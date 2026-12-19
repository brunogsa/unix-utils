import json
from inspect import unwrap
from pathlib import Path
import runpy

import pytest


SCRIPT = Path(__file__).resolve().parents[1] / "pin-pr-snapshot.py"
REPOSITORY = "owner/repo"
HEAD = "1" * 40
REPORTED_BASE = "2" * 40
TARGET = "3" * 40
PATCH_HEADER = "diff --git a/sample.txt b/sample.txt\n--- a/sample.txt\n+++ b/sample.txt\n"
PATCH = PATCH_HEADER + "@@ -3,3 +3,3 @@\n before\n-old\n+new\n after\n"
GITHUB_PATCH = PATCH_HEADER + "@@ -4 +4 @@\n-old\n+new\n"
FILES = [[{"filename": "sample.txt", "status": "modified", "additions": 1, "deletions": 1}]]


@pytest.fixture
def snapshot_inputs(monkeypatch, tmp_path):
    prepare = runpy.run_path(str(SCRIPT), run_name="pin-pr-snapshot")["prepare"]
    module = unwrap(prepare).__globals__
    (tmp_path / "repo").mkdir()
    pr = {
        "number": 7,
        "state": "open",
        "html_url": "https://github.com/owner/repo/pull/7",
        "changed_files": 1,
        "head": {"sha": HEAD, "ref": "feature"},
        "base": {"sha": REPORTED_BASE, "ref": "main", "repo": {"default_branch": "main"}},
    }
    (tmp_path / "pr.json").write_text(json.dumps(pr))
    inputs = {
        "local_patch": PATCH,
        "remote_pr": pr,
        "remote_patch": GITHUB_PATCH,
        "remote_files": FILES,
        "target_merge_base": REPORTED_BASE,
        "live_target": TARGET,
    }

    def github(endpoint, *options):
        if endpoint.endswith("/git/ref/heads/main"):
            return json.dumps({
                "ref": "refs/heads/main", "object": {"sha": inputs["live_target"], "type": "commit"},
            })
        if "/files?" in endpoint:
            return json.dumps(inputs["remote_files"])
        if options:
            return inputs["remote_patch"]
        return json.dumps(inputs["remote_pr"])

    def git(clone, *args):
        assert clone == tmp_path / "repo"
        if args[0] == "rev-parse":
            return {"refs/pinned/head": HEAD, "refs/pinned/base": TARGET}[args[-1]] + "\n"
        if args[0] == "merge-base":
            return (inputs["target_merge_base"] if args[1] == TARGET else REPORTED_BASE) + "\n"
        if "--name-status" in args:
            return "M\0sample.txt\0"
        assert args[0] == "diff"
        return inputs["local_patch"]

    monkeypatch.setitem(module, "github", github)
    monkeypatch.setitem(module, "git", git)
    return module, tmp_path, inputs


def test_accepts_matching_changed_lines_when_target_advances_without_changing_merge_base(snapshot_inputs):
    module, directory, _ = snapshot_inputs
    snapshot = module["prepare"](REPOSITORY, 7, directory)

    assert snapshot["base_sha"] == TARGET
    assert snapshot["reported_base_sha"] == REPORTED_BASE
    assert snapshot["merge_base"] == REPORTED_BASE
    assert snapshot["head_sha"] == HEAD
    assert Path(snapshot["diff"]).read_text() == PATCH
    assert (directory / "commentable-lines.txt").read_text() == "sample.txt:4\n"
    assert (directory / "skipped-deleted.txt").read_text() == ""
    assert (directory / "skipped-binary.txt").read_text() == ""
    assert json.loads((directory / "snapshot.json").read_text()) == snapshot


def test_accepts_matching_changed_lines_with_an_unterminated_final_context_line(snapshot_inputs):
    module, directory, inputs = snapshot_inputs
    inputs["local_patch"] += "\\ No newline at end of file\n"

    snapshot = module["prepare"](REPOSITORY, 7, directory)

    assert Path(snapshot["diff"]).read_text() == inputs["local_patch"]
    assert (directory / "commentable-lines.txt").read_text() == "sample.txt:4\n"


@pytest.mark.parametrize("changed_line", ["-old\n", "+new\n"])
def test_rejects_a_diff_disagreement_about_a_changed_lines_final_newline(snapshot_inputs, changed_line):
    module, directory, inputs = snapshot_inputs
    inputs["local_patch"] = PATCH.replace(changed_line, changed_line + "\\ No newline at end of file\n")

    with pytest.raises(ValueError, match="changed lines"):
        module["prepare"](REPOSITORY, 7, directory)

    assert not (directory / "snapshot.json").exists()


@pytest.mark.parametrize(
    ("key", "value", "diagnostic"),
    [
        ("live_target", "5" * 40, "live target"),
        ("target_merge_base", "5" * 40, "merge bases"),
        ("remote_files", [[]], "file count"),
        ("remote_files", [[{**FILES[0][0], "filename": "other.txt"}]], "files differ"),
        ("remote_files", [[{**FILES[0][0], "additions": 2}]], "change counts"),
        ("remote_patch", GITHUB_PATCH.replace("+new\n", ""), "incomplete"),
        ("remote_patch", GITHUB_PATCH.replace("+new\n", "+different\n"), "changed lines"),
        ("remote_patch", GITHUB_PATCH.replace("@@ -4 +4 @@", "@@ -4 +5 @@"), "changed lines"),
        ("remote_patch", "", "diff files"),
    ],
)
def test_rejects_moved_refs_or_incomplete_and_inconsistent_github_diffs(
    snapshot_inputs, key, value, diagnostic
):
    module, directory, inputs = snapshot_inputs
    inputs[key] = value

    with pytest.raises(ValueError, match=diagnostic):
        module["prepare"](REPOSITORY, 7, directory)

    assert not (directory / "snapshot.json").exists()

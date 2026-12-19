import importlib.util
import json
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parents[1]
CHECKOUT_SCRIPTS = SCRIPTS.parent if SCRIPTS.name == "mutants" else SCRIPTS
SCRIPT = SCRIPTS / "prepare-review-context.py"
SPEC = importlib.util.spec_from_file_location("prepare-review-context", SCRIPT)
assert SPEC is not None and SPEC.loader is not None
prepare_review_context = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(prepare_review_context)


def git(repo, *arguments):
    return subprocess.check_output(["git", "-C", str(repo), *arguments], text=True).strip()


def commit(repo, message):
    git(repo, "add", "--all")
    git(repo, "commit", "-m", message)
    return git(repo, "rev-parse", "HEAD")


def write(repo, name, content):
    path = repo / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


@pytest.fixture
def repository(tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    git(repo, "init")
    git(repo, "config", "user.name", "Review tests")
    git(repo, "config", "user.email", "review@example.test")
    git(repo, "config", "commit.gpgsign", "false")
    return repo


@pytest.fixture
def run_review(monkeypatch, capsys):
    def run(repo, out_dir, revisions, *flags):
        base, start, reviewed = revisions
        argv = [
            str(SCRIPT), "--repo", str(repo), "--base-sha", base, "--start-sha", start,
            "--reviewed-sha", reviewed, "--out-dir", str(out_dir), *flags,
        ]
        monkeypatch.setattr(sys, "argv", argv)
        exit_code = prepare_review_context.main()
        return exit_code, capsys.readouterr().err

    return run


def test_should_pin_rereview_changes_and_preserve_both_instruction_scopes_when_a_file_moves(repository, tmp_path, run_review):
    repo = repository
    write(repo, "AGENTS.md", "Root instructions\n")
    (repo / "CLAUDE.md").symlink_to("AGENTS.md")
    write(repo, "from/AGENTS.md", "Original scope\n")
    write(repo, "to/AGENTS.md", "Destination scope\n")
    write(repo, "other/AGENTS.md", "Outside scope\n")
    write(repo, "from/file.txt", "File subject to review\n")
    base = commit(repo, "Base revision")
    write(repo, "other/unrelated.txt", "prior work\n")
    start = commit(repo, "Earlier review")
    git(repo, "mv", "from/file.txt", "to/file.txt")
    write(repo, "to/AGENTS.md", "Proposed scope\n")
    reviewed = commit(repo, "Rename within branch")
    out = tmp_path / "context"

    exit_code, stderr = run_review(repo, out, (base, start, reviewed))

    assert exit_code == 0, stderr
    assert "R100\tfrom/file.txt\tto/file.txt" in (out / "changed-paths.txt").read_text()
    assert "rename from from/file.txt" in (out / "diff.patch").read_text()
    messages = (out / "commit-messages.txt").read_text()
    assert "Rename within branch" in messages
    assert "Earlier review" not in messages
    rules = (out / "base-rules.md").read_text()
    assert rules.count("Root instructions") == 1
    assert "`CLAUDE.md` → `AGENTS.md`" in rules
    assert "Original scope" in rules
    assert "Destination scope" in rules
    assert "Proposed scope" not in rules
    assert "Outside scope" not in rules
    context = json.loads((out / "context.json").read_text())
    assert context["base_sha"] == base
    assert context["start_sha"] == start
    assert context["reviewed_sha"] == reviewed
    assert context["working_tree"] is False


def test_should_leave_an_explicit_empty_rule_inventory_and_ignore_configured_diff_programs(repository, tmp_path, run_review):
    repo = repository
    write(repo, ".gitattributes", "*.txt diff=review-hook\n")
    write(repo, "body.txt", "old value\n")
    base = commit(repo, "Base snapshot")
    write(repo, "body.txt", "new value\n")
    reviewed = commit(repo, "Update body")
    git(repo, "config", "diff.review-hook.command", "false")
    git(repo, "config", "diff.review-hook.textconv", "false")
    git(repo, "config", "core.fsmonitor", "/no/such/fsmonitor")
    out = tmp_path / "context"

    exit_code, stderr = run_review(repo, out, (base, base, reviewed))

    assert exit_code == 0, stderr
    assert "+new value" in (out / "diff.patch").read_text()
    assert "No applicable base instructions" in (out / "base-rules.md").read_text()


def test_should_fail_before_publishing_readiness_when_an_applicable_base_link_is_unavailable(repository, tmp_path, run_review):
    repo = repository
    (repo / "AGENTS.md").symlink_to("missing/AGENTS.md")
    write(repo, "file.txt", "before\n")
    base = commit(repo, "Unavailable instructions")
    write(repo, "file.txt", "after\n")
    reviewed = commit(repo, "Review change")
    out = tmp_path / "context"

    exit_code, stderr = run_review(repo, out, (base, base, reviewed))

    assert exit_code == 1
    assert "AGENTS.md" in stderr
    assert not (out / "context.json").exists()


@pytest.mark.parametrize("target", [
    pytest.param("/other-project/AGENTS.md", id="absolute"),
    pytest.param("AGENTS.md", id="cyclic"),
])
def test_rejects_invalid_base_instruction_links_before_publishing_readiness(repository, tmp_path, target, run_review):
    repo = repository
    (repo / "AGENTS.md").symlink_to(target)
    write(repo, "file.txt", "before\n")
    base = commit(repo, "Invalid instruction link")
    write(repo, "file.txt", "after\n")
    reviewed = commit(repo, "Review change")
    out = tmp_path / "context"

    exit_code, stderr = run_review(repo, out, (base, base, reviewed))

    assert exit_code == 1
    assert f"Invalid base instruction link: AGENTS.md → {target}" in stderr
    assert not (out / "context.json").exists()


def test_base_instructions_follow_a_relative_link_through_its_parent_directory(repository, tmp_path, run_review):
    write(repository, 'rules.md', 'Shared review instructions\n')
    write(repository, 'sub/file.txt', 'before\n')
    (repository / 'sub/AGENTS.md').symlink_to('../rules.md')
    base = commit(repository, 'Shared scoped rules')
    write(repository, 'sub/file.txt', 'after\n')
    reviewed = commit(repository, 'Proposed change')
    out = tmp_path / 'context'

    exit_code, stderr = run_review(repository, out, (base, base, reviewed))

    assert exit_code == 0, stderr
    assert 'Shared review instructions' in (out / 'base-rules.md').read_text()


def test_base_instructions_follow_a_chain_of_distinct_relative_links(repository, tmp_path, run_review):
    write(repository, 'rules.md', 'Shared review instructions\n')
    write(repository, 'file.txt', 'before\n')
    (repository / 'AGENTS.md').symlink_to('alias.md')
    (repository / 'alias.md').symlink_to('rules.md')
    base = commit(repository, 'Linked rules')
    write(repository, 'file.txt', 'after\n')
    reviewed = commit(repository, 'Proposed change')
    out = tmp_path / 'context'

    exit_code, stderr = run_review(repository, out, (base, base, reviewed))

    assert exit_code == 0, stderr
    assert 'Shared review instructions' in (out / 'base-rules.md').read_text()


def test_should_fail_when_the_requested_reviewed_commit_no_longer_matches_head(repository, tmp_path, run_review):
    repo = repository
    write(repo, "file.txt", "before\n")
    base = commit(repo, "Base snapshot")
    write(repo, "file.txt", "after\n")
    commit(repo, "Advance HEAD")
    out = tmp_path / "context"

    exit_code, stderr = run_review(repo, out, (base, base, base))

    assert exit_code == 1
    assert "HEAD" in stderr
    assert not (out / "context.json").exists()


def test_should_include_tracked_working_changes_and_label_untracked_files_outside_scope(repository, tmp_path, run_review):
    repo = repository
    write(repo, "file.txt", "committed\n")
    reviewed = commit(repo, "Base snapshot")
    write(repo, "file.txt", "tracked edit\n")
    write(repo, "untracked.txt", "untracked edit\n")
    out = tmp_path / "context"

    exit_code, stderr = run_review(repo, out, (reviewed, reviewed, reviewed), "--working-tree")

    assert exit_code == 0, stderr
    patch = (out / "diff.patch").read_text()
    assert "+tracked edit" in patch
    assert "untracked.txt" not in patch
    context = json.loads((out / "context.json").read_text())
    assert context["working_tree"] is True
    assert context["scope"] == "committed range and tracked working-tree changes"


def test_should_exclude_imported_base_commits_during_rereview(repository, tmp_path, run_review):
    repo = repository
    write(repo, "base.txt", "before\n")
    base = commit(repo, "Base snapshot")
    review_branch = git(repo, "branch", "--show-current")
    git(repo, "branch", "integration")
    write(repo, "reviewed.txt", "already reviewed\n")
    start = commit(repo, "Reviewed work")
    git(repo, "switch", "integration")
    write(repo, "base.txt", "imported value\n")
    base_tip = commit(repo, "Imported change")
    git(repo, "switch", review_branch)
    git(repo, "merge", "--no-ff", "--no-edit", "integration")
    reviewed = git(repo, "rev-parse", "HEAD")
    out = tmp_path / "no-new-work"

    exit_code, stderr = run_review(repo, out, (base, start, reviewed), "--exclude-through", base_tip)

    assert exit_code == 0, stderr
    assert not json.loads((out / "context.json").read_text())["has_changes"]
    assert not (out / "changed-paths.txt").read_text()
    assert "Imported change" not in (out / "commit-messages.txt").read_text()

    write(repo, "reviewed.txt", "new value\n")
    reviewed = commit(repo, "New work")
    out = tmp_path / "new-work"

    exit_code, stderr = run_review(repo, out, (base, start, reviewed), "--exclude-through", base_tip)

    assert exit_code == 0, stderr
    assert json.loads((out / "context.json").read_text())["has_changes"]
    patch = (out / "diff.patch").read_text()
    assert "+new value" in patch
    assert "imported value" not in patch
    assert (out / "changed-paths.txt").read_text() == "M\treviewed.txt\n"


def test_should_keep_conflict_resolution_hunks_during_rereview(repository, tmp_path, run_review):
    repo = repository
    write(repo, "shared.txt", "original\n")
    base = commit(repo, "Base snapshot")
    review_branch = git(repo, "branch", "--show-current")
    git(repo, "branch", "integration")
    write(repo, "shared.txt", "reviewed edit\n")
    start = commit(repo, "Reviewed work")
    git(repo, "switch", "integration")
    write(repo, "shared.txt", "base edit\n")
    base_tip = commit(repo, "Imported change")
    git(repo, "switch", review_branch)
    with pytest.raises(subprocess.CalledProcessError):
        git(repo, "merge", "--no-ff", "--no-edit", "integration")
    write(repo, "shared.txt", "resolved edit\n")
    reviewed = commit(repo, "Resolve conflict")
    out = tmp_path / "context"

    exit_code, stderr = run_review(repo, out, (base, start, reviewed), "--exclude-through", base_tip)

    assert exit_code == 0, stderr
    assert json.loads((out / "context.json").read_text())["has_changes"]
    assert "++resolved edit" in (out / "diff.patch").read_text()
    assert (out / "changed-paths.txt").read_text() == "MM\tshared.txt\n"


def test_should_reuse_the_supplied_full_pr_patch_and_read_change_metadata_from_the_pinned_range(repository, tmp_path, run_review):
    repo = repository
    write(repo, "file.txt", "before\n")
    base = commit(repo, "Base snapshot")
    write(repo, "file.txt", "after\n")
    reviewed = commit(repo, "Update")
    patch = subprocess.check_output(["git", "-C", str(repo), "diff", base, reviewed]) + b"\n"
    supplied = tmp_path / "adapter.patch"
    supplied.write_bytes(patch)
    out = tmp_path / "context"

    exit_code, stderr = run_review(repo, out, (base, base, reviewed), "--diff-file", str(supplied))

    assert exit_code == 0, stderr
    assert (out / "diff.patch").read_bytes() == patch
    assert (out / "changed-paths.txt").read_text() == "M\tfile.txt\n"
    assert json.loads((out / "context.json").read_text())["supplied_diff"]


def test_cli_describes_the_pinned_review_arguments():
    result = subprocess.run(
        [sys.executable, str(CHECKOUT_SCRIPTS / SCRIPT.name), "--help"],
        capture_output=True,
        text=True,
    )

    assert result.returncode == 0, result.stderr
    assert "--reviewed-sha" in result.stdout
    assert "--out-dir" in result.stdout

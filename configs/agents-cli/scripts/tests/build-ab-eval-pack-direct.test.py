import importlib.util
import json
import os
import shutil
import subprocess
from pathlib import Path
from unittest.mock import patch

import pytest


@pytest.fixture
def pack_builder():
    script = Path(__file__).resolve().parents[1] / "build-ab-eval-pack.py"
    spec = importlib.util.spec_from_file_location("build-ab-eval-pack", script)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize(
    ("seed", "expected"),
    [(7, {"X": "top-down", "Y": "bottom-up"}), (2, {"X": "bottom-up", "Y": "top-down"})],
)
def test_seed_assigns_a_reproducible_blind_label_to_each_mode(pack_builder, seed, expected):
    assert pack_builder.get_modes_by_label(seed) == expected


def test_preserves_the_usage_cost_and_duration_fields(pack_builder, tmp_path):
    path = tmp_path / "usage.json"
    path.write_text(json.dumps({
        "total": 12.45, "main_cost": 4.44, "subagent_cost": 8.01,
        "compactions": 2, "kpis": {"session_hours": 1.75},
    }))

    cost = pack_builder.get_cost_fields(path)

    assert cost == {
        "total": 12.45, "main_cost": 4.44, "subagent_cost": 8.01,
        "session_hours": 1.75, "compactions": 2,
    }
    assert pack_builder.format_cost_line("top-down", cost) == (
        "top-down: total=$12.45 main=$4.44 subagents=$8.01 hours=1.75 compactions=2"
    )


def test_formats_missing_cost_and_duration_without_inventing_measurements(pack_builder):
    assert pack_builder.get_cost_fields(None) is None
    assert pack_builder.format_cost_line("bottom-up", None) == "bottom-up: cost n/a (no usage report given)"
    cost = dict.fromkeys(("total", "main_cost", "subagent_cost", "session_hours", "compactions"))
    assert pack_builder.format_cost_line("bottom-up", cost) == (
        "bottom-up: total=n/a main=n/a subagents=n/a hours=n/a compactions=n/a"
    )


def test_refuses_a_malformed_usage_report(pack_builder, tmp_path):
    path = tmp_path / "usage.json"
    path.write_text("{broken JSON")

    with pytest.raises(pack_builder.UsageError, match="cannot read usage report"):
        pack_builder.get_cost_fields(path)


def answer_key(count):
    return "\n".join(
        f"### Q{number} (behavior)\nWhat does export step {number} do?\nAnswer: Private expected behavior\n"
        for number in range(1, count + 1)
    )


def test_reader_questions_preserve_locations_and_behavior_without_answers(pack_builder, tmp_path):
    path = tmp_path / "answer-key.md"
    path.write_text(
        answer_key(14) + "\n### Q15 (location)\nWhere is the export implemented?\n  Change: src/export.py\n"
    )

    questions = pack_builder.get_readers_questions_text(path)

    assert questions.startswith("### Q1 (behavior)\nWhat does export step 1 do?\n")
    assert questions.endswith("### Q15 (location)\nWhere is the export implemented?\n")
    assert questions.count("### Q") == 15
    assert "\n\n### Q2 (behavior)\n" in questions
    assert "Answer:" not in questions
    assert "Change:" not in questions
    assert "src/export.py" not in questions


@pytest.mark.parametrize(
    ("contents", "diagnostic"),
    [
        (answer_key(9), "must hold 10 to 15 questions; got 9"),
        (answer_key(16), "must hold 10 to 15 questions; got 16"),
        ("unexpected preamble\n" + answer_key(10), "must open with"),
        (answer_key(10).replace("### Q5", "### Q4"), "expected Q5, got Q4"),
        (answer_key(10).replace("Answer: Private expected behavior\n", "", 1), "exactly one 'Answer:' line; got 0"),
        (answer_key(10).replace("Answer: Private expected behavior", "Change: src/export.py", 1), "must start with 'Answer:'"),
    ],
    ids=["too-few", "too-many", "preamble", "repeated", "without-answer", "wrong-kind"],
)
def test_rejects_invalid_answers_before_creating_reader_questions(pack_builder, tmp_path, contents, diagnostic):
    path = tmp_path / "answer-key.md"
    path.write_text(contents)

    with pytest.raises(pack_builder.UsageError, match=diagnostic):
        pack_builder.get_readers_questions_text(path)


def test_refuses_a_pack_destination_with_existing_content(pack_builder, tmp_path):
    (tmp_path / "existing.txt").write_text("previous pack")

    with pytest.raises(pack_builder.UsageError, match="already holds files"):
        pack_builder.require_empty_out_dir(tmp_path)


def test_writes_each_snapshot_under_the_assigned_blind_label(pack_builder, tmp_path):
    spec = tmp_path / "spec.md"
    spec.write_text("# Spec: Widget export\n")
    out = tmp_path / "pack"
    snapshots = {
        "top-down": {"diff": "top-down patch", "tests": ["tests/export.test.py"]},
        "bottom-up": {"diff": "bottom-up patch", "tests": []},
    }
    key = {"seed": 2, "labels": {"X": {"mode": "bottom-up"}, "Y": {"mode": "top-down"}}}

    pack_builder.write_pack(out, spec, snapshots, {"X": "bottom-up", "Y": "top-down"}, key)

    assert (out / "judge" / "X" / "diff.patch").read_text() == "bottom-up patch"
    assert (out / "judge" / "X" / "tests.txt").read_text() == ""
    assert (out / "judge" / "Y" / "diff.patch").read_text() == "top-down patch"
    assert (out / "judge" / "Y" / "tests.txt").read_text() == "tests/export.test.py\n"
    assert (out / "judge" / "spec.md").read_text() == "# Spec: Widget export\n"
    assert json.loads((out / "key.json").read_text()) == key


def test_missing_cli_arguments_produce_a_usage_diagnostic(pack_builder, capsys):
    assert pack_builder.main([]) == 1
    output = capsys.readouterr()
    assert not output.out
    assert "--base" in output.err
    assert "See --help." in output.err


def test_help_names_the_readers_and_blind_review_options(pack_builder, capsys):
    assert pack_builder.main(["--help"]) == 0
    output = capsys.readouterr()
    assert "--answer-key" in output.out
    assert "--review-dir" in output.out
    assert not output.err


def test_missing_answer_key_and_existing_review_destination_are_refused(pack_builder, tmp_path):
    missing = tmp_path / "answer-key.md"
    with pytest.raises(pack_builder.UsageError, match=f"cannot read answer key {missing}"):
        pack_builder.get_readers_questions_text(missing)
    (tmp_path / "X").mkdir()
    with pytest.raises(pack_builder.UsageError, match="already exists; give a --review-dir without an X or Y folder"):
        pack_builder.get_review_copy_dirs(tmp_path)


def test_empty_patch_requires_no_git_repository(pack_builder, tmp_path):
    pack_builder.require_patch_applies_to_base(repo=tmp_path, base="missing", patch_text="", label="X")


def isolated_git_environment(home):
    home.mkdir()
    identity = {"GIT_AUTHOR_NAME": "Ana Souza", "GIT_AUTHOR_EMAIL": "ana@example.com"}
    environment = {
        "PATH": os.environ["PATH"], "HOME": str(home), "GIT_CONFIG_NOSYSTEM": "1",
        **identity, "GIT_COMMITTER_NAME": identity["GIT_AUTHOR_NAME"],
        "GIT_COMMITTER_EMAIL": identity["GIT_AUTHOR_EMAIL"],
    }
    return patch.dict(os.environ, environment, clear=True)


def git(repo, *args, input_data=None):
    return subprocess.run(
        ["git", "-C", str(repo), *args], input=input_data, check=True, capture_output=True,
    ).stdout.decode().strip()


def seed_review_history(repo, commits):
    git(repo, "init", "-q", "--template=", "-b", "main")
    stream = b""
    for index, (branch, subject, files) in enumerate(commits):
        message = subject.encode()
        stream += f"commit refs/heads/{branch}\n".encode()
        if index == 0:
            stream += b"mark :1\n"
        stream += b"committer Ana Souza <ana@example.com> 1700000000 +0000\n"
        stream += f"data {len(message)}\n".encode() + message + b"\n"
        if index > 0:
            stream += b"from :1\n"
        for path, contents in files.items():
            stream += f"M 100644 inline {path}\ndata {len(contents)}\n".encode() + contents + b"\n"
        stream += b"\n"
    git(repo, "fast-import", "--quiet", input_data=stream)


@pytest.fixture(scope="module")
def committed_review_history(tmp_path_factory):
    root = tmp_path_factory.mktemp("committed-review-history")
    repo = root / "repo"
    repo.mkdir()
    with isolated_git_environment(root / "home"):
        seed_review_history(repo, [
            ("main", "base", {"export.test.py": b"EXPECTED = 'base'\n"}),
            ("top", "export stream", {
                "export.test.py": b"EXPECTED = 'stream'\n", "plan_widget.md": b"tdd-mode: top\n",
            }),
            ("bottom", "export buffer", {
                "export.test.py": b"EXPECTED = 'buffer'\n", "plan_widget.md": b"tdd-mode: bottom\n",
            }),
            ("binary", "binary export", {"binary.dat": b"\x00\xff\x00"}),
            ("main", "later", {"local.md": b"unrelated later commit"}),
        ])
        git(repo, "reset", "--hard", "-q")
        base = git(repo, "rev-parse", "HEAD^")
    return repo, base


@pytest.fixture
def review_repository(committed_review_history, tmp_path):
    template, base = committed_review_history
    repo = tmp_path / "repo"
    shutil.copytree(template, repo)
    with isolated_git_environment(tmp_path / "home"):
        yield repo, base


def test_builds_blind_review_copies_from_real_git_branches(pack_builder, tmp_path, capsys, review_repository):
    repo, base = review_repository
    spec_path = tmp_path / "spec.md"
    spec_path.write_text("# Widget export\n")
    answer_path = tmp_path / "answer-key.md"
    answer_path.write_text(answer_key(10))
    out = tmp_path / "pack"
    review_dir = tmp_path / "review"
    (repo / "export.test.py").write_text("EXPECTED = 'caller work'\n")
    (repo / "staged.md").write_text("uncommitted work")
    git(repo, "add", "export.test.py", "staged.md")

    def observe_git(command, **options):
        assert command[0] == "git"
        if command[3] != "clone":
            return subprocess.run(command, **options)
        assert Path(command[-2]).resolve() == repo.resolve()
        result = subprocess.run(command, **options)
        assert not (Path(command[-1]) / "local.md").exists()
        return result

    with patch.object(pack_builder, "subprocess", wraps=subprocess) as subprocess_spy:
        subprocess_spy.run.side_effect = observe_git
        assert pack_builder.main([
            "--repo", str(repo), "--base", base, "--top-down", "top", "--bottom-up", "bottom",
            "--spec", str(spec_path), "--out", str(out), "--seed", "7", "--review-dir", str(review_dir),
            "--answer-key", str(answer_path),
        ]) == 0
    assert git(repo, "status", "--porcelain") == "M  export.test.py\nA  staged.md"
    assert git(repo, "show", ":export.test.py") == "EXPECTED = 'caller work'"
    for label in ("X", "Y"):
        copy = review_dir / label
        parent, subject, patch_text = git(copy, "show", "--format=%P%n%s", "--binary", "HEAD").split("\n", 2)
        assert parent == base
        assert subject == f"candidate {label}"
        assert patch_text.strip() == (out / "judge" / label / "diff.patch").read_text().strip()
        assert git(copy, "for-each-ref", "--format=%(refname)") == "refs/heads/candidate"
        assert git(copy, "status", "--porcelain") == ""
        assert git(copy, "remote") == ""
    output = capsys.readouterr()
    assert f"readers' questions: {out / 'questions.md'}" in output.out
    assert f"review copy X: {review_dir / 'X'}" in output.out
    assert f"review copy Y: {review_dir / 'Y'}" in output.out
    assert not output.err

    assert (review_dir / "X" / "export.test.py").read_text() == "EXPECTED = 'stream'\n"
    assert (review_dir / "Y" / "export.test.py").read_text() == "EXPECTED = 'buffer'\n"
    assert not (review_dir / "X" / "plan_widget.md").exists()
    assert not (review_dir / "X" / "local.md").exists()
    assert {entry.name for entry in out.iterdir()} == {"judge", "key.json", "questions.md"}
    assert (out / "questions.md").read_text().count("### Q") == 10
    assert "Answer:" not in (out / "questions.md").read_text()
    assert (out / "judge" / "Y" / "tests.txt").read_text() == "export.test.py\n"
    assert json.loads((out / "key.json").read_text())["labels"]["X"]["branch"] == "top"


def test_binary_patch_is_refused_before_writing_pack_or_review_copies(pack_builder, tmp_path, review_repository):
    repo, base = review_repository
    spec_path = tmp_path / "spec.md"
    spec_path.write_text("# Widget export\n")
    out = tmp_path / "pack"
    review_dir = tmp_path / "review"

    with pytest.raises(pack_builder.UsageError, match="label X's diff.patch does not apply cleanly"):
        pack_builder.build_pack(pack_builder.parse_args([
            "--repo", str(repo), "--base", base, "--top-down", "binary", "--bottom-up", base,
            "--spec", str(spec_path), "--out", str(out), "--seed", "7", "--review-dir", str(review_dir),
        ]))
    assert not out.exists()
    assert not review_dir.exists()


def test_review_copies_can_be_built_when_the_source_is_already_on_candidate_branch(pack_builder, tmp_path, review_repository):
    repo, base = review_repository
    git(repo, "checkout", "-q", "-b", "candidate", "main")
    source_head = git(repo, "rev-parse", "HEAD")
    source_refs = git(repo, "for-each-ref", "--format=%(refname) %(objectname)")
    spec_path = tmp_path / "spec.md"
    spec_path.write_text("# Widget export\n")
    review_dir = tmp_path / "review"

    assert pack_builder.main([
        "--repo", str(repo), "--base", base, "--top-down", "top", "--bottom-up", "bottom",
        "--spec", str(spec_path), "--out", str(tmp_path / "pack"), "--seed", "7", "--review-dir", str(review_dir),
    ]) == 0

    for label in ("X", "Y"):
        copy = review_dir / label
        assert git(copy, "rev-parse", "HEAD^") == base
        assert git(copy, "for-each-ref", "--format=%(refname)") == "refs/heads/candidate"
        assert git(copy, "branch", "--show-current") == "candidate"
    assert git(repo, "branch", "--show-current") == "candidate"
    assert git(repo, "rev-parse", "HEAD") == source_head
    assert git(repo, "for-each-ref", "--format=%(refname) %(objectname)") == source_refs
    assert git(repo, "status", "--porcelain") == ""


def test_review_copy_has_a_candidate_commit_even_when_its_patch_is_empty(pack_builder, tmp_path, review_repository):
    repo, base = review_repository
    copy = tmp_path / "X"

    pack_builder.create_review_copy(repo=repo, base=base, patch_text="", label="X", copy_dir=copy)

    assert git(copy, "show", "--format=%P%n%s", "--binary", "HEAD") == f"{base}\ncandidate X"
    assert (copy / "export.test.py").read_text() == "EXPECTED = 'base'\n"

import importlib.util
import json
import os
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
        answer_key(9) + "\n### Q10 (location)\nWhere is the export implemented?\nChange: src/export.py\n"
    )

    questions = pack_builder.get_readers_questions_text(path)

    assert questions.startswith("### Q1 (behavior)\nWhat does export step 1 do?\n")
    assert questions.endswith("### Q10 (location)\nWhere is the export implemented?\n")
    assert questions.count("### Q") == 10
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


def test_builds_blind_review_copies_from_real_git_branches(pack_builder, tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    home = tmp_path / "home"
    home.mkdir()
    identity = {"GIT_AUTHOR_NAME": "Ana Souza", "GIT_AUTHOR_EMAIL": "ana@example.com"}
    environment = {
        "PATH": os.environ["PATH"], "HOME": str(home), "GIT_CONFIG_NOSYSTEM": "1",
        **identity, "GIT_COMMITTER_NAME": identity["GIT_AUTHOR_NAME"],
        "GIT_COMMITTER_EMAIL": identity["GIT_AUTHOR_EMAIL"],
    }

    def git(*args):
        return subprocess.run(
            ["git", "-C", str(repo), *args], check=True, capture_output=True, text=True,
        ).stdout.strip()

    spec_path = tmp_path / "spec.md"
    spec_path.write_text("# Widget export\n")
    out = tmp_path / "pack"
    review_dir = tmp_path / "review"
    with patch.dict(os.environ, environment, clear=True):
        git("init", "-q", "-b", "main")
        git("commit", "--allow-empty", "-qm", "base")
        for branch, value in (("top", "stream"), ("bottom", "buffer")):
            git("checkout", "-qb", branch, "main")
            (repo / "export.test.py").write_text(f"EXPECTED = {value!r}\n")
            (repo / "plan_widget.md").write_text(f"tdd-mode: {branch}\n")
            git("add", "-A")
            git("commit", "-qm", f"export {value}")
        git("checkout", "-q", "main")
        base = git("rev-parse", "HEAD")
        assert pack_builder.main([
            "--repo", str(repo), "--base", base, "--top-down", "top", "--bottom-up", "bottom",
            "--spec", str(spec_path), "--out", str(out), "--seed", "7", "--review-dir", str(review_dir),
        ]) == 0

    assert (review_dir / "X" / "export.test.py").read_text() == "EXPECTED = 'stream'\n"
    assert (review_dir / "Y" / "export.test.py").read_text() == "EXPECTED = 'buffer'\n"
    assert not (review_dir / "X" / "plan_widget.md").exists()
    assert (out / "judge" / "Y" / "tests.txt").read_text() == "export.test.py\n"
    assert json.loads((out / "key.json").read_text())["labels"]["X"]["branch"] == "top"

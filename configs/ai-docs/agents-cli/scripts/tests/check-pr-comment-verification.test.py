import importlib
import json
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
run_python_cli = importlib.import_module("python_cli").run_python_cli

CHECKER = Path(__file__).resolve().parents[1] / "check-pr-comment-verification.py"


def run_subprocess_cli(script, *args):
    return subprocess.run(
        [sys.executable, str(script), *args], capture_output=True, text=True, check=False,
    )


def run_checker(tmp_path, targets, results, *, runner=run_subprocess_cli):
    targets_path = tmp_path / "targets.json"
    results_path = tmp_path / "results.json"
    targets_path.write_text(json.dumps(targets), encoding="utf-8")
    results_path.write_text(json.dumps(results), encoding="utf-8")
    return runner(CHECKER, "--targets", str(targets_path), "--results", str(results_path))


def test_returns_all_verifications_in_target_order(tmp_path):
    first = {"target_id": "thread-1", "status": "solved", "evidence": "test passed"}
    second = {"target_id": "thread-2", "status": "not solved", "evidence": "still fails"}

    run = run_checker(tmp_path, ["thread-1", "thread-2"], [second, first])

    assert run.returncode == 0, run.stderr
    assert json.loads(run.stdout) == {"verified": [first, second], "retry": [], "unexpected": []}


def test_retries_missing_duplicate_and_invalid_results_while_keeping_valid_rows(tmp_path):
    valid = {"target_id": "valid", "status": "solved", "evidence": "test passed"}
    duplicate = {"target_id": "duplicate", "status": "solved", "evidence": "code changed"}
    invalid_status = {"target_id": "invalid-status", "status": "fixed", "evidence": "test passed"}
    blank_evidence = {"target_id": "blank-evidence", "status": "solved", "evidence": "  "}
    unknown = {"target_id": "unrequested", "status": "solved", "evidence": "test passed"}

    run = run_checker(
        tmp_path,
        ["absent", "duplicate", "invalid-status", "blank-evidence", "valid"],
        [valid, duplicate, {"target_id": "duplicate"}, invalid_status, blank_evidence, unknown],
        runner=run_python_cli,
    )

    assert run.returncode == 1, run.stderr
    assert json.loads(run.stdout) == {
        "verified": [valid],
        "retry": ["absent", "duplicate", "invalid-status", "blank-evidence"],
        "unexpected": ["unrequested"],
    }


def test_rejects_an_unattributed_row_even_when_every_target_has_a_valid_result(tmp_path):
    valid = {"target_id": "thread-1", "status": "solved", "evidence": "test passed"}

    run = run_checker(tmp_path, ["thread-1"], [valid, {"target_id": ["unusable"]}], runner=run_python_cli)

    assert run.returncode == 1, run.stderr
    assert json.loads(run.stdout) == {"verified": [valid], "retry": [], "unexpected": []}
    assert "row 2" in run.stderr


@pytest.mark.parametrize(
    ("targets", "results"),
    [([], []), (["same", "same"], []), (["  "], []), ([12], []), (["thread-1"], {})],
)
def test_rejects_invalid_top_level_input(tmp_path, targets, results):
    run = run_checker(tmp_path, targets, results)

    assert run.returncode == 2
    assert not run.stdout
    assert "can't open file" not in run.stderr

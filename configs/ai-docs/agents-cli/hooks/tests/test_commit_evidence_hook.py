import importlib.util
import io
import json
import sys
from pathlib import Path

import pytest


@pytest.fixture
def hook():
    path = Path(__file__).resolve().parents[1] / "check-tdd-coder-commit-evidence.py"
    spec = importlib.util.spec_from_file_location("check-tdd-coder-commit-evidence", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize("agent_type", ["tdd-coder", "tdd-red-verifier"])
def test_a_check_failure_produces_a_denial_with_the_error(hook, monkeypatch, capsys, agent_type):
    def fail(*_):
        raise OSError("evidence file unreadable")

    payload = {"agent_type": agent_type, "tool_name": "Bash", "tool_input": {"command": "git commit"}}
    monkeypatch.setattr(hook, "get_commit_problem", fail)
    monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps(payload)))

    assert hook.main() == 0
    output = json.loads(capsys.readouterr().out)["hookSpecificOutput"]
    assert output["permissionDecision"] == "deny"
    assert "OSError: evidence file unreadable" in output["permissionDecisionReason"]


def test_gated_calls_ignore_payloads_without_a_command(hook, monkeypatch, capsys):
    payload = {"agent_type": "tdd-coder", "tool_name": "Bash", "tool_input": {"command": 7}}
    monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps(payload)))

    assert hook.main() == 0
    assert capsys.readouterr().out == ""


def test_capture_screen_denial_explains_why_the_capture_must_run_alone(hook, monkeypatch, capsys):
    payload = {"agent_type": "tdd-coder", "tool_name": "Bash", "tool_input": {"command": "capture"}}
    monkeypatch.setattr(hook.capture_calls, "runs_capture_in_pipe_or_chain", lambda _: True)
    monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps(payload)))

    assert hook.main() == 0
    output = json.loads(capsys.readouterr().out)["hookSpecificOutput"]
    assert output["permissionDecision"] == "deny"
    assert output["permissionDecisionReason"] == hook.capture_calls.CAPTURE_IN_PIPE_OR_CHAIN_PROBLEM


def test_loads_each_checkouts_own_package_and_reuses_it(hook, tmp_path, monkeypatch):
    packages = []
    try:
        for checkout_name in ("committed", "working"):
            checkout = tmp_path / checkout_name
            package_dir = checkout / "lib" / "tdd_commit_evidence"
            package_dir.mkdir(parents=True)
            (package_dir / "__init__.py").write_text(f"CHECKOUT = {checkout_name!r}\n")
            monkeypatch.setattr(hook, "__file__", str(checkout / "check-tdd-coder-commit-evidence.py"))

            package = hook.load_evidence_package()
            packages.append(package)

            assert getattr(package, "CHECKOUT") == checkout_name
            assert hook.load_evidence_package() is package

        assert packages[0] is not packages[1]
    finally:
        for package in packages:
            sys.modules.pop(package.__name__, None)


def test_reports_the_package_path_when_python_cannot_load_it(hook, tmp_path, monkeypatch):
    monkeypatch.setattr(hook, "__file__", str(tmp_path / "check-tdd-coder-commit-evidence.py"))
    monkeypatch.setattr(hook.importlib.util, "spec_from_file_location", lambda *_: None)

    with pytest.raises(ImportError, match="cannot load commit evidence checks from") as failure:
        hook.load_evidence_package()

    assert str(tmp_path / "lib" / "tdd_commit_evidence" / "__init__.py") in str(failure.value)


@pytest.mark.parametrize(
    ("tool", "field"),
    [("Write", "file_path"), ("Edit", "file_path"), ("NotebookEdit", "notebook_path")],
)
def test_reads_the_path_from_the_edit_tools_own_field(hook, tool, field):
    payload = {"tool_name": tool, "tool_input": {field: "report.txt"}}

    assert hook.get_edited_paths(payload) == ["report.txt"]


@pytest.mark.parametrize(
    ("entries", "problem"),
    [
        ("=== GREEN 2000-01-01T00:00:01Z ===\nexit: 0\n", "holds no === RED"),
        ("=== RED 2000-01-01T00:00:00Z ===\nexit: 0\n", "holds no non-zero"),
        ("=== NEVER-RED 2000-01-01T00:00:00Z ===\nexit: 0\n", "holds no GREEN entry"),
        (
            "=== RED 2000-01-01T00:00:00Z ===\nexit: 1\n=== GREEN 2000-01-01T00:00:01Z ===\nexit: 1\n",
            "records exit 1, so its run did not pass",
        ),
    ],
)
def test_names_the_problem_in_an_incomplete_or_failing_evidence_attempt(hook, tmp_path, entries, problem):
    evidence = tmp_path / "test-evidence.txt"
    evidence.write_text(entries)

    result = hook.get_evidence_problem(evidence, "git commit", str(tmp_path))

    assert result is not None
    assert str(evidence) in result
    assert problem in result


def test_never_red_evidence_allows_a_commit_that_stages_only_tests(hook, tmp_path):
    evidence = tmp_path / "test-evidence.txt"
    evidence.write_text(
        "=== NEVER-RED 2000-01-01T00:00:00Z ===\nexit: 0\n"
        "=== GREEN 2000-01-01T00:00:01Z ===\nexit: 0\n"
    )
    command = "git diff --cached --quiet && git add tests/test_parser.py && git commit -m 'test: check blank rows'"

    assert hook.get_evidence_problem(evidence, command, str(tmp_path)) is None


def test_never_red_evidence_denies_a_commit_that_stages_production_code(hook, tmp_path):
    evidence = tmp_path / "test-evidence.txt"
    evidence.write_text(
        "=== NEVER-RED 2000-01-01T00:00:00Z ===\nexit: 0\n"
        "=== GREEN 2000-01-01T00:00:01Z ===\nexit: 0\n"
    )
    command = "git diff --cached --quiet && git add parser.py && git commit -m 'fix: handle blank rows'"

    result = hook.get_evidence_problem(evidence, command, str(tmp_path))

    assert result is not None
    assert str(evidence) in result
    assert "stages parser.py, which is no test file" in result

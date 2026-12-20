import importlib.util
import shutil
import subprocess
import sys
from pathlib import Path

import pytest


SCRIPTS = Path(__file__).resolve().parents[1]
CHECKOUT_SCRIPTS = SCRIPTS.parent if SCRIPTS.name == "mutants" else SCRIPTS
COVERAGE = CHECKOUT_SCRIPTS / "check-spec-and-plan.py"
FIXTURES = CHECKOUT_SCRIPTS.parent / "skills/check-spec-and-plan/scripts/tests/fixtures/clarify-task"
sys.path.insert(0, str(CHECKOUT_SCRIPTS / "tests"))
write_shell_stub = importlib.import_module("shell_stub").write_shell_stub


@pytest.fixture
def planning_cli():
    source = SCRIPTS / COVERAGE.name
    spec = importlib.util.spec_from_file_location("check-spec-and-plan", source)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_should_check_a_plan_with_or_without_its_spec(planning_cli, tmp_path, monkeypatch, capsys):
    plan = FIXTURES / "plan_clarify.md"
    spec = FIXTURES / "spec_widget.md"
    monkeypatch.setattr(planning_cli, "__file__", str(COVERAGE))
    for documents in ((plan,), (plan, spec)):
        monkeypatch.setattr(sys, "argv", [str(COVERAGE), "coverage", *map(str, documents)])
        assert planning_cli.main() == 0
    changed = tmp_path / spec.name
    changed.write_text(spec.read_text().replace("### UTAC-3:", "### UTAC-4:"))
    result = subprocess.run([COVERAGE, "coverage", plan, changed], capture_output=True, text=True)
    assert result.returncode == 1
    assert "UTAC-4" in result.stdout + result.stderr
    assert capsys.readouterr().err == ""


def test_should_check_criterion_coverage_on_a_plan_alone_with_the_coverage_command(tmp_path):
    uncovered_plan = tmp_path / "plan_uncovered.md"
    uncovered_plan.write_text(
        "# Plan\n\n## Testable Acceptance Criteria\n\n"
        "### DTAC-1: The gate runs in the pipeline\n"
        "<details>\n<summary>Scenario</summary>\n\n"
        "- **Given** a plan\n- **When** the gate runs\n- **Then** it answers\n\n</details>\n\n"
        "<details>\n<summary>Proofs</summary>\n\n"
        "- Test output from the gate.\n"
        "  - **Planned Evidence Score** - 4/7. Run the checker on a plan.\n"
        "  - **Required Score for category 'Harness, skills & docs'** - 2/7.\n\n</details>\n"
    )
    result = subprocess.run([COVERAGE, "coverage", uncovered_plan], capture_output=True, text=True)
    assert result.returncode == 1
    assert "plan criteria that list no test leaf and no review check" in result.stdout + result.stderr
    assert "DTAC-1" in result.stdout + result.stderr


def test_should_report_both_checks_when_one_cannot_run(tmp_path):
    commands = tmp_path / "scripts"
    commands.mkdir()
    cli = Path(shutil.copy2(COVERAGE, commands))
    checks = tmp_path / "skills/check-spec-and-plan/scripts"
    checks.mkdir(parents=True)
    for name, code in [("check-test-distribution.py", 2), ("check-ac-coverage.py", 1)]:
        check = checks / name
        write_shell_stub(check, f"#!/bin/sh\necho '{name}' >&2\nexit {code}\n")
    result = subprocess.run([cli, "coverage", __file__, __file__], capture_output=True, text=True)
    assert result.returncode == 1
    assert "check-test-distribution.py" in result.stderr
    assert "check-ac-coverage.py" in result.stderr


def test_coverage_dispatches_distribution_then_criterion_coverage(planning_cli, monkeypatch):
    plan = FIXTURES / "plan_clarify.md"
    spec = FIXTURES / "spec_widget.md"
    commands = []

    def record_command(arguments):
        commands.append(arguments)
        return subprocess.CompletedProcess(arguments, 0)

    monkeypatch.setattr(planning_cli, "__file__", str(COVERAGE))
    monkeypatch.setattr(sys, "argv", [str(COVERAGE), "coverage", str(plan), str(spec)])
    monkeypatch.setattr(planning_cli.subprocess, "run", record_command)

    assert planning_cli.main() == 0
    assert commands == [
        [FIXTURES.parents[2] / "check-test-distribution.py", str(plan)],
        [FIXTURES.parents[2] / "check-ac-coverage.py", str(plan), str(spec)],
    ]


@pytest.mark.parametrize("documents", [[], ["plan.md", "spec.md", "extra.md"]])
def test_should_reject_coverage_without_one_plan_and_at_most_one_spec(
    planning_cli, monkeypatch, capsys, documents,
):
    monkeypatch.setattr(sys, "argv", [COVERAGE.name, "coverage", *documents])

    with pytest.raises(SystemExit) as exited:
        planning_cli.main()

    assert exited.value.code == 2
    assert capsys.readouterr().err.splitlines()[-1].endswith(": error: coverage requires PLAN [SPEC]")


def test_should_report_the_missing_document_path_when_checking_coverage(planning_cli, tmp_path, monkeypatch, capsys):
    plan = tmp_path / "plan_missing.md"
    monkeypatch.setattr(sys, "argv", [COVERAGE.name, "coverage", str(plan)])

    with pytest.raises(SystemExit) as exited:
        planning_cli.main()

    assert exited.value.code == 2
    assert f"file not found: {plan}" in capsys.readouterr().err


def test_should_return_status_two_when_the_validation_checker_cannot_start(planning_cli, tmp_path, monkeypatch, capsys):
    cli = tmp_path / "scripts" / COVERAGE.name
    checker = tmp_path / "skills/check-spec-and-plan/scripts/check-deterministic-gates.py"
    plan = tmp_path / "plan_widget.md"
    plan.write_text("# Widget plan\n")
    monkeypatch.setattr(planning_cli, "__file__", str(cli))
    monkeypatch.setattr(sys, "argv", [COVERAGE.name, "validate", str(plan)])

    assert planning_cli.main() == 2
    assert str(checker) in capsys.readouterr().err

from pathlib import Path
import shutil
import subprocess


SCRIPTS = Path(__file__).resolve().parents[1]
COVERAGE = SCRIPTS / "check-spec-and-plan.py"
FIXTURES = SCRIPTS.parent / "skills/check-spec-and-plan/scripts/tests/fixtures/clarify-task"


def test_should_check_a_plan_with_or_without_its_spec(tmp_path):
    plan = FIXTURES / "plan_clarify.md"
    spec = FIXTURES / "spec_widget.md"
    for documents in ((plan,), (plan, spec)):
        result = subprocess.run([COVERAGE, "coverage", *documents], capture_output=True, text=True)
        assert result.returncode == 0, result.stderr
    changed = tmp_path / spec.name
    changed.write_text(spec.read_text().replace("### UTAC-3:", "### UTAC-4:"))
    result = subprocess.run([COVERAGE, "coverage", plan, changed], capture_output=True, text=True)
    assert result.returncode == 1
    assert "UTAC-4" in result.stdout + result.stderr


def test_should_check_criterion_coverage_on_a_plan_alone_with_the_coverage_command(tmp_path):
    uncovered_plan = tmp_path / "plan_uncovered.md"
    uncovered_plan.write_text(
        "# Plan\n\n## Testable Acceptance Criteria\n\n"
        "### DTAC-1: The gate runs in the pipeline\n"
        "<details>\n<summary>Scenario</summary>\n\n"
        "- **Given** a plan\n- **When** the gate runs\n- **Then** it answers\n\n</details>\n\n"
        "**Proofs**\n\n- The gate run (step 4 of 7): the checker is run on a plan.\n"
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
        check.write_text(f"#!/bin/sh\necho '{name}' >&2\nexit {code}\n")
        check.chmod(0o755)
    result = subprocess.run([cli, "coverage", __file__, __file__], capture_output=True, text=True)
    assert result.returncode == 1
    assert "check-test-distribution.py" in result.stderr
    assert "check-ac-coverage.py" in result.stderr

"""Blackbox CLI tests for check-tac-verification.py.

Fixtures: each test writes its own plan and spec to tmp_path.
The plan carries the plan template's `## Verification per TAC`
table, and the spec its `### AC-<n>:` headings.

Usage:
  pytest scripts/tests/check-tac-verification.test.py
"""

import subprocess
import sys
from pathlib import Path

SCRIPT = Path(__file__).parent.parent / "check-tac-verification.py"

TABLE_HEAD = "| TAC | Verification level | Why | Proof artifact |\n|---|---|---|---|\n"


def row(tac):
    return f"| {tac} | 4 - Whitebox test | the export is pure code | `test/export.spec.ts` |\n"


def plan_text(section):
    return "# Plan\n\n## Test Design\n\nTitles.\n\n" + section + "## Task Breakdown\n\n### 1. Export\n"


def verification(body):
    return "## Verification per TAC\n\n" + body + "\n"


def spec_text(*headings):
    acs = "".join(f"{heading}\n\nBody.\n\n" for heading in headings)
    return "# Spec\n\n## Testable Acceptance Criteria\n\n" + acs + "## Open Questions\n\nNone.\n"


SPEC_ACS = (
    "### AC-1: When the operator exports, the system shall stream a CSV",
    "### AC-2: When the batch is empty, the system shall return a header-only file",
    "### AC-3: If the batch exceeds the row cap, then the system shall reject it",
)


def write_pair(tmp_path, plan, spec):
    plan_path = tmp_path / "plan_export.md"
    spec_path = tmp_path / "spec_export.md"
    plan_path.write_text(plan)
    spec_path.write_text(spec)
    return plan_path, spec_path


def run_checker(*paths):
    return subprocess.run([sys.executable, str(SCRIPT), *map(str, paths)], capture_output=True, text=True)


# Happy cases


def test_should_pass_when_every_spec_criterion_has_a_row(tmp_path):
    table = TABLE_HEAD + row("AC-1") + row("AC-2") + row("AC-3")
    plan, spec = write_pair(tmp_path, plan_text(verification(table)), spec_text(*SPEC_ACS))
    result = run_checker(plan, spec)
    assert (result.returncode, result.stdout) == (0, ""), result.stderr


def test_should_not_require_a_row_for_a_retired_criterion(tmp_path):
    table = TABLE_HEAD + row("AC-1") + row("AC-2") + row("AC-3")
    plan, spec = write_pair(tmp_path, plan_text(verification(table)), spec_text(*SPEC_ACS, "### Retired: AC-4"))
    result = run_checker(plan, spec)
    assert (result.returncode, result.stdout) == (0, ""), result.stderr


# Failure scenarios


def test_should_fail_naming_a_spec_criterion_that_has_no_row(tmp_path):
    table = TABLE_HEAD + row("AC-1") + row("AC-3")
    plan, spec = write_pair(tmp_path, plan_text(verification(table)), spec_text(*SPEC_ACS))
    result = run_checker(plan, spec)
    assert result.returncode == 1
    assert "AC-2" in result.stdout
    assert "AC-1" not in result.stdout


def test_should_fail_a_plan_with_no_verification_per_tac_section(tmp_path):
    plan, spec = write_pair(tmp_path, plan_text(""), spec_text(*SPEC_ACS))
    result = run_checker(plan, spec)
    assert result.returncode == 1
    assert "## Verification per TAC" in result.stdout


def test_should_fail_a_section_with_a_not_applicable_body_while_the_spec_defines_criteria(tmp_path):
    plan, spec = write_pair(tmp_path, plan_text(verification("N/A - nothing to verify.\n")), spec_text(*SPEC_ACS))
    result = run_checker(plan, spec)
    assert result.returncode == 1
    assert "AC-1" in result.stdout


def test_should_fail_a_row_whose_first_cell_names_no_criterion(tmp_path):
    table = TABLE_HEAD + row("AC-1") + row("AC-2") + row("AC-3") + "|  |  |  |  |\n"
    plan, spec = write_pair(tmp_path, plan_text(verification(table)), spec_text(*SPEC_ACS))
    result = run_checker(plan, spec)
    assert result.returncode == 1
    assert "|  |  |  |  |" in result.stdout


def test_should_fail_a_spec_that_defines_no_criterion(tmp_path):
    plan, spec = write_pair(tmp_path, plan_text(verification(TABLE_HEAD + row("AC-1"))), spec_text())
    result = run_checker(plan, spec)
    assert result.returncode == 1
    assert "### AC-<n>:" in result.stdout


def test_should_exit_2_with_usage_when_given_only_a_plan(tmp_path):
    plan, _ = write_pair(tmp_path, plan_text(""), spec_text(*SPEC_ACS))
    result = run_checker(plan)
    assert result.returncode == 2
    assert "usage:" in result.stderr


def test_should_exit_2_naming_the_file_when_the_spec_is_missing(tmp_path):
    plan, _ = write_pair(tmp_path, plan_text(""), spec_text(*SPEC_ACS))
    missing = tmp_path / "absent.md"
    result = run_checker(plan, missing)
    assert result.returncode == 2
    assert str(missing) in result.stderr

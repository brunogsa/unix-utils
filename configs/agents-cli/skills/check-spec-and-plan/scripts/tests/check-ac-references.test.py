"""Blackbox CLI tests for check-ac-references.py.

Fixtures: none on disk except what each test writes to tmp_path,
so no suite run can be steered, or broken, by a planning
document its author is still editing.

Each passing fixture holds one anchor shape the planning docs
join on, and each failing fixture holds one prose citation of an
acceptance criterion by its ID, the shape SKILL.md bans.

Usage:
  pytest scripts/tests/check-ac-references.test.py
"""

import importlib.util
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parent.parent / "check-ac-references.py"
CLI_SCRIPT = SCRIPT.parent.parent / SCRIPT.name if SCRIPT.parent.name == "mutants" else SCRIPT


@pytest.fixture
def run_checker(monkeypatch, capsys):
    spec = importlib.util.spec_from_file_location("check-ac-references", SCRIPT)
    assert spec is not None and spec.loader is not None
    checker = importlib.util.module_from_spec(spec)
    checker.__file__ = str(CLI_SCRIPT)
    with monkeypatch.context() as context:
        context.setattr(sys, "path", sys.path.copy())
        spec.loader.exec_module(checker)

    def check(*paths):
        argv = [str(SCRIPT), *map(str, paths)]
        with monkeypatch.context() as context:
            context.setattr(sys, "argv", argv)
            try:
                status = checker.main()
            except SystemExit as exit_error:
                assert isinstance(exit_error.code, int)
                status = exit_error.code
        captured = capsys.readouterr()
        return subprocess.CompletedProcess(argv, status, captured.out, captured.err)

    return check


def run_checker_cli(*paths):
    return subprocess.run(
        [sys.executable, str(CLI_SCRIPT), *map(str, paths)],
        capture_output=True,
        text=True,
    )


def write_doc(tmp_path, body, name="doc.md"):
    doc = tmp_path / name
    doc.write_text(body)
    return doc


# Happy cases - every anchor shape passes


@pytest.mark.parametrize("heading", ["###", "####", "#####"])
@pytest.mark.parametrize("prefix", ["UTAC", "DTAC"])
def test_should_pass_the_definition_heading_of_an_acceptance_criterion(tmp_path, heading, prefix):
    doc = write_doc(tmp_path, f"## Testable Acceptance Criteria\n\n{heading} {prefix}-{12}: When a CNPJ has no account, the lookup shall return none\n")
    result = run_checker_cli(doc)
    assert (result.returncode, result.stdout) == (0, "")


def test_should_pass_the_spec_heading_of_a_retired_acceptance_criterion(tmp_path, run_checker):
    doc = write_doc(tmp_path, "### Retired: UTAC-14\n\nMerged into the record-type rule.\n")
    result = run_checker(doc)
    assert (result.returncode, result.stdout) == (0, "")


@pytest.mark.parametrize("label", ["Acceptance criteria", "Tests", "Proofs"])
def test_local_criterion_links_belong_in_pr_coverage_fields_only(tmp_path, run_checker, label):
    bullet = "- [UTAC-5: The user shall see a receipt](#utac-5)\n"
    pr = f"## PR Breakdown\n### PR-1. Receipts\n**{label}**:\n\n{bullet}"
    assert run_checker(write_doc(tmp_path, pr)).returncode == 0
    assert run_checker(write_doc(tmp_path, pr + "**Rollback**:\n\n" + bullet)).returncode == 1
    assert run_checker(write_doc(tmp_path, pr + "See UTAC-5")).returncode == 1


def test_should_pass_the_plan_coverage_list_header_of_an_acceptance_criterion(tmp_path, run_checker):
    doc = write_doc(tmp_path, "- **UTAC-3** Each CNPJ syncs as its own Escola\n")
    result = run_checker(doc)
    assert (result.returncode, result.stdout) == (0, "")


def test_should_pass_a_test_design_row_whose_trailing_annotation_names_its_criteria_and_tasks(tmp_path, run_checker):
    doc = write_doc(
        tmp_path,
        "## Test Design\n\n```\n"
        'describe("SchoolSync", () => {\n'
        '  it("should skip an Institution event with an info log");  // UTAC-10 UTAC-34 T9 [on-demand]\n'
        "});\n```\n",
    )
    result = run_checker(doc)
    assert (result.returncode, result.stdout) == (0, "")


def test_should_pass_the_prose_coverage_marker_line_in_test_design(tmp_path, run_checker):
    doc = write_doc(
        tmp_path,
        "```\n// UTAC-7 - prose, verified by direct-coder diff review, no test\n```\n",
    )
    result = run_checker(doc)
    assert (result.returncode, result.stdout) == (0, "")


def test_should_pass_the_task_breakdown_criteria_field_another_gate_joins_on(tmp_path, run_checker):
    # plan_criteria.read_task_details reads the ids a Covers
    # bullet names on this field's lines as the task's declared
    # criteria, so the IDs are a join key.
    doc = write_doc(
        tmp_path,
        "## Task Breakdown\n\n### 3. Lookups\n\n"
        "**Testable Acceptance criteria**:\n"
        "- Covers UTAC-4 and UTAC-7 through the 2 tests tagged T3.\n\n"
        "**Verification**: `yarn test`\n",
    )
    result = run_checker(doc)
    assert (result.returncode, result.stdout) == (0, "")


def test_should_pass_criteria_bullets_after_a_blank_line_inside_the_task_breakdown_criteria_field(
    tmp_path,
    run_checker,
):
    doc = write_doc(
        tmp_path,
        "## Task Breakdown\n\n### 3. Lookups\n\n"
        "**Testable Acceptance criteria**:\n"
        "- Covers UTAC-4 through the 1 test tagged T3, matched by the account's own document number.\n\n"
        "- Covers UTAC-7 through the 1 test tagged T4.\n"
        "- Covers UTAC-8 through the 1 test tagged T5.\n\n"
        "**Verification**: `yarn test`\n",
    )
    result = run_checker(doc)
    assert (result.returncode, result.stdout) == (0, "")


def test_should_pass_the_criteria_field_of_the_last_task_breakdown_entry_before_the_next_task(tmp_path, run_checker):
    doc = write_doc(
        tmp_path,
        "## Task Breakdown\n\n### 3. Lookups\n\n"
        "**Testable Acceptance criteria**:\n- Covers UTAC-4 through the 1 test tagged T3.\n\n"
        "### 4. Logging\n\n**Testable Acceptance criteria**:\n- Covers UTAC-8 through the 1 test tagged T4.\n",
    )
    result = run_checker(doc)
    assert (result.returncode, result.stdout) == (0, "")


def test_should_pass_a_document_that_spells_out_every_behavior(tmp_path, run_checker):
    doc = write_doc(tmp_path, "- Covers the no-CNPJ rule: the event goes to the DLQ.\n")
    result = run_checker(doc)
    assert (result.returncode, result.stdout) == (0, "")


LEGACY_PREFIX = "A" + "C-"

APPENDIX = "# Appendix\n\n"

WHOLE_ID_SHAPES = {
    "prose line": "Covered by UTAC-3 and DTAC-4 below.\n",
    "criterion heading": "### UTAC-3: A legacy id fails loudly\n",
    "table row": "| DTAC-4 | Tests are read from the criterion tree |\n",
    "fenced block": "```\nthe T1 tests prove UTAC-3 and DTAC-4\n```\n",
}


@pytest.mark.parametrize("shape", WHOLE_ID_SHAPES)
def test_should_not_read_a_legacy_id_inside_a_user_or_delivery_criterion_id_on_a(tmp_path, shape, run_checker):
    doc = write_doc(tmp_path, APPENDIX + WHOLE_ID_SHAPES[shape])
    result = run_checker(doc)
    assert (result.returncode, result.stdout) == (0, "")


ANCHOR_SHAPES = {
    "criterion heading": "### UTAC-3: Spec criteria are read\n\n### DTAC-4: Delivery criteria are read\n",
    "PR coverage list": "- **UTAC-3** Each criterion syncs\n- **DTAC-4** Each PR maps its criteria\n",
    "task criteria field": (
        "## Task Breakdown\n\n### 3. Lookups\n\n"
        "**Testable Acceptance criteria**:\n"
        "- Covers UTAC-3 and DTAC-4 through the 2 tests tagged T3.\n\n"
        "**Verification**: `yarn test`\n"
    ),
}


@pytest.mark.parametrize("shape", ANCHOR_SHAPES)
def test_should_accept_a_user_or_delivery_criterion_id_in_a(tmp_path, shape, run_checker):
    doc = write_doc(tmp_path, ANCHOR_SHAPES[shape])
    result = run_checker(doc)
    assert (result.returncode, result.stdout) == (0, "")


def test_should_flag_a_user_criterion_id_cited_in_plan_prose_above_the_appendix_line_outside_every_anchor(
    tmp_path,
    run_checker,
):
    line = "The lookup rule proves UTAC-3 for every school."
    doc = write_doc(tmp_path, f"## Technical Approach\n\n{line}\n\n{APPENDIX}Quoted again: UTAC-3.\n")
    result = run_checker(doc)
    assert result.returncode == 1
    assert result.stdout == f"{doc}:3: {line}\n"


def test_should_ignore_a_criterion_id_cited_at_or_below_the_appendix_line(tmp_path, run_checker):
    doc = write_doc(
        tmp_path,
        "# Appendix - quotes UTAC-3 by design\n\nThe lookup rule proves DTAC-4 for every school.\n",
    )
    result = run_checker(doc)
    assert (result.returncode, result.stdout) == (0, "")


def test_should_fail_on_a_legacy_acceptance_criterion_id_naming_the_file_the_line_and_the_rename_script_command(
    tmp_path,
    run_checker,
):
    line = f"Covered by {LEGACY_PREFIX}7 below."
    doc = write_doc(tmp_path, f"First line.\n{line}\n")
    result = run_checker(doc)
    assert result.returncode == 1
    first = result.stdout.splitlines()[0]
    assert first.startswith(f"{doc}:2: ")
    assert "legacy acceptance-criterion id" in first
    assert f"rename-criterion-ids.py --write {doc}" in first


def test_should_fail_on_a_legacy_acceptance_criterion_id_even_below_the_appendix_line(tmp_path, run_checker):
    doc = write_doc(tmp_path, f"{APPENDIX}Quoted {LEGACY_PREFIX}7 here.\n")
    result = run_checker(doc)
    assert result.returncode == 1
    assert f"{doc}:3: legacy acceptance-criterion id" in result.stdout


# Failure scenarios - every prose citation fails, naming its
# file and line


def test_should_flag_a_prose_bullet_leading_with_criterion_ids(tmp_path, run_checker):
    doc = write_doc(tmp_path, "## Technical Approach\n\n- UTAC-4, UTAC-7: lookups see allowlisted accounts only.\n")
    result = run_checker(doc)
    assert result.returncode == 1
    assert result.stdout == f"{doc}:3: - UTAC-4, UTAC-7: lookups see allowlisted accounts only.\n"


def test_should_flag_a_criterion_cited_as_spec_ac_in_running_prose(tmp_path, run_checker):
    doc = write_doc(tmp_path, "The guard-miss composite verifies the premise of spec UTAC-37.\n")
    result = run_checker(doc)
    assert result.returncode == 1
    assert result.stdout == f"{doc}:1: The guard-miss composite verifies the premise of spec UTAC-37.\n"


def test_should_flag_a_parenthesized_criterion_inside_a_decision(tmp_path, run_checker):
    doc = write_doc(tmp_path, "## Decisions\n\n- Check the record type before PIC (UTAC-41), since PIC is costly.\n")
    result = run_checker(doc)
    assert result.returncode == 1
    assert result.stdout == f"{doc}:3: - Check the record type before PIC (UTAC-41), since PIC is costly.\n"


def test_should_flag_a_criterion_id_inside_a_test_title_even_with_a_valid_trailing_annotation(tmp_path, run_checker):
    row = '  it("should satisfy UTAC-5 for a LegalUnit event");  // UTAC-1 T3'
    doc = write_doc(tmp_path, f"## Test Design\n\n```\n{row}\n```\n")
    result = run_checker(doc)
    assert result.returncode == 1
    assert result.stdout == f"{doc}:4: {row}\n"


def test_should_flag_a_criterion_cited_in_a_prose_comment_inside_test_design(tmp_path, run_checker):
    line = "// UTAC-22 asserts contract validation in all 4 consumers."
    doc = write_doc(tmp_path, f"```\n{line}\n```\n")
    result = run_checker(doc)
    assert result.returncode == 1
    assert result.stdout == f"{doc}:2: {line}\n"


@pytest.mark.parametrize("heading", ["###", "####", "#####"])
def test_should_flag_a_second_criterion_cited_after_an_anchor_on_the_same_line(tmp_path, run_checker, heading):
    line = f"{heading} UTAC-{37}: The write-back shall retry, unlike UTAC-{4}"
    doc = write_doc(tmp_path, f"{line}\n")
    result = run_checker(doc)
    assert result.returncode == 1
    assert result.stdout == f"{doc}:1: {line}\n"


def test_should_flag_a_criterion_cited_after_the_task_breakdown_criteria_field_ends(tmp_path, run_checker):
    doc = write_doc(
        tmp_path,
        "## Task Breakdown\n\n### 3. Lookups\n\n"
        "**Testable Acceptance criteria**:\n- Covers UTAC-4 through the 1 test tagged T3.\n\n"
        "**Verification**: the test proving UTAC-4\n",
    )
    result = run_checker(doc)
    assert result.returncode == 1
    assert result.stdout == f"{doc}:8: **Verification**: the test proving UTAC-4\n"


@pytest.mark.parametrize(
    ("prefix", "line"),
    [
        ("**Testable Acceptance criteria**:\n", "The lookup verifies UTAC-3."),
        ("## Task Breakdown\n\n", "The lookup verifies UTAC-3."),
        ("", "## Lookups that verify UTAC-3"),
    ],
    ids=["before-first-section", "before-criteria-field", "in-section-heading"],
)
def test_reports_citations_before_a_task_criteria_field(tmp_path, run_checker, prefix, line):
    doc = write_doc(tmp_path, f"{prefix}{line}\n")
    line_number = len(prefix.splitlines()) + 1

    result = run_checker(doc)

    assert result.returncode == 1
    assert result.stdout == f"{doc}:{line_number}: {line}\n"


def test_should_flag_a_criterion_cited_in_a_task_details_criteria_field_the_plan_shape_no_longer_has(
    tmp_path,
    run_checker,
):
    line = "- UTAC-4, UTAC-7: lookups see allowlisted accounts only."
    doc = write_doc(
        tmp_path,
        f"## Task Details\n\n<details>\n<summary>Task 3 - lookups</summary>\n\n**Testable Acceptance criteria**:\n{line}\n</details>\n",
    )
    result = run_checker(doc)
    assert result.returncode == 1
    assert result.stdout == f"{doc}:7: {line}\n"


def test_should_flag_a_table_row_led_by_a_criterion_under_a_verification_per_tac_heading_the_plan_shape_no_longer_has(
    tmp_path,
    run_checker,
):
    line = "| UTAC-3 | 4 - Whitebox test | pure merge code | `test/merge.spec.ts` |"
    doc = write_doc(tmp_path, f"## Verification per TAC\n\n{line}\n")
    result = run_checker(doc)
    assert result.returncode == 1
    assert result.stdout == f"{doc}:3: {line}\n"


def test_should_flag_a_table_row_led_by_a_criterion_outside_every_plan_section(tmp_path, run_checker):
    line = "| UTAC-3 | merge rule |"
    doc = write_doc(tmp_path, f"## Technical Approach\n\n{line}\n")
    result = run_checker(doc)
    assert result.returncode == 1
    assert result.stdout == f"{doc}:3: {line}\n"


def test_should_report_hits_from_every_named_file(tmp_path, run_checker):
    spec = write_doc(tmp_path, "See UTAC-2.\n", name="spec.md")
    plan = write_doc(tmp_path, "See UTAC-3.\n", name="plan.md")
    result = run_checker(spec, plan)
    assert result.returncode == 1
    assert result.stdout == f"{spec}:1: See UTAC-2.\n{plan}:1: See UTAC-3.\n"


def test_should_exit_2_with_usage_when_given_no_file(run_checker):
    result = run_checker()
    assert result.returncode == 2
    assert "usage:" in result.stderr


def test_should_exit_2_naming_the_file_when_a_named_file_is_missing(tmp_path, run_checker):
    missing = tmp_path / "absent.md"
    result = run_checker(missing)
    assert result.returncode == 2
    assert str(missing) in result.stderr

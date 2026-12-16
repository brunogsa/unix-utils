"""Blackbox CLI tests for check-ac-coverage.py.

Fixtures: each case writes its plan and spec to tmp_path and
runs the checker with a private HOME and LC_ALL=C. The list
plan's Test Design always yields two breadcrumbs:
  check-thing > happy > should accept a valid path
  check-thing > failure > should reject a missing path

Usage:
  pytest scripts/tests/check-ac-coverage.test.py
"""

import os
import subprocess
from pathlib import Path

import pytest
from child_process_env import with_coverage_collector_variables

SCRIPT = Path(__file__).parent.parent / "check-ac-coverage.py"

LIST_DESIGN = (
    "```\n"
    'describe("check-thing", () => {\n'
    "  // Happy cases\n"
    '  it("should accept a valid path");\n'
    "  // Failure scenarios\n"
    '  it("should reject a missing path");\n'
    "});\n"
    "```\n\n"
)

AC1_ONLY = '- **UTAC-1** valid path accepted\n  - "check-thing > happy > should accept a valid path"'
AC2_ENTRY = '- **UTAC-2** missing path rejected\n  - "check-thing > failure > should reject a missing path"'
BOTH_ACS = AC1_ONLY + "\n" + AC2_ENTRY

SPEC_AC1 = "### UTAC-1: The checker accepts a valid path"
SPEC_BOTH = SPEC_AC1 + "\n\n### UTAC-2: The checker rejects a missing path"
PROSE_SPEC_BODY = SPEC_AC1 + "\n\n### UTAC-2: The reminder text tells the operator to retry"

FENCED_HEADING = "## Not a real heading, just sample doc text quoted in the fence"
UNCOVERED_AC2 = (1, "UTAC-2")


def list_plan(coverage):
    return "# Plan\n\n## Test Design\n\n" + LIST_DESIGN + f"## AC Coverage\n\n{coverage}\n"


def annotated_plan(design_body):
    return f"# Plan\n\n## Test Design\n\n{design_body}\n"


def annotated_design(ac1_note, ac2_note):
    return (
        "```\n"
        'describe("check-thing", () => {\n'
        "  // Happy cases\n"
        f'  it("should accept a valid path");   {ac1_note}\n'
        "  // Failure scenarios\n"
        f'  it("should reject a missing path");   {ac2_note}\n'
        "});\n"
        "```"
    )


def prose_marker_plan(ac2_line, tail=""):
    return annotated_plan(
        "```\n"
        'describe("check-thing", () => {\n'
        "  // Happy cases\n"
        '  it("should accept a valid path");   // UTAC-1 T1\n'
        f"{ac2_line}\n"
        "});\n"
        "```" + tail
    )


def spec(body):
    return f"# Spec\n\n## Testable Acceptance Criteria\n\n{body}\n"


def run_checker(tmp_path, *args):
    home = tmp_path / "home"
    home.mkdir(exist_ok=True)
    env = with_coverage_collector_variables({"PATH": os.environ["PATH"], "LC_ALL": "C", "HOME": str(home)})
    return subprocess.run([str(SCRIPT), *map(str, args)], capture_output=True, text=True, env=env)


def write_pair(tmp_path, plan_text, spec_text):
    plan_path = tmp_path / "plan.md"
    spec_path = tmp_path / "spec.md"
    plan_path.write_text(plan_text)
    spec_path.write_text(spec_text)
    return plan_path, spec_path


CASES = [
    (
        "it_should_pass_when_every_spec_ac_has_a_header_and_every_citation_is_a_real_design_title",
        list_plan(BOTH_ACS),
        spec(SPEC_BOTH),
        (0, None),
    ),
    (
        "it_should_fail_when_a_spec_ac_has_no_coverage_header_in_the_plan",
        list_plan(AC1_ONLY),
        spec(SPEC_BOTH),
        UNCOVERED_AC2,
    ),
    (
        "it_should_fail_when_a_plan_coverage_header_names_an_ac_absent_from_the_spec",
        list_plan(
            AC1_ONLY + '\n- **UTAC-7** an AC the spec never defines\n  - "check-thing > failure > should reject a missing path"'
        ),
        spec(SPEC_AC1),
        (1, "UTAC-7"),
    ),
    (
        "it_should_fail_when_a_cited_test_is_absent_verbatim_from_test_design",
        list_plan('- **UTAC-1** valid path accepted\n  - "check-thing > happy > should accept a valid pathway"'),
        spec(SPEC_AC1),
        (1, "should accept a valid pathway"),
    ),
    (
        "it_should_report_a_diagnostic_when_the_spec_defines_no_ac_headings_at_all",
        list_plan(AC1_ONLY),
        spec("None yet."),
        (1, "no '### UTAC-N:' definitions found"),
    ),
    (
        "it_should_warn_and_scan_the_whole_file_when_a_spec_with_a_code_fence_has_no_acceptance_criteria_heading",
        list_plan(AC1_ONLY),
        "# Spec\n\n```sh\necho sample\n```\n\n### UTAC-1: The checker accepts a valid path\n",
        (None, "no '## ...Acceptance Criteria...' heading"),
    ),
    (
        "it_should_warn_when_the_only_acceptance_criteria_heading_is_quoted_inside_an_odd_number_of_nested_fences",
        list_plan(AC1_ONLY),
        "# Spec\n\n````md\n```sh\n## Acceptance Criteria\n````\n\n### UTAC-1: The checker accepts a valid path\n",
        (None, "no '## ...Acceptance Criteria...' heading"),
    ),
    (
        "it_should_ignore_an_ac_heading_sitting_outside_the_specs_acceptance_criteria_section",
        list_plan(AC1_ONLY),
        spec(SPEC_AC1 + "\n\n## Appendix\n\n### UTAC-9: An example AC quoted well outside the criteria section"),
        (0, None),
    ),
    (
        "it_should_pass_in_annotated_form_when_every_spec_ac_appears_in_at_least_one_annotation",
        annotated_plan(annotated_design("// UTAC-1 T1", "// UTAC-2 T2")),
        spec(SPEC_BOTH),
        (0, None),
    ),
    (
        "it_should_fail_naming_the_specs_user_criterion_that_no_designed_test_covers",
        annotated_plan(annotated_design("// UTAC-1 T1", "// T2")),
        spec(SPEC_BOTH),
        UNCOVERED_AC2,
    ),
    (
        "it_should_pass_in_annotated_form_when_a_prose_ac_carries_the_direct_coder_review_marker_in_test_design",
        prose_marker_plan("  // UTAC-2 - prose, verified by direct-coder diff review, no test"),
        spec(PROSE_SPEC_BODY),
        (0, None),
    ),
    (
        "it_should_fail_when_a_prose_ac_has_only_a_free_comment_instead_of_the_full_marker",
        prose_marker_plan("  // UTAC-2 reminder wording, reviewed by hand"),
        spec(PROSE_SPEC_BODY),
        UNCOVERED_AC2,
    ),
    (
        "it_should_fail_when_a_prose_ac_carries_a_truncated_marker",
        prose_marker_plan("  // UTAC-2 - prose"),
        spec(PROSE_SPEC_BODY),
        UNCOVERED_AC2,
    ),
    (
        "it_should_fail_when_the_prose_marker_sits_outside_the_test_design_section",
        prose_marker_plan(
            "", "\n\n## Task Breakdown\n\n// UTAC-2 - prose, verified by direct-coder diff review, no test"
        ),
        spec(PROSE_SPEC_BODY),
        UNCOVERED_AC2,
    ),
    (
        "it_should_keep_reading_spec_acs_after_a_fenced_line_that_starts_with_a_heading_marker",
        list_plan(BOTH_ACS),
        spec(SPEC_AC1 + f"\n\n```\n{FENCED_HEADING}\n```\n\n### UTAC-2: The checker rejects a missing path"),
        (0, None),
    ),
    (
        "it_should_keep_reading_spec_acs_after_a_longer_fence_quoting_an_inner_opener",
        list_plan(BOTH_ACS),
        spec(
            SPEC_AC1
            + f"\n\n````markdown\n```markdown\n{FENCED_HEADING}\n````\n\n### UTAC-2: The checker rejects a missing path"
        ),
        (0, None),
    ),
    (
        "it_should_keep_reading_spec_acs_after_an_inner_bare_line_inside_a_longer_fence",
        list_plan(BOTH_ACS),
        spec(SPEC_AC1 + f"\n\n````markdown\n```\n{FENCED_HEADING}\n````\n\n### UTAC-2: The checker rejects a missing path"),
        (0, None),
    ),
    (
        "it_should_keep_reading_plan_ac_headers_after_an_inner_bare_line_inside_a_longer_fence",
        list_plan(AC1_ONLY + f"\n\n````markdown\n```\n{FENCED_HEADING}\n````\n\n" + AC2_ENTRY),
        spec(SPEC_BOTH),
        (0, None),
    ),
    (
        "it_should_keep_reading_plan_ac_headers_after_a_fenced_line_that_starts_with_a_heading_marker",
        list_plan(AC1_ONLY + f"\n\n```\n{FENCED_HEADING}\n```\n\n" + AC2_ENTRY),
        spec(SPEC_BOTH),
        (0, None),
    ),
    (
        "it_should_fail_closed_when_the_plans_backtick_fence_is_left_open_at_eof",
        "# Plan\n\n## Test Design\n\n```\nunclosed fence in the plan\n",
        spec(SPEC_AC1),
        (2, "unclosed code fence"),
    ),
    (
        "it_should_fail_closed_when_the_specs_tilde_fence_is_left_open_at_eof",
        list_plan(AC1_ONLY),
        "## Testable Acceptance Criteria\n\n~~~\nunclosed fence in the spec\n",
        (2, None),
    ),
]


@pytest.mark.parametrize(("plan_text", "spec_text", "expected"), [c[1:] for c in CASES], ids=[c[0] for c in CASES])
def test_check_ac_coverage(tmp_path, plan_text, spec_text, expected):
    expected_exit, needle = expected
    result = run_checker(tmp_path, *write_pair(tmp_path, plan_text, spec_text))
    if expected_exit is not None:
        assert result.returncode == expected_exit, result.stderr
    if needle is not None:
        assert needle in result.stderr


def test_should_exit_1_naming_the_rename_script_when_the_spec_holds_a_legacy_acceptance_criterion_heading(tmp_path):
    legacy_spec = spec(f"### {'A' + 'C'}-1: The checker accepts a valid path")
    plan_path, spec_path = write_pair(tmp_path, list_plan(AC1_ONLY), legacy_spec)
    result = run_checker(tmp_path, plan_path, spec_path)
    assert result.returncode == 1
    assert f"{spec_path}:5: legacy acceptance-criterion heading" in result.stderr
    assert f"rename-criterion-ids.py --write {spec_path}" in result.stderr


def test_should_report_a_usage_error_when_a_named_file_is_missing(tmp_path):
    plan, _ = write_pair(tmp_path, list_plan(AC1_ONLY), "")
    assert run_checker(tmp_path, plan, tmp_path / "absent-spec.md").returncode == 2


def test_should_report_a_usage_error_when_given_the_wrong_argument_count(tmp_path):
    plan, _ = write_pair(tmp_path, list_plan(AC1_ONLY), "")
    assert run_checker(tmp_path, plan).returncode == 2

"""Blackbox CLI tests for check-ac-coverage.py.

Fixtures: each case writes its plan and spec to tmp_path and
runs the checker with a private HOME and LC_ALL=C. A plan covers
a user criterion through the Automated tests tree of that
criterion's entry.

Usage:
  pytest scripts/tests/check-ac-coverage.test.py
"""

import os
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).parent.parent / "check-ac-coverage.py"

FENCED_HEADING = "## Not a real heading, just sample doc text quoted in the fence"
UNCOVERED_AC2 = (1, "UTAC-2")

SCENARIO = """\
<details>
<summary>Scenario</summary>

- **Given** a path
- **When** the checker runs
- **Then** it answers

</details>
"""


def entry(heading, tests="", proofs="- The test above (step 4 of 7): the checker is run on a path."):
    tests_block = f"**Automated tests**\n\n{tests}\n\n" if tests else ""
    return f"### {heading}\n{SCENARIO}\n{tests_block}**Proofs**\n\n{proofs}\n"


def tree(title, file="scripts/tests/check-thing.test.py"):
    return f'- `{file}`\n  - `it("{title}"); // T1`'


ENTRY_AC1 = entry("UTAC-1: The checker accepts a valid path", tree("should accept a valid path"))
ENTRY_AC2 = entry("UTAC-2: The checker rejects a missing path", tree("should reject a missing path"))
ENTRY_AC2_NO_TESTS = entry("UTAC-2: The checker rejects a missing path")
REVIEW_CHECK_PROOF = (
    "- Review check (step 3 of 7): does the reminder text tell the operator to retry?\n"
    "  - Is the retry named?\n"
    "  - **Answer**: pending"
)

SPEC_AC1 = "### UTAC-1: The checker accepts a valid path"
SPEC_BOTH = SPEC_AC1 + "\n\n### UTAC-2: The checker rejects a missing path"


def plan(*entries):
    return "# Plan\n\n## Testable Acceptance Criteria\n\n" + "\n".join(entries)


def spec(body):
    return f"# Spec\n\n## Testable Acceptance Criteria\n\n{body}\n"


@pytest.fixture
def run_checker(tmp_path, child_process_env):
    def check(*args):
        home = tmp_path / "home"
        home.mkdir(exist_ok=True)
        env = child_process_env({"PATH": os.environ["PATH"], "LC_ALL": "C", "HOME": str(home)})
        return subprocess.run([str(SCRIPT), *map(str, args)], capture_output=True, text=True, env=env)

    return check


def write_pair(tmp_path, plan_text, spec_text):
    plan_path = tmp_path / "plan.md"
    spec_path = tmp_path / "spec.md"
    plan_path.write_text(plan_text)
    spec_path.write_text(spec_text)
    return plan_path, spec_path


CASES = [
    (
        "it_reads_a_criterions_covering_tests_from_its_automated_tests_tree",
        plan(ENTRY_AC1, ENTRY_AC2),
        spec(SPEC_BOTH),
        (0, "all 2 spec user criteria"),
    ),
    (
        "it_should_fail_naming_the_spec_user_criterion_whose_entry_lists_no_test",
        plan(ENTRY_AC1, ENTRY_AC2_NO_TESTS),
        spec(SPEC_BOTH),
        UNCOVERED_AC2,
    ),
    (
        "it_should_fail_naming_the_spec_user_criterion_with_no_plan_entry",
        plan(ENTRY_AC1),
        spec(SPEC_BOTH),
        UNCOVERED_AC2,
    ),
    (
        "it_should_pass_a_user_criterion_covered_by_a_review_check_proof_in_place_of_a_test",
        plan(ENTRY_AC1, entry("UTAC-2: The checker rejects a missing path", proofs=REVIEW_CHECK_PROOF)),
        spec(SPEC_BOTH),
        (0, None),
    ),
    (
        "it_should_fail_when_a_plan_user_criterion_entry_names_a_criterion_absent_from_the_spec",
        plan(ENTRY_AC1, entry("UTAC-7: A criterion the spec never defines", tree("should do something else"))),
        spec(SPEC_AC1),
        (1, "UTAC-7"),
    ),
    (
        "it_should_accept_a_delivery_criterion_entry_the_spec_does_not_define",
        plan(ENTRY_AC1, entry("DTAC-1: The gate runs in the pipeline", tree("should run the gate"))),
        spec(SPEC_AC1),
        (0, None),
    ),
    (
        "it_should_not_count_a_criterion_entry_quoted_inside_a_code_fence",
        plan(ENTRY_AC1, f"```md\n{ENTRY_AC2}```\n"),
        spec(SPEC_BOTH),
        UNCOVERED_AC2,
    ),
    (
        "it_should_report_a_diagnostic_when_the_spec_defines_no_ac_headings_at_all",
        plan(ENTRY_AC1),
        spec("None yet."),
        (1, "no '### UTAC-N:' definitions found"),
    ),
    (
        "it_should_warn_and_scan_the_whole_file_when_a_spec_with_a_code_fence_has_no_acceptance_criteria_heading",
        plan(ENTRY_AC1),
        "# Spec\n\n```sh\necho sample\n```\n\n### UTAC-1: The checker accepts a valid path\n",
        (None, "no '## ...Acceptance Criteria...' heading"),
    ),
    (
        "it_should_ignore_an_ac_heading_sitting_outside_the_specs_acceptance_criteria_section",
        plan(ENTRY_AC1),
        spec(SPEC_AC1 + "\n\n## Appendix\n\n### UTAC-9: An example AC quoted well outside the criteria section"),
        (0, None),
    ),
    (
        "it_should_keep_reading_spec_acs_after_a_fenced_line_that_starts_with_a_heading_marker",
        plan(ENTRY_AC1, ENTRY_AC2),
        spec(SPEC_AC1 + f"\n\n```\n{FENCED_HEADING}\n```\n\n### UTAC-2: The checker rejects a missing path"),
        (0, None),
    ),
    (
        "it_should_keep_reading_spec_acs_after_a_longer_fence_quoting_an_inner_opener",
        plan(ENTRY_AC1, ENTRY_AC2),
        spec(
            SPEC_AC1
            + f"\n\n````markdown\n```markdown\n{FENCED_HEADING}\n````\n\n### UTAC-2: The checker rejects a missing path"
        ),
        (0, None),
    ),
    (
        "it_should_fail_closed_when_the_plans_backtick_fence_is_left_open_at_eof",
        "# Plan\n\n## Testable Acceptance Criteria\n\n```\nunclosed fence in the plan\n",
        spec(SPEC_AC1),
        (2, "unclosed code fence"),
    ),
    (
        "it_should_fail_closed_when_the_specs_tilde_fence_is_left_open_at_eof",
        plan(ENTRY_AC1),
        "## Testable Acceptance Criteria\n\n~~~\nunclosed fence in the spec\n",
        (2, None),
    ),
]


@pytest.mark.parametrize(("plan_text", "spec_text", "expected"), [c[1:] for c in CASES], ids=[c[0] for c in CASES])
def test_check_ac_coverage(tmp_path, plan_text, spec_text, expected, run_checker):
    expected_exit, needle = expected
    result = run_checker(*write_pair(tmp_path, plan_text, spec_text))
    if expected_exit is not None:
        assert result.returncode == expected_exit, result.stderr
    if needle is not None:
        assert needle in result.stderr + result.stdout


def test_should_exit_1_naming_the_rename_script_when_the_spec_holds_a_legacy_acceptance_criterion_heading(tmp_path, run_checker):
    legacy_spec = spec(f"### {'A' + 'C'}-1: The checker accepts a valid path")
    plan_path, spec_path = write_pair(tmp_path, plan(ENTRY_AC1), legacy_spec)
    result = run_checker(plan_path, spec_path)
    assert result.returncode == 1
    assert f"{spec_path}:5: legacy acceptance-criterion heading" in result.stderr
    assert f"rename-criterion-ids.py --write {spec_path}" in result.stderr


def test_should_report_a_usage_error_when_a_named_file_is_missing(tmp_path, run_checker):
    plan_path, _ = write_pair(tmp_path, plan(ENTRY_AC1), "")
    assert run_checker(plan_path, tmp_path / "absent-spec.md").returncode == 2


def test_should_report_a_usage_error_when_given_the_wrong_argument_count(tmp_path, run_checker):
    plan_path, _ = write_pair(tmp_path, plan(ENTRY_AC1), "")
    assert run_checker(plan_path).returncode == 2

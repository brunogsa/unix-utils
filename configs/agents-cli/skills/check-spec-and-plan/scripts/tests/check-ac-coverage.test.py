import importlib.util
import os
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parent.parent / "check-ac-coverage.py"
CLI_SCRIPT = SCRIPT.parent.parent / SCRIPT.name if SCRIPT.parent.name == "mutants" else SCRIPT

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


def entry(
    heading,
    tests="",
    proofs=(
        "- Test output from the path checker.\n"
        "  - **Planned Evidence Score** - 4/7. Run the checker on a path.\n"
        "  - **Required Score for category 'Harness, skills & docs'** - 2/7."
    ),
):
    tests_block = f"**Automated tests**\n\n{tests}\n\n" if tests else ""
    return f"### {heading}\n{SCENARIO}\n{tests_block}<details>\n<summary>Proofs</summary>\n\n{proofs}\n\n</details>\n"


def tree(title, file="scripts/tests/check-thing.test.py"):
    return f'- `{file}`\n  - `it("{title}"); // T1`'


ENTRY_AC1 = entry("UTAC-1: The checker accepts a valid path", tree("should accept a valid path"))
ENTRY_AC2 = entry("UTAC-2: The checker rejects a missing path", tree("should reject a missing path"))
ENTRY_AC2_NO_TESTS = entry("UTAC-2: The checker rejects a missing path")
REVIEW_CHECK_PROOF = (
    "- Review check: reminder text that tells the operator to retry.\n"
    "  - **Planned Evidence Score** - 3/7. Walk through the operator's reminder.\n"
    "  - **Required Score for category 'Harness, skills & docs'** - 2/7.\n"
    "  - Is the retry named?\n"
    "  - **Answer**: pending"
)

SPEC_AC1 = ENTRY_AC1
SPEC_BOTH = ENTRY_AC1 + "\n" + ENTRY_AC2


def plan(*entries):
    return "# Plan\n\n## Testable Acceptance Criteria\n\n" + "\n".join(entries)


def spec(body):
    return f"# Spec\n\n## Testable Acceptance Criteria\n\n{body}\n"


@pytest.fixture
def run_checker(checker_from_spec):
    script_spec = importlib.util.spec_from_file_location("check-ac-coverage", SCRIPT)
    return checker_from_spec(script_spec, cli_path=CLI_SCRIPT)


def write_pair(tmp_path, plan_text, spec_text):
    plan_path = tmp_path / "plan.md"
    spec_path = tmp_path / "spec.md"
    plan_path.write_text(plan_text)
    spec_path.write_text(spec_text)
    return plan_path, spec_path


def test_cli_reads_covering_tests_from_the_automated_tests_tree(tmp_path, child_process_env):
    plan_path, spec_path = write_pair(tmp_path, plan(ENTRY_AC1, ENTRY_AC2), spec(SPEC_BOTH))
    home = tmp_path / "home"
    home.mkdir()
    env = child_process_env({"PATH": os.environ["PATH"], "LC_ALL": "C", "HOME": str(home)})
    result = subprocess.run([str(CLI_SCRIPT), str(plan_path), str(spec_path)], capture_output=True, text=True, env=env)
    assert result.returncode == 0, result.stderr
    assert "all 2 spec user criteria" in result.stdout


CASES = [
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
        "it_should_require_a_plan_entry_inside_the_testable_acceptance_criteria_section",
        plan(ENTRY_AC1) + f"\n## Appendix\n\n{ENTRY_AC2}",
        spec(SPEC_BOTH),
        UNCOVERED_AC2,
    ),
    (
        "it_should_report_a_diagnostic_when_the_spec_defines_no_ac_headings_at_all",
        plan(ENTRY_AC1),
        spec("None yet."),
        (1, "no '#### UTAC-N:' definitions found"),
    ),
    (
        "it_should_warn_and_scan_the_whole_file_when_a_spec_with_a_code_fence_has_no_acceptance_criteria_heading",
        plan(ENTRY_AC1),
        f"# Spec\n\n```sh\necho sample\n```\n\n{SPEC_AC1}",
        (0, "scanning whole file for '#### UTAC-N:'"),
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
        spec(SPEC_AC1 + f"\n```\n{FENCED_HEADING}\n```\n\n{ENTRY_AC2}"),
        (0, "all 2 spec user criteria"),
    ),
    (
        "it_should_keep_reading_spec_acs_after_a_longer_fence_quoting_an_inner_opener",
        plan(ENTRY_AC1, ENTRY_AC2),
        spec(
            SPEC_AC1
            + f"\n````markdown\n```markdown\n{FENCED_HEADING}\n````\n\n{ENTRY_AC2}"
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


def test_names_the_legacy_heading_in_each_document_in_document_order(tmp_path, run_checker):
    legacy = f"### {'A' + 'C'}-1: A former criterion"
    plan_path, spec_path = write_pair(tmp_path, plan(legacy), spec(legacy))

    result = run_checker(plan_path, spec_path)

    assert result.returncode == 1
    headings = [line for line in result.stderr.splitlines() if "legacy acceptance-criterion heading" in line]
    assert [line.split(":5:", 1)[0] for line in headings] == [str(plan_path), str(spec_path)]
    assert f"rename-criterion-ids.py --write {plan_path}" in result.stderr
    assert f"rename-criterion-ids.py --write {spec_path}" in result.stderr


def test_should_report_a_usage_error_when_a_named_file_is_missing(tmp_path, run_checker):
    plan_path, _ = write_pair(tmp_path, plan(ENTRY_AC1), "")
    assert run_checker(plan_path, tmp_path / "absent-spec.md").returncode == 2


def test_should_report_a_usage_error_when_given_the_wrong_argument_count(tmp_path, run_checker):
    plan_path, spec_path = write_pair(tmp_path, plan(ENTRY_AC1), "")
    assert run_checker().returncode == 2
    assert run_checker(plan_path, spec_path, spec_path).returncode == 2


@pytest.mark.parametrize("option", ["-h", "--help"])
def test_help_shows_how_to_check_a_plan_with_or_without_a_spec(run_checker, option):
    result = run_checker(option)

    assert result.returncode == 0
    assert result.stderr == ""
    assert result.stdout.startswith("Usage: check-ac-coverage.py <plan-path> [<spec-path>]\n")
    assert "'#### UTAC-N:'" in result.stdout


def test_names_the_spec_file_when_it_declares_no_user_criterion(tmp_path, run_checker):
    plan_path, spec_path = write_pair(tmp_path, plan(ENTRY_AC1), spec("None yet."))

    result = run_checker(plan_path, spec_path)

    assert result.returncode == 1
    assert result.stderr == f"error: no '#### UTAC-N:' definitions found in spec {spec_path}\n"


ENTRY_DTAC1 = entry("DTAC-1: The gate runs in the pipeline", tree("should run the gate"))
ENTRY_DTAC1_NO_TESTS = entry("DTAC-1: The gate runs in the pipeline")


def check_plan_alone(tmp_path, run_checker, plan_text):
    plan_path = tmp_path / "plan.md"
    plan_path.write_text(plan_text)
    return run_checker(plan_path)


def test_reports_an_empty_criteria_section_in_the_plan_without_a_spec(tmp_path, run_checker):
    result = check_plan_alone(tmp_path, run_checker, plan("Nothing here yet."))

    assert result.returncode == 1
    assert result.stdout == ""
    assert result.stderr == f"error: no criterion entries found in plan {tmp_path / 'plan.md'}\n"


def test_rejects_a_plan_whose_only_covered_criterion_after_a_fenced_example_has_a_legacy_heading(tmp_path, run_checker):
    example = "~~~~\n~~~\n~~~~\n"
    legacy = entry(f"{'A' + 'C'}-1: Former criterion", tree("checks the former requirement"))
    result = check_plan_alone(tmp_path, run_checker, plan(example + legacy))

    assert result.returncode == 1
    assert result.stdout == ""
    assert str(tmp_path / "plan.md") in result.stderr
    assert "no criterion entries" in result.stderr or "legacy acceptance-criterion heading" in result.stderr


def test_reports_missing_spec_criteria_when_the_plan_has_no_criteria(tmp_path, run_checker):
    plan_path, spec_path = write_pair(tmp_path, plan("Nothing here yet."), spec(SPEC_BOTH))

    result = run_checker(plan_path, spec_path)

    assert result.returncode == 1
    assert result.stderr.splitlines() == [
        "FAIL (completeness): spec user criteria whose plan entry is missing, or lists no test leaf and no review check:",
        "  - UTAC-1",
        "  - UTAC-2",
    ]


def test_reports_coverage_and_review_check_problems_in_separate_groups(tmp_path, run_checker):
    incomplete = (
        "- Review check: diagnostic naming the missing path.\n"
        "  - **Planned Evidence Score** - 3/7. Walk through the diagnostic.\n"
        "  - **Required Score for category 'Harness, skills & docs'** - 2/7.\n"
        "  - Is the missing path named?"
    )
    delivery = ENTRY_DTAC1_NO_TESTS
    review = entry("DTAC-2: A reader confirms the diagnostic", proofs=incomplete)
    plan_path, spec_path = write_pair(tmp_path, plan(delivery, review, ENTRY_AC2), spec(SPEC_AC1))

    result = run_checker(plan_path, spec_path)

    assert result.returncode == 1
    assert result.stderr.splitlines() == [
        "FAIL (completeness): spec user criteria whose plan entry is missing, or lists no test leaf and no review check:",
        "  - UTAC-1",
        "FAIL (completeness): plan criteria that list no test leaf and no review check:",
        "  - DTAC-1",
        "  - DTAC-2",
        "FAIL (review check): incomplete review checks:",
        "  - DTAC-2: a review check holds no answer slot",
        "FAIL (completeness): plan criterion entries naming a user criterion absent from the spec:",
        "  - UTAC-2",
    ]


def test_it_passes_a_plan_only_plan_whose_every_user_and_delivery_criterion_has_a_test_leaf(tmp_path, run_checker):
    result = check_plan_alone(tmp_path, run_checker, plan(ENTRY_AC1, ENTRY_DTAC1))
    assert result.returncode == 0, result.stderr
    assert result.stdout == "OK: all 2 plan criteria are covered by an Automated tests tree or a review check.\n"


def test_it_passes_a_criterion_whose_only_coverage_is_a_review_check_holding_named_questions_and_an_answer_slot(
    tmp_path, run_checker
):
    review = entry("DTAC-1: The gate runs in the pipeline", proofs=REVIEW_CHECK_PROOF)
    result = check_plan_alone(tmp_path, run_checker, plan(ENTRY_AC1, review))
    assert result.returncode == 0, result.stderr


def test_it_passes_a_plan_whose_copied_user_criterion_keeps_the_specs_title_and_scenario_verbatim(
    tmp_path, run_checker
):
    plan_path, spec_path = write_pair(tmp_path, plan(ENTRY_AC1), spec(ENTRY_AC1))
    result = run_checker(plan_path, spec_path)
    assert result.returncode == 0, result.stderr
    assert result.stdout == "OK: all 1 spec user criteria are covered by an Automated tests tree or a review check.\n"


def test_it_fails_naming_a_delivery_criterion_with_no_test_leaf_and_no_review_check(tmp_path, run_checker):
    result = check_plan_alone(tmp_path, run_checker, plan(ENTRY_AC1, ENTRY_DTAC1_NO_TESTS))
    assert result.returncode == 1
    assert "DTAC-1" in result.stderr
    assert "UTAC-1" not in result.stderr


@pytest.mark.parametrize(
    ("proof_leaf", "diagnostic"),
    [
        ("**Answer**: pending", "no named question"),
        ("Is the retry named?", "no answer slot"),
    ],
    ids=["no-named-question", "no-answer-slot"],
)
def test_it_fails_naming_an_incomplete_review_check(tmp_path, run_checker, proof_leaf, diagnostic):
    proofs = (
        "- Review check: reminder text that tells the operator to retry.\n"
        "  - **Planned Evidence Score** - 3/7. Walk through the operator's reminder.\n"
        "  - **Required Score for category 'Harness, skills & docs'** - 2/7.\n"
        f"  - {proof_leaf}"
    )
    result = check_plan_alone(
        tmp_path, run_checker, plan(entry("DTAC-1: The gate runs in the pipeline", tree("should run"), proofs))
    )
    assert result.returncode == 1
    assert "DTAC-1" in result.stderr
    assert diagnostic in result.stderr


@pytest.mark.parametrize(
    ("old", "new"),
    [
        ("The checker accepts a valid path", "The checker takes any path"),
        ("the checker runs", "the checker is stopped"),
    ],
    ids=["title", "scenario"],
)
def test_it_fails_naming_a_copied_user_criterion_whose_title_or_scenario_differs_from_the_specs(
    tmp_path, run_checker, old, new
):
    plan_path, spec_path = write_pair(tmp_path, plan(ENTRY_AC1), spec(ENTRY_AC1.replace(old, new)))
    result = run_checker(plan_path, spec_path)
    assert result.returncode == 1
    assert result.stderr.splitlines() == [
        "FAIL (verbatim): plan user criteria whose title or scenario differs from the spec's:",
        "  - UTAC-1",
    ]


def test_reports_an_unknown_criterion_alongside_a_copied_criterion_with_a_changed_title(tmp_path, run_checker):
    drifted = ENTRY_AC1.replace("The checker accepts a valid path", "The checker takes any path")
    plan_path, spec_path = write_pair(tmp_path, plan(drifted, ENTRY_AC2), spec(ENTRY_AC1))

    result = run_checker(plan_path, spec_path)

    assert result.returncode == 1
    assert result.stderr.splitlines() == [
        "FAIL (completeness): plan criterion entries naming a user criterion absent from the spec:",
        "  - UTAC-2",
        "FAIL (verbatim): plan user criteria whose title or scenario differs from the spec's:",
        "  - UTAC-1",
    ]

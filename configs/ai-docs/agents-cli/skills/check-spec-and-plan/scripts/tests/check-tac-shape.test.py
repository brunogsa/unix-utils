"""Blackbox CLI tests for check-tac-shape.py.

Fixtures: none on disk. Each test writes a spec or plan to
tmp_path from the builders below, so no run can be steered by a
planning document its author is still editing.

Usage:
  ./run-tests.py configs/ai-docs/agents-cli/skills/\
check-spec-and-plan/scripts/tests/check-tac-shape.test.py
"""

import importlib.util
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).parent.parent / "check-tac-shape.py"
CLI_SCRIPT = SCRIPT.parent.parent / SCRIPT.name if SCRIPT.parent.name == "mutants" else SCRIPT

SCENARIO_LINES = {
    "Given": "- **Given** a school with two contracts",
    "When": "- **When** the sync runs",
    "Then": "- **Then** one merged offer is listed",
}
TEST_LEAF = "- Sync run over two contracts (step 4 of 7): the real merge runs end to end."
DEFAULT_TITLE = "When two contracts overlap, the system shall list one merged offer"


def criterion(
    criterion_id,
    *,
    title=DEFAULT_TITLE,
    missing=None,
    is_collapsed=True,
    proofs=(TEST_LEAF,),
):
    """Render one criterion entry, leaving out the part named
    by `missing`."""
    lines = [f"### {criterion_id}: {title}"]
    if is_collapsed:
        lines += ["<details>", "<summary>Scenario</summary>", ""]
    lines += [text for word, text in SCENARIO_LINES.items() if word != missing]
    if is_collapsed:
        lines += ["", "</details>"]
    if missing != "Proofs tree":
        lines += ["", "**Proofs**", ""]
        for leaf in proofs:
            lines += [leaf, ""]
    return "\n".join(lines) + "\n"


def spec_doc(*entries):
    return "# Spec: Merged offers\n\n---\n## Testable Acceptance Criteria\n\n" + "\n".join(entries)


def plan_doc(*entries, spec_line="N/A - plan-only run"):
    return f"# Plan: Merged offers\n\nSpec: {spec_line}\n\n---\n## Acceptance Criteria\n\n" + "\n".join(entries)


@pytest.fixture
def run_main(monkeypatch, checker_runner):
    spec = importlib.util.spec_from_file_location("check-tac-shape", SCRIPT)
    assert spec is not None and spec.loader is not None
    checker = importlib.util.module_from_spec(spec)
    with monkeypatch.context() as context:
        context.setattr(sys, "path", sys.path.copy())
        spec.loader.exec_module(checker)

    return checker_runner(checker.main)


@pytest.fixture
def run_gate(tmp_path, run_main):
    def check(body):
        doc = tmp_path / "doc.md"
        doc.write_text(body)
        return run_main(doc)

    return check


def assert_fails_naming(result, *fragments):
    assert result.returncode == 1
    for fragment in fragments:
        assert fragment in result.stdout


# Happy cases


def test_should_pass_a_spec_whose_every_user_criterion_entry_has_a_title_a_collapsed_scenario_and_a_proofs_tree(run_gate):
    result = run_gate(spec_doc(criterion("UTAC-1"), criterion("UTAC-2")))

    assert (result.returncode, result.stdout) == (0, "")


def test_ignores_legacy_headings_when_checking_current_criterion_shape(run_gate):
    legacy = f"### {'A' + 'C'}-9: Former criterion"
    result = run_gate(spec_doc(criterion("UTAC-1"), legacy))

    assert (result.returncode, result.stdout, result.stderr) == (0, "", "")


def test_should_read_the_document_kind_after_a_leading_frontmatter_block_of_comments_and_budgets(run_gate):
    frontmatter = "---\n# performance-check budget override, approved 2026-11-21.\nwords-budget: 32768\nlines-budget: 2048\n---\n\n"
    result = run_gate(frontmatter + spec_doc(criterion("UTAC-1")))

    assert (result.returncode, result.stdout) == (0, "")


def test_should_pass_a_plan_only_plan_holding_user_and_delivery_criteria(run_gate):
    result = run_gate(plan_doc(criterion("UTAC-1"), criterion("DTAC-1")))

    assert (result.returncode, result.stdout) == (0, "")


def test_should_pass_a_proofs_leaf_that_names_a_review_check_in_place_of_a_test_file(run_gate):
    review_leaf = (
        '- Review check "reader wording" (T11), on `skills/to-spec/SKILL.md` (step 2 of 7): only a reader can judge prose.\n'
        "  - Does the step ask the user before splitting?\n"
        "\n"
        "  - **Answer** (at most 2 small paragraphs, quoting at least one snippet): pending."
    )
    result = run_gate(plan_doc(criterion("DTAC-1", proofs=(review_leaf,))))

    assert (result.returncode, result.stdout) == (0, "")


def test_should_pass_an_after_deploy_proofs_leaf_at_step_7_naming_who_checks_and_when(run_gate):
    leaf = "- Prod smoke on the live gate (step 7 of 7) after deploy: the owner runs validate on the first merged plan."
    result = run_gate(spec_doc(criterion("UTAC-1", proofs=(TEST_LEAF, leaf))))

    assert (result.returncode, result.stdout) == (0, "")


def test_accepts_step_one_for_proof_that_requires_no_deployment(run_gate):
    leaf = "- State how the offer is merged (step 1 of 7): identifies the expected result."
    result = run_gate(spec_doc(criterion("UTAC-1", proofs=(leaf,))))

    assert (result.returncode, result.stdout) == (0, "")


def test_should_pass_entries_below_a_proofs_leaf_that_holds_a_unicode_line_separator(run_gate):
    leaf = "- Sync run over two contracts (step 4 of 7): the real merge runs end to end."
    result = run_gate(spec_doc(criterion("UTAC-1", proofs=(leaf,)), criterion("UTAC-2")))

    assert (result.returncode, result.stdout) == (0, "")


# Failure cases - each names the criterion and what is wrong


@pytest.mark.parametrize("part", ["Given", "When", "Then", "Proofs tree"])
def test_should_fail_naming_the_criterion_when_it_lacks_its_part(run_gate, part):
    result = run_gate(spec_doc(criterion("UTAC-1"), criterion("UTAC-2", missing=part)))

    assert_fails_naming(result, "UTAC-2", f"lacks its {part}")
    assert "UTAC-1" not in result.stdout


def test_should_fail_naming_the_criterion_when_it_has_no_title(run_gate):
    result = run_gate(spec_doc(criterion("UTAC-3", title="")))

    assert_fails_naming(result, "UTAC-3", "lacks its title")


EARS_RULE_POINTER = "spec-standards/SKILL.md"
NOT_EARS = 'title is not an EARS sentence (no "shall")'


@pytest.mark.parametrize(
    ("criterion_id", "doc"),
    [("UTAC-3", spec_doc), ("DTAC-3", plan_doc)],
    ids=["user criterion in a spec", "delivery criterion in a plan"],
)
@pytest.mark.parametrize(
    "title",
    [
        "Merged offer listing",
        "When two contracts overlap, the system Shall list one merged offer",
        "When two contracts overlap, the system shallowly lists one merged offer",
    ],
    ids=["a noun phrase", "a capitalized Shall", "shall only inside a longer word"],
)
def test_should_fail_naming_the_criterion_and_the_ears_rule_when_its_title_lacks_the_whole_lowercase_word_shall(
    run_gate, criterion_id, doc, title
):
    result = run_gate(doc(criterion(criterion_id, title=title)))

    assert_fails_naming(result, criterion_id, NOT_EARS, EARS_RULE_POINTER, "EARS titles")


def test_should_fail_a_title_without_shall_even_when_its_automated_tests_and_proofs_say_shall(run_gate):
    tests_block = (
        "**Automated tests**\n\n"
        "- `skills/offers/tests/merge.test.ts`\n"
        '  - `it("the system shall list one merged offer")`\n'
    )
    proof = "- Sync run over two contracts (step 4 of 7): the system shall merge them end to end."
    entry = criterion("UTAC-3", title="Merged offer listing", proofs=(proof,))
    result = run_gate(spec_doc(entry.replace("**Proofs**", tests_block + "\n**Proofs**")))

    assert_fails_naming(result, "UTAC-3", NOT_EARS)


@pytest.mark.parametrize(
    "title",
    [
        "The offer list shall show one merged offer per school",
        "If the two contracts conflict, then the sync shall keep the newer one",
        "While a sync runs, the offer list shall show the previous merge",
        "Where offer merging is enabled, the sync shall list one merged offer",
    ],
    ids=["ubiquitous", "unwanted behaviour", "state-driven", "optional feature"],
)
def test_should_pass_a_title_written_in_each_ears_pattern(run_gate, title):
    result = run_gate(spec_doc(criterion("UTAC-1", title=title)))

    assert (result.returncode, result.stdout) == (0, "")


def test_should_not_read_a_criterion_heading_inside_a_code_fence_as_a_title(run_gate):
    fenced = "```markdown\n### UTAC-9: Merged offer listing\n```\n"
    result = run_gate(spec_doc(criterion("UTAC-1"), fenced))

    assert (result.returncode, result.stdout) == (0, "")


def test_should_fail_naming_the_criterion_when_its_scenario_is_not_collapsed(run_gate):
    result = run_gate(spec_doc(criterion("UTAC-4", is_collapsed=False), criterion("UTAC-5")))

    assert_fails_naming(result, "UTAC-4", "scenario is not collapsed")
    assert "UTAC-5" not in result.stdout


def test_reports_the_document_path_and_heading_line_for_each_malformed_criterion_before_a_valid_one(run_gate):
    body = spec_doc(criterion("UTAC-1", missing="Given"), criterion("UTAC-2", missing="Then"), criterion("UTAC-3"))
    first_line = body.splitlines().index(f"### UTAC-1: {DEFAULT_TITLE}") + 1
    second_line = body.splitlines().index(f"### UTAC-2: {DEFAULT_TITLE}") + 1

    result = run_gate(body)

    assert result.returncode == 1
    assert result.stdout.splitlines() == [
        f"{result.args[0]}:{first_line}: UTAC-1: lacks its Given",
        f"{result.args[0]}:{second_line}: UTAC-2: lacks its Then",
    ]


@pytest.mark.parametrize("step", [0, 8])
def test_should_fail_a_proofs_leaf_whose_proof_scale_step_is_outside_1_to_7(run_gate, step):
    leaf = f"- Sync run over two contracts (step {step} of 7): the real merge runs."
    result = run_gate(spec_doc(criterion("UTAC-5", proofs=(leaf,))))

    assert_fails_naming(result, "UTAC-5", f"step {step}", "outside 1 to 7")


def test_should_fail_a_proofs_leaf_that_names_no_proof_scale_step(run_gate):
    result = run_gate(spec_doc(criterion("UTAC-6", proofs=("- None: the outcome is skill prose.",))))

    assert_fails_naming(result, "UTAC-6", "names no step")


def test_should_fail_a_proofs_leaf_that_gives_no_why(run_gate):
    result = run_gate(spec_doc(criterion("UTAC-7", proofs=("- Sync run over two contracts (step 4 of 7)",))))

    assert_fails_naming(result, "UTAC-7", "gives no why")


@pytest.mark.parametrize(
    "leaf",
    [
        "- Prod smoke on the live gate (step 4 of 7) after deploy: the owner runs validate on the first merged plan.",
        "- Prod smoke on the live gate (step 7 of 7) after deploy",
    ],
    ids=["not at step 7", "names no who and when"],
)
def test_should_fail_an_after_deploy_proofs_leaf_not_at_step_7_or_naming_no_who_and_when(run_gate, leaf):
    result = run_gate(spec_doc(criterion("UTAC-8", proofs=(leaf,))))

    assert_fails_naming(result, "UTAC-8", "after-deploy")


def test_reports_both_proof_scale_and_after_deploy_errors_at_step_eight(run_gate):
    leaf = "- Prod smoke (step 8 of 7) after deploy: the owner validates the first merged plan."
    result = run_gate(spec_doc(criterion("UTAC-8", proofs=(leaf,))))

    assert_fails_naming(
        result, "UTAC-8: Proofs leaf step 8 is outside 1 to 7", "UTAC-8: after-deploy leaf sits at step 7, not step 8"
    )


def test_should_fail_a_spec_that_declares_a_delivery_criterion(run_gate):
    result = run_gate(spec_doc(criterion("UTAC-1"), criterion("DTAC-1")))

    assert_fails_naming(result, "DTAC-1", "a spec declares no delivery criterion")


def test_should_fail_a_criterion_number_declared_twice(run_gate):
    result = run_gate(spec_doc(criterion("UTAC-1"), criterion("UTAC-2"), criterion("UTAC-1")))

    assert_fails_naming(result, "UTAC-1", "declared twice")


# The 64-criterion cap


def user_criteria(count, first=1):
    return [criterion(f"UTAC-{number}") for number in range(first, first + count)]


def delivery_criteria(count, first=1):
    return [criterion(f"DTAC-{number}") for number in range(first, first + count)]


COPIED_FROM_SPEC = "spec_merged-offers.md"


@pytest.mark.parametrize(
    "build",
    [
        lambda: spec_doc(*user_criteria(65)),
        lambda: plan_doc(*delivery_criteria(65), *user_criteria(10), spec_line=COPIED_FROM_SPEC),
        lambda: plan_doc(*user_criteria(40), *delivery_criteria(25)),
    ],
    ids=[
        "a spec with 65 user criteria",
        "a full-run plan with 65 delivery criteria",
        "a plan-only plan with 40 user and 25 delivery criteria",
    ],
)
def test_should_fail_a_document_over_the_cap_and_print_the_count_it_measured_65(run_gate, build):
    result = run_gate(build())

    assert_fails_naming(result, "65 criteria", "cap is 64")


def test_should_pass_a_full_run_plan_with_64_delivery_criteria_and_10_user_criteria_copied_from_its_spec(run_gate):
    body = plan_doc(*delivery_criteria(64), *user_criteria(10), spec_line=COPIED_FROM_SPEC)
    result = run_gate(body)

    assert (result.returncode, result.stdout) == (0, "")


# Usage failures


def test_should_exit_2_naming_the_path_when_the_document_is_missing(tmp_path):
    missing = tmp_path / "absent.md"
    result = subprocess.run([sys.executable, str(CLI_SCRIPT), str(missing)], capture_output=True, text=True)

    assert result.returncode == 2
    assert str(missing) in result.stderr


def test_should_exit_2_with_usage_when_given_no_document():
    result = subprocess.run([sys.executable, str(CLI_SCRIPT)], capture_output=True, text=True)

    assert result.returncode == 2
    assert "usage: check-tac-shape.py <doc>" in result.stderr


def test_help_shows_how_to_check_a_spec_or_plan_without_opening_a_document(run_main):
    result = run_main("--help")

    assert (result.returncode, result.stderr) == (0, "")
    assert "Usage:\n  check-tac-shape.py <doc>" in result.stdout
    assert "Each UTAC or DTAC entry" in result.stdout

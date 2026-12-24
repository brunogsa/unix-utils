"""Blackbox CLI tests for check-tac-shape.py.

Fixtures: none on disk. Each test writes a spec or plan to
tmp_path from the builders below, so no run can be steered by a
planning document its author is still editing.

Usage:
  ./run-tests.py configs/agents-cli/skills/\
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
PLANNED_SCORE = "  - **Planned Evidence Score** - 6/7. Run the sync against the staging ERP."
REQUIRED_SCORE = "  - **Required Score for category 'Backend & integrations'** - 6/7."
ARTIFACT = "- Sync output over two contracts showing one merged offer."
TEST_LEAF = "\n".join((ARTIFACT, PLANNED_SCORE, REQUIRED_SCORE))
DEFAULT_TITLE = "When two contracts overlap, the system shall list one merged offer"


def user_criterion_id(number):
    return f"UTAC-{number}"


def delivery_criterion_id(number):
    return f"DTAC-{number}"


def automated_test_line(title, task_number):
    return f'  - `it("{title}"); // T{task_number}`\n'


TESTS_BLOCK = (
    "<details>\n<summary>Automated tests</summary>\n\n"
    "- `skills/offers/tests/merge.test.ts`\n"
    + automated_test_line("the system shall list one merged offer", 2)
    + "\n</details>\n"
)


def criterion(
    criterion_id,
    *,
    title=DEFAULT_TITLE,
    missing=None,
    proofs=(TEST_LEAF,),
    tests_block=None,
):
    """Render one criterion entry, leaving out the part named
    by `missing`."""
    lines = [f"### {criterion_id}: {title}"]
    if missing != "Scenario details":
        lines += ["<details>", "<summary>Scenario in Gherkin</summary>", ""]
    lines += [text for word, text in SCENARIO_LINES.items() if word != missing]
    if missing != "Scenario details":
        lines += ["", "</details>"]
    if tests_block is not None and missing != "Automated tests":
        lines += ["", tests_block.rstrip()]
    if missing != "Proofs tree":
        lines += ["", "<details>", "<summary>Proofs</summary>", ""]
        for leaf in proofs:
            lines += [leaf, ""]
        lines += ["</details>"]
    return "\n".join(lines) + "\n"


def spec_doc(*entries):
    return "# Spec: Merged offers\n\n---\n## Testable Acceptance Criteria\n\n" + "\n".join(entries)


def plan_doc(*entries, spec_line="N/A - plan-only run"):
    return f"# Plan: Merged offers\n\nSpec: {spec_line}\n\n---\n## Acceptance Criteria\n\n" + "\n".join(entries)


@pytest.fixture
def run_main(checker_from_spec):
    spec = importlib.util.spec_from_file_location("check-tac-shape", SCRIPT)
    return checker_from_spec(spec)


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


def test_should_read_nested_user_proofs_without_consuming_the_outer_closing_tag(run_gate):
    user = criterion(user_criterion_id(1), tests_block=TESTS_BLOCK).replace("### ", "##### ")
    delivery = criterion(delivery_criterion_id(1), tests_block=TESTS_BLOCK).replace("### ", "##### ")
    parts = (
        "### User Testable Acceptance Criteria\n\n<details>\n<summary>Criteria copied from the spec</summary>\n\n"
        "#### Happy Path\n\nNone\n\n#### Failure Scenarios\n\nNone\n\n#### Corner Cases\n\n"
        + user + "\n</details>\n\n### Delivery Testable Acceptance Criteria\n\n#### Happy Path\n\n" + delivery
    )
    document = plan_doc(parts, spec_line="spec_merge.md")
    result = run_gate(document)
    assert (result.returncode, result.stdout) == (0, "")
    malformed = document.replace(PLANNED_SCORE, "", 1)
    assert_fails_naming(run_gate(malformed), user_criterion_id(1), "planned score")


def test_should_check_both_entry_kinds_in_a_standalone_shape_check(run_gate):
    result = run_gate(plan_doc(
        criterion(user_criterion_id(1), tests_block=TESTS_BLOCK),
        criterion(delivery_criterion_id(1), tests_block=TESTS_BLOCK),
    ))

    assert (result.returncode, result.stdout) == (0, "")


def test_should_ignore_quoted_details_tags_in_the_scenario_and_tests(run_gate):
    entry = criterion(delivery_criterion_id(1), tests_block=TESTS_BLOCK)
    example = entry.replace("two contracts", "a `<details>` block").replace("merged offer\");", "</details>\");")
    result = run_gate(plan_doc(example))
    assert (result.returncode, result.stdout) == (0, "")


def test_should_pass_a_proofs_leaf_that_names_a_review_check_in_place_of_a_test_file(run_gate):
    review_leaf = (
        f'- Review check "reader wording" (T{11}) on `skills/to-spec/SKILL.md`.\n'
        "  - **Planned Evidence Score** - 2/7. A reader reviews the skill prose.\n"
        "  - **Required Score for category 'Harness, skills & docs'** - 2/7.\n"
        "  - Does the step ask the user before splitting?\n"
        "\n"
        "  - **Answer** (at most 2 small paragraphs, quoting at least one snippet): pending."
    )
    tests_block = "<details>\n<summary>Automated tests</summary>\n\nN/A - prose deliverable, no automated test.\n\n</details>"
    result = run_gate(plan_doc(criterion(delivery_criterion_id(1), proofs=(review_leaf,), tests_block=tests_block)))

    assert (result.returncode, result.stdout) == (0, "")


def test_should_pass_an_after_deploy_proof_scored_seven_naming_who_checks_and_when(run_gate):
    leaf = (
        "- After deploy: the owner runs validate on the first merged plan and records its output.\n"
        "  - **Planned Evidence Score** - 7/7. Run validate on the live gate.\n"
        + REQUIRED_SCORE
    )
    result = run_gate(spec_doc(criterion("UTAC-1", proofs=(TEST_LEAF, leaf))))

    assert (result.returncode, result.stdout) == (0, "")


def test_accepts_a_planned_score_of_one_even_when_the_category_requires_more(run_gate):
    leaf = TEST_LEAF.replace(PLANNED_SCORE, "  - **Planned Evidence Score** - 1/7. State how the offer is merged.")
    result = run_gate(spec_doc(criterion("UTAC-1", proofs=(leaf,))))

    assert (result.returncode, result.stdout) == (0, "")


def test_should_pass_entries_below_a_proofs_leaf_that_holds_a_unicode_line_separator(run_gate):
    leaf = TEST_LEAF.replace("Run the sync against", "Run the sync against")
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


EARS_RULE_POINTER = "formats/tac.md"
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
    result = run_gate(doc(criterion(criterion_id, title=title, tests_block=TESTS_BLOCK if doc == plan_doc else None)))

    assert_fails_naming(result, criterion_id, NOT_EARS, EARS_RULE_POINTER, "EARS titles")


def test_should_fail_a_title_without_shall_even_when_its_automated_tests_and_proofs_say_shall(run_gate):
    proof = TEST_LEAF.replace(ARTIFACT, "- Sync output showing the system shall merge the contracts.")
    entry = criterion(user_criterion_id(3), title="Merged offer listing", proofs=(proof,), tests_block=TESTS_BLOCK)
    result = run_gate(plan_doc(entry))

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


def test_should_ignore_fenced_section_examples_and_a_separator_between_criteria(run_gate):
    example = f"```markdown\n<details open>\n<summary>Proofs</summary>\n### {user_criterion_id(9)}: Example\n```"
    entry = criterion(user_criterion_id(1)).replace(SCENARIO_LINES["Then"], SCENARIO_LINES["Then"] + "\n\n" + example)
    result = run_gate(spec_doc(entry, "---\n", criterion(user_criterion_id(2))))

    assert (result.returncode, result.stdout) == (0, "")


def test_plan_links_can_target_the_next_criterion_and_its_evidence(run_gate):
    first = criterion(user_criterion_id(1), tests_block=TESTS_BLOCK)
    second = criterion(user_criterion_id(2), tests_block=TESTS_BLOCK)
    second = second.replace(TESTS_BLOCK, '<a id="user-tests-2"></a>\n' + TESTS_BLOCK)
    second = second.replace("<details>\n<summary>Proofs", '<a id="user-proofs-2"></a>\n<details>\n<summary>Proofs')
    document = plan_doc(first, '<a id="utac-2"></a>\n', second)
    result = run_gate(document)
    assert (result.returncode, result.stdout) == (0, "")
    assert run_gate(document.replace('id="utac-2"', 'id="unrelated"')).returncode == 1


def test_should_accept_covers_before_the_scenario_and_headings_grouping_plan_criteria(run_gate):
    entry = criterion(delivery_criterion_id(1), tests_block=TESTS_BLOCK).replace(
        "<details>", f"\n**Covers:** {user_criterion_id(1)}\n\n<details>", 1,
    )
    result = run_gate(plan_doc(criterion(user_criterion_id(1), tests_block=TESTS_BLOCK), "## Delivery criteria\n", entry))

    assert (result.returncode, result.stdout) == (0, "")


@pytest.mark.parametrize(
    ("before", "after"),
    [
        ("<summary>Scenario in Gherkin</summary>", "<summary>Scenario</summary>"),
        ("<summary>Proofs</summary>", "<summary>proofs</summary>"),
        ("<summary>Proofs</summary>\n", ""),
        ("<details>\n<summary>Scenario", "<details open>\n<summary>Scenario"),
        ("<details>\n<summary>Proofs", "<details open>\n<summary>Proofs"),
        ("</details>\n\n<details>\n<summary>Proofs", "<details>\n<summary>Proofs"),
        (f"{TEST_LEAF}\n\n</details>", TEST_LEAF),
        (f"{TEST_LEAF}\n\n</details>", f"</details>\n\n{TEST_LEAF}"),
        (f"{TEST_LEAF}\n\n</details>", f"{TEST_LEAF}\n\n</details>\n\n{TEST_LEAF}"),
        (f"{SCENARIO_LINES['Then']}\n\n</details>", f"</details>\n\n{SCENARIO_LINES['Then']}"),
        (f"{SCENARIO_LINES['Then']}\n\n</details>", f"{SCENARIO_LINES['Then']}\n\n</details>\n\n- **And** the merged offer remains listed"),
        (f"{TEST_LEAF}\n\n</details>", f"{TEST_LEAF}\n\n</details>\n\n<details>\n<summary>Proofs</summary>\n\n{TEST_LEAF}\n\n</details>"),
        (TEST_LEAF, ""),
    ],
    ids=[
        "historical scenario label", "wrong proof label", "missing summary", "open scenario", "open proofs", "nested proofs",
        "unclosed proofs", "proof outside its block", "extra proof outside its block", "Then outside its block",
        "extra scenario line outside its block", "duplicate proofs", "empty proofs",
    ],
)
def test_should_reject_malformed_spec_sections(run_gate, before, after):
    entry = criterion(user_criterion_id(2)).replace(before, after)
    result = run_gate(spec_doc(criterion(user_criterion_id(1)), entry))

    assert_fails_naming(result, user_criterion_id(2))
    assert user_criterion_id(1) not in result.stdout


def test_should_reject_historical_bold_proofs_in_an_authored_spec(run_gate):
    entry = criterion(user_criterion_id(1)).replace(
        f"<details>\n<summary>Proofs</summary>\n\n{TEST_LEAF}\n\n</details>",
        f"**Proofs**\n\n{TEST_LEAF}",
    )
    result = run_gate(spec_doc(entry))

    assert_fails_naming(result, user_criterion_id(1))


def test_should_reject_automated_tests_in_a_spec(run_gate):
    result = run_gate(spec_doc(criterion(user_criterion_id(1), tests_block=TESTS_BLOCK)))

    assert_fails_naming(result, user_criterion_id(1), "Automated tests")


def test_should_reject_a_plan_criterion_missing_automated_tests(run_gate):
    result = run_gate(plan_doc(criterion(delivery_criterion_id(1), tests_block=TESTS_BLOCK, missing="Automated tests")))

    assert_fails_naming(result, delivery_criterion_id(1), "Automated tests")


@pytest.mark.parametrize(
    "replacement",
    [
        "<details>\n<summary>Automated tests</summary>\n\n</details>\n",
        "<details open>" + TESTS_BLOCK.removeprefix("<details>"),
        TESTS_BLOCK.replace("<summary>Automated tests</summary>", "<summary>Tests</summary>"),
        TESTS_BLOCK.replace("</details>\n", "</details>\n" + TESTS_BLOCK),
    ],
    ids=["empty tests", "open tests", "wrong test label", "duplicate tests"],
)
def test_should_reject_malformed_plan_automated_tests_sections(run_gate, replacement):
    entry = criterion(delivery_criterion_id(1), tests_block=TESTS_BLOCK).replace(TESTS_BLOCK, replacement)
    result = run_gate(plan_doc(entry))

    assert_fails_naming(result, delivery_criterion_id(1))


def test_should_reject_an_automated_test_outside_its_section_even_when_another_test_is_inside(run_gate):
    escaped = automated_test_line("merges duplicate offers", 3)
    entry = criterion(delivery_criterion_id(1), tests_block=TESTS_BLOCK + "\n" + escaped)
    result = run_gate(plan_doc(entry))

    assert_fails_naming(result, delivery_criterion_id(1))


def test_should_reject_a_plan_with_automated_tests_after_proofs(run_gate):
    entry = criterion(delivery_criterion_id(1), tests_block=TESTS_BLOCK).replace(TESTS_BLOCK, "") + "\n" + TESTS_BLOCK
    result = run_gate(plan_doc(entry))

    assert_fails_naming(result, delivery_criterion_id(1))


def test_should_reject_a_spec_with_the_proofs_section_before_the_scenario(run_gate):
    entry = criterion(user_criterion_id(1))
    heading, scenario, proofs = entry.split("<details>")
    result = run_gate(spec_doc(heading + "<details>" + proofs + "\n<details>" + scenario))

    assert_fails_naming(result, user_criterion_id(1))


def test_should_fail_naming_the_criterion_when_its_scenario_is_not_collapsed(run_gate):
    result = run_gate(spec_doc(criterion(user_criterion_id(4), missing="Scenario details"), criterion(user_criterion_id(5))))

    assert_fails_naming(result, user_criterion_id(4), "scenario is not collapsed")
    assert user_criterion_id(5) not in result.stdout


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


@pytest.mark.parametrize(
    ("leaf", "diagnostic"),
    [
        ("- Sync output (step 6 of 7): run the staging sync.", "must name an artifact without legacy step syntax"),
        ("\n".join((ARTIFACT, REQUIRED_SCORE)), "lacks its planned score in the required order"),
        ("\n".join((ARTIFACT, PLANNED_SCORE)), "lacks its required score in the required order"),
        ("\n".join((ARTIFACT, PLANNED_SCORE, PLANNED_SCORE, REQUIRED_SCORE)), "lacks its required score"),
        ("\n".join((ARTIFACT, PLANNED_SCORE, REQUIRED_SCORE, REQUIRED_SCORE)), "has unexpected fields"),
        ("\n".join((ARTIFACT, REQUIRED_SCORE, PLANNED_SCORE)), "lacks its planned score"),
        (TEST_LEAF.replace("**Planned Evidence Score**", "**Planned Score**"), "lacks its planned score"),
        (TEST_LEAF.replace("**Required Score for category", "**Required Evidence Score for category"), "lacks its required score"),
        (TEST_LEAF + "\n  - **Actual Evidence Score** - 6/7.", "has unexpected fields"),
        (TEST_LEAF + "\n  - Record a second result.", "has unexpected fields"),
        (TEST_LEAF.replace(ARTIFACT, "- "), "must name an artifact"),
        (TEST_LEAF.replace(PLANNED_SCORE, PLANNED_SCORE.replace("6/7", "0/7")), "planned score 0 is outside 1 to 7"),
        (TEST_LEAF.replace(PLANNED_SCORE, PLANNED_SCORE.replace("6/7", "8/7")), "planned score 8 is outside 1 to 7"),
        (TEST_LEAF.replace(REQUIRED_SCORE, REQUIRED_SCORE.replace("6/7", "0/7")), "required score 0 is outside 1 to 7"),
        (TEST_LEAF.replace(REQUIRED_SCORE, REQUIRED_SCORE.replace("6/7", "8/7")), "required score 8 is outside 1 to 7"),
        (TEST_LEAF.replace(PLANNED_SCORE, PLANNED_SCORE.replace("6/7", "6/8")), "lacks its planned score"),
        (TEST_LEAF.replace(REQUIRED_SCORE, REQUIRED_SCORE.replace("6/7", "6/8")), "lacks its required score"),
        (TEST_LEAF.replace(PLANNED_SCORE, "  - **Planned Evidence Score** - 6/7."), "gives no planned method"),
        (TEST_LEAF.replace("Backend & integrations", "Unknown delivery type"), "required score must match the catalog category"),
        (TEST_LEAF.replace(REQUIRED_SCORE, REQUIRED_SCORE.replace("6/7", "5/7")), "required score must match the catalog category"),
        (TEST_LEAF.replace("\n  - **", "\n**"), "has unexpected fields"),
        (TEST_LEAF.replace(PLANNED_SCORE, PLANNED_SCORE.replace("  - ", "  ", 1)), "lacks its planned score"),
        ("  - **Actual Evidence Score** - 6/7.\n" + TEST_LEAF, "has unexpected fields"),
        (TEST_LEAF.replace(PLANNED_SCORE, PLANNED_SCORE + "\n    **Actual Evidence Score** - 6/7."), "has unexpected fields"),
    ],
    ids=[
        "legacy step", "missing planned", "missing required", "duplicate planned", "duplicate required",
        "reversed scores", "malformed planned", "malformed required", "extra score", "extra field", "empty artifact",
        "planned zero", "planned eight", "required zero", "required eight", "planned wrong denominator",
        "required wrong denominator", "missing method", "unknown category", "catalog mismatch",
        "unbulleted unindented scores", "unbulleted indented planned score", "extra score before artifact",
        "extra score in method continuation",
    ],
)
def test_should_reject_a_proof_with_invalid_artifact_or_score_fields(run_gate, leaf, diagnostic):
    criterion_id = user_criterion_id(5)
    result = run_gate(spec_doc(criterion(criterion_id, proofs=(leaf,))))

    assert_fails_naming(result, criterion_id, diagnostic)


@pytest.mark.parametrize(
    "leaf",
    [
        "\n".join(("- After deploy: the owner records live gate output on the first merged plan.", PLANNED_SCORE, REQUIRED_SCORE)),
        "\n".join(("- After deploy:", PLANNED_SCORE.replace("6/7", "7/7"), REQUIRED_SCORE)),
    ],
    ids=["planned below seven", "names no who and when"],
)
def test_should_fail_an_after_deploy_proof_scored_below_seven_or_naming_no_who_and_when(run_gate, leaf):
    criterion_id = user_criterion_id(8)
    result = run_gate(spec_doc(criterion(criterion_id, proofs=(leaf,))))

    assert_fails_naming(result, criterion_id, "after-deploy")


def test_reports_both_score_range_and_after_deploy_errors_at_eight(run_gate):
    leaf = "\n".join(("- After deploy: the owner records live gate output on the first merged plan.", PLANNED_SCORE.replace("6/7", "8/7"), REQUIRED_SCORE))
    criterion_id = user_criterion_id(8)
    result = run_gate(spec_doc(criterion(criterion_id, proofs=(leaf,))))

    assert_fails_naming(
        result, f"{criterion_id}: Proofs leaf planned score 8 is outside 1 to 7",
        f"{criterion_id}: after-deploy leaf requires planned score 7",
    )


def test_should_fail_a_spec_that_declares_a_delivery_criterion(run_gate):
    result = run_gate(spec_doc(criterion("UTAC-1"), criterion("DTAC-1")))

    assert_fails_naming(result, "DTAC-1", "a spec declares no delivery criterion")


def test_should_fail_a_criterion_number_declared_twice(run_gate):
    result = run_gate(spec_doc(criterion("UTAC-1"), criterion("UTAC-2"), criterion("UTAC-1")))

    assert_fails_naming(result, "UTAC-1", "declared twice")


# The 64-criterion cap


def user_criteria(count, first=1, *, plan=False):
    tests_block = TESTS_BLOCK if plan else None
    return [criterion(f"UTAC-{number}", tests_block=tests_block) for number in range(first, first + count)]


def delivery_criteria(count, first=1):
    return [criterion(f"DTAC-{number}", tests_block=TESTS_BLOCK) for number in range(first, first + count)]


COPIED_FROM_SPEC = "spec_merged-offers.md"


@pytest.mark.parametrize(
    "build",
    [
        lambda: spec_doc(*user_criteria(65)),
        lambda: plan_doc(*delivery_criteria(65), *user_criteria(10, plan=True), spec_line=COPIED_FROM_SPEC),
        lambda: plan_doc(*delivery_criteria(65)),
        lambda: plan_doc(*user_criteria(40, plan=True), *delivery_criteria(25)),
    ],
    ids=[
        "a spec with 65 user criteria",
        "a full-run plan with 65 delivery criteria",
        "a plan-only plan with 65 delivery criteria",
        "a plan-only plan with 40 user and 25 delivery criteria",
    ],
)
def test_should_fail_a_document_over_the_cap_and_print_the_count_it_measured_65(run_gate, build):
    result = run_gate(build())

    assert_fails_naming(result, "65 criteria", "cap is 64")


def test_should_pass_a_full_run_plan_with_64_delivery_criteria_and_10_user_criteria_copied_from_its_spec(run_gate):
    body = plan_doc(*delivery_criteria(64), *user_criteria(10, plan=True), spec_line=COPIED_FROM_SPEC)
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

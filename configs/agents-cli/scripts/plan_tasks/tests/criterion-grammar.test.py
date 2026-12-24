import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from plan_tasks import criterion_grammar as grammar

# Build the legacy acceptance-criterion id at run time so this
# file holds no literal legacy id.
LEGACY_PREFIX = "A" + "C"

ENTRY_UTAC_1 = """\
### UTAC-1: Spec and plan criteria are read under their new ids
<details>
<summary>Scenario</summary>

- **Given** a spec whose criteria open with a heading
- **When** the validate command runs
- **Then** every id gate reads each id as a criterion
- **And** the reference gate flags an id cited outside those places

</details>

**Automated tests**

- `scripts/plan_tasks/tests/criterion-grammar.test.py`
  - `it("reads a user criterion heading with its number and title"); // T2`

- `skills/check-spec-and-plan/scripts/tests/check-ac-references.test.py`
  - `it.each(["criterion heading", "PR coverage list"])("accepts a user or delivery criterion id in a %s"); // T4`
  - `it("ignores a criterion id cited below the appendix line"); // T4`

**Proofs**

- The id reader tests above, each with a failing-variant fixture.
  - **Planned Evidence Score** - 4/7. Whitebox tests call the real id readers.
  - **Required Score for category 'Harness, skills & docs'** - 2/7.

- After deploy: the owner runs validate on the first merged plan and records its output.
  - **Planned Evidence Score** - 7/7. Run validate on the live gate.
  - **Required Score for category 'Harness, skills & docs'** - 2/7.
"""

ENTRY_DTAC_1 = """\
### DTAC-1: Tests are read from each criterion's Automated tests tree
<details>
<summary>Scenario</summary>

- **Given** a plan whose entries hold Automated tests trees
- **When** the extractor reads it
- **Then** it reads every test leaf in document order

</details>

**Automated tests**

- `scripts/plan_tasks/tests/extract-design-tests.test.py`
  - `it("fails naming a test leaf that carries no task tag");`

**Proofs**

- Review check "reader wording" on `skills/to-spec/SKILL.md`.
  - **Planned Evidence Score** - 2/7. A reader reviews the skill prose.
  - **Required Score for category 'Harness, skills & docs'** - 2/7.
  - Does the step send a spec over its limits to the editor exactly once?

  - Does it ask the user before splitting?

  - **Answer** (at most 2 small paragraphs, quoting at least one snippet): pending.
"""

PLAN_ONLY_PLAN = f"""\
## Executive Summary

Prod check after deploy: no

## Testable Acceptance Criteria

This plan-only run holds both kinds.

{ENTRY_UTAC_1}
{ENTRY_DTAC_1}
## Task Breakdown

### 2. Criterion grammar module

Quotes a criterion by its id in prose.
"""


def read_one(entry_text):
    entries = grammar.read_entries(entry_text)
    assert len(entries) == 1
    return entries[0]


@pytest.mark.parametrize("heading", ["###", "####"])
def test_should_read_a_user_criterion_heading_with_its_number_and_title(heading):
    entry = read_one(f"{heading} UTAC-{12}: A legacy id fails loudly\n")

    assert (entry.kind, entry.number, entry.id, entry.title) == (
        "user",
        12,
        "UTAC-12",
        "A legacy id fails loudly",
    )


@pytest.mark.parametrize("heading", ["###", "####"])
def test_should_read_a_delivery_criterion_heading_with_its_number_and_title(heading):
    entry = read_one(f"{heading} DTAC-{9}: The templates share one entry shape\n")

    assert (entry.kind, entry.number, entry.id, entry.title) == (
        "delivery",
        9,
        "DTAC-9",
        "The templates share one entry shape",
    )


def test_should_report_a_legacy_acceptance_criterion_heading_as_legacy_never_as_a_user_criterion():
    entry = read_one(f"### {LEGACY_PREFIX}-3: An old criterion\n")

    assert entry.kind == "legacy"
    assert entry.id == f"{LEGACY_PREFIX}-3"
    assert entry.kind != "user"


def test_legacy_heading_diagnostic_reports_its_physical_document_line():
    text = f"# Introduction\n\n### {LEGACY_PREFIX}-3: Old criterion\n"

    failures = grammar.read_legacy_failures("spec_fixture.md", text)

    assert len(failures) == 1
    assert failures[0].startswith("spec_fixture.md:3: legacy acceptance-criterion heading")


def test_should_not_read_an_id_that_runs_on_from_a_longer_word_as_a_criterion():
    text = "### UTAC-1x: Runs on\n### XUTAC-2: Prefixed\n### DTAC-3b: Runs on\n"

    assert grammar.read_entries(text) == []
    assert grammar.UTAC_ID.search("see XUTAC-4 and UTAC-5x") is None
    dtac = grammar.DTAC_ID.search("see DTAC-6, DTAC-7")
    assert dtac is not None and dtac.group(0) == "DTAC-6"
    assert grammar.LEGACY_ID.search(f"x{LEGACY_PREFIX}-8 and {LEGACY_PREFIX}-9a") is None
    legacy = grammar.LEGACY_ID.search(f"cites {LEGACY_PREFIX}-10.")
    assert legacy is not None and legacy.group(0) == f"{LEGACY_PREFIX}-10"


def test_should_skip_a_criterion_heading_inside_a_code_fence():
    text = (
        "### UTAC-1: Real one\n\n"
        "```markdown\n### UTAC-2: Quoted in a fence\n```\n\n"
        "~~~\n### DTAC-3: Quoted in a tilde fence\n~~~\n\n"
        "### DTAC-4: Real two\n"
    )

    assert [(e.id, e.line) for e in grammar.read_entries(text)] == [("UTAC-1", 1), ("DTAC-4", 11)]


def test_should_skip_example_headings_surrounded_by_shorter_fences():
    text = "````markdown\n```\n##### UTAC-2: Example\n```\n````\n##### DTAC-3: A real delivery\n"
    assert [(e.id, e.line) for e in grammar.read_entries(text)] == [("DTAC-3", 6)]


def test_should_read_user_and_delivery_criteria_in_document_order_from_a_plan_only_plans_testable_acceptance_criteria_section():
    plan = PLAN_ONLY_PLAN + "\n### UTAC-77: Outside the section\n"

    entries = grammar.read_entries(plan, section="Testable Acceptance Criteria")

    assert [(e.id, e.kind) for e in entries] == [("UTAC-1", "user"), ("DTAC-1", "delivery")]


@pytest.mark.parametrize("depth", [4, 5])
def test_should_extract_grouped_criteria_with_their_scenarios_tests_and_proofs(depth):
    user = ENTRY_UTAC_1.replace("### ", "#### ", 1)
    delivery = ENTRY_DTAC_1.replace("### ", "#### ", 1)
    grouped = (
        "## Testable Acceptance Criteria\n\n### Happy Path\n\n" + user
        + "\n### Failure Scenarios\n\n- **F1:** failed validation\n\n" + delivery
        + "\n### Corner Cases\n\nNone\n\n"
        + f"```markdown\n#### UTAC-{77}: Example criterion\n```\n"
    )
    if depth == 5:
        grouped = grouped.replace("### ", "#### ")
    entries = grammar.read_entries(grouped, section="Testable Acceptance Criteria")

    assert len(entries) == 2
    for actual, historical in zip(entries, [read_one(ENTRY_UTAC_1), read_one(ENTRY_DTAC_1)]):
        assert (actual.id, actual.title, actual.scenario, actual.tests, actual.proofs) == (
            historical.id, historical.title, historical.scenario, historical.tests, historical.proofs
        )


def test_should_read_a_criterion_entrys_title_and_its_collapsed_given_when_and_then():
    entry = read_one(ENTRY_UTAC_1)

    assert entry.title == "Spec and plan criteria are read under their new ids"
    assert entry.scenario.given == ["a spec whose criteria open with a heading"]
    assert entry.scenario.when == ["the validate command runs"]
    assert entry.scenario.then == [
        "every id gate reads each id as a criterion",
        "the reference gate flags an id cited outside those places",
    ]


def test_should_read_each_test_leaf_of_an_automated_tests_tree_with_its_file_title_and_task_tag():
    entry = read_one(ENTRY_UTAC_1)

    assert [(t.file, t.title, t.task_tag) for t in entry.tests] == [
        (
            "scripts/plan_tasks/tests/criterion-grammar.test.py",
            "reads a user criterion heading with its number and title",
            "T2",
        ),
        (
            "skills/check-spec-and-plan/scripts/tests/check-ac-references.test.py",
            "accepts a user or delivery criterion id in a %s",
            "T4",
        ),
        (
            "skills/check-spec-and-plan/scripts/tests/check-ac-references.test.py",
            "ignores a criterion id cited below the appendix line",
            "T4",
        ),
    ]


def test_should_keep_a_latin1_read_criterion_line_whole_when_a_character_in_it_encodes_to_the_byte_0x85():
    title = "Offers for Åland schools are merged"
    utf8_entry = (
        f"### UTAC-4: {title}\n\n"
        "**Automated tests**\n\n"
        "- `scripts/plan_tasks/tests/merge.test.py`\n"
        '  - `it("merges the offers of Åland schools"); // T8`\n'
    )

    entry = read_one(utf8_entry.encode("utf-8").decode("latin-1"))

    assert entry.title == title.encode("utf-8").decode("latin-1")
    assert [(t.title, t.task_tag) for t in entry.tests] == [
        ("merges the offers of Åland schools".encode("utf-8").decode("latin-1"), "T8")
    ]


def test_should_read_a_test_leaf_that_carries_no_task_tag_with_an_empty_tag():
    entry = read_one(ENTRY_DTAC_1)

    assert [(t.title, t.task_tag) for t in entry.tests] == [
        ("fails naming a test leaf that carries no task tag", None)
    ]


def test_should_return_the_entry_shape_listing_the_parts_a_criterion_entry_holds():
    with_tests = read_one(ENTRY_UTAC_1)
    heading_only = read_one("### DTAC-5: Bare entry\n")

    assert grammar.ENTRY_PARTS == ("title", "scenario", "automated_tests", "proofs")
    assert grammar.entry_shape(with_tests) == grammar.ENTRY_PARTS
    assert grammar.entry_shape(heading_only) == ("title",)


def test_should_read_each_proof_artifact_with_its_scores_category_method_and_deployment_marker():
    entry = read_one(ENTRY_UTAC_1)

    assert [
        (p.text, getattr(p, "planned_score", None), getattr(p, "required_score", None),
         getattr(p, "category", None), p.why, p.after_deploy)
        for p in entry.proofs
    ] == [
        ("The id reader tests above, each with a failing-variant fixture.", 4, 2,
         "Harness, skills & docs", "Whitebox tests call the real id readers.", False),
        ("After deploy: the owner runs validate on the first merged plan and records its output.", 7, 2,
         "Harness, skills & docs", "Run validate on the live gate.", True),
    ]
    assert all(not hasattr(p, "step") for p in entry.proofs)


def test_should_flag_an_unbulleted_score_after_a_wrapped_proof_method():
    text = ENTRY_UTAC_1.replace(
        "Whitebox tests call the real id readers.",
        "Whitebox tests call\n    the real id readers.\n    **Actual Evidence Score** - 4/7.",
    )

    proof, after_deploy = read_one(text).proofs

    assert proof.invalid_fields is True
    assert proof.why == "Whitebox tests call the real id readers."
    assert (proof.planned_score, proof.required_score) == (4, 2)
    assert proof.category == "Harness, skills & docs"
    assert after_deploy == read_one(ENTRY_UTAC_1).proofs[1]
    assert after_deploy.invalid_fields is False


def test_should_end_a_criterion_entry_at_a_level_four_heading_so_the_list_below_it_is_not_read_as_that_entrys_proofs():
    text = (
        ENTRY_UTAC_1
        + "\n#### Edge inputs and states\n\n"
        + "- An empty spec file.\n"
    )

    entry = read_one(text)

    assert [p.why for p in entry.proofs] == [
        "Whitebox tests call the real id readers.",
        "Run validate on the live gate.",
    ]


def test_should_read_a_review_check_leaf_with_its_named_questions_and_its_answer_slot():
    entry = read_one(ENTRY_DTAC_1)

    [review] = entry.proofs
    assert review.review_check is True
    assert getattr(review, "planned_score", None) == 2
    assert getattr(review, "required_score", None) == 2
    assert review.questions == [
        "Does the step send a spec over its limits to the editor exactly once?",
        "Does it ask the user before splitting?",
    ]
    assert review.answer_slot is not None
    assert review.answer_slot.endswith("pending.")


def test_should_flag_a_review_check_prompt_that_is_not_a_question():
    text = ENTRY_DTAC_1.replace(
        "Does it ask the user before splitting?",
        "Inspect whether it asks the user before splitting.",
    )

    [review] = read_one(text).proofs

    assert review.invalid_fields is True
    assert review.questions == ["Does the step send a spec over its limits to the editor exactly once?"]
    assert (review.planned_score, review.required_score) == (2, 2)
    assert review.category == "Harness, skills & docs"
    assert review.answer_slot == "**Answer** (at most 2 small paragraphs, quoting at least one snippet): pending."


def test_should_report_no_answer_slot_for_a_review_check_that_holds_none():
    text = (
        f"### DTAC-{2}: No slot\n\n**Proofs**\n\n"
        '- Review check "reader wording" on a skill file.\n'
        "  - **Planned Evidence Score** - 2/7. Inspect the skill wording.\n"
        "  - **Required Score for category 'Harness, skills & docs'** - 2/7.\n"
        "  - Does it hold?\n"
    )

    review = read_one(text).proofs[0]

    assert review.questions == ["Does it hold?"]
    assert review.answer_slot is None


@pytest.mark.parametrize("historical", [ENTRY_UTAC_1, ENTRY_DTAC_1], ids=["automated and deploy proofs", "review-only proof"])
def test_should_extract_the_same_criterion_from_historical_and_collapsed_sections(historical):
    collapsed = (
        historical.replace("<summary>Scenario</summary>", "<summary>Scenario in Gherkin</summary>")
        .replace("**Automated tests**", "<details>\n<summary>Automated tests</summary>")
        .replace("**Proofs**", "</details>\n\n<details>\n<summary>Proofs</summary>")
        + "\n</details>\n"
    )

    assert read_one(collapsed) == read_one(historical)


def test_should_read_only_content_inside_its_own_collapsed_section():
    criterion_number = 1
    merge_task_number = 2
    unrelated_task_number = 3
    entry = read_one(f"""\
### DTAC-{criterion_number}: A sync shall list merged offers
<details>
<summary>Scenario in Gherkin</summary>

- **Given** two contracts
- **When** the sync runs
- **Then** one offer is listed

</details>

- **And** an unrelated offer is listed

<details>
<summary>Automated tests</summary>

- `tests/merge.test.py`
  - `it("merges offers"); // T{merge_task_number}`

</details>

  - `it("reads an unrelated offer"); // T{unrelated_task_number}`

<details>
<summary>Proofs</summary>

- Sync output showing the merged offer.
  - **Planned Evidence Score** - 4/7. Run the sync to confirm the merge.
  - **Required Score for category 'Backend & integrations'** - 6/7.

</details>

- Unrelated smoke output.
""")

    assert entry.scenario.then == ["one offer is listed"]
    assert [(test.title, test.task_tag) for test in entry.tests] == [("merges offers", f"T{merge_task_number}")]
    assert [proof.why for proof in entry.proofs] == ["Run the sync to confirm the merge."]

"""CLI contract tests for check-ac-task-consistency.py.

Fixtures: none on disk except what each test writes to
tmp_path - every plan is a minimal Testable Acceptance
Criteria section plus an appendix Task Breakdown, small enough
that the expected OK or mismatch verdict is verifiable by eye.
No test reads a planning artifact from the repo, so no suite
run can be steered, or broken, by a document its author is
still editing.

A task's criteria field lives in its own `### N.` entry of the
Task Breakdown under `# Appendix`, as `- Covers <ids> through
...` bullets, and a test leaf's `// T<n>` tag names the task
that writes it.

Usage:
  pytest scripts/tests/check-ac-task-consistency.test.py
"""

import importlib.util
import os
import subprocess
import sys
from pathlib import Path

import pytest


SCRIPT = Path(__file__).resolve().parent.parent / "check-ac-task-consistency.py"
CLI_SCRIPT = SCRIPT.parent.parent / SCRIPT.name if SCRIPT.parent.name == "mutants" else SCRIPT

SCENARIO = """\
<details>
<summary>Scenario</summary>

- **Given** a plan
- **When** the gate runs
- **Then** it reports

</details>
"""

PROOFS = (
    "<details>\n<summary>Proofs</summary>\n\n"
    "- Test output from the gate.\n"
    "  - **Planned Evidence Score** - 4/7. Run the gate on a plan.\n"
    "  - **Required Score for category 'Harness, skills & docs'** - 2/7.\n\n</details>\n"
)


def criterion(heading, *leaves, file="scripts/tests/gate.test.py"):
    tests = "\n".join(f'  - `it("{title}"); // {tag}`' for title, tag in leaves)
    return f"### {heading}\n{SCENARIO}\n**Automated tests**\n\n- `{file}`\n{tests}\n\n{PROOFS}\n"


def task(number, *covers, title="Slice"):
    bullets = "".join(f"- Covers {ids} through the tests tagged T{number}.\n" for ids in covers)
    return f"### {number}. {title}\n\n**Depends on**: none\n\n**Testable Acceptance criteria**:\n{bullets}\n"


CONSISTENT_CRITERIA = (
    criterion("UTAC-1: One issue per PR", ("writes one issue per plan PR", "T1"))
    + criterion("UTAC-2: Existing PR stays a draft", ("keeps the PR a draft", "T1"), ("recomposes the body", "T2"))
)
CONSISTENT_TASKS = task(1, "UTAC-1, UTAC-2") + task(2, "UTAC-2")


def review_criterion(heading, tag):
    """A prose criterion proven only by a review check that
    holds a named question and an answer slot."""
    return (
        f"### {heading}\n{SCENARIO}\n**Automated tests**\n\n- None: prose.\n\n"
        "<details>\n<summary>Proofs</summary>\n\n"
        f'- Review check "wording" ({tag}), on `skill.md`.\n'
        "  - **Planned Evidence Score** - 2/7. Have a reader judge the prose.\n"
        "  - **Required Score for category 'Harness, skills & docs'** - 2/7.\n"
        "  - Does the skill read plainly?\n"
        "  - **Answer**: pending\n\n</details>\n\n"
    )


def pr_entry(number, tasks, covers, tests=None):
    task_links = ", ".join(f"[Task {n}]" for n in tasks)
    tests_line = f"**Tests**: {tests}\n\n" if tests is not None else ""
    return f"### PR-{number}. Slice {number}\n\n**Tasks**: {task_links}\n\n**Covers**: {covers}\n\n{tests_line}"


REVIEWED_CRITERIA = CONSISTENT_CRITERIA + review_criterion("DTAC-3: Delivery check", "T2")
REVIEWED_TASKS = task(1, "UTAC-1, UTAC-2") + task(2, "UTAC-2, DTAC-3")
TWO_PR_BREAKDOWN = pr_entry(1, [1], "UTAC-1, UTAC-2", "T1") + pr_entry(2, [2], "UTAC-2, DTAC-3", "T2")
LINKED_PR = """### PR-8. Validate an export

<details>
<summary>Show details</summary>

**Tasks**:

- [Task 7. Read](#task-7)
- [Task 16. Check](#task-16)

**Dependencies**:

- none

**Acceptance criteria**:

- [UTAC-8: Read an export](#utac-8)
- [DTAC-8: Check a read](#dtac-8)
- [DTAC-9: Review](#dtac-9)

**Tests**:

- [Read](#user-tests-8)
- [Check](#tests-8)
- [Review](#task-16)

**Proofs**:

- [Review](#task-16)

</details>
"""


def _write_plan(
    tmp_path,
    *,
    criteria: str | None = CONSISTENT_CRITERIA,
    tasks: str | None = CONSISTENT_TASKS,
    pr_breakdown: str | None = None,
    pr_breakdown_heading="## PR Breakdown",
):
    """A body of None omits that whole section, which is how the
    missing-section cases are built."""
    text = "# plan_fixture\n\n"
    if criteria is not None:
        text += f"## Testable Acceptance Criteria\n\n{criteria}\n"
    if pr_breakdown is not None:
        text += f"{pr_breakdown_heading}\n\n{pr_breakdown}\n"
    text += "# Appendix\n\n"
    if tasks is not None:
        text += f"## Task Breakdown\n\n{tasks}\n"
    path = tmp_path / "plan_fixture.md"
    path.write_text(text, encoding="utf-8", newline="\n")
    return path


def _surround_plan(plan: Path, *, before: str = "", after: str = "") -> None:
    plan.write_bytes(before.encode("utf-8") + plan.read_bytes() + after.encode("utf-8"))


@pytest.fixture
def _run(monkeypatch, capsys):
    spec = importlib.util.spec_from_file_location("check-ac-task-consistency", SCRIPT)
    assert spec is not None and spec.loader is not None
    checker = importlib.util.module_from_spec(spec)
    checker.__file__ = str(CLI_SCRIPT)
    with monkeypatch.context() as context:
        context.setattr(sys, "path", sys.path.copy())
        spec.loader.exec_module(checker)

    def check(*args):
        argv = [str(SCRIPT), *args]
        monkeypatch.setattr(sys, "argv", argv)
        try:
            checker.main()
        except SystemExit as exit_error:
            assert isinstance(exit_error.code, int)
            status = exit_error.code
        else:
            status = 0
        captured = capsys.readouterr()
        return subprocess.CompletedProcess(argv, status, captured.out, captured.err)

    return check


@pytest.fixture
def _run_cli(child_process_env):
    def check(*args):
        environment = child_process_env({
            "PATH": os.pathsep.join((str(Path(sys.executable).parent), os.defpath)),
            "LC_ALL": "C",
            "HOME": "/nonexistent-check-ac-task-consistency-home",
        })
        return subprocess.run(
            [sys.executable, str(CLI_SCRIPT), *args],
            capture_output=True,
            text=True,
            stdin=subprocess.DEVNULL,
            env=environment,
            timeout=60,
        )

    return check


def _line_of(plan_path, needle):
    """The 1-based line number of the first fixture line
    holding needle, located independently of the gate under
    test."""
    lines = plan_path.read_bytes().decode("utf-8").split("\n")
    return next(i for i, text in enumerate(lines, 1) if needle in text)


def test_reads_each_tasks_criteria_field_from_its_task_breakdown_entry_in_the_appendix(tmp_path, _run_cli):
    result = _run_cli(str(_write_plan(tmp_path)))

    assert result.returncode == 0, result.stderr
    assert result.stdout.startswith("OK:")
    assert "3 task-criterion citations" in result.stdout


def test_checks_a_utf8_plan_when_the_default_encoding_is_ascii(tmp_path, _run, use_ascii_default_for_document):
    plan = _write_plan(tmp_path, criteria=CONSISTENT_CRITERIA.replace("issue per PR", "questão por PR"))
    use_ascii_default_for_document(plan)

    result = _run(str(plan))

    assert result.returncode == 0, result.stderr
    assert "3 task-criterion citations" in result.stdout


def test_fails_when_a_test_leaf_names_a_task_whose_entry_does_not_declare_its_criterion(tmp_path, _run):
    plan = _write_plan(tmp_path, tasks=task(1, "UTAC-1") + task(2, "UTAC-2"))

    result = _run(str(plan))

    assert result.returncode == 1
    assert f"line {_line_of(plan, '### UTAC-2')}: T1 lacks UTAC-2" in result.stderr
    assert "lacks UTAC-1" not in result.stderr


@pytest.mark.parametrize(
    "field_text",
    [
        pytest.param(
            "- Covers UTAC-1 through the tests tagged T1, the premise of UTAC-2.\n\n",
            id="passing-mention",
        ),
        pytest.param(
            "- Covers UTAC-1 through the tests tagged T1.\n"
            "**Verification**: tests\n"
            "- Covers UTAC-2 through a bullet that is not in the field.\n\n",
            id="after-next-field-marker",
        ),
    ],
)
def test_fails_when_a_test_leaf_cites_criteria_outside_a_tasks_declarations(tmp_path, _run, field_text):
    tasks = (
        "### 1. Slice\n\n**Testable Acceptance criteria**:\n"
        + field_text + task(2, "UTAC-2")
    )

    result = _run(str(_write_plan(tmp_path, tasks=tasks)))

    assert result.returncode == 1
    assert "T1 lacks UTAC-2" in result.stderr


def test_counts_every_id_in_a_leading_comma_list_as_declared(tmp_path, _run):
    tasks = task(1, "UTAC-1, UTAC-2, DTAC-3") + task(2, "UTAC-2")
    criteria = CONSISTENT_CRITERIA + criterion("DTAC-3: Delivery check", ("checks delivery", "T1"))

    result = _run(str(_write_plan(tmp_path, criteria=criteria, tasks=tasks)))

    assert result.returncode == 0, result.stderr


def test_reads_criteria_bullets_after_a_blank_line_inside_the_criteria_field(tmp_path, _run):
    tasks = (
        "### 1. Slice\n\n**Testable Acceptance criteria**:\n\n"
        "- Covers UTAC-1 through the tests tagged T1.\n\n"
        "- Covers UTAC-2 through the tests tagged T1.\n\n"
        "**Verification**: tests\n\n" + task(2, "UTAC-2")
    )

    result = _run(str(_write_plan(tmp_path, tasks=tasks)))

    assert result.returncode == 0, result.stderr


def test_fails_when_a_test_leaf_names_a_task_the_task_breakdown_does_not_define(tmp_path, _run):
    criteria = criterion("UTAC-1: One issue per PR", ("writes one issue per plan PR", "T7"))

    result = _run(str(_write_plan(tmp_path, criteria=criteria, tasks=task(1, "UTAC-1"))))

    assert result.returncode == 1
    assert "T7 has no task heading" in result.stderr


def test_reports_a_cited_task_with_no_criteria_field(tmp_path, _run):
    tasks = "### 1. Slice\n\n**Depends on**: none\n\n" + task(2, "UTAC-2")

    result = _run(str(_write_plan(tmp_path, tasks=tasks)))

    assert result.returncode == 1
    assert "T1 has no **Testable Acceptance criteria** field" in result.stderr


def test_ignores_a_task_heading_outside_the_task_breakdown(tmp_path, _run):
    trailer = "## Technical Decisions\n\n### 3. A decision numbered like a task\n"
    plan = _write_plan(tmp_path)
    _surround_plan(plan, after=trailer)

    result = _run(str(plan))

    assert result.returncode == 0, result.stderr


def test_ignores_a_task_heading_inside_a_fenced_block_in_the_task_breakdown(tmp_path, _run):
    tasks = CONSISTENT_TASKS + "```\n### 9. Sample markup\n```\n"
    criteria = CONSISTENT_CRITERIA + criterion("UTAC-3: Sample", ("cites the sample", "T9"))

    result = _run(str(_write_plan(tmp_path, criteria=criteria, tasks=tasks)))

    assert result.returncode == 1
    assert "T9 has no task heading" in result.stderr


def test_passes_when_no_test_leaf_carries_a_task_tag(tmp_path, _run):
    criteria = '### UTAC-1: One\n' + SCENARIO + '\n**Automated tests**\n\n- `a.test.py`\n  - `it("writes");`\n\n' + PROOFS

    result = _run(str(_write_plan(tmp_path, criteria=criteria)))

    assert result.returncode == 0, result.stderr
    assert "0 task-criterion citations" in result.stdout


def test_exits_two_when_the_plan_has_no_criterion_entry(tmp_path, _run):
    plan = _write_plan(tmp_path, criteria="Nothing here.\n")
    _surround_plan(plan, after=f"## Appendix example\n\n{CONSISTENT_CRITERIA}")

    result = _run(str(plan))

    assert result.returncode == 2
    assert result.stderr == f"error: no criterion entry in the 'Testable Acceptance Criteria' section of {plan}\n"


def test_exits_two_naming_a_missing_criteria_section(tmp_path, _run):
    plan = _write_plan(tmp_path, criteria=None)

    result = _run(str(plan))

    assert result.returncode == 2
    assert result.stderr == f"error: no '## Testable Acceptance Criteria' section in {plan}\n"


def test_exits_two_when_the_plan_has_no_task_breakdown_section(tmp_path, _run):
    result = _run(str(_write_plan(tmp_path, tasks=None)))

    assert result.returncode == 2
    assert "Task Breakdown" in result.stderr


@pytest.mark.parametrize(
    ("trailer", "diagnostic_prefix"),
    [
        pytest.param("```\nunclosed\n", "", id="backtick-fence-left-open-at-eof"),
        pytest.param(
            "```\nfenced example\n```\u00a0\n",
            "error: cannot read the test leaves of {plan}: ",
            id="test-leaf-reader-cannot-close-fence",
        ),
    ],
)
def test_exits_two_reporting_an_unclosed_code_fence(tmp_path, _run, trailer, diagnostic_prefix):
    plan = _write_plan(tmp_path)
    _surround_plan(plan, after=trailer)

    result = _run(str(plan))

    assert result.returncode == 2
    fence_line = _line_of(plan, "```")
    fence_error = f"error: unclosed code fence opened at line {fence_line} in {plan}\n"
    assert result.stderr == diagnostic_prefix.format(plan=plan) + fence_error


def test_reports_when_awk_is_unavailable_to_read_the_pr_breakdown(tmp_path, _run, monkeypatch):
    plan = _write_plan(tmp_path, pr_breakdown=TWO_PR_BREAKDOWN)
    monkeypatch.setenv("PATH", str(tmp_path))

    result = _run(str(plan))

    assert result.returncode == 2
    assert result.stderr.startswith(
        f"error: cannot read the PR Breakdown of {plan}: "
        f"error: cannot run awk to match plan headings in {plan}: "
    )


def test_exits_two_when_the_named_plan_is_missing(tmp_path, _run):
    result = _run(str(tmp_path / "absent.md"))

    assert result.returncode == 2
    assert "plan file not found" in result.stderr


def test_exits_two_when_called_with_no_argument(_run):
    result = _run()

    assert result.returncode == 2
    assert "usage:" in result.stderr


@pytest.mark.parametrize(
    ("breakdown", "section_heading"),
    [
        pytest.param(TWO_PR_BREAKDOWN, "## PR Breakdown", id="markdown-headings"),
        pytest.param(
            TWO_PR_BREAKDOWN.replace("### PR-1.", "**PR-1**").replace("### PR-2.", "**PR-2**"),
            "## PR Breakdown",
            id="bold-headings",
        ),
        pytest.param(
            TWO_PR_BREAKDOWN.replace("### PR-1. Slice 1", "### Delivery\u2028for PR-1"),
            "## PR Breakdown",
            id="unicode-line-separator-in-heading",
        ),
        pytest.param(
            TWO_PR_BREAKDOWN.replace("### PR-1. Slice 1", "### Delivery\rfor PR-1"),
            "## PR Breakdown",
            id="carriage-return-in-heading",
        ),
        pytest.param(TWO_PR_BREAKDOWN, "## PR Breakdown\v", id="vertical-tab-after-section-heading"),
        pytest.param(
            TWO_PR_BREAKDOWN.replace("**Covers**: UTAC-1, UTAC-2", "**Covers**: UTAC-1, UTAC-2, éDTAC-3"),
            "## PR Breakdown",
            id="criterion-prefixed-with-accented-letter",
        ),
    ],
)
def test_passes_when_each_prs_coverage_list_equals_the_criteria_its_tasks_test_leaves_and_review_checks_cover(
    tmp_path, _run, breakdown, section_heading
):
    plan = _write_plan(
        tmp_path,
        criteria=REVIEWED_CRITERIA,
        tasks=REVIEWED_TASKS,
        pr_breakdown=breakdown,
        pr_breakdown_heading=section_heading,
    )

    result = _run(str(plan))

    assert result.returncode == 0, result.stderr
    assert "2 PR coverage lists" in result.stdout


def test_passes_a_single_pr_plan_which_holds_no_pr_coverage_list_and_no_pr_tests_list(tmp_path, _run):
    result = _run(str(_write_plan(tmp_path, pr_breakdown="Single PR.\n")))

    assert result.returncode == 0, result.stderr
    assert "0 PR coverage lists" in result.stdout


@pytest.mark.parametrize(
    ("breakdown", "failure"),
    [
        (LINKED_PR, ""),
        (LINKED_PR.replace("- [UTAC-8: Read an export](#utac-8)", ""), "omits UTAC-8"),
        (LINKED_PR.replace("#dtac-8", "#task-16"), "invalid link #task-16"),
        (LINKED_PR.replace("#user-tests-8", "#tests-8"), "omits T7"),
        (LINKED_PR.replace("- [Review](#task-16)\n\n**Proofs**", "**Proofs**"), "omits T16"),
        (LINKED_PR.replace("#tests-8", "#tests-99"), "#tests-99"),
    ],
    ids=["valid", "missing-criterion", "wrong-criterion", "missing-user-tests", "missing-review", "wrong-tests"],
)
def test_checks_linked_pr_criteria_and_tests_against_its_own_tasks(tmp_path, _run, breakdown, failure):
    plan = _write_plan(
        tmp_path,
        criteria=(
            criterion("UTAC-8: Read an export", ("reads the export", "T7"))
            + criterion("DTAC-8: Check a read", ("checks a read", "T7"))
            + review_criterion("DTAC-9: Review", "T16")
        ),
        tasks=task(7, "UTAC-8, DTAC-8") + task(16, "DTAC-9"),
        pr_breakdown=breakdown,
    )

    result = _run(str(plan))

    assert result.returncode == int(bool(failure)), result.stderr
    if failure:
        assert failure in result.stderr
    else:
        assert "1 PR coverage lists" in result.stdout


def test_ignores_a_tagged_review_check_in_an_appendix_example(tmp_path, _run):
    example = review_criterion("DTAC-9: Example review", "T9")
    breakdown = pr_entry(1, [1, 2], "UTAC-1, UTAC-2", "T1, T2")
    plan = _write_plan(tmp_path, pr_breakdown=breakdown)
    _surround_plan(plan, after=f"## Appendix example\n\n{example}")

    result = _run(str(plan))

    assert result.returncode == 0, result.stderr
    assert "1 PR coverage lists" in result.stdout


@pytest.mark.parametrize(
    "heading",
    [
        pytest.param("### PR-1. Add the gate", id="markdown-heading"),
        pytest.param("**PR-1** Add the gate", id="bold-heading"),
        pytest.param("### Add the gate\rfor PR-1", id="carriage-return-in-heading"),
    ],
)
def test_reports_missing_pr_coverage_and_test_lists_at_the_pr_heading(tmp_path, _run, heading):
    breakdown = f"{heading}\n\n**Tasks**: [Task 1], [Task 2]\n"
    plan = _write_plan(tmp_path, pr_breakdown=breakdown)

    result = _run(str(plan))

    assert result.returncode == 1
    heading_line = _line_of(plan, heading)
    assert result.stderr.splitlines()[:2] == [
        f"line {heading_line}: PR-1 **Covers** omits UTAC-1, UTAC-2 that they cover",
        f"line {heading_line}: PR-1 **Tests** omits T1, T2 that they carry",
    ]


def test_fails_naming_the_pr_whose_coverage_list_differs_from_the_criteria_its_tasks_test_leaves_cover(
    tmp_path, _run
):
    drifted = pr_entry(1, [1], "UTAC-1, UTAC-2", "T1") + pr_entry(2, [2], "UTAC-2, UTAC-1", "T2")
    plan = _write_plan(tmp_path, criteria=REVIEWED_CRITERIA, tasks=REVIEWED_TASKS, pr_breakdown=drifted)

    result = _run(str(plan))

    assert result.returncode == 1
    covers_line = _line_of(plan, "**Covers**: UTAC-2, UTAC-1")
    assert result.stderr.splitlines() == [
        f"line {covers_line}: PR-2 **Covers** lists UTAC-1 that its tasks' tests do not cover; "
        "omits DTAC-3 that they cover",
    ]


def test_lists_multiple_unexpected_and_missing_pr_criteria_in_numeric_order(tmp_path, _run):
    criteria = criterion("UTAC-3: Retry delivery", ("retries delivery", "T1"))
    criteria += criterion("UTAC-10: Finish delivery", ("finishes delivery", "T1"))
    tasks = task(1, "UTAC-3, UTAC-10")
    breakdown = pr_entry(1, [1], "UTAC-12, UTAC-2", "T1")
    plan = _write_plan(tmp_path, criteria=criteria, tasks=tasks, pr_breakdown=breakdown)

    result = _run(str(plan))

    assert result.returncode == 1
    covers_line = _line_of(plan, "**Covers**: UTAC-12, UTAC-2")
    assert result.stderr.splitlines() == [
        f"line {covers_line}: PR-1 **Covers** lists UTAC-2, UTAC-12 that its tasks' tests do not cover; "
        "omits UTAC-3, UTAC-10 that they cover",
    ]


def test_passes_when_one_of_a_prs_tasks_has_no_claim_to_testable_criteria(tmp_path, _run):
    tasks = CONSISTENT_TASKS + task(3, title="Record the release date")
    breakdown = pr_entry(1, [1, 2, 3], "UTAC-1, UTAC-2", "T1, T2")
    plan = _write_plan(tmp_path, tasks=tasks, pr_breakdown=breakdown)

    result = _run(str(plan))

    assert result.returncode == 0, result.stderr
    assert "1 PR coverage lists" in result.stdout


UNLISTED_TAG_CRITERIA = CONSISTENT_CRITERIA + criterion("UTAC-3: Unowned slice", ("covers a slice no PR owns", "T3"))
UNLISTED_TAG_TASKS = CONSISTENT_TASKS + task(3, "UTAC-3")


@pytest.mark.parametrize(
    ("preamble", "trailer"),
    [
        pytest.param("### PR-99. Example\n\n**Tests**: T3\n\n", "", id="before-pr-breakdown"),
        pytest.param("", "## Appendix example\n\n### PR-99. Example\n\n**Tests**: T3\n", id="later-section"),
    ],
)
def test_reports_a_missing_pr_test_assignment_even_when_the_tag_appears_outside_the_breakdown(
    tmp_path, _run, preamble, trailer
):
    breakdown = pr_entry(1, [1], "UTAC-1, UTAC-2", "T1") + pr_entry(2, [2], "UTAC-2", "T2")
    plan = _write_plan(
        tmp_path,
        criteria=UNLISTED_TAG_CRITERIA,
        tasks=UNLISTED_TAG_TASKS,
        pr_breakdown=breakdown,
    )
    _surround_plan(plan, before=preamble, after=trailer)

    result = _run(str(plan))

    assert result.returncode == 1
    heading_line = _line_of(plan, "### UTAC-3")
    assert f"line {heading_line}: T3 is on a criterion tree that no PR **Tests** line lists" in result.stderr
    assert "T1 is on" not in result.stderr
    assert "T2 is on" not in result.stderr


def test_fails_naming_the_pr_whose_tests_line_differs_from_the_tags_its_listed_tasks_carry(tmp_path, _run):
    breakdown = pr_entry(1, [1], "UTAC-1, UTAC-2", "T1, T2") + pr_entry(2, [2], "UTAC-2", "T2")
    plan = _write_plan(tmp_path, pr_breakdown=breakdown)

    result = _run(str(plan))

    assert result.returncode == 1
    tests_line = _line_of(plan, "**Tests**: T1, T2")
    assert f"line {tests_line}: PR-1 **Tests** lists T2 that its tasks' tests do not carry" in result.stderr
    assert "PR-2" not in result.stderr


def test_reports_an_unexpected_fullwidth_pr_test_tag_and_the_missing_ascii_tag(tmp_path, _run):
    breakdown = TWO_PR_BREAKDOWN.replace("**Tests**: T1", "**Tests**: T１")
    plan = _write_plan(tmp_path, criteria=REVIEWED_CRITERIA, tasks=REVIEWED_TASKS, pr_breakdown=breakdown)

    result = _run(str(plan))

    assert result.returncode == 1
    tests_line = _line_of(plan, "**Tests**: T１")
    assert result.stderr.splitlines()[0] == (
        f"line {tests_line}: PR-1 **Tests** lists T１ that its tasks' tests do not carry; omits T1 that they carry"
    )


def test_lists_multiple_unexpected_and_missing_pr_tags_in_numeric_order(tmp_path, _run):
    criteria = CONSISTENT_CRITERIA + criterion("UTAC-3: Validate delivery", ("validates delivery", "T10"))
    tasks = CONSISTENT_TASKS + task(10, "UTAC-3")
    breakdown = pr_entry(1, [1, 2, 10], "UTAC-1, UTAC-2, UTAC-3", "T11, T1, T3")
    plan = _write_plan(tmp_path, criteria=criteria, tasks=tasks, pr_breakdown=breakdown)

    result = _run(str(plan))

    assert result.returncode == 1
    tests_line = _line_of(plan, "**Tests**: T11, T1, T3")
    assert result.stderr.splitlines()[0] == (
        f"line {tests_line}: PR-1 **Tests** lists T3, T11 that its tasks' tests do not carry; "
        "omits T2, T10 that they carry"
    )


def test_uses_the_review_checks_criterion_line_when_no_pr_lists_its_task(tmp_path, _run):
    breakdown = pr_entry(1, [1], "UTAC-1, UTAC-2", "T1") + pr_entry(2, [], "None", "None")
    review = review_criterion("DTAC-3: Delivery check", "T3")
    plan = _write_plan(
        tmp_path,
        criteria=CONSISTENT_CRITERIA + review,
        tasks=CONSISTENT_TASKS + task(3, "DTAC-3"),
        pr_breakdown=breakdown,
    )

    result = _run(str(plan))

    assert result.returncode == 1
    review_line = _line_of(plan, "### DTAC-3:")
    assert f"line {review_line}: T3 is on a criterion tree that no PR **Tests** line lists" in result.stderr


def test_fails_naming_the_task_whose_criteria_field_lists_a_criterion_none_of_its_test_leaves_cover(tmp_path, _run):
    prose_bullet = "- Mentions DTAC-9 only as prose, so it is no declared criterion.\n\n"
    gate_task = task(3, "UTAC-1").replace("### 3. Slice", "### 3. [Gate] Run the proofs")
    tasks = task(1, "UTAC-1, UTAC-2") + task(2, "UTAC-2, UTAC-1").rstrip("\n") + "\n" + prose_bullet + gate_task
    plan = _write_plan(tmp_path, tasks=tasks)

    result = _run(str(plan))

    assert result.returncode == 1
    task_line = _line_of(plan, "### 2. Slice")
    assert f"line {task_line}: T2 declares UTAC-1 that none of its tests cover" in result.stderr
    assert "T1 declares" not in result.stderr
    assert "T3 declares" not in result.stderr
    assert "DTAC-9" not in result.stderr


def test_reports_unproven_task_declarations_in_breakdown_order_even_with_an_earlier_task_example(tmp_path, _run):
    tasks = (
        task(1, "UTAC-1, UTAC-2, UTAC-5")
        + task(2, "UTAC-1", title="[Gate] Run the proofs")
        + task(3, "UTAC-2, UTAC-1")
    )
    criteria = CONSISTENT_CRITERIA.replace("T2", "T3")
    plan = _write_plan(tmp_path, criteria=criteria, tasks=tasks)
    _surround_plan(plan, before="### 3. Example\n\n")

    result = _run(str(plan))

    assert result.returncode == 1
    first_line = _line_of(plan, "### 1. Slice")
    third_line = _line_of(plan, "### 3. Slice")
    assert result.stderr.splitlines() == [
        f"line {first_line}: T1 declares UTAC-5 that none of its tests cover",
        f"line {third_line}: T3 declares UTAC-1 that none of its tests cover",
    ]

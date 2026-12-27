"""check.py's `instructions-budget` gate on `*-standards`
skills: every such skill declares its own cap, and the declared
and measured totals stay within the 200-instruction budget."""

import pytest

from perf_check_support import (
    MARKED_CLAUDE_MD,
    new_fixture,
    row_cell,
    run_check_in_process as run_check,
    section_lines,
    table_row,
    write_skill,
)

MISSING_BUDGET_SECTION = r"^## \*-standards skills with no `instructions-budget`"
OVER_BUDGET_SECTION = r"^## Skills over their `instructions-budget`"
EXCLUDED = (
    "skill-standards agent-standards agents-md-standards doc-sections-standards"
    " slack-standards script-standards hook-standards reviewer-standards"
)
INSTRUCTION_PAIR = (
    "- [Instruction] Never bundle unrelated changes into one commit.\n"
    "  - [Why] A mixed commit cannot be reverted without losing the unrelated half.\n"
)


def write_standards(fixture, name, budget_line):
    """A skill with one [Instruction], declaring `budget_line`
    in its frontmatter unless that is empty."""
    return write_standards_with_count(fixture, name, budget_line, count=1)


def write_standards_with_count(fixture, name, budget_line, *, count):
    budget = f"{budget_line}\n" if budget_line else ""
    header = f'---\nname: {name}\ndescription: "Demo standards skill."\n{budget}---\n\n'
    return write_skill(fixture, name, header + INSTRUCTION_PAIR * count)


def lines_containing(report, needle):
    return "\n".join(line for line in report.splitlines() if needle in line)


def declared_total_cells(report):
    """The declared-budget total row's measured and status
    cells, e.g. "200 OK"."""
    row = lines_containing(report, "declared instructions-budget total")
    return f"{row_cell(row, 2)} {row_cell(row, 4)}"


def measured_total_cells(report):
    """The measured-total row from its measured cell onward,
    e.g. "| 200 | 200 | OK |"."""
    row = lines_containing(report, "| *-standards [Instruction] total")
    return "|" + "|".join(row.split("|")[2:])


@pytest.fixture
def fixture(tmp_path):
    return new_fixture(tmp_path, MARKED_CLAUDE_MD)


def test_a_standards_skill_with_no_declared_budget_is_flagged_and_fails(fixture, fake_home):
    write_standards(fixture, "foo-standards", "")

    result = run_check(fixture, fake_home)

    assert section_lines(result.stdout, MISSING_BUDGET_SECTION) == ["- foo-standards"]
    assert result.returncode == 1


def test_a_standards_skill_declaring_its_budget_passes_silently(fixture, fake_home):
    write_standards(fixture, "foo-standards", "instructions-budget: 5")

    result = run_check(fixture, fake_home)

    assert section_lines(result.stdout, MISSING_BUDGET_SECTION) == []
    assert result.returncode == 0


def test_an_ordinary_skill_needs_no_declared_budget(fixture, fake_home):
    write_skill(
        fixture,
        "plain-skill",
        '---\nname: plain-skill\ndescription: "Demo ordinary skill."\n---\n\n' + INSTRUCTION_PAIR,
    )

    result = run_check(fixture, fake_home)

    assert section_lines(result.stdout, MISSING_BUDGET_SECTION) == []
    assert result.returncode == 0


def test_declared_budgets_summing_to_exactly_200_pass(fixture, fake_home):
    write_standards(fixture, "foo-standards", "instructions-budget: 120")
    write_standards(fixture, "bar-standards", "instructions-budget: 80")

    result = run_check(fixture, fake_home)

    assert declared_total_cells(result.stdout) == "200 OK"
    assert result.returncode == 0


@pytest.mark.parametrize(
    ("global_instructions", "invocation_metadata", "expected_exit"),
    [
        (None, "\ndisable-model-invocation: true", 0),
        (MARKED_CLAUDE_MD, "", 1),
    ],
    ids=["200-combined-passes", "205-combined-fails"],
)
def test_200_standards_pass_if_combined_budget_allows_and_201_fail(
    tmp_path, fake_home, global_instructions, invocation_metadata, expected_exit
):
    fixture = new_fixture(tmp_path, global_instructions or "")
    if global_instructions is None:
        (fixture / "CLAUDE.md").unlink()
    extra_pairs = "".join(
        f"- [Instruction] Verify case {case}.\n  - [Why] Each case exercises a distinct input.\n"
        for case in range(1, 50)
    )
    for name in ("one", "two", "three", "four"):
        skill_md = write_standards(
            fixture, f"{name}-standards", "instructions-budget: 50" + invocation_metadata
        )
        skill_md.write_text(skill_md.read_text(encoding="utf-8") + extra_pairs, encoding="utf-8")

    at_budget = run_check(fixture, fake_home)
    one_standards = fixture / "skills" / "one-standards" / "SKILL.md"
    one_standards.write_text(
        one_standards.read_text(encoding="utf-8") + "- [Instruction] Verify the additional case.\n",
        encoding="utf-8",
    )
    over_budget = run_check(fixture, fake_home)

    assert at_budget.returncode == expected_exit
    assert measured_total_cells(at_budget.stdout) == "| 200 | 200 | OK |"
    assert over_budget.returncode == 1
    assert measured_total_cells(over_budget.stdout) == "| 201 | 200 | OVER |"


@pytest.mark.parametrize("name", ["plan-standards", "spec-standards"])
def test_retired_standards_names_count_toward_both_totals(fixture, fake_home, name):
    write_standards(fixture, name, "instructions-budget: 5")

    result = run_check(fixture, fake_home)

    assert declared_total_cells(result.stdout) == "5 OK"
    assert measured_total_cells(result.stdout) == "| 1 | 200 | OK |"
    assert result.returncode == 0


def test_specialized_standards_leave_both_totals_and_meet_their_own_budgets(fixture, fake_home):
    budgets = {
        "foo-standards": 200,
        "skill-standards": 90,
        "agent-standards": 90,
        "agents-md-standards": 1,
        "doc-sections-standards": 4,
        "slack-standards": 1,
        "script-standards": 2,
        "hook-standards": 6,
        "reviewer-standards": 1,
    }
    for name, budget in budgets.items():
        write_standards(fixture, name, f"instructions-budget: {budget}")
    agents_md = fixture / "skills" / "agents-md-standards" / "SKILL.md"
    agents_md.write_text(
        agents_md.read_text(encoding="utf-8")
        + "\n- [Instruction] Document exact commands for important workflows.\n"
        + "  - [Why] A plausible substitute can skip the required check.\n",
        encoding="utf-8",
    )

    report = run_check(fixture, fake_home).stdout

    assert lines_containing(report, "| *-standards declared instructions-budget total (") == (
        f"| *-standards declared instructions-budget total (excl. {EXCLUDED}) | 200 | 200 | OK |"
    )
    assert lines_containing(report, "| *-standards [Instruction] total (") == (
        f"| *-standards [Instruction] total (excl. {EXCLUDED}) | 1 | 200 | OK |"
    )
    for name in EXCLUDED.split():
        count, status = (2, "OVER") if name == "agents-md-standards" else (1, "OK")
        label = f"| {name} [Instruction] count |"
        assert lines_containing(report, label) == f"{label} {count} | {budgets[name]} | {status} |"
    assert lines_containing(report, "- agents-md-standards: 2 [Instruction] (>1 budget)") == (
        "- agents-md-standards: 2 [Instruction] (>1 budget)"
    )


@pytest.mark.parametrize(
    "count, status, expected_exit",
    [(1, "OK", 0), (2, "OVER", 1)],
)
def test_excludes_reviewer_guidance_from_shared_measured_and_declared_totals_while_enforcing_its_own_limit(
    fixture, fake_home, count, status, expected_exit
):
    write_standards(fixture, "code-standards", "instructions-budget: 5")
    write_standards_with_count(fixture, "reviewer-standards", "instructions-budget: 1", count=count)

    result = run_check(fixture, fake_home)

    assert measured_total_cells(result.stdout) == "| 1 | 200 | OK |"
    assert declared_total_cells(result.stdout) == "5 OK"
    label = "| reviewer-standards [Instruction] count |"
    assert lines_containing(result.stdout, label) == f"{label} {count} | 1 | {status} |"
    assert result.returncode == expected_exit


def test_still_reports_an_existing_common_instruction_overage_after_adding_reviewer_guidance(
    fixture, fake_home
):
    write_standards_with_count(fixture, "code-standards", "instructions-budget: 201", count=201)
    before = run_check(fixture, fake_home)

    write_standards(fixture, "reviewer-standards", "instructions-budget: 1")
    after = run_check(fixture, fake_home)

    for result in (before, after):
        assert measured_total_cells(result.stdout) == "| 201 | 200 | OVER |"
        declared = table_row(result.stdout, "*-standards declared instructions-budget total")
        assert declared.endswith("| 201 | 200 | OVER |")
        assert result.returncode == 1


@pytest.mark.parametrize(
    "instruction_count, expected_status, expected_exit",
    [(6, "OK", 0), (7, "OVER", 1)],
)
def test_hook_standards_enforce_their_six_instruction_budget_locally(
    fixture, fake_home, instruction_count, expected_status, expected_exit
):
    write_standards(fixture, "foo-standards", "instructions-budget: 200")
    hook_standards = write_standards(fixture, "hook-standards", "instructions-budget: 6")
    extra_pairs = "".join(
        f"- [Instruction] Verify hook case {case}.\n  - [Why] Each case exercises a distinct input.\n"
        for case in range(1, instruction_count)
    )
    hook_standards.write_text(hook_standards.read_text(encoding="utf-8") + extra_pairs, encoding="utf-8")

    result = run_check(fixture, fake_home)

    assert declared_total_cells(result.stdout) == "200 OK"
    assert measured_total_cells(result.stdout) == "| 1 | 200 | OK |"
    assert lines_containing(result.stdout, "| hook-standards [Instruction] count |") == (
        f"| hook-standards [Instruction] count | {instruction_count} | 6 | {expected_status} |"
    )
    assert result.returncode == expected_exit


@pytest.mark.parametrize("name", EXCLUDED.split())
def test_a_missing_specialized_budget_fails_only_the_individual_check(
    fixture, fake_home, name
):
    write_standards(fixture, "foo-standards", "instructions-budget: 200")
    write_standards(fixture, name, "")

    result = run_check(fixture, fake_home)

    assert declared_total_cells(result.stdout) == "200 OK"
    assert section_lines(result.stdout, MISSING_BUDGET_SECTION) == [f"- {name}"]
    assert result.returncode == 1


def test_declared_budgets_summing_to_201_fail(fixture, fake_home):
    write_standards(fixture, "foo-standards", "instructions-budget: 121")
    write_standards(fixture, "bar-standards", "instructions-budget: 80")

    result = run_check(fixture, fake_home)

    assert declared_total_cells(result.stdout) == "201 OVER"
    assert result.returncode == 1


@pytest.mark.parametrize(
    "bar_budget_line",
    [
        pytest.param("", id="a standards skill declaring no budget"),
        pytest.param("instructions-budget: 12.5", id="a budget that is not a whole number"),
    ],
)
def test_an_undeclared_or_invalid_budget_forces_the_declared_total_over(
    fixture, fake_home, bar_budget_line
):
    write_standards(fixture, "foo-standards", "instructions-budget: 50")
    write_standards(fixture, "bar-standards", bar_budget_line)

    assert declared_total_cells(run_check(fixture, fake_home).stdout) == "50 OVER"


def test_a_zero_padded_budget_is_read_as_decimal(fixture, fake_home):
    write_standards(fixture, "foo-standards", "instructions-budget: 120")
    write_standards(fixture, "bar-standards", "instructions-budget: 090")

    result = run_check(fixture, fake_home)

    assert declared_total_cells(result.stdout) == "210 OVER"
    assert result.returncode == 1


def test_a_standards_skill_at_its_own_budget_is_not_listed_over_it(fixture, fake_home):
    write_standards(fixture, "foo-standards", "instructions-budget: 1")

    assert section_lines(run_check(fixture, fake_home).stdout, OVER_BUDGET_SECTION) == []


@pytest.mark.parametrize("name", ["foo-standards", *EXCLUDED.split()])
def test_a_standards_skill_past_its_own_budget_is_listed_and_fails(
    fixture, fake_home, name
):
    write_standards(fixture, name, "instructions-budget: 0")

    result = run_check(fixture, fake_home)

    assert section_lines(result.stdout, OVER_BUDGET_SECTION) == [
        f"- {name}: 1 [Instruction] (>0 budget)"
    ]
    assert result.returncode == 1

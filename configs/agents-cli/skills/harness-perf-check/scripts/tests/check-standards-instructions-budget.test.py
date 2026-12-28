import pytest

from perf_check_support import (
    MARKED_CLAUDE_MD,
    new_fixture,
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
    budget = f"{budget_line}\n" if budget_line else ""
    header = f'---\nname: {name}\ndescription: "Demo standards skill."\n{budget}---\n\n'
    return write_skill(fixture, name, header + INSTRUCTION_PAIR)


def lines_containing(report, needle):
    return "\n".join(line for line in report.splitlines() if needle in line)


def declared_total_cells(report):
    row = lines_containing(report, "declared instructions-budget total")
    return "|" + "|".join(row.split("|")[2:])


def measured_total_cells(report):
    row = lines_containing(report, "| *-standards [Instruction] total")
    return "|" + "|".join(row.split("|")[2:])


@pytest.fixture
def fixture(tmp_path):
    return new_fixture(tmp_path, MARKED_CLAUDE_MD)


def test_a_standards_skill_with_no_declared_budget_is_flagged_and_fails(fixture, fake_home):
    write_standards(fixture, "code-standards", "")

    result = run_check(fixture, fake_home)

    assert section_lines(result.stdout, MISSING_BUDGET_SECTION) == ["- code-standards"]
    assert result.returncode == 1


def test_a_standards_skill_declaring_its_budget_passes_silently(fixture, fake_home):
    write_standards(fixture, "code-standards", "instructions-budget: 5")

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


COMMON_CAPS = {
    "code-standards": 54,
    "test-standards": 55,
    "debug-standards": 16,
    "task-standards": 14,
    "doc-standards": 14,
    "commit-standards": 13,
    "logging-standards": 13,
    "code-comment-standards": 10,
    "proof-standards": 9,
}
SPECIALIZED_CAPS = {
    "skill-standards": 64,
    "agent-standards": 32,
    "agents-md-standards": 16,
    "doc-sections-standards": 20,
    "slack-standards": 5,
    "script-standards": 12,
    "hook-standards": 6,
    "reviewer-standards": 8,
}


def counted_standard(fixture, name, count, declared):
    path = write_standards(fixture, name, f"instructions-budget: {declared}")
    rules = "".join(f"- [Instruction] Verify case {index}.\n" for index in range(1, count))
    path.write_text(path.read_text() + rules)
    return path


@pytest.mark.parametrize("offset", [-1, 0, 1])
@pytest.mark.parametrize("name,limit", {**COMMON_CAPS, **SPECIALIZED_CAPS}.items())
def test_each_standard_enforces_its_own_cap_with_other_counts_low(fixture, fake_home, name, limit, offset):
    count = limit + offset
    counted_standard(fixture, name, count, limit)

    result = run_check(fixture, fake_home)

    status = "OVER" if offset > 0 else "OK"
    label = f"| {name} [Instruction] count |"
    assert lines_containing(result.stdout, label) == f"{label} {count} | {limit} | {status} |"
    assert result.returncode == int(offset > 0)
    if offset > 0:
        assert f"- {name} measured {count} over cap {limit} (+1)" in result.stdout.splitlines()
        assert section_lines(result.stdout, OVER_BUDGET_SECTION) == [
            f"- {name}: {count} [Instruction] (>{limit} budget)"
        ]


@pytest.mark.parametrize("offset", [-1, 0, 1])
@pytest.mark.parametrize("field", ["measured", "declared"])
def test_shared_measurements_and_declarations_each_stop_at_196(fixture, fake_home, offset, field):
    shared_counts = {**COMMON_CAPS, "debug-standards": 14}
    for name, shared_count in shared_counts.items():
        change = offset if name == "debug-standards" else 0
        count = shared_count + change if field == "measured" else 1
        declared = shared_count + change if field == "declared" else shared_count
        counted_standard(fixture, name, count, declared)

    result = run_check(fixture, fake_home)

    measured = 196 + offset if field == "measured" else 9
    declared = 196 + offset if field == "declared" else 196
    expected_status = "OVER" if offset > 0 else "OK"
    measured_status = expected_status if field == "measured" else "OK"
    declared_status = expected_status if field == "declared" else "OK"
    if field == "measured":
        assert measured_total_cells(result.stdout) == f"| {measured} | 196 | {measured_status} |"
        assert declared_total_cells(result.stdout) == f"| {declared} | 196 | {declared_status} |"
    else:
        assert declared_total_cells(result.stdout) == f"| {declared} | 196 | {declared_status} |"
        assert measured_total_cells(result.stdout) == f"| {measured} | 196 | {measured_status} |"
    if offset > 0:
        label = "Common instruction total" if field == "measured" else "Common declared instructions-budget sum"
        assert f"- {label} measured 197 over limit 196 (+1)" in result.stdout.splitlines()
        assert "over cap" not in result.stdout
    assert result.returncode == int(offset > 0)


@pytest.mark.parametrize("name", ["plan-standards", "spec-standards"])
def test_unclassified_standards_cannot_join_the_common_inventory(fixture, fake_home, name):
    write_standards(fixture, name, "instructions-budget: 5")

    result = run_check(fixture, fake_home)

    assert result.returncode == 1
    assert name in result.stdout
    assert "unclassified" in result.stdout.lower()


def test_specialized_standards_leave_both_totals_and_meet_their_own_budgets(fixture, fake_home):
    budgets = {
        "code-standards": 32,
        "skill-standards": 64,
        "agent-standards": 32,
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
        f"| *-standards declared instructions-budget total (excl. {EXCLUDED}) | 32 | 196 | OK |"
    )
    assert lines_containing(report, "| *-standards [Instruction] total (") == (
        f"| *-standards [Instruction] total (excl. {EXCLUDED}) | 1 | 196 | OK |"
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
    counted_standard(fixture, "reviewer-standards", count, 1)

    result = run_check(fixture, fake_home)

    assert measured_total_cells(result.stdout) == "| 1 | 196 | OK |"
    assert declared_total_cells(result.stdout) == "| 5 | 196 | OK |"
    label = "| reviewer-standards [Instruction] count |"
    assert lines_containing(result.stdout, label) == f"{label} {count} | 1 | {status} |"
    assert result.returncode == expected_exit


def test_still_reports_an_existing_common_instruction_overage_after_adding_reviewer_guidance(
    fixture, fake_home
):
    counted_standard(fixture, "code-standards", 197, 197)
    before = run_check(fixture, fake_home)

    write_standards(fixture, "reviewer-standards", "instructions-budget: 1")
    after = run_check(fixture, fake_home)

    for result in (before, after):
        assert measured_total_cells(result.stdout) == "| 197 | 196 | OVER |"
        declared = table_row(result.stdout, "*-standards declared instructions-budget total")
        assert declared.endswith("| 197 | 196 | OVER |")
        assert "- code-standards measured 197 over cap 54 (+143)" in result.stdout.splitlines()
        assert "- code-standards declared 197 over cap 54 (+143)" in result.stdout.splitlines()
        assert result.returncode == 1


@pytest.mark.parametrize(
    "instruction_count, expected_status, expected_exit",
    [(6, "OK", 0), (7, "OVER", 1)],
)
def test_hook_standards_enforce_their_six_instruction_budget_locally(
    fixture, fake_home, instruction_count, expected_status, expected_exit
):
    write_standards(fixture, "code-standards", "instructions-budget: 32")
    hook_standards = write_standards(fixture, "hook-standards", "instructions-budget: 6")
    extra_pairs = "".join(
        f"- [Instruction] Verify hook case {case}.\n  - [Why] Each case exercises a distinct input.\n"
        for case in range(1, instruction_count)
    )
    hook_standards.write_text(hook_standards.read_text(encoding="utf-8") + extra_pairs, encoding="utf-8")

    result = run_check(fixture, fake_home)

    assert declared_total_cells(result.stdout) == "| 32 | 196 | OK |"
    assert measured_total_cells(result.stdout) == "| 1 | 196 | OK |"
    assert lines_containing(result.stdout, "| hook-standards [Instruction] count |") == (
        f"| hook-standards [Instruction] count | {instruction_count} | 6 | {expected_status} |"
    )
    assert result.returncode == expected_exit


@pytest.mark.parametrize("name", EXCLUDED.split())
def test_a_missing_specialized_budget_fails_only_the_individual_check(
    fixture, fake_home, name
):
    write_standards(fixture, "code-standards", "instructions-budget: 32")
    write_standards(fixture, name, "")

    result = run_check(fixture, fake_home)

    assert declared_total_cells(result.stdout) == "| 32 | 196 | OK |"
    assert section_lines(result.stdout, MISSING_BUDGET_SECTION) == [f"- {name}"]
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
    write_standards(fixture, "code-standards", "instructions-budget: 5")
    write_standards(fixture, "test-standards", bar_budget_line)

    assert declared_total_cells(run_check(fixture, fake_home).stdout) == "| 5 | 196 | OVER |"


def test_a_zero_padded_budget_is_read_as_decimal(fixture, fake_home):
    write_standards(fixture, "code-standards", "instructions-budget: 32")
    write_standards(fixture, "test-standards", "instructions-budget: 009")

    result = run_check(fixture, fake_home)

    assert declared_total_cells(result.stdout) == "| 41 | 196 | OK |"
    assert result.returncode == 0


def test_a_standards_skill_at_its_own_budget_is_not_listed_over_it(fixture, fake_home):
    write_standards(fixture, "code-standards", "instructions-budget: 1")

    assert section_lines(run_check(fixture, fake_home).stdout, OVER_BUDGET_SECTION) == []


@pytest.mark.parametrize("name", ["code-standards", *EXCLUDED.split()])
def test_a_standards_skill_past_its_own_budget_is_listed_and_fails(
    fixture, fake_home, name
):
    write_standards(fixture, name, "instructions-budget: 0")

    result = run_check(fixture, fake_home)

    assert section_lines(result.stdout, OVER_BUDGET_SECTION) == [
        f"- {name}: 1 [Instruction] (>0 budget)"
    ]
    assert result.returncode == 1


@pytest.mark.parametrize("name,cap", {**COMMON_CAPS, **SPECIALIZED_CAPS}.items())
def test_a_larger_declaration_cannot_raise_a_standards_limit(fixture, fake_home, name, cap):
    counted_standard(fixture, name, 1, cap + 1)

    result = run_check(fixture, fake_home)

    assert result.returncode == 1
    assert f"- {name} declared {cap + 1} over cap {cap} (+1)" in result.stdout.splitlines()
    assert table_row(result.stdout, f"{name} [Instruction] count") == (
        f"| {name} [Instruction] count | 1 | {cap} | OK |"
    )


def test_a_standard_with_no_marked_rules_fails_even_with_a_positive_declaration(fixture, fake_home):
    write_skill(fixture, "code-standards", "---\nname: code-standards\ninstructions-budget: 1\n---\nVerify cases.\n")

    result = run_check(fixture, fake_home)

    assert result.returncode == 1
    assert "- code-standards (0 [Instruction] markers)" in result.stdout


def test_existing_declarations_remain_visible_when_measurements_exceed_local_budgets(
    fixture, fake_home,
):
    test_skill = counted_standard(fixture, "test-standards", 56, 52)
    proof_skill = counted_standard(fixture, "proof-standards", 9, 7)
    original = {path: path.read_bytes() for path in (test_skill, proof_skill)}

    result = run_check(fixture, fake_home)

    assert result.returncode == 1
    assert "- test-standards: 56 [Instruction] (>52 budget)" in result.stdout
    assert "- proof-standards: 9 [Instruction] (>7 budget)" in result.stdout
    assert "- test-standards measured 56 over cap 55 (+1)" in result.stdout.splitlines()
    assert {path: path.read_bytes() for path in original} == original

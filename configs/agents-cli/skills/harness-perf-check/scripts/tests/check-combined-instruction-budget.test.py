import pytest

from perf_check_support import (
    new_fixture,
    row_cell,
    run_check_in_process as run_check,
    table_row,
    write_skill,
)


TOTAL = "Combined instruction load"
AGENTS = "Canonical agent count"
SKILLS = "Model-invocable skill count"
GLOBAL = "CLAUDE.md [Instruction] count"
STANDARDS = "*-standards [Instruction] total"


def instructions(count):
    return "".join(f"- [Instruction] Verify case {number}.\n" for number in range(count))


def skill(fixture, name, count=1, metadata="", body=""):
    return write_skill(
        fixture, name,
        f'---\nname: {name}\ndescription: "Verify cases."\n{metadata}---\n\n'
        + instructions(count) + body,
    )


def agent(home, name):
    path = home / ".claude" / "agents" / f"{name}.md"
    path.write_text(
        f'---\nname: {name}\ndescription: "Verify cases."\nmodel: sonnet\neffort: medium\n---\n\n'
        "## Objective\nVerify cases.\n\n## Inputs\nCases.\n\n"
        "## Sources and tools\nLocal files.\n\n## Procedure\nVerify each case.\n\n"
        "## Boundaries\nRead only.\n\n## Report format\nResults.\n",
        encoding="utf-8",
    )
    return path


def measured(report, label):
    return row_cell(table_row(report, label), 2)


@pytest.mark.parametrize(
    "added_component,expected_counts",
    [
        ("global", ("51", "145", "2", "3")),
        ("standards", ("50", "146", "2", "3")),
        ("agent", ("50", "145", "3", "3")),
        ("skill", ("50", "145", "2", "4")),
    ],
)
def test_combined_cap_passes_at_200_and_fails_when_any_component_adds_one(
    tmp_path, fake_home, added_component, expected_counts,
):
    fixture = new_fixture(tmp_path, instructions(50))
    first = skill(fixture, "code-standards", 70, "instructions-budget: 71\n")
    skill(fixture, "test-standards", 75, "instructions-budget: 75\ndisable-model-invocation: true\n")
    agent(fake_home, "reviewer")
    agent(fake_home, "writer")
    skill(fixture, "review")
    skill(fixture, "plan")

    at_cap = run_check(fixture, fake_home)

    if added_component == "global":
        path = fixture / "CLAUDE.md"
        path.write_text(path.read_text() + instructions(1), encoding="utf-8")
    elif added_component == "standards":
        first.write_text(first.read_text() + instructions(1), encoding="utf-8")
    elif added_component == "agent":
        agent(fake_home, "editor")
    else:
        skill(fixture, "summarize")

    over_cap = run_check(fixture, fake_home)

    assert measured(at_cap.stdout, GLOBAL) == "50"
    assert measured(at_cap.stdout, STANDARDS) == "145"
    assert measured(at_cap.stdout, AGENTS) == "2"
    assert measured(at_cap.stdout, SKILLS) == "3"
    assert table_row(at_cap.stdout, TOTAL) == f"| {TOTAL} | 200 | 200 | OK |"
    assert at_cap.returncode == 0
    assert tuple(measured(over_cap.stdout, label) for label in (GLOBAL, STANDARDS, AGENTS, SKILLS)) == expected_counts
    assert table_row(over_cap.stdout, TOTAL) == f"| {TOTAL} | 201 | 200 | OVER |"
    assert over_cap.returncode == 1


def test_counts_one_discoverable_reviewer_skill_without_adding_its_instructions_twice(tmp_path, fake_home):
    fixture = new_fixture(tmp_path, instructions(1))
    skill(fixture, "code-standards", 2, "instructions-budget: 2\n")
    before = run_check(fixture, fake_home)

    skill(fixture, "reviewer-standards", 3, "instructions-budget: 3\nuser-invocable: false\n")
    after = run_check(fixture, fake_home)

    assert measured(before.stdout, SKILLS) == "1"
    assert measured(after.stdout, SKILLS) == "2"
    assert measured(before.stdout, STANDARDS) == measured(after.stdout, STANDARDS) == "2"
    assert table_row(before.stdout, TOTAL) == f"| {TOTAL} | 4 | 200 | OK |"
    assert table_row(after.stdout, TOTAL) == f"| {TOTAL} | 5 | 200 | OK |"
    assert before.returncode == after.returncode == 0


def test_shared_standards_count_instructions_with_existing_specialized_exclusions(tmp_path, fake_home):
    fixture = new_fixture(tmp_path, instructions(1))
    counts = {
        "logging-standards": 2,
        "code-comment-standards": 3,
        "script-standards": 7,
        "hook-standards": 6,
        "skill-standards": 11,
        "agent-standards": 13,
        "agents-md-standards": 17,
        "doc-sections-standards": 19,
        "slack-standards": 23,
    }
    for name, count in counts.items():
        skill(fixture, name, count, f"instructions-budget: {count}\ndisable-model-invocation: true\n")

    result = run_check(fixture, fake_home)

    assert measured(result.stdout, STANDARDS) == "5"
    assert table_row(result.stdout, TOTAL) == f"| {TOTAL} | 6 | 200 | OK |"
    assert result.returncode == 0


def test_only_explicit_model_invocation_disable_in_frontmatter_excludes_authored_skills(tmp_path, fake_home):
    fixture = new_fixture(tmp_path, instructions(1))
    skill(fixture, "ordinary")
    skill(fixture, "user-hidden", metadata="user-invocable: false\n")
    skill(fixture, "model-enabled", metadata="disable-model-invocation: false\n")
    skill(fixture, "disabled", metadata="disable-model-invocation: true\nuser-invocable: true\n")
    skill(fixture, "body-mention", body="\ndisable-model-invocation: true\n")
    skill(fixture, "code-standards", metadata="instructions-budget: 1\n")
    skill(fixture, "script-standards", metadata="instructions-budget: 1\n")
    skill(fixture, "hook-standards", count=6, metadata="instructions-budget: 6\n")
    skill(fixture, "synced/bucket/upstream")

    result = run_check(fixture, fake_home)

    assert measured(result.stdout, SKILLS) == "7"
    assert table_row(result.stdout, TOTAL) == f"| {TOTAL} | 9 | 200 | OK |"
    assert result.returncode == 0


def test_agent_aliases_and_other_files_leave_the_canonical_agent_count_unchanged(tmp_path, fake_home):
    fixture = new_fixture(tmp_path, instructions(1))
    canonical = agent(fake_home, "reviewer")
    canonical.with_name("alias.md").symlink_to(canonical)
    canonical.with_name("README.txt").write_text("Agent directory information.\n", encoding="utf-8")

    result = run_check(fixture, fake_home)

    assert measured(result.stdout, AGENTS) == "1"
    assert table_row(result.stdout, TOTAL) == f"| {TOTAL} | 2 | 200 | OK |"

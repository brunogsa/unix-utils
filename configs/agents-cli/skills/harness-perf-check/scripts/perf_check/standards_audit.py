"""The *-standards gates: the shared [Instruction] and declared
`instructions-budget` totals, the CRITICAL ratio per skill, and
the rows for the skills the totals exclude."""

from perf_check.budgets import (
    CRITICAL_RATIO_BUDGET,
    EXCLUDED_LABEL,
    STANDARDS_INSTRUCTIONS_BUDGET,
    STANDARDS_SUBTOTAL_EXCLUDED,
    status_of,
)
from perf_check.text_measures import ratio_percent

UNMIGRATED_TEXT = (
    "These skills have 0 [Instruction] markers. Either migrate them to the marker"
    ' convention (see CLAUDE.md → "Counting conventions") or rename the directory'
    " so it no longer matches the `*-standards` glob."
)
MISSING_BUDGET_TEXT = (
    "Every `*-standards` skill must cap its own [Instruction] count. Add"
    " `instructions-budget: N` to the skill's frontmatter, or rename the directory so"
    " it no longer matches the `*-standards` glob."
)


def _is_shared(skill):
    return skill.name not in STANDARDS_SUBTOTAL_EXCLUDED


def _ratio(skill):
    return ratio_percent(skill.criticals, skill.instructions)


def shared_instruction_count(standards):
    return sum(skill.instructions for skill in standards if _is_shared(skill))


def standards_rows(standards):
    """The two shared-total rows and whether either is over."""
    shared = [skill for skill in standards if _is_shared(skill)]
    measured = shared_instruction_count(standards)
    declared = sum(int(skill.instructions_budget or 0) for skill in shared)
    is_undeclared = any(skill.instructions_budget is None for skill in shared)
    declared_status = "OVER" if is_undeclared else status_of(declared, STANDARDS_INSTRUCTIONS_BUDGET)
    rows = [
        f"| *-standards [Instruction] total (excl. {EXCLUDED_LABEL}) | {measured}"
        f" | {STANDARDS_INSTRUCTIONS_BUDGET}"
        f" | {status_of(measured, STANDARDS_INSTRUCTIONS_BUDGET)} |",
        f"| *-standards declared instructions-budget total (excl. {EXCLUDED_LABEL})"
        f" | {declared} | {STANDARDS_INSTRUCTIONS_BUDGET} | {declared_status} |",
    ]
    is_over = measured > STANDARDS_INSTRUCTIONS_BUDGET or declared_status == "OVER"
    return rows, is_over


def excluded_rows(standards):
    """Each excluded skill's [Instruction] count against its own
    budget, then its CRITICAL ratio."""
    rows = []
    for skill in standards:
        if not _is_shared(skill):
            rows += _excluded_skill_rows(skill)
    return rows


def _excluded_skill_rows(skill):
    budget = skill.instructions_budget
    shown_budget = budget if budget is not None else "none declared"
    if skill.instructions == 0:
        return [
            f"| {skill.name} [Instruction] count | 0 | {shown_budget} | UNMIGRATED |",
            f"| {skill.name} CRITICAL ratio | N/A | {CRITICAL_RATIO_BUDGET}% | UNMIGRATED |",
        ]
    count_status = status_of(skill.instructions, int(budget)) if budget is not None else "-"
    ratio = _ratio(skill)
    return [
        f"| {skill.name} [Instruction] count | {skill.instructions} | {shown_budget}"
        f" | {count_status} |",
        f"| {skill.name} CRITICAL ratio | {ratio}% ({skill.criticals}/{skill.instructions})"
        f" | {CRITICAL_RATIO_BUDGET}% | {status_of(ratio, CRITICAL_RATIO_BUDGET)} |",
    ]


def standards_failed(standards):
    """Whether a CRITICAL ratio is over, a skill is unmigrated,
    or a skill declares no budget."""
    return any(
        skill.instructions == 0
        or skill.instructions_budget is None
        or _ratio(skill) > CRITICAL_RATIO_BUDGET
        for skill in standards
    )


def ratio_section(standards):
    rows = [
        f"| {skill.name} | {skill.instructions} | {skill.criticals} | {_ratio(skill)}%"
        f" | {status_of(_ratio(skill), CRITICAL_RATIO_BUDGET)} |"
        for skill in standards
        if skill.instructions
    ]
    if not rows:
        return []
    return [
        "## *-standards CRITICAL ratio per skill",
        "",
        "| Skill | [Instruction] | CRITICAL | Ratio | Status |",
        "|---|---|---|---|---|",
        *rows,
        "",
    ]


def missing_budget_section(standards):
    names = [f"- {skill.name}" for skill in standards if skill.instructions_budget is None]
    if not names:
        return []
    heading = "## *-standards skills with no `instructions-budget` declared (FAIL)"
    return [heading, "", MISSING_BUDGET_TEXT, "", *names, ""]


def unmigrated_section(standards):
    names = [
        f"- {skill.name} (0 [Instruction] markers)"
        for skill in standards
        if skill.instructions == 0
    ]
    if not names:
        return []
    return ["## Unmigrated *-standards skills (FAIL)", "", UNMIGRATED_TEXT, "", *names, ""]

from perf_check.budgets import (
    CRITICAL_RATIO_BUDGET,
    EXCLUDED_LABEL,
    SHARED_CAPS,
    STANDARD_CAPS,
    STANDARDS_INSTRUCTIONS_BUDGET,
    count_overages,
    critical_ratio_status,
    status_of,
)
from perf_check.text_measures import critical_ratio_display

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
    return skill.name in SHARED_CAPS


def shared_instruction_count(standards):
    return sum(skill.instructions for skill in standards if _is_shared(skill))


def standards_rows(standards, full_inventory):
    shared = [skill for skill in standards if _is_shared(skill)]
    measured = shared_instruction_count(standards)
    declared = sum(skill.instructions_budget or 0 for skill in shared)
    is_undeclared = any(skill.instructions_budget is None for skill in shared)
    declared_status = "OVER" if is_undeclared else status_of(declared, STANDARDS_INSTRUCTIONS_BUDGET)
    declared_value = "N/A" if full_inventory and is_undeclared else declared
    rows = [
        f"| *-standards [Instruction] total (excl. {EXCLUDED_LABEL}) | {measured}"
        f" | {STANDARDS_INSTRUCTIONS_BUDGET}"
        f" | {status_of(measured, STANDARDS_INSTRUCTIONS_BUDGET)} |",
        f"| *-standards declared instructions-budget total (excl. {EXCLUDED_LABEL})"
        f" | {declared_value} | {STANDARDS_INSTRUCTIONS_BUDGET} | {declared_status} |",
    ]
    findings = count_overages([
        ("Common instruction total", measured, STANDARDS_INSTRUCTIONS_BUDGET),
        ("Common declared instructions-budget sum", declared, STANDARDS_INSTRUCTIONS_BUDGET),
    ])
    return rows, findings


def individual_rows(standards):
    rows = []
    for skill in standards:
        if skill.name in STANDARD_CAPS:
            rows += _standard_rows(skill)
    return rows


def _standard_rows(skill):
    cap = STANDARD_CAPS[skill.name]
    budget = min(cap, skill.instructions_budget) if skill.instructions_budget is not None else cap
    if skill.instructions == 0:
        return [
            f"| {skill.name} [Instruction] count | 0 | {budget} | UNMIGRATED |",
            f"| {skill.name} CRITICAL ratio | N/A | {CRITICAL_RATIO_BUDGET}% | UNMIGRATED |",
        ]
    count_status = status_of(skill.instructions, budget) if skill.instructions_budget is not None else "INVALID"
    ratio = critical_ratio_display(skill)
    return [
        f"| {skill.name} [Instruction] count | {skill.instructions} | {budget}"
        f" | {count_status} |",
        f"| {skill.name} CRITICAL ratio | {ratio}% ({skill.criticals}/{skill.instructions})"
        f" | {CRITICAL_RATIO_BUDGET}% | {critical_ratio_status(skill)} |",
    ]


def standard_violations(standards):
    findings = []
    for skill in standards:
        cap = STANDARD_CAPS.get(skill.name)
        if cap is None:
            findings.append(f"- {skill.name} is unclassified")
            continue
        if skill.instructions > cap:
            excess = skill.instructions - cap
            findings.append(f"- {skill.name} measured {skill.instructions} over cap {cap} (+{excess})")
        if skill.frontmatter_error:
            continue
        if skill.instructions_budget is None:
            findings.append(f"- {skill.name} has a missing or invalid instructions-budget")
            continue
        declared = skill.instructions_budget
        if declared > cap:
            findings.append(f"- {skill.name} declared {declared} over cap {cap} (+{declared - cap})")
    return findings


def standards_failed(standards):
    """Whether a CRITICAL ratio is over, a skill is unmigrated,
    or a skill declares no budget."""
    return any(
        skill.instructions == 0
        or skill.instructions_budget is None
        or critical_ratio_status(skill) == "OVER"
        for skill in standards
    )


def ratio_section(standards):
    rows = [
        f"| {skill.name} | {skill.instructions} | {skill.criticals} | {critical_ratio_display(skill)}%"
        f" | {critical_ratio_status(skill)} |"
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
    names = [
        f"- {skill.name}" for skill in standards
        if skill.instructions_budget is None and not skill.frontmatter_error
    ]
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

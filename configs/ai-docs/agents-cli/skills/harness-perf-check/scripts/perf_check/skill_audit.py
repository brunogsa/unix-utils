"""Per-skill SKILL.md measures and the skill rows and sections
built from them."""

import os
from dataclasses import dataclass

from perf_check.budgets import (
    SKILL_DESC_BUDGET,
    SKILL_LINES_BUDGET,
    SKILL_NAME_BUDGET,
    SKILL_WORDS_BUDGET,
    SKILL_WORDS_BUDGET_CEILING,
    SKILLS_COUNT_BUDGET,
    status_of,
)
from perf_check.text_measures import (
    char_count,
    critical_count,
    frontmatter_budget,
    frontmatter_description,
    frontmatter_lines,
    instruction_count,
    missing_why_sites,
    non_blank_count,
    over_cap_why_lines,
    read_bytes,
    split_lines,
    word_count,
)


@dataclass(frozen=True)
class Skill:
    name: str
    size_issues: str
    label_issues: str
    desc_chars: int
    instructions: int
    criticals: int
    instructions_budget: str | None
    missing_why: list
    why_over: list

    @property
    def issues(self):
        return self.size_issues + self.label_issues

    @property
    def is_standards(self):
        return self.name.endswith("-standards")


def measure_skill(path):
    data = read_bytes(path)
    lines = split_lines(data)
    frontmatter = frontmatter_lines(lines)
    name = os.path.basename(os.path.dirname(path))
    desc_chars = char_count(frontmatter_description(frontmatter))
    return Skill(
        name=name,
        size_issues=size_issues(
            non_blank_count(lines),
            word_count(data),
            frontmatter_budget(frontmatter, b"words-budget"),
        ),
        label_issues=label_issues(desc_chars, len(name)),
        desc_chars=desc_chars,
        instructions=instruction_count(lines),
        criticals=critical_count(lines),
        instructions_budget=frontmatter_budget(frontmatter, b"instructions-budget"),
        missing_why=missing_why_sites(path, lines),
        why_over=over_cap_why_lines(path, lines),
    )


def size_issues(line_count, words, words_override):
    """The line and word overages of one SKILL.md, each led by a
    space, or "" when it is within budget."""
    shown_budget = words_override or str(SKILL_WORDS_BUDGET)
    suffix = f" (override; default={SKILL_WORDS_BUDGET})" if words_override else ""
    issues = ""
    if line_count > SKILL_LINES_BUDGET:
        issues += f" lines={line_count}"
    if words > int(shown_budget):
        issues += f" words={words}(>{shown_budget}{suffix})"
    if int(shown_budget) > SKILL_WORDS_BUDGET_CEILING:
        issues += (
            f" words-budget={shown_budget}(>{SKILL_WORDS_BUDGET_CEILING} ceiling;"
            " SKILL.md override)"
        )
    return issues


def label_issues(desc_chars, name_chars):
    issues = ""
    if desc_chars > SKILL_DESC_BUDGET:
        issues += f" desc={desc_chars}c"
    if name_chars > SKILL_NAME_BUDGET:
        issues += f" name={name_chars}c"
    return issues


def instruction_overages(skills):
    """`- <name>: N [Instruction] (>budget budget)` for each
    skill past its own declared `instructions-budget`."""
    return [
        f"- {skill.name}: {skill.instructions} [Instruction]"
        f" (>{skill.instructions_budget} budget)"
        for skill in skills
        if skill.instructions_budget is not None
        and skill.instructions > int(skill.instructions_budget)
    ]


def skill_rows(skill_count, skills):
    """The skill status-table rows and whether any is over."""
    widest_desc = _widest((skill.desc_chars, skill.name) for skill in skills)
    widest_name = _widest((len(skill.name), skill.name) for skill in skills)
    size_over = sum(1 for skill in skills if skill.size_issues)
    rows = [
        f"| Skill count (excl. synced/) | {skill_count} | {SKILLS_COUNT_BUDGET}"
        f" | {status_of(skill_count, SKILLS_COUNT_BUDGET)} |",
        f"| Max skill desc chars | {widest_desc[0]} ({widest_desc[1]}) | {SKILL_DESC_BUDGET}"
        f" | {status_of(widest_desc[0], SKILL_DESC_BUDGET)} |",
        f"| Max skill name chars | {widest_name[0]} ({widest_name[1]}) | {SKILL_NAME_BUDGET}"
        f" | {status_of(widest_name[0], SKILL_NAME_BUDGET)} |",
        f"| Skills failing line/word checks (excl. synced/) | {size_over} of {skill_count}"
        f" | 0 | {status_of(size_over, 0)} |",
    ]
    is_over = skill_count > SKILLS_COUNT_BUDGET or any(skill.issues for skill in skills)
    return rows, is_over


def _widest(pairs):
    widest = (0, "-")
    for value, name in pairs:
        if value > widest[0]:
            widest = (value, name)
    return widest


def skill_sections(skills):
    overages = [f"- {skill.name}:{skill.issues}" for skill in skills if skill.issues]
    if not overages:
        return []
    heading = (
        f"## Skills exceeding budgets (lines >{SKILL_LINES_BUDGET},"
        f" words >{SKILL_WORDS_BUDGET}, desc >{SKILL_DESC_BUDGET}c,"
        f" name >{SKILL_NAME_BUDGET}c)"
    )
    return [heading, "", *overages, ""]


def instruction_overage_sections(skills):
    overages = instruction_overages(skills)
    if not overages:
        return []
    heading = "## Skills over their `instructions-budget` frontmatter override"
    return [heading, "", "", *overages, ""]

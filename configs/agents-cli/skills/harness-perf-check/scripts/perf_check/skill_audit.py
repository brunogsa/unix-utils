"""Per-skill SKILL.md measures and the skill rows and sections
built from them."""

import os
import re
from dataclasses import dataclass
from pathlib import Path

from perf_check.budgets import (
    SKILL_DESC_BUDGET,
    SKILL_LINES_BUDGET,
    SKILL_NAME_BUDGET,
    SKILL_WORDS_BUDGET,
    SKILLS_COUNT_BUDGET,
    status_of,
)
from perf_check.file_listing import shared_script
from perf_check.text_measures import (
    FRONTMATTER_FENCE,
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
    unreferenced_tool_scoped_bullet_sites,
    word_count,
)

TOOL_SCOPED_LABEL = "SKILL.md bullets naming one tool"
MODEL_INVOCATION = re.compile(rb"^disable-model-invocation:\s+(true|false)(?:\s+#.*)?\s*$")
TOOL_SCOPED_TEXT = (
    "Each bullet opens a clause with In/Under/On/For Codex or Claude Code. Move its"
    " steps to references/codex.md or references/claude-code.md, keeping a pointer"
    " saying when to read each."
)


@dataclass(frozen=True)
class Skill:
    name: str
    internal: bool
    size_issues: str
    label_issues: str
    desc_chars: int
    instructions: int
    criticals: int
    instructions_budget: int | None
    instructions_budget_text: str | None
    missing_why: list
    why_over: list
    tool_scoped_bullets: list
    is_model_invocable: bool
    invocation_error: str | None
    frontmatter_error: str | None

    @property
    def issues(self):
        return self.size_issues + self.label_issues

    @property
    def is_standards(self):
        return not self.internal and self.name.endswith("-standards")


def _frontmatter_error(lines, frontmatter):
    if not lines or not lines[0].strip():
        return "missing frontmatter" if non_blank_count(lines) else "empty SKILL.md"
    if not FRONTMATTER_FENCE.match(lines[0]):
        return "missing frontmatter"
    if len(frontmatter) + 2 > len(lines):
        return "unclosed frontmatter"
    return None


def _inventory_budget(lines, frontmatter, name):
    error_message = _frontmatter_error(lines, frontmatter)
    if error_message:
        return None, error_message
    try:
        import yaml
        authoring = shared_script("check-skill-authoring")
    except ModuleNotFoundError as error:
        return None, f"missing required module {error.name} for full inventory"
    try:
        fields = authoring.header(b"\n".join(lines).decode("utf-8"))
    except (ValueError, yaml.YAMLError, RecursionError):
        return None, "invalid YAML frontmatter"
    return _validated_budget(authoring, fields, name)


def _validated_budget(authoring, fields, name):
    keys = ("name", "description", "disable-model-invocation")
    discovery = {key: fields[key] for key in keys if key in fields}
    error = next(authoring.inventory_errors(discovery, name), None)
    if error:
        return None, f"invalid frontmatter: {error}"
    budget = fields.get("instructions-budget")
    if budget is None or budget.style or not re.fullmatch("[1-9][0-9]*", budget.value):
        return None, None
    return budget.value, None


def _model_invocation(frontmatter):
    declarations = [line for line in frontmatter if line.startswith(b"disable-model-invocation:")]
    if not declarations:
        return True, None
    if len(declarations) > 1:
        return True, "duplicate disable-model-invocation"
    match = MODEL_INVOCATION.fullmatch(declarations[0])
    if not match:
        return True, "invalid disable-model-invocation"
    return match[1] == b"false", None


def measure_skill(path, *, full_inventory):
    data = read_bytes(path)
    lines = split_lines(data)
    frontmatter = frontmatter_lines(lines)
    name = os.path.basename(os.path.dirname(path))
    desc_chars = char_count(frontmatter_description(frontmatter))
    is_model_invocable, invocation_error = _model_invocation(frontmatter)
    frontmatter_error = None
    if full_inventory:
        budget, frontmatter_error = _inventory_budget(lines, frontmatter, name)
    else:
        budget = frontmatter_budget(frontmatter, b"instructions-budget")
        invocation_error = None
    return Skill(
        name=name,
        internal=Path(path).parent.parent.name == "internal-skills",
        size_issues=size_issues(
            name=name,
            line_count=non_blank_count(lines),
            words=word_count(data),
            words_override=frontmatter_budget(frontmatter, b"words-budget"),
        ),
        label_issues=label_issues(desc_chars, len(name)),
        desc_chars=desc_chars,
        instructions=instruction_count(lines),
        criticals=critical_count(lines),
        instructions_budget=int(budget) if budget is not None else None,
        instructions_budget_text=budget,
        missing_why=missing_why_sites(path, lines),
        why_over=over_cap_why_lines(path, lines),
        tool_scoped_bullets=unreferenced_tool_scoped_bullet_sites(path, lines),
        is_model_invocable=is_model_invocable,
        invocation_error=invocation_error,
        frontmatter_error=frontmatter_error,
    )


def size_issues(*, name, line_count, words, words_override):
    """The line and word overages of one SKILL.md, each led by a
    space, or "" when it is within budget."""
    shown_budget = words_override or str(SKILL_WORDS_BUDGET)
    suffix = f" (override; default={SKILL_WORDS_BUDGET})" if words_override else ""
    issues = ""
    if line_count > SKILL_LINES_BUDGET:
        issues += f" lines={line_count}"
    if words > int(shown_budget):
        issues += f" words={words}(>{shown_budget}{suffix})"
    ceiling = shared_script("skill_caps").words_budget_ceiling(name)
    if int(shown_budget) > ceiling:
        issues += (
            f" words-budget={shown_budget}(>{ceiling} ceiling;"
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
        f" (>{skill.instructions_budget_text} budget)"
        for skill in skills
        if skill.instructions_budget is not None
        and skill.instructions > skill.instructions_budget
    ]


def skill_rows(skill_count, skills):
    """The skill status-table rows and whether any is over."""
    widest_desc = _widest((skill.desc_chars, skill.name) for skill in skills)
    widest_name = _widest((len(skill.name), skill.name) for skill in skills)
    size_over = sum(1 for skill in skills if skill.size_issues)
    tool_scoped = sum(len(skill.tool_scoped_bullets) for skill in skills)
    rows = [
        f"| Skill count (excl. synced/) | {skill_count} | {SKILLS_COUNT_BUDGET}"
        f" | {status_of(skill_count, SKILLS_COUNT_BUDGET)} |",
        f"| Max skill desc chars | {widest_desc[0]} ({widest_desc[1]}) | {SKILL_DESC_BUDGET}"
        f" | {status_of(widest_desc[0], SKILL_DESC_BUDGET)} |",
        f"| Max skill name chars | {widest_name[0]} ({widest_name[1]}) | {SKILL_NAME_BUDGET}"
        f" | {status_of(widest_name[0], SKILL_NAME_BUDGET)} |",
        f"| Skills failing line/word checks (excl. synced/) | {size_over} of {skill_count}"
        f" | 0 | {status_of(size_over, 0)} |",
        f"| {TOOL_SCOPED_LABEL} (In/Under/On/For Codex or Claude Code, excl. synced/)"
        f" | {tool_scoped} | 0 | {status_of(tool_scoped, 0)} |",
    ]
    is_over = (
        skill_count > SKILLS_COUNT_BUDGET
        or any(skill.issues for skill in skills)
        or tool_scoped > 0
    )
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


def tool_scoped_bullet_section(skills):
    sites = [site for skill in skills for site in skill.tool_scoped_bullets]
    if not sites:
        return []
    return [f"## {TOOL_SCOPED_LABEL}", "", TOOL_SCOPED_TEXT, "", *sites, ""]


def instruction_overage_sections(skills):
    overages = instruction_overages(skills)
    if not overages:
        return []
    heading = "## Skills over their `instructions-budget` frontmatter override"
    return [heading, "", "", *overages, ""]

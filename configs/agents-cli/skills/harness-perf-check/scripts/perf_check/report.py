"""Runs every audit for one set of targets and prints the
report; the exit code is 1 when any budget is over."""

import os
import sys
from pathlib import Path

from perf_check.budgets import (
    AGENTS_BUDGET,
    CLAUDE_INSTRUCTIONS_BUDGET,
    COMBINED_INSTRUCTIONS_BUDGET,
    MODEL_INVOCABLE_SKILLS_BUDGET,
    PRINCIPLES_BUDGET,
    SKILLS_COUNT_BUDGET,
    WHY_BYTES_BUDGET,
    count_overages,
    status_of,
)
from perf_check.bundled_audit import bundled_row, bundled_section, measure_bundled
from perf_check.claude_md import claude_md_rows, claude_md_sections, measure_claude_md
from perf_check.external_checks import agent_contract, density_section, skill_boundaries_failed
from perf_check.file_listing import (
    agent_files,
    bundled_files,
    density_skill_files,
    format_files,
    has_top_level_skill,
    top_level_skill_files,
)
from perf_check.skill_audit import (
    instruction_overage_sections,
    instruction_overages,
    measure_skill,
    skill_rows,
    skill_sections,
    tool_scoped_bullet_section,
)
from perf_check.standards_audit import (
    individual_rows,
    missing_budget_section,
    ratio_section,
    shared_instruction_count,
    standard_violations,
    standards_failed,
    standards_rows,
    unmigrated_section,
)
from perf_check.targets import TargetError, require_inventory

TABLE_HEADER = ["| Target | Measured | Budget | Status |", "|---|---|---|---|"]
MISSING_WHY_TEXT = (
    "Fix each by adding the missing `[Why]`, or by dropping the `CRITICAL` prefix - an"
    " unexplained tiebreaker cannot be weighed against the rule it overrides."
)
WHY_OVER_TEXT = (
    "A `[Why]` adds no constraint, so every byte past the cap is always-on context"
    " buying no rule - trim each to one decision-shaping sentence.",
    "An over-cap `[Why]` fails this check.",
)


def _measure_inventory(targets):
    claude = measure_claude_md(targets.claude_md) if os.path.isfile(targets.claude_md) else None
    skills = [
        measure_skill(path, full_inventory=targets.full_inventory)
        for path in top_level_skill_files(targets.skills_dir)
    ]
    bundled = [measure_bundled(path, targets.skills_dir) for path in bundled_files(targets.skills_dir)]
    root = Path(targets.skills_dir).resolve().parent
    formats = format_files(root / "formats")
    bundled.extend(measure_bundled(path, root) for path in formats)
    return claude, skills, bundled, formats


def _marker_findings(claude, skills, bundled, standards):
    missing_why = (claude.missing_why if claude else []) + [
        site for skill in standards for site in skill.missing_why
    ]
    why_over = (
        (claude.why_over if claude else [])
        + [line for skill in skills for line in skill.why_over]
        + [line for file in bundled for line in file.why_over]
    )
    return missing_why, why_over


def run_report(targets):
    try:
        require_inventory(targets)
    except TargetError as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 1
    claude, skills, bundled, formats = _measure_inventory(targets)
    standards = [skill for skill in skills if skill.is_standards]
    findings = _marker_findings(claude, skills, bundled, standards)
    missing_why, why_over = findings
    table, is_table_over, contract_section = _status_table(targets, claude, skills, bundled, findings)
    sections = (
        (claude_md_sections(claude) if claude else [])
        + skill_sections(skills)
        + tool_scoped_bullet_section(skills)
        + contract_section
        + bundled_section(bundled)
        + ratio_section(standards)
        + _missing_why_section(missing_why)
        + _why_over_section(why_over)
        + instruction_overage_sections(skills)
        + missing_budget_section(standards)
        + unmigrated_section(standards)
    )
    density, is_density_over = _density(targets, claude is not None, formats)
    title = f"# Performance Check - {targets.label}"
    print("\n".join([title, "", *TABLE_HEADER, *table, "", *sections, *density]))
    is_boundary_over = _boundaries(targets)
    is_over = (
        is_table_over
        or bool(instruction_overages(skills))
        or standards_failed(standards)
        or is_density_over
        or is_boundary_over
    )
    if is_over:
        return 1
    return 0


def _status_table(targets, claude, skills, bundled, marker_findings):
    """The status-table rows, whether any row is over, and the
    agent-contract failure section its row summarizes."""
    missing_why, why_over = marker_findings
    claude_rows, is_claude_over = (
        claude_md_rows(claude)
        if claude
        else ([f"| CLAUDE.md | - | - | NOT FOUND at {targets.claude_md} |"], False)
    )
    rows_of_skills, is_skills_over = skill_rows(len(skills), skills)
    bundle_row, is_bundled_over = bundled_row(bundled)
    markdown_roles = {Path(path).stem for path in agent_files(targets.agents_dir)}
    agent_count = len(markdown_roles | targets.codex_roles)
    contract_row, contract_section, is_contract_over = agent_contract(
        targets.contract_script, targets.agents_dir, len(markdown_roles)
    )
    standards = [skill for skill in skills if skill.is_standards]
    total_rows, common_findings = standards_rows(standards, targets.full_inventory)
    catalog = [skill for skill in skills if not skill.internal]
    invocation_errors = [
        f"- {skill.name}: {skill.frontmatter_error or skill.invocation_error}"
        for skill in catalog if skill.frontmatter_error or skill.invocation_error
    ]
    combined_rows, findings = _combined_instruction_rows(
        invocation_errors=invocation_errors,
        claude=claude, standards=standards, skills=catalog, agent_count=agent_count
    )
    findings.extend(common_findings)
    findings.extend(count_overages([("Skill count", len(skills), SKILLS_COUNT_BUDGET)]))
    findings.extend(standard_violations(standards))
    if findings:
        contract_section += ["## Instruction budget failures", "", *findings, ""]
    marker_rows = [
        f"| CRITICAL [Instruction] missing [Why] | {len(missing_why)} | 0"
        f" | {status_of(len(missing_why), 0)} |",
        f"| [Why] lines over {WHY_BYTES_BUDGET} bytes | {len(why_over)} | 0"
        f" | {status_of(len(why_over), 0)} |",
    ]
    rows = [
        *claude_rows,
        *rows_of_skills,
        bundle_row,
        contract_row,
        *total_rows,
        *combined_rows,
        *marker_rows,
        *individual_rows(standards),
    ]
    is_over = any(
        (is_claude_over, is_skills_over, is_bundled_over, is_contract_over,
         bool(findings))
    ) or bool(missing_why or why_over)
    return rows, is_over, contract_section


def _combined_instruction_rows(*, claude, standards, skills, agent_count, invocation_errors):
    skill_count = None if invocation_errors else sum(skill.is_model_invocable for skill in skills)
    principles = sum(skill.name.startswith("principle-") for skill in skills)
    global_count = claude.instructions if claude else 0
    total = None
    if skill_count is not None:
        total = global_count + shared_instruction_count(standards) + agent_count + skill_count
    limits = [
        ("Canonical agent count", agent_count, AGENTS_BUDGET),
        ("Model-invocable skill count", skill_count, MODEL_INVOCABLE_SKILLS_BUDGET),
        ("Principle count", principles, PRINCIPLES_BUDGET),
        ("Combined instruction load", total, COMBINED_INSTRUCTIONS_BUDGET),
    ]
    rows = [
        f"| {label} | {count} | {limit} | {status_of(count, limit)} |"
        if count is not None else f"| {label} | N/A | {limit} | INVALID |"
        for label, count, limit in limits
    ]
    limits.append(("CLAUDE.md [Instruction] count", global_count, CLAUDE_INSTRUCTIONS_BUDGET))
    measured = [entry for entry in limits if entry[1] is not None]
    return rows, invocation_errors + count_overages(measured)


def _missing_why_section(missing_why):
    if not missing_why:
        return []
    heading = "## CRITICAL [Instruction] lines with no [Why] in the next 3 non-blank lines"
    return [heading, "", MISSING_WHY_TEXT, *missing_why, ""]


def _why_over_section(why_over):
    if not why_over:
        return []
    return [f"## [Why] lines over {WHY_BYTES_BUDGET} bytes", "", *WHY_OVER_TEXT, "", *why_over, ""]


def _density(targets, has_claude_md, formats):
    script = f"{targets.scripts_dir}/check-doc-format.py"
    if not os.access(script, os.X_OK):
        return [f"FAIL density checker missing: {script}"], True
    files = (
        ([targets.claude_md] if has_claude_md else [])
        + density_skill_files(targets.skills_dir)
        + formats
        + agent_files(targets.agents_dir)
    )
    if not files:
        return [], False
    return density_section(script, files)


def _boundaries(targets):
    if not has_top_level_skill(targets.skills_dir):
        print("Skill boundary check: no skill entry points in this audit.")
        return False
    script = f"{targets.scripts_dir}/check-skill-boundaries.py"
    if skill_boundaries_failed(script, targets.skills_dir):
        print("FAIL skill boundary check")
        sys.stdout.flush()
        return True
    return False

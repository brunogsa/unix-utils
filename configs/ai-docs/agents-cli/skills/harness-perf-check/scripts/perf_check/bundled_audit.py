"""Size and heading checks on bundled references/ and assets/
files, so moving SKILL.md text into one cannot hide it from
every budget."""

import os
from dataclasses import dataclass

from perf_check.budgets import (
    BUNDLED_HEADINGS_THRESHOLD,
    BUNDLED_LINES_BUDGET,
    BUNDLED_WORDS_BUDGET,
    status_of,
)
from perf_check.text_measures import (
    frontmatter_budget,
    frontmatter_lines,
    non_blank_count,
    over_cap_why_lines,
    read_bytes,
    split_lines,
    word_count,
)

HEADING_EXEMPT_NAME = "flowchart.md"
REMEDY_LINES = (
    "Remedy in order: drop redundancy, tighten wording, then split the file by topic.",
    "A missing-headings flag is fixed by adding `## ` landmarks, never by trimming"
    " under the threshold.",
    "A `words-budget:`/`lines-budget:` YAML frontmatter override on the file is the"
    " user's call only - never AI's.",
)


@dataclass(frozen=True)
class BundledFile:
    relative_path: str
    issues: str
    why_over: list


def measure_bundled(path, skills_dir):
    data = read_bytes(path)
    lines = split_lines(data)
    frontmatter = frontmatter_lines(lines)
    words = word_count(data)
    issues = _budget_issue(
        "words", words, frontmatter_budget(frontmatter, b"words-budget"), BUNDLED_WORDS_BUDGET
    ) + _budget_issue(
        "lines",
        non_blank_count(lines),
        frontmatter_budget(frontmatter, b"lines-budget"),
        BUNDLED_LINES_BUDGET,
    )
    is_heading_checked = (
        words > BUNDLED_HEADINGS_THRESHOLD and os.path.basename(path) != HEADING_EXEMPT_NAME
    )
    if is_heading_checked and not any(line.startswith(b"## ") for line in lines):
        issues += f" no-'## '-headings(words={words}>{BUNDLED_HEADINGS_THRESHOLD})"
    return BundledFile(
        relative_path=path.removeprefix(f"{skills_dir}/"),
        issues=issues,
        why_over=over_cap_why_lines(path, lines),
    )


def _budget_issue(label, measured, override, default):
    """` <label>=N(>budget)` when `measured` passes the
    override, else the default; "" when within it."""
    budget = override or str(default)
    suffix = f" (override; default={default})" if override else ""
    return f" {label}={measured}(>{budget}{suffix})" if measured > int(budget) else ""


def bundled_row(bundled):
    failing = sum(1 for file in bundled if file.issues)
    row = (
        "| Bundled files failing size or heading checks (references/ + assets/,"
        f" excl. synced/) | {failing} of {len(bundled)} | 0 | {status_of(failing, 0)} |"
    )
    return row, failing > 0


def bundled_section(bundled):
    overages = [f"- {file.relative_path}:{file.issues}" for file in bundled if file.issues]
    if not overages:
        return []
    budgets = (
        f"Size: words >{BUNDLED_WORDS_BUDGET}, lines >{BUNDLED_LINES_BUDGET}."
        f" Headings: at least one `## ` past {BUNDLED_HEADINGS_THRESHOLD} words."
    )
    return [
        "## Bundled resources failing size or heading checks",
        "",
        budgets,
        "",
        *REMEDY_LINES,
        "",
        *overages,
        "",
    ]

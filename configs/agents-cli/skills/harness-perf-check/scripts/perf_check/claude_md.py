"""CLAUDE.md measures, its status-table rows and its follow-up
sections."""

import re
from dataclasses import dataclass

from perf_check.budgets import (
    CLAUDE_CHARS_BUDGET,
    CLAUDE_IMPORTS_BUDGET,
    CLAUDE_INSTRUCTIONS_BUDGET,
    CLAUDE_LINES_BUDGET,
    CLAUDE_WORDS_PER_LINE_BUDGET,
    CRITICAL_RATIO_BUDGET,
    critical_ratio_status,
    status_of,
)
from perf_check.text_measures import (
    char_count,
    critical_count,
    decoded,
    field_count,
    instruction_count,
    missing_why_sites,
    non_blank_count,
    over_cap_why_lines,
    critical_ratio_display,
    read_bytes,
    split_lines,
)

FENCE = re.compile(rb"^ ? ? ?(?:```|~~~)")
CODE_SPAN = re.compile(rb"`[^`]*`")
IMPORT = re.compile(rb"(?:^|\s)@[./~A-Za-z0-9_-]")


@dataclass(frozen=True)
class ClaudeMd:
    path: str
    non_blank_lines: int
    chars: int
    max_words: int
    max_words_line: int
    long_lines: list
    import_lines: list
    instructions: int
    criticals: int
    missing_why: list
    why_over: list

    @property
    def ratio(self):
        return critical_ratio_display(self)


def measure_claude_md(path):
    data = read_bytes(path)
    lines = split_lines(data)
    max_words, max_words_line = widest_line(lines)
    return ClaudeMd(
        path=path,
        non_blank_lines=non_blank_count(lines),
        chars=char_count(data),
        max_words=max_words,
        max_words_line=max_words_line,
        long_lines=[
            f"{number}: {field_count(line)} words"
            for number, line in enumerate(lines, 1)
            if field_count(line) > CLAUDE_WORDS_PER_LINE_BUDGET
        ],
        import_lines=import_lines(lines),
        instructions=instruction_count(lines),
        criticals=critical_count(lines),
        missing_why=missing_why_sites(path, lines),
        why_over=over_cap_why_lines(path, lines),
    )


def widest_line(lines):
    """The highest per-line word count and the first line number
    holding it, or (0, 0) for an empty file."""
    widest = (0, 0)
    for number, line in enumerate(lines, 1):
        words = field_count(line)
        if words > widest[0]:
            widest = (words, number)
    return widest


def import_lines(lines):
    """`line <n>: <text>` for each line holding an @path import,
    skipping fenced blocks and inline code spans."""
    found = []
    is_fenced = False
    for number, line in enumerate(lines, 1):
        if FENCE.match(line):
            is_fenced = not is_fenced
        elif not is_fenced and IMPORT.search(CODE_SPAN.sub(b"", line)):
            found.append(f"line {number}: {decoded(line)}")
    return found


def claude_md_rows(claude):
    """The CLAUDE.md status-table rows and whether any is
    over."""
    imports = len(claude.import_lines)
    rows = [
        _row("CLAUDE.md non-blank lines", claude.non_blank_lines, CLAUDE_LINES_BUDGET),
        _row("CLAUDE.md chars", claude.chars, CLAUDE_CHARS_BUDGET),
        _row("CLAUDE.md @path imports", imports, CLAUDE_IMPORTS_BUDGET),
        f"| CLAUDE.md max words/line | {claude.max_words} (line {claude.max_words_line})"
        f" | {CLAUDE_WORDS_PER_LINE_BUDGET}"
        f" | {status_of(claude.max_words, CLAUDE_WORDS_PER_LINE_BUDGET)} |",
    ]
    is_over = (
        claude.non_blank_lines > CLAUDE_LINES_BUDGET
        or claude.chars > CLAUDE_CHARS_BUDGET
        or imports > CLAUDE_IMPORTS_BUDGET
        or claude.max_words > CLAUDE_WORDS_PER_LINE_BUDGET
    )
    density_rows, is_density_over = _instruction_rows(claude)
    return rows + density_rows, is_over or is_density_over


def _instruction_rows(claude):
    if claude.instructions == 0:
        return [
            f"| CLAUDE.md [Instruction] count | 0 | {CLAUDE_INSTRUCTIONS_BUDGET} | UNMIGRATED |",
            f"| CLAUDE.md CRITICAL ratio | N/A | {CRITICAL_RATIO_BUDGET}% | UNMIGRATED |",
        ], True
    rows = [
        _row("CLAUDE.md [Instruction] count", claude.instructions, CLAUDE_INSTRUCTIONS_BUDGET),
        f"| CLAUDE.md CRITICAL ratio | {claude.ratio}% ({claude.criticals}/{claude.instructions})"
        f" | {CRITICAL_RATIO_BUDGET}% | {critical_ratio_status(claude)} |",
    ]
    is_over = (
        claude.instructions > CLAUDE_INSTRUCTIONS_BUDGET or critical_ratio_status(claude) == "OVER"
    )
    return rows, is_over


def _row(label, measured, budget):
    return f"| {label} | {measured} | {budget} | {status_of(measured, budget)} |"


def claude_md_sections(claude):
    sections = []
    if claude.long_lines:
        sections += [
            f"## CLAUDE.md lines exceeding {CLAUDE_WORDS_PER_LINE_BUDGET} words",
            "",
            *claude.long_lines,
            "",
        ]
    if len(claude.import_lines) > CLAUDE_IMPORTS_BUDGET:
        sections += ["## CLAUDE.md @path imports", "", *claude.import_lines, ""]
    return sections

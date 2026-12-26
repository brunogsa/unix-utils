"""Byte-level line, word and marker measures. Lines split on
newline only, words on ASCII whitespace, and fields on spaces
and tabs, so counts match what grep, wc and awk report."""

import re
from pathlib import Path

from perf_check.budgets import CRITICAL_RATIO_BUDGET, WHY_BYTES_BUDGET, critical_ratio_status

LEADING_TAG = rb"^\s*(?:[-*]|[0-9]+\.)?\s*"
INSTRUCTION = re.compile(LEADING_TAG + rb"\[Instruction\]")
WHY = re.compile(LEADING_TAG + rb"\[Why\]")
NON_BLANK = re.compile(rb"\S")
FIELD = re.compile(rb"[^ \t]+")
FRONTMATTER_FENCE = re.compile(rb"^---\s*$")
DESCRIPTION_KEY = re.compile(rb"^description:\s")
WHOLE_NUMBER = re.compile(rb"[0-9]+")
BUDGET_OFF = b"off"
CONTINUATION_BYTES = bytes(range(0x80, 0xC0))
WHY_WINDOW_LINES = 3
LIST_BULLET = re.compile(rb"^\s*(?:[-*]|[0-9]+\.)\s")
TOOL_SCOPE = re.compile(rb"\b(?:In|Under|On|For) (?:Codex|Claude Code)\b")
TOOL_REFERENCE_LINK = re.compile(rb"references/(?:claude-code|codex)\.md")


def read_bytes(path):
    return Path(path).read_bytes()


def split_lines(data):
    lines = data.split(b"\n")
    if lines[-1] == b"":
        lines.pop()
    return lines


def decoded(raw):
    return raw.decode("utf-8", errors="surrogateescape")


def non_blank_count(lines):
    return sum(1 for line in lines if NON_BLANK.search(line))


def word_count(data):
    return len(data.split())


def field_count(line):
    return len(FIELD.findall(line))


def char_count(data):
    """UTF-8 code points: every byte except continuation
    bytes."""
    return len(data.translate(None, CONTINUATION_BYTES))


def frontmatter_lines(lines):
    """The lines between the first two `---` lines, or every
    line after a lone opening one."""
    inside = []
    is_open = False
    for line in lines:
        if FRONTMATTER_FENCE.match(line):
            if is_open:
                return inside
            is_open = True
        elif is_open:
            inside.append(line)
    return inside


def frontmatter_description(frontmatter):
    """The first `description:` value with one surrounding quote
    pair removed, or b"" when there is none."""
    for line in frontmatter:
        if DESCRIPTION_KEY.match(line):
            value = re.sub(rb"^description:\s+", b"", line, count=1)
            value = re.sub(rb"^[\"']", b"", value, count=1)
            return re.sub(rb"[\"']\s*$", b"", value, count=1)
    return b""


def frontmatter_budget(frontmatter, key):
    """The whole-number value of a `<key>: N` line as written,
    zero padding kept, or None when missing or not whole."""
    for line in frontmatter:
        fields = FIELD.findall(line)
        is_budget = len(fields) == 2 and fields[0] == key + b":"
        if is_budget and WHOLE_NUMBER.fullmatch(fields[1]):
            return decoded(fields[1])
    return None


def is_budget_off(frontmatter, key):
    return any(FIELD.findall(line) == [key + b":", BUDGET_OFF] for line in frontmatter)


def instruction_count(lines):
    return sum(1 for line in lines if INSTRUCTION.match(line))


def critical_count(lines):
    return sum(1 for line in lines if INSTRUCTION.match(line) and b"CRITICAL" in line)


def missing_why_sites(label, lines):
    """`- <label>:<line>` for each CRITICAL [Instruction] with
    no [Why] in its next 3 non-blank lines; a later
    [Instruction] closes the window."""
    sites = []
    pending = 0
    seen = 0
    for number, line in enumerate(lines, 1):
        if INSTRUCTION.match(line):
            sites += _site(label, pending)
            pending = number if b"CRITICAL" in line else 0
            seen = 0
        elif pending and WHY.match(line):
            pending = 0
        elif pending and FIELD.search(line):
            seen += 1
            if seen >= WHY_WINDOW_LINES:
                sites += _site(label, pending)
                pending = 0
    return sites + _site(label, pending)


def _site(label, pending):
    return [f"- {label}:{pending}"] if pending else []


def over_cap_why_lines(label, lines):
    return [
        f"{label}:{number}: {len(line)} bytes (>{WHY_BYTES_BUDGET})"
        for number, line in enumerate(lines, 1)
        if WHY.match(line) and len(line) > WHY_BYTES_BUDGET
    ]


def unreferenced_tool_scoped_bullet_sites(label, lines):
    body_start = _index_after_frontmatter(lines)
    return [
        f"- {label}:{number}"
        for number, line in enumerate(lines[body_start:], body_start + 1)
        if LIST_BULLET.match(line)
        and TOOL_SCOPE.search(line)
        and not TOOL_REFERENCE_LINK.search(line)
    ]


def _index_after_frontmatter(lines):
    if not lines or not FRONTMATTER_FENCE.match(lines[0]):
        return 0
    for index, line in enumerate(lines[1:], 1):
        if FRONTMATTER_FENCE.match(line):
            return index + 1
    return len(lines)


def ratio_percent(part, total):
    """`part` as a percentage of `total`, rounded half up; 0
    when `total` is 0."""
    return int(part * 100 / total + 0.5) if total else 0


def critical_ratio_display(source):
    rounded = ratio_percent(source.criticals, source.instructions)
    if rounded == CRITICAL_RATIO_BUDGET and critical_ratio_status(source) == "OVER":
        return f"{source.criticals * 100 / source.instructions:.2f}"
    return str(rounded)

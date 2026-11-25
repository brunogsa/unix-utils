"""Split verdict text, or a standalone finding body, into
lines paired with whether each sits inside a code block."""

import re
from datetime import date

# Headings without a farol before the severity tag are still
# read through this day, ISO-8601 2026-12-25, and flagged from
# the day after. Delete the legacy read once it passes.
LEGACY_HEADING_LAST_DAY = date(2026, 12, 25)

FAROLS = "🔴🟡🟢"

# Group 2 holds tags before the farol (e.g. [Done]), group 3 the
# farol, group 4 the tags after it, group 5 the path. A heading
# with no farol puts every tag in group 2.
FINDING_HEADING = re.compile(
    r"^### (\d+)\. ((?:\[[^\]]*\])*)"
    rf"(?:([{FAROLS}]) ((?:\[[^\]]*\])*))?"
    r"\s*(?:`([^`:]*))?"
)
MISPLACED_FINDING_HEADING = re.compile(r"^(?:#{1,2}|#{4,6}) \d+\. ")
FINDING_BOUNDARY = re.compile(r"^(?:#{1,3} |---$)")
FENCE_DELIMITER = re.compile(r"^\s*```")
BRACKET_TOKEN = re.compile(r"\[([^\]]*)\]")


class Finding:
    """One numbered finding; `lines` holds (text, is_fenced)
    pairs, with fence delimiter lines counted as fenced."""

    def __init__(self, number, heading_tokens, path, is_expired_legacy_heading=False):
        self.number = number
        self.heading_tokens = heading_tokens
        self.path = path
        self.is_expired_legacy_heading = is_expired_legacy_heading
        self.lines = []


def _finding_from_heading(heading, today):
    tokens = BRACKET_TOKEN.findall(heading.group(2) + (heading.group(4) or ""))
    has_farol = heading.group(3) is not None
    is_expired = not has_farol and today > LEGACY_HEADING_LAST_DAY
    return Finding(int(heading.group(1)), tokens, heading.group(5) or "", is_expired)


class _VerdictParser:
    """Walks a verdict line by line, tracking the open finding
    and whether the walk is inside a code fence."""

    def __init__(self, today):
        self.today = today
        self.findings = []
        self.misplaced_heading_lines = []
        self.current = None
        self.is_in_fence = False

    def feed(self, line_number, line):
        is_delimiter = bool(FENCE_DELIMITER.match(line))
        is_structure_line = not self.is_in_fence and not is_delimiter
        if is_structure_line and self._read_structure(line_number, line):
            return
        if is_delimiter:
            self.is_in_fence = not self.is_in_fence
        if self.current is not None:
            self.current.lines.append((line, self.is_in_fence or is_delimiter))

    def _read_structure(self, line_number, line):
        """Handle a heading or boundary line outside a fence;
        return True when the line was one of them."""
        if MISPLACED_FINDING_HEADING.match(line):
            self.misplaced_heading_lines.append(line_number)
        heading = FINDING_HEADING.match(line)
        if heading:
            self.current = _finding_from_heading(heading, self.today)
            self.findings.append(self.current)
            return True
        if FINDING_BOUNDARY.match(line):
            self.current = None
            return True
        return False


def parse_findings(text, today=None):
    """Split a verdict into findings, ignoring headings inside
    code fences.
    Also return the line numbers of numbered findings filed
    under a heading level other than ###.
    `today` (default: the real date) decides whether a heading
    with no farol is still within its legacy read."""
    parser = _VerdictParser(today or date.today())
    for line_number, line in enumerate(text.splitlines(), start=1):
        parser.feed(line_number, line)
    return parser.findings, parser.misplaced_heading_lines


def fence_body_text(text):
    """Pair each line of a standalone body with whether it sits
    in a code block, fence delimiter lines counted as fenced."""
    pairs = []
    is_in_fence = False
    for line in text.splitlines():
        is_delimiter = bool(FENCE_DELIMITER.match(line))
        if is_delimiter:
            is_in_fence = not is_in_fence
        pairs.append((line, is_in_fence or is_delimiter))
    return pairs

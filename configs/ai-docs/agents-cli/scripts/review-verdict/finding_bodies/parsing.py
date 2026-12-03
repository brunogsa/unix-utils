"""Split verdict text, or a standalone finding body, into
lines paired with whether each sits inside a code block."""

import re
from datetime import date
from pathlib import Path
import runpy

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
BRACKET_TOKEN = re.compile(r"\[([^\]]*)\]")
EMPTY_FENCE = (False, "", 0)
toggle_fence = runpy.run_path(
    str(Path(__file__).resolve().parents[2] / "parse-fences.py")
)["toggle_fence"]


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
        self.fence = EMPTY_FENCE

    def feed(self, line_number, line):
        next_fence = toggle_fence(line.lstrip(), *self.fence)
        is_fenced = self.fence[0] or next_fence[0]
        self.fence = next_fence
        if not is_fenced and self._read_structure(line_number, line):
            return
        if self.current is not None:
            self.current.lines.append((line, is_fenced))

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
    fence = EMPTY_FENCE
    for line in text.splitlines():
        next_fence = toggle_fence(line.lstrip(), *fence)
        pairs.append((line, fence[0] or next_fence[0]))
        fence = next_fence
    return pairs

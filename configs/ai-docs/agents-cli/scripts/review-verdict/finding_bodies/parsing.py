"""Split verdict text, or a standalone finding body, into
lines paired with whether each sits inside a code block."""

import re
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
import runpy

# Headings without a farol before the severity tag are still
# read through this day, ISO-8601 2026-12-25, and flagged from
# the day after. Delete the legacy read once it passes.
LEGACY_HEADING_LAST_DAY = date(2026, 12, 25)

# A code finding may still omit its **Anchor** line, and an
# APPLIED one its **Fix anchor** line, through this day,
# ISO-8601 2026-12-25; both are flagged from the day after.
# Delete this grace once it passes.
ANCHOR_OPTIONAL_LAST_DAY = date(2026, 12, 25)

ANCHOR_LABEL = "**Anchor**: "
FIX_ANCHOR_LABEL = "**Fix anchor**: "

# `<sha> <path>:<start>-<end> <side>`; the path is greedy, so a
# path holding a colon keeps it. The sha and side are checked
# by finding_bodies.checks, so a wrong one still parses here.
ANCHOR_VALUE = re.compile(r"^(\S+)\s+(.+):(\d+)-(\d+)\s+(\S+)$")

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


@dataclass(frozen=True)
class LineAnchor:
    """A commit-pinned line range, like a GitHub review
    comment's location. `text` is the value after the label; the
    other fields are None when it is off the documented
    shape."""

    text: str
    sha: str | None = None
    path: str | None = None
    start: int | None = None
    end: int | None = None
    side: str | None = None


def _line_anchor(text):
    match = ANCHOR_VALUE.match(text)
    if match is None:
        return LineAnchor(text)
    sha, path, start, end, side = match.groups()
    return LineAnchor(text, sha, path, int(start), int(end), side)


@dataclass
class Finding:
    """One numbered finding; `lines` holds (text, is_fenced)
    pairs, with fence delimiter lines counted as fenced."""

    number: int
    heading_tokens: list[str]
    path: str
    is_expired_legacy_heading: bool = False
    is_anchor_optional: bool = True
    lines: list[tuple[str, bool]] = field(default_factory=list)

    def _labelled_anchor(self, label):
        for line, is_fenced in self.lines:
            if not is_fenced and line.startswith(label):
                return _line_anchor(line[len(label):].strip())
        return None

    @property
    def anchor(self):
        """The reviewed-commit location from the body's first
        **Anchor** line outside a code block, or None."""
        return self._labelled_anchor(ANCHOR_LABEL)

    @property
    def fix_anchor(self):
        """The fix-commit location from the body's first
        **Fix anchor** line outside a code block, or None."""
        return self._labelled_anchor(FIX_ANCHOR_LABEL)


def _finding_from_heading(heading, today):
    tokens = BRACKET_TOKEN.findall(heading.group(2) + (heading.group(4) or ""))
    has_farol = heading.group(3) is not None
    is_expired = not has_farol and today > LEGACY_HEADING_LAST_DAY
    return Finding(
        int(heading.group(1)), tokens, heading.group(5) or "", is_expired,
        is_anchor_optional=today <= ANCHOR_OPTIONAL_LAST_DAY,
    )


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

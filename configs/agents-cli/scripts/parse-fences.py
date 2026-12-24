# parse-fences.py - CommonMark code-fence state machine.
#
# Load it with importlib.util.spec_from_file_location because
# a hyphenated name cannot be imported.
#
# Usage:
#   toggle_fence(text, in_fence, fence_char, fence_len)
#   find_unclosed_fence(lines)
#   scan_fence_events(lines, indent=False)
#
# toggle_fence returns (in_fence, fence_char, fence_len).
#
# find_unclosed_fence returns the opener line number, or None.
#
# scan_fence_events returns (one FenceEvent per line, the line
# number of a fence still open at the end or None).
#
# A fence opens on 3+ backticks or tildes at column 0.
#
# It closes only on a line with the same character, a run at
# least as long as the opener, and no info string.
#
# stdin: none
# stdout: none
# exit: none - a library, not a command

import re
from typing import NamedTuple

FENCE_MARKERS = ("```", "~~~")
COLUMN_ZERO_FENCE = re.compile(r"(```|~~~)")
INDENTED_FENCE = re.compile(r"[ \t]*(```|~~~)")
INLINE_CODE = re.compile(r"(?<!`)(`+)(?!`).*?(?<!`)\1(?!`)")


def mask_inline_code(text):
    return INLINE_CODE.sub("code", text)


class FenceEvent(NamedTuple):
    """event is "open", "close", "inner" (a fence-shaped line
    that stays content) or "" for any other line; in_fence is
    the state after the line; tail is the text after the marker
    run of a fence-shaped line, else ""."""

    event: str
    in_fence: bool
    tail: str


def scan_fence_events(lines, *, indent=False):
    pattern = INDENTED_FENCE if indent else COLUMN_ZERO_FENCE
    in_fence, fence_char, fence_len, opener_line = False, "", 0, None
    events = []
    for number, text in enumerate(lines, start=1):
        match = pattern.match(text)
        if match is None:
            events.append(FenceEvent("", in_fence, ""))
            continue
        marker = match.group(1)[0]
        after_lead = text[match.start(1):]
        run = len(after_lead) - len(after_lead.lstrip(marker))
        tail = after_lead[run:]
        if not in_fence:
            in_fence, fence_char, fence_len, opener_line = True, marker, run, number
            event = "open"
        elif marker == fence_char and run >= fence_len and not tail.strip(" \t"):
            in_fence, event = False, "close"
        else:
            event = "inner"
        events.append(FenceEvent(event, in_fence, tail))
    return events, opener_line if in_fence else None


def toggle_fence(text, in_fence, fence_char, fence_len, *, closing_whitespace=None):
    if not text.startswith(FENCE_MARKERS):
        return in_fence, fence_char, fence_len
    marker = text[0]
    run = len(text) - len(text.lstrip(marker))
    if not in_fence:
        return True, marker, run
    tail = text[run:].strip(closing_whitespace)
    is_closer = marker == fence_char and run >= fence_len and not tail
    if is_closer:
        return False, fence_char, fence_len
    return in_fence, fence_char, fence_len


def find_unclosed_fence(lines, *, closing_whitespace=None):
    in_fence, fence_char, fence_len = False, "", 0
    opener_line = None
    for number, text in enumerate(lines, start=1):
        was_in_fence = in_fence
        in_fence, fence_char, fence_len = toggle_fence(
            text, in_fence, fence_char, fence_len, closing_whitespace=closing_whitespace
        )
        if in_fence and not was_in_fence:
            opener_line = number
    return opener_line if in_fence else None

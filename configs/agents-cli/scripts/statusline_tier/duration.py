"""The "· ⏱ 3h" session-duration segment, measured from the
earliest timestamp in the transcript's opening lines."""

import calendar
import re
import time

from .values import JqError, alt, index, is_number, parse_json_text, raw_field

SESSION_START_SCAN_LINES = 200
FRACTIONAL_SECONDS = re.compile(r"\.[0-9]+Z\Z")
INTEGER_TEXT = re.compile(r"[-+]?[0-9]+\Z")
ISO_8601_UTC = "%Y-%m-%dT%H:%M:%SZ"


class NotAnInteger(Exception):
    """A duration the shell's integer arithmetic would
    reject."""


def _opening_lines(transcript_path):
    with open(transcript_path, "rb") as handle:
        lines = [handle.readline() for _ in range(SESSION_START_SCAN_LINES)]
    return [line.decode("utf-8", "replace").rstrip("\n") for line in lines if line]


def _timestamps(lines):
    found = []
    for line in lines:
        try:
            entry = parse_json_text(line)
        except JqError:
            continue
        timestamp = alt(index(entry, "timestamp"), None)
        if timestamp is not None:
            found.append(timestamp)
    return found


def _earliest(timestamps):
    """jq's `min` over the timestamps, None when it is not a
    string: true and numbers sort below strings, arrays and
    objects above."""
    if any(value is True or is_number(value) for value in timestamps):
        return None
    strings = [value for value in timestamps if isinstance(value, str)]
    return min(strings) if strings else None


def session_start_epoch(transcript_path):
    """Epoch seconds of the earliest whole-second timestamp in
    the transcript's first lines, or None."""
    try:
        earliest = _earliest(_timestamps(_opening_lines(transcript_path)))
    except (OSError, JqError):
        return None
    if earliest is None:
        return None
    try:
        parsed = time.strptime(FRACTIONAL_SECONDS.sub("Z", earliest, count=1), ISO_8601_UTC)
    except ValueError:
        return None
    return calendar.timegm(parsed)


def _start_from_duration(payload, now):
    duration_ms = raw_field(payload, "cost", "total_duration_ms")
    if duration_ms is None:
        return None
    if not INTEGER_TEXT.match(duration_ms):
        raise NotAnInteger(duration_ms)
    milliseconds = int(duration_ms)
    elapsed_secs = abs(milliseconds) // 1000 * (1 if milliseconds >= 0 else -1)
    return now - elapsed_secs


def session_duration(payload, now):
    """"· ⏱ 3h\n" for whole elapsed hours, falling back to the
    payload's total_duration_ms when the transcript has no
    usable timestamp; "" when neither source has a duration."""
    transcript_path = raw_field(payload, "transcript_path")
    start = session_start_epoch(transcript_path) if transcript_path else None
    if start is None:
        start = _start_from_duration(payload, now)
    if start is None:
        return ""
    hours = max(0, now - start) // 3600
    return "· ⏱ %dh\n" % hours

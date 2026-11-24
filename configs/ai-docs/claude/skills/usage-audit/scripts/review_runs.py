"""Review run bounds and minutes, read from transcripts."""

from collections import namedtuple

from usage_report_core import is_human_message, iter_records, parse_ts

IDLE_GAP_MINUTES = 30
SECONDS_PER_MINUTE = 60

Minutes = namedtuple("Minutes", "developer harness")


def turn_gaps(path, start, end):
    """Seconds from each turn end to the developer's next typed
    message, for messages typed inside [start, end]."""
    gaps = []
    last_turn_end = None
    for record in iter_records(path):
        epoch = parse_ts(record.get("timestamp"))
        if epoch is None or not start <= epoch <= end:
            continue
        content = (record.get("message") or {}).get("content")
        if record.get("type") == "assistant":
            last_turn_end = epoch
        elif record.get("type") == "user" and is_human_message(record, content):
            if last_turn_end is not None:
                gaps.append(epoch - last_turn_end)
            last_turn_end = None
    return gaps


def run_minutes(path, start, end):
    """Developer minutes: the gaps of 30 minutes or less.

    Harness minutes: the run's length minus every gap, idle
    ones too."""
    gaps = turn_gaps(path, start, end)
    idle_limit = IDLE_GAP_MINUTES * SECONDS_PER_MINUTE
    developer_seconds = sum(gap for gap in gaps if gap <= idle_limit)
    harness_seconds = (end - start) - sum(gaps)
    return Minutes(
        developer_seconds / SECONDS_PER_MINUTE,
        harness_seconds / SECONDS_PER_MINUTE)

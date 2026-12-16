"""Shared utilities for calendar parsers (parse_ics.py and
parse_gcal_mcp.py)."""

import re
from datetime import datetime, timedelta, timezone
from typing import NamedTuple

# BRT (UTC-3) - Google Calendar exports from Brazil use this or
# UTC
BRT = timezone(timedelta(hours=-3))


class Occurrence(NamedTuple):
    starts_at: datetime
    summary: str
    duration_min: int
    created_iso: str | None


def resolve_overlaps(events):
    """Resolve overlapping non-OO events using creation time.

    The most recently created event takes priority - the user
    stopped the older activity to attend the newer one. The
    overlap duration is decremented from the older event.

    Falls back to "later-starting event wins" when _created is
    unavailable.
    """
    for index, event in enumerate(events):
        if not event["summary"].startswith("[OO]"):
            trim_later_overlaps(events=events, event=event, index=index)

    return [ev for ev in events if ev["duration_min"] > 0]


def trim_later_overlaps(*, events, event, index):
    start = datetime.strptime(event["start"], "%Y-%m-%d %H:%M")
    end = start + timedelta(minutes=event["duration_min"])
    for later_index in range(index + 1, len(events)):
        later = events[later_index]
        if later["summary"].startswith("[OO]"):
            continue
        later_start = datetime.strptime(later["start"], "%Y-%m-%d %H:%M")
        if later_start >= end:
            break
        later_end = later_start + timedelta(minutes=later["duration_min"])
        overlap_min = int((min(end, later_end) - later_start).total_seconds() / 60)
        if overlap_min <= 0:
            continue
        created = event.get("_created")
        later_created = later.get("_created")
        should_trim_earlier_event = not (created and later_created) or created <= later_created
        older = event if should_trim_earlier_event else later
        older["duration_min"] -= overlap_min
        end = start + timedelta(minutes=event["duration_min"])


def append_event(*, events, seen, occurrence):
    """Add an event to the list if not already seen (dedup by
    summary + datetime)."""
    starts_at, summary, duration_min, created_iso = occurrence
    key = (summary, starts_at.isoformat())
    if key in seen:
        return
    seen.add(key)
    events.append({
        "start": starts_at.strftime("%Y-%m-%d %H:%M"),
        "day": starts_at.strftime("%A"),
        "summary": summary,
        "duration_min": duration_min,
        "_created": created_iso,
    })


def finish_events(events):
    events.sort(key=lambda event: event["start"])
    merged = []
    for event in events:
        if re.match(r"^#\d+$", event["summary"]) and merged:
            merged[-1]["duration_min"] += event["duration_min"]
        else:
            merged.append(event)

    resolved = resolve_overlaps(merged)
    for event in resolved:
        event.pop("_created", None)
    return resolved

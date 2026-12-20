#!/usr/bin/env python3
"""Parse Google Calendar MCP JSON and output events as JSON for
a given date range.

Usage:
  parse_gcal_mcp.py <mcp_json_path> <start_date> <end_date>
  parse_gcal_mcp.py /tmp/gcal.json 2026-04-13 2026-04-18

Output: JSON array of {start, day, summary, duration_min} sorted
by start time.
End date is exclusive.
"""

import json
import sys
from datetime import datetime

from shared import BRT, Occurrence, append_event, finish_events


def to_brt(dt_str):
    """Parse ISO 8601 datetime string and return naive BRT
    datetime."""
    dt = datetime.fromisoformat(dt_str)
    if dt.tzinfo is not None:
        dt = dt.astimezone(BRT).replace(tzinfo=None)
    return dt


def get_self_response(attendees):
    """Return the self attendee's responseStatus, or None if no
    attendees list."""
    for a in attendees:
        if a.get("self"):
            return a.get("responseStatus")
    return None


def parse_gcal_events(mcp_json_path, start_range, end_range):
    with open(mcp_json_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    events = []
    seen = set()

    for ev in data.get("events", []):
        occurrence = timed_occurrence(event=ev, start_range=start_range, end_range=end_range)
        if occurrence is not None:
            append_event(events=events, seen=seen, occurrence=occurrence)

    return finish_events(events)


def timed_occurrence(*, event, start_range, end_range):
    start_block = event.get("start", {})
    if "dateTime" not in start_block:
        return None

    starts_at = to_brt(start_block["dateTime"])
    ends_at = to_brt(event.get("end", {})["dateTime"])
    if not start_range <= starts_at < end_range:
        return None

    response = get_self_response(event.get("attendees", []))
    if response is not None and response != "accepted":
        return None

    duration_min = int((ends_at - starts_at).total_seconds() / 60)
    if duration_min <= 0:
        return None

    summary = event.get("summary", "(no title)").strip()
    return Occurrence(starts_at, summary, duration_min, occurrence_created_iso(event))


def occurrence_created_iso(event):
    # The series creation date is misleading for overlap
    # resolution.
    if "recurringEventId" in event:
        return None
    created = event.get("created")
    return datetime.fromisoformat(created.replace("Z", "+00:00")).isoformat() if created else None


def main():
    if len(sys.argv) != 4:
        print(f"Usage: {sys.argv[0]} <mcp_json_path> <start_date> <end_date>", file=sys.stderr)
        print("Dates in YYYY-MM-DD format. End date is exclusive.", file=sys.stderr)
        sys.exit(1)

    mcp_json_path = sys.argv[1]
    start_range = datetime.strptime(sys.argv[2], "%Y-%m-%d")
    end_range = datetime.strptime(sys.argv[3], "%Y-%m-%d")

    events = parse_gcal_events(mcp_json_path, start_range, end_range)
    print(json.dumps(events, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()

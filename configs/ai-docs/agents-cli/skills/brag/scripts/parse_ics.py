#!/usr/bin/env python3
"""Parse .ics calendar export and output events as JSON for a
given date range.

Usage:
  parse_ics.py <ics_path> <start_date> <end_date>
  parse_ics.py ~/cal.ics 2026-03-15 2026-03-21

Examples:
  parse_ics.py <scratchpad>/brag-cal/calendar.ics \
    2026-03-15 2026-03-22
  # Outputs JSON array of {start, summary, duration_min}
  # sorted by start time
"""

import json
import re
import sys
from datetime import datetime, timedelta, timezone

from shared import BRT, Occurrence, append_event, finish_events

# Safety limit for RRULE expansion (~10 years of weekly events)
MAX_WEEKLY_ITERATIONS = 520
WEEKDAYS = {"MO": 0, "TU": 1, "WE": 2, "TH": 3, "FR": 4, "SA": 5, "SU": 6}


def unfold(block):
    """Unfold iCal line continuations (RFC 5545 §3.1)."""
    return re.sub(r"\r?\n[ \t]", "", block)


def parse_dt_with_tz(raw_line):
    """Parse iCal DTSTART/DTEND line, normalizing to local time
    (America/Sao_Paulo).

    Handles:
      - DTSTART;TZID=America/Sao_Paulo:20260316T140000 →
        already local
      - DTSTART:20260316T180000Z → UTC, convert to BRT
      - DTSTART:20260316 → date-only, no conversion
    """
    val = raw_line.split(":")[-1].strip()

    if val.endswith("Z"):
        dt_utc = datetime.strptime(val, "%Y%m%dT%H%M%SZ").replace(tzinfo=timezone.utc)
        return dt_utc.astimezone(BRT).replace(tzinfo=None)

    for fmt in ("%Y%m%dT%H%M%S", "%Y%m%d"):
        try:
            return datetime.strptime(val, fmt)
        except ValueError:
            continue
    return None


def get_field(unfolded, field):
    """Extract a field value from an unfolded iCal VEVENT
    block.
    """
    m = re.search(rf"^{field}[^:]*:(.*?)$", unfolded, re.MULTILINE)
    return m.group(1).strip() if m else None


def get_raw_line(unfolded, field):
    """Extract the full raw line for a field (including params
    like TZID).
    """
    m = re.search(rf"^({field}[^:]*:.*?)$", unfolded, re.MULTILINE)
    return m.group(1).strip() if m else None


def extract_owner_email(ics_path):
    """Derive owner email from the .ics filename
    (Google Calendar exports use email as filename)."""
    basename = re.sub(r"\.ics$", "", ics_path.rsplit("/", 1)[-1])
    if "@" in basename:
        return basename
    return ""


def is_owner_attending(unfolded_ev, owner_email):
    """Check if the owner is attending the event.

    Only includes events where the owner explicitly accepted
    (PARTSTAT=ACCEPTED).
    Returns True for personal events (no ATTENDEE line for
    owner).
    """
    if not owner_email:
        return True
    owner_attendee = re.search(
        r"ATTENDEE.*mailto:" + re.escape(owner_email),
        unfolded_ev
    )
    if not owner_attendee:
        return True
    attendee_line = owner_attendee.group(0)
    return "PARTSTAT=ACCEPTED" in attendee_line


def detect_event_prefix(unfolded):
    """Detect Google Calendar special event types (OOO, Focus
    Time).
    """
    display = get_field(unfolded, "X-GOOGLE-CALENDAR-CONTENT-DISPLAY")
    if display == "outOfOffice":
        return "[OO] "
    if display == "focusTime":
        return "[FT] "
    return ""


def collect_exdates(unfolded):
    """Collect all EXDATE datetimes from an unfolded VEVENT
    block.
    """
    exdates = set()
    for m in re.finditer(r"^EXDATE[^:]*:(.+)$", unfolded, re.MULTILINE):
        for val in m.group(1).split(","):
            parsed = parse_dt_with_tz("EXDATE:" + val.strip())
            if parsed:
                exdates.add(parsed)
    return exdates


def collect_recurrence_overrides(events_raw):
    """Collect (UID, datetime) pairs for events that override a
    recurring occurrence.

    When a single occurrence of a recurring event is edited,
    Google Calendar keeps the original series VEVENT and adds
    a new VEVENT with the same UID plus a RECURRENCE-ID. The
    override supersedes the original for that date.
    """
    overrides = set()
    for ev in events_raw:
        unfolded = unfold(ev)
        recurrence_line = get_raw_line(unfolded, "RECURRENCE-ID")
        if not recurrence_line:
            continue
        uid = get_field(unfolded, "UID")
        rec_dt = parse_dt_with_tz(recurrence_line)
        if uid and rec_dt:
            overrides.add((uid, rec_dt.isoformat()))
    return overrides


def expand_rrule(dtstart, rrule_str, start_range, end_range):
    """Expand an RRULE to generate occurrence datetimes within
    [start_range, end_range).

    Supports FREQ=WEEKLY and FREQ=DAILY with INTERVAL, BYDAY,
    UNTIL, and COUNT.
    """
    parts = dict(p.split("=", 1) for p in rrule_str.split(";") if "=" in p)
    freq = parts.get("FREQ")
    interval = int(parts.get("INTERVAL", "1"))
    until_raw = parts.get("UNTIL")
    count_raw = parts.get("COUNT")
    byday_raw = parts.get("BYDAY", "")

    until = parse_dt_with_tz("UNTIL:" + until_raw) if until_raw else None
    max_count = int(count_raw) if count_raw else None
    effective_end = min(until, end_range) if until else end_range
    target_days = [WEEKDAYS[d.strip()] for d in byday_raw.split(",") if d.strip() in WEEKDAYS]

    if freq == "WEEKLY":
        starts = weekly_starts(
            dtstart=dtstart, interval=interval, target_days=target_days, end=effective_end,
        )
        return select_weekly_starts(starts=starts, start_range=start_range, max_count=max_count)
    if freq == "DAILY":
        return daily_starts(
            dtstart=dtstart, interval=interval, start_range=start_range,
            end=effective_end, max_count=max_count,
        )
    return []


def weekly_starts(*, dtstart, interval, target_days, end):
    weekdays = sorted(target_days) or [dtstart.weekday()]
    anchor_monday = dtstart - timedelta(days=dtstart.weekday())
    for week_idx in range(MAX_WEEKLY_ITERATIONS + 1):
        current_monday = anchor_monday + timedelta(weeks=week_idx * interval)
        if current_monday > end + timedelta(days=6):
            break
        for day_num in weekdays:
            starts_at = current_monday + timedelta(days=day_num)
            starts_at = starts_at.replace(hour=dtstart.hour, minute=dtstart.minute, second=dtstart.second)
            if starts_at < dtstart:
                continue
            if starts_at >= end:
                return
            yield starts_at


def select_weekly_starts(*, starts, start_range, max_count):
    occurrences = []
    for count, starts_at in enumerate(starts, 1):
        if max_count and count > max_count:
            break
        if starts_at >= start_range:
            occurrences.append(starts_at)
    return occurrences


def daily_starts(*, dtstart, interval, start_range, end, max_count):
    occurrences = []
    count = 0
    current = dtstart
    while current < end:
        if max_count and count >= max_count:
            break
        count += 1
        if current >= start_range:
            occurrences.append(current)
        current += timedelta(days=interval)
    return occurrences


def parse_ics_events(ics_path, start_range, end_range):
    owner_email = extract_owner_email(ics_path)
    with open(ics_path, "r", encoding="utf-8") as f:
        content = f.read()

    events_raw = re.findall(r"BEGIN:VEVENT(.*?)END:VEVENT", content, re.DOTALL)
    recurrence_overrides = collect_recurrence_overrides(events_raw)

    events = []
    seen = set()
    for ev in events_raw:
        unfolded = unfold(ev)
        if not is_owner_attending(unfolded, owner_email):
            continue
        for occurrence in event_occurrences(
            unfolded=unfolded, recurrence_overrides=recurrence_overrides,
            start_range=start_range, end_range=end_range,
        ):
            append_event(events=events, seen=seen, occurrence=occurrence)
    return finish_events(events)


def timed_event_start(unfolded):
    start_line = get_raw_line(unfolded, "DTSTART")
    if not start_line or "T" not in start_line.split(":")[-1].strip():
        return None
    return parse_dt_with_tz(start_line)


def event_occurrences(*, unfolded, recurrence_overrides, start_range, end_range):
    starts_at = timed_event_start(unfolded)
    if starts_at is None:
        return
    end_line = get_raw_line(unfolded, "DTEND")
    ends_at = parse_dt_with_tz(end_line) if end_line else None
    duration = int((ends_at - starts_at).total_seconds() / 60) if ends_at else 0
    title = get_field(unfolded, "SUMMARY") or "(no title)"
    summary = detect_event_prefix(unfolded) + title.replace("\\,", ",").replace("\\;", ";")
    uid = get_field(unfolded, "UID")
    rrule = get_field(unfolded, "RRULE")
    is_override = get_raw_line(unfolded, "RECURRENCE-ID") is not None
    exdates = collect_exdates(unfolded)
    created_line = get_raw_line(unfolded, "CREATED")
    created_at = parse_dt_with_tz(created_line) if created_line else None
    # Recurrence overrides also inherit the series
    # CREATED date, which is misleading for overlap
    # resolution.
    created_iso = created_at.isoformat() if created_at and not is_override else None

    if rrule and not is_override:
        starts = expand_rrule(starts_at, rrule, start_range, end_range)
        series_starts = unmodified_series_starts(
            starts=starts, uid=uid, exdates=exdates, overrides=recurrence_overrides,
        )
        yield from (Occurrence(start, summary, duration, created_iso=None) for start in series_starts)
        return
    if start_range <= starts_at < end_range and starts_at not in exdates:
        yield Occurrence(starts_at, summary, duration, created_iso)


def unmodified_series_starts(*, starts, uid, exdates, overrides):
    for starts_at in starts:
        if starts_at not in exdates and (uid, starts_at.isoformat()) not in overrides:
            yield starts_at


def main():
    if len(sys.argv) != 4:
        print(f"Usage: {sys.argv[0]} <ics_path> <start_date> <end_date>", file=sys.stderr)
        print("Dates in YYYY-MM-DD format. End date is exclusive.", file=sys.stderr)
        sys.exit(1)

    ics_path = sys.argv[1]
    start_range = datetime.strptime(sys.argv[2], "%Y-%m-%d")
    end_range = datetime.strptime(sys.argv[3], "%Y-%m-%d")

    events = parse_ics_events(ics_path, start_range, end_range)
    print(json.dumps(events, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()

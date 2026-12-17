#!/usr/bin/env python3
"""Parity tests: both parsers must produce identical output for
the 2026-W16 fixtures.

Fixtures:
  scripts/tests/fixtures/gcal_mcp_2026w16.json
    - raw MCP JSON for Apr 13-17 2026
  scripts/tests/fixtures/expected_2026w16.json
    - golden output both parsers must match
  scripts/tests/fixtures/ics_2026w16/
    person000@acme.example.com.ics
    - anonymized ICS slice of the same week; the filename is
      the owner email the parser reads to drop declined events

Usage:
  python3 scripts/tests/test_parsers_parity.py
"""

import json
import sys
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory

SCRIPTS = Path(__file__).parent.parent
FIXTURES = Path(__file__).parent / "fixtures"
sys.path.insert(0, str(SCRIPTS))

from parse_gcal_mcp import parse_gcal_events
from parse_ics import (
    MAX_WEEKLY_ITERATIONS,
    expand_rrule,
    parse_ics_events,
)
from shared import Occurrence, append_event, finish_events

START = datetime(2026, 4, 13)
END = datetime(2026, 4, 18)

MCP_FIXTURE = FIXTURES / "gcal_mcp_2026w16.json"
ICS_FIXTURE = FIXTURES / "ics_2026w16" / "person000@acme.example.com.ics"
GOLDEN = FIXTURES / "expected_2026w16.json"


class TestParserParity(unittest.TestCase):
    def setUp(self):
        with open(GOLDEN) as f:
            self.expected = json.load(f)

    def test_mcp_parser_matches_golden(self):
        result = parse_gcal_events(str(MCP_FIXTURE), START, END)
        self.assertEqual(result, self.expected)

    def test_ics_parser_matches_golden(self):
        result = parse_ics_events(str(ICS_FIXTURE), START, END)
        self.assertEqual(result, self.expected)


class TestSharedCalendarEvents(unittest.TestCase):
    def test_out_of_office_entries_do_not_trim_meetings(self):
        morning = START.replace(hour=9)
        events = []
        seen = set()
        for occurrence in (
            Occurrence(morning, "[OO] Breakfast", 30, None),
            Occurrence(morning.replace(minute=15), "Planning", 30, None),
            Occurrence(morning.replace(minute=30), "[OO] Break", 30, None),
        ):
            append_event(events=events, seen=seen, occurrence=occurrence)

        self.assertEqual([event["duration_min"] for event in finish_events(events)], [30, 30, 30])

    def test_equal_creation_times_favor_later_meetings(self):
        morning = START.replace(hour=9)
        created = "2026-04-10T13:00:00Z"
        events = []
        seen = set()
        for occurrence in (
            Occurrence(morning, "Planning", 60, created),
            Occurrence(morning.replace(minute=15), "Review", 15, created),
            Occurrence(morning.replace(minute=40), "Demo", 30, created),
        ):
            append_event(events=events, seen=seen, occurrence=occurrence)

        self.assertEqual([event["duration_min"] for event in finish_events(events)], [40, 15, 30])

    def test_finishes_an_event_without_creation_metadata(self):
        event = {"start": "2026-04-13 09:00", "day": "Monday", "summary": "Planning", "duration_min": 30}

        self.assertEqual(finish_events([event]), [event])

    def test_finishes_events_in_order_and_combines_numbered_fragments(self):
        morning = START.replace(hour=9)
        fragment = morning + timedelta(minutes=20)
        afternoon = morning.replace(hour=14)
        events = []
        seen = set()
        for occurrence in (
            Occurrence(afternoon, "[OO] Break", 30, None),
            Occurrence(fragment, "#2", 15, None),
            Occurrence(morning, "Planning", 20, "2026-04-10T13:00:00Z"),
            Occurrence(morning, "Planning", 99, None),
        ):
            append_event(events=events, seen=seen, occurrence=occurrence)

        self.assertEqual(finish_events(events), [
            {"start": "2026-04-13 09:00", "day": "Monday", "summary": "Planning", "duration_min": 35},
            {"start": "2026-04-13 14:00", "day": "Monday", "summary": "[OO] Break", "duration_min": 30},
        ])


class TestGoogleCalendarEvents(unittest.TestCase):
    def events_in_window(self, *events):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "calendar.json"
            path.write_text(json.dumps({"events": events}), encoding="utf-8")
            return parse_gcal_events(path, START, END)

    def test_includes_the_start_and_excludes_the_end_of_the_window(self):
        starts_at_boundary = calendar_event(START, summary="Window opens")
        ends_at_boundary = calendar_event(END, summary="Window closes")

        events = self.events_in_window(starts_at_boundary, ends_at_boundary)

        self.assertEqual([event["summary"] for event in events], ["Window opens"])

    def test_skips_entries_without_a_timed_start(self):
        no_start = {"summary": "No start"}
        all_day = {"summary": "All day", "start": {"date": "2026-04-14"}}

        self.assertEqual(self.events_in_window(no_start, all_day), [])

    def test_uses_the_default_title_when_summary_is_missing(self):
        events = self.events_in_window(calendar_event(START.replace(hour=9)))

        self.assertEqual([event["summary"] for event in events], ["(no title)"])

    def test_an_empty_event_does_not_hide_a_one_minute_event_with_the_same_title(self):
        start = START.replace(hour=9)
        empty = calendar_event(start, duration_minutes=0, summary="Check-in")
        check_in = calendar_event(start, duration_minutes=1, summary="Check-in")

        events = self.events_in_window(empty, check_in)

        self.assertEqual([event["duration_min"] for event in events], [1])

    def test_only_one_off_events_use_creation_time_to_resolve_overlaps(self):
        earlier_start = START.replace(hour=9)
        later = calendar_event(earlier_start.replace(minute=30), summary="Demo", created="2026-04-10T13:00:00Z")
        for kind, recurrence, durations in (
            ("one-off", {}, [("Review", 45), ("Demo", 30)]),
            ("recurring", {"recurringEventId": "review-series"}, [("Review", 30), ("Demo", 45)]),
        ):
            with self.subTest(kind=kind):
                earlier = calendar_event(earlier_start, summary="Review", created="2026-04-13T12:18:00Z")
                earlier.update(recurrence)

                events = self.events_in_window(earlier, later)

                self.assertEqual([(event["summary"], event["duration_min"]) for event in events], durations)


def calendar_event(start, *, duration_minutes=45, **fields):
    end = start + timedelta(minutes=duration_minutes)
    return {"start": {"dateTime": start.isoformat()}, "end": {"dateTime": end.isoformat()}, **fields}


class TestRecurrence(unittest.TestCase):
    def test_daily_rule_stops_after_the_requested_occurrences(self):
        first_start = START.replace(hour=9, minute=30)

        starts = expand_rrule(first_start, "FREQ=DAILY;COUNT=2", START, END)

        self.assertEqual(starts, [first_start, first_start + timedelta(days=1)])

    def test_daily_recurrence_includes_the_window_start_and_excludes_the_end(self):
        first_start = START.replace(hour=9)
        next_day = first_start + timedelta(days=1)

        starts = expand_rrule(first_start, "FREQ=DAILY", first_start, next_day)

        self.assertEqual(starts, [first_start])

    def test_weekly_count_includes_starts_before_the_window(self):
        monday = START.replace(hour=9)
        wednesday = monday + timedelta(days=2)
        end = END + timedelta(weeks=1)

        starts = expand_rrule(monday, "FREQ=WEEKLY;BYDAY=MO,WE;COUNT=2", wednesday, end)

        self.assertEqual(starts, [wednesday])

    def test_weekly_recurrence_skips_days_before_the_series_starts(self):
        wednesday = START.replace(hour=9) + timedelta(days=2)
        friday = wednesday + timedelta(days=2)

        starts = expand_rrule(wednesday, "FREQ=WEEKLY;BYDAY=MO,FR", START, END)

        self.assertEqual(starts, [friday])

    def test_weekly_recurrence_includes_the_final_week_before_the_cap(self):
        last_start = START + timedelta(weeks=MAX_WEEKLY_ITERATIONS)
        end = last_start + timedelta(weeks=2)

        starts = expand_rrule(START, "FREQ=WEEKLY", START, end)

        self.assertEqual(starts[-1], last_start)

    def test_weekly_recurrence_excludes_the_start_at_the_window_end(self):
        monday = START.replace(hour=9)
        friday = monday + timedelta(days=4)

        starts = expand_rrule(monday, "FREQ=WEEKLY;BYDAY=MO,WE,FR", monday, friday)

        self.assertEqual(starts, [monday, monday + timedelta(days=2)])

    def test_weekly_recurrence_keeps_appointments_before_the_next_week_overflows(self):
        first_monday = datetime(9999, 12, 20, 10)
        last_monday = datetime(9999, 12, 27, 10)

        starts = expand_rrule(first_monday, "FREQ=WEEKLY", first_monday, datetime.max)

        self.assertEqual(starts, [first_monday, last_monday])

    def test_weekly_recurrence_keeps_appointments_in_the_partial_final_week(self):
        monday = datetime(9999, 12, 27, 10)
        friday = datetime(9999, 12, 31, 10)

        starts = expand_rrule(monday, "FREQ=WEEKLY;BYDAY=MO,FR,SU", monday, datetime.max)

        self.assertEqual(starts, [monday, friday])


class TestICSEvents(unittest.TestCase):
    def events_in_window(self, *events):
        lines = ["BEGIN:VCALENDAR", "VERSION:2.0"]
        for fields in events:
            lines.extend(("BEGIN:VEVENT", *fields, "END:VEVENT"))
        lines.append("END:VCALENDAR")
        with TemporaryDirectory() as folder:
            path = Path(folder) / "person@example.com.ics"
            path.write_text("\n".join(lines), encoding="utf-8")
            return parse_ics_events(str(path), START, END)

    def test_skips_an_all_day_entry_and_an_entry_without_a_start(self):
        all_day = ("UID:holiday", "DTSTART;VALUE=DATE:20260413", "DTEND;VALUE=DATE:20260414")
        start_missing = ("UID:unscheduled", "SUMMARY:No date")

        self.assertEqual(self.events_in_window(all_day, start_missing), [])

    def test_keeps_timed_events_with_escaped_punctuation_or_no_title(self):
        titled = ("UID:review", "DTSTART:20260413T100000", "DTEND:20260413T104500", r"SUMMARY:Review\; plan")
        untitled = ("UID:reminder", "DTSTART:20260413T110000", "DTEND:20260413T114500")

        events = self.events_in_window(titled, untitled)

        self.assertEqual([event["summary"] for event in events], ["Review; plan", "(no title)"])

    def test_reads_a_timed_start_after_a_colon_inside_a_quoted_parameter(self):
        imported = (
            "UID:imported",
            'DTSTART;X-SOURCE="calendar:imported":20260413T100000',
            "DTEND:20260413T104500",
        )

        events = self.events_in_window(imported)

        self.assertEqual([event["duration_min"] for event in events], [45])

    def test_excludes_a_single_appointment_named_in_its_exdate(self):
        excluded = (
            "UID:check-in", "DTSTART:20260413T100000", "DTEND:20260413T104500", "EXDATE:20260413T100000",
        )

        self.assertEqual(self.events_in_window(excluded), [])

    def test_appointment_without_an_end_has_no_duration_to_report(self):
        no_end = ("UID:reminder", "DTSTART:20260413T100000", "SUMMARY:Reminder")

        self.assertEqual(self.events_in_window(no_end), [])

    def test_single_appointments_include_the_window_start_and_exclude_the_end(self):
        first = ("UID:first", "DTSTART:20260413T000000", "DTEND:20260413T004500", "SUMMARY:Window opens")
        last = ("UID:last", "DTSTART:20260418T000000", "DTEND:20260418T004500", "SUMMARY:Window closes")

        events = self.events_in_window(first, last)

        self.assertEqual([event["summary"] for event in events], ["Window opens"])

    def test_only_a_one_off_appointment_uses_its_created_date_for_overlap_priority(self):
        early = ("UID:review", "DTSTART:20260413T090000", "DTEND:20260413T094500", "CREATED:20260413T121800Z")
        late = ("UID:demo", "DTSTART:20260413T093000", "DTEND:20260413T101500", "CREATED:20260410T130000Z")
        cases = (
            ("one-off", early, [45, 30]),
            ("override", (*early, "RECURRENCE-ID:20260413T083000"), [30, 45]),
        )

        for case, appointment, expected in cases:
            with self.subTest(case=case):
                events = self.events_in_window(appointment, late)
                self.assertEqual([event["duration_min"] for event in events], expected)


if __name__ == "__main__":
    unittest.main(verbosity=2)

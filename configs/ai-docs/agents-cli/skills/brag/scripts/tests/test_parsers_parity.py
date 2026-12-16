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

from parse_gcal_mcp import parse_gcal_events  # noqa: E402
from parse_ics import expand_rrule, parse_ics_events  # noqa: E402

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

    def test_the_more_recently_created_one_off_event_keeps_its_duration(self):
        earlier_start = START.replace(hour=9)
        earlier = calendar_event(earlier_start, summary="Review", created="2026-04-13T12:18:00Z")
        later = calendar_event(earlier_start.replace(minute=30), summary="Demo", created="2026-04-10T13:00:00Z")

        events = self.events_in_window(earlier, later)

        self.assertEqual([(event["summary"], event["duration_min"]) for event in events], [("Review", 45), ("Demo", 30)])

    def test_a_recurring_event_does_not_use_its_series_creation_time_for_overlaps(self):
        earlier_start = START.replace(hour=9)
        earlier = calendar_event(earlier_start, summary="Review", created="2026-04-13T12:18:00Z", recurringEventId="review-series")
        later = calendar_event(earlier_start.replace(minute=30), summary="Demo", created="2026-04-10T13:00:00Z")

        events = self.events_in_window(earlier, later)

        self.assertEqual([(event["summary"], event["duration_min"]) for event in events], [("Review", 30), ("Demo", 45)])


def calendar_event(start, **fields):
    end = start + timedelta(minutes=45)
    return {"start": {"dateTime": start.isoformat()}, "end": {"dateTime": end.isoformat()}, **fields}


class TestDailyRecurrence(unittest.TestCase):
    def test_daily_rule_stops_after_the_requested_occurrences(self):
        first_start = START.replace(hour=9, minute=30)

        starts = expand_rrule(first_start, "FREQ=DAILY;COUNT=2", START, END)

        self.assertEqual(starts, [first_start, first_start + timedelta(days=1)])


if __name__ == "__main__":
    unittest.main(verbosity=2)

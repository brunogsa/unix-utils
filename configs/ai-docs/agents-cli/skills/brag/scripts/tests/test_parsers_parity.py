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


class TestDailyRecurrence(unittest.TestCase):
    def test_daily_rule_stops_after_the_requested_occurrences(self):
        first_start = START.replace(hour=9, minute=30)

        starts = expand_rrule(first_start, "FREQ=DAILY;COUNT=2", START, END)

        self.assertEqual(starts, [first_start, first_start + timedelta(days=1)])


if __name__ == "__main__":
    unittest.main(verbosity=2)

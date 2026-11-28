#!/usr/bin/env python3
"""Tests for run_modes.py - the mode tag of a code-writing run,
read from the flags its transcript shows.

Fixtures: synthetic transcript JSONL files written into
tempfile directories; nothing here reads ~/.claude.

Usage:
  python3 scripts/tests/test_run_modes.py
"""

import importlib
import json
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).parent.parent
sys.path.insert(0, str(SCRIPTS))

run_modes = importlib.import_module("run_modes")

DAY = "2026-11-20"
AUTO_SOLVE = "auto-solve"
ATTENDED = "attended"


def at(clock):
    return f"{DAY}T{clock}Z"


def typed(clock, text):
    """A message the developer typed."""
    return {
        "type": "user",
        "timestamp": at(clock),
        "message": {
            "role": "user",
            "content": [{"type": "text", "text": text}]},
    }


def said(clock, text):
    return {
        "type": "assistant",
        "timestamp": at(clock),
        "message": {
            "role": "assistant",
            "content": [{"type": "text", "text": text}]},
    }


def write_transcript(folder, records):
    path = Path(folder) / "session.jsonl"
    path.write_text(
        "".join(json.dumps(record) + "\n" for record in records))
    return path


class TestRunModes(unittest.TestCase):

    def mode_of(self, records, skill):
        with tempfile.TemporaryDirectory() as tmp:
            path = write_transcript(tmp, records)
            return run_modes.mode_of(path, skill)

    def test_should_tag_the_run_auto_solve_and_every_other_run_of_those_two_skills_attended(self):
        cases = [
            ("address-pr-comments", "--auto", AUTO_SOLVE),
            ("address-pr-comments", "--auto-solve", AUTO_SOLVE),
            ("address-pr-comments", "", ATTENDED),
            ("address-ai-comments", "--auto", AUTO_SOLVE),
            ("address-ai-comments", "", ATTENDED),
        ]
        for skill, flags, expected in cases:
            with self.subTest(skill=skill, flags=flags):
                records = [typed("10:00:00", f"/{skill} {flags}".strip())]
                self.assertEqual(self.mode_of(records, skill), expected)

    def test_should_tag_attended_a_run_a_retired_flag_stopped_before_any_work(self):
        records = [
            typed("10:00:00", "/address-pr-comments --auto-solve"),
            said("10:00:05", "--auto-solve is retired; use --auto"),
        ]
        self.assertEqual(
            self.mode_of(records, "address-pr-comments"), ATTENDED)


if __name__ == "__main__":
    unittest.main()

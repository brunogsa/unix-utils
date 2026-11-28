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


def calls_skill(clock, skill, args):
    """An assistant turn that invokes a skill through the Skill
    tool, the way a skill nests another."""
    return {
        "type": "assistant",
        "timestamp": at(clock),
        "message": {
            "role": "assistant",
            "content": [{
                "type": "tool_use", "name": "Skill",
                "id": f"toolu_{skill}",
                "input": {"skill": skill, "args": args}}]},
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

    def test_should_tag_an_auto_run_auto_solve_when_only_an_earlier_run_of_another_skill_in_the_same_session_printed_the_retired_flag_notice(self):
        records = [
            typed("10:00:00", "/quality-gate --auto-solve"),
            said("10:00:05", "--auto-solve is retired; use --auto"),
            typed("10:10:00", "/address-pr-comments --auto"),
            said("10:10:30", "Applied 3 findings"),
        ]
        later_run_span = (
            run_modes.usage_report_core.parse_ts(at("10:10:00")),
            run_modes.usage_report_core.parse_ts(at("10:20:00")))
        with tempfile.TemporaryDirectory() as tmp:
            path = write_transcript(tmp, records)
            mode = run_modes.mode_of(
                path, "address-pr-comments", span=later_run_span)
        self.assertEqual(mode, AUTO_SOLVE)

    def test_should_tag_the_nested_address_verdicts_run_auto_solve_and_give_the_implement_run_no_mode(self):
        cases = [
            # Auto-fix answer yes, then the retired flags of a
            # backfilled run.
            ("--auto", "--auto"),
            ("--auto-solve", "--no-ask"),

            # Auto-fix answer no: quality-gate reports only.
            ("--report-only", "--auto"),
            ("--report-only", "--no-ask"),
        ]
        for gate_flags, verdicts_flags in cases:
            with self.subTest(gate=gate_flags, verdicts=verdicts_flags):
                records = [
                    typed("10:00:00", "/implement"),
                    calls_skill("10:05:00", "quality-gate", gate_flags),
                    calls_skill("10:06:00", "address-verdicts", verdicts_flags),
                ]
                self.assertEqual(
                    self.mode_of(records, "address-verdicts"), AUTO_SOLVE)
                self.assertIsNone(self.mode_of(records, "implement"))

    def test_should_tag_the_developers_address_verdicts_run_auto_solve_with_auto_and_attended_without_it(self):
        cases = [
            ("/address-verdicts --auto", AUTO_SOLVE),
            ("/address-verdicts", ATTENDED),

            # A human invocation before the address-skills phase
            # ignored --no-ask.
            ("/address-verdicts --no-ask", ATTENDED),
        ]
        for text, expected in cases:
            with self.subTest(text=text):
                records = [typed("10:00:00", text)]
                self.assertEqual(
                    self.mode_of(records, "address-verdicts"), expected)

    def test_should_record_it_as_an_s1_review_skill_run_while_a_test_sdd_leg_nested_in_quality_gate_stays_part_of_quality_gates_run(self):
        standalone = [typed("10:00:00", "/test-sdd")]
        nested = [
            typed("11:00:00", "/quality-gate"),
            calls_skill("11:01:00", "test-sdd", ""),
        ]
        cases = [
            ("standalone run", standalone, ["test-sdd"]),
            ("nested leg", nested, []),
        ]
        for label, records, expected in cases:
            with self.subTest(label):
                with tempfile.TemporaryDirectory() as tmp:
                    path = write_transcript(tmp, records)
                    self.assertEqual(
                        run_modes.standalone_review_skills(path),
                        expected)


if __name__ == "__main__":
    unittest.main()

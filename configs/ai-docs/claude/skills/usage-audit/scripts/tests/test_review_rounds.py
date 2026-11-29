#!/usr/bin/env python3
"""Tests for review_rounds.py - how many review rounds a PR had,
and how many quality-gate fixes it applied.

Fixtures: review_runs.Run tuples at fixed times; nothing here
reads a transcript.

Usage:
  python3 scripts/tests/test_review_rounds.py
"""

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

SCRIPTS = Path(__file__).parent.parent
sys.path.insert(0, str(SCRIPTS))
sys.path.insert(0, str(SCRIPTS.parents[1] / "improve-from-user" / "scripts"))

learning_sources = __import__("learning_sources")

review_rounds = __import__("review_rounds")
review_runs = __import__("review_runs")
review_transcript_runs = __import__("review_transcript_runs")
parse_ts = __import__("usage_report_core").parse_ts

QUALITY_GATE = review_transcript_runs.QUALITY_GATE_SKILL
LEG_SKILL = "auto-review"


def at(clock):
    return parse_ts(f"2026-11-22T{clock}:00Z")


def quality_gate_run(start, end):
    return review_runs.Run(at(start), at(end), True, at(end), QUALITY_GATE)


def leg_run(start, end, *, is_done=True):
    return review_runs.Run(at(start), at(end), is_done, at(end), LEG_SKILL)


class CountReviewRoundsTest(unittest.TestCase):
    def test_should_count_each_quality_gate_run_on_the_PR_in_which_at_least_one_leg_finished_as_one_round(self):
        runs = [
            quality_gate_run("09:00", "09:40"), leg_run("09:05", "09:20"),
            quality_gate_run("11:00", "11:50"), leg_run("11:10", "11:30"),
            leg_run("11:35", "11:45"),
        ]

        self.assertEqual(2, review_rounds.count_review_rounds(runs))

    def test_should_not_count_a_quality_gate_run_in_which_no_leg_finished(self):
        runs = [
            quality_gate_run("09:00", "09:40"),
            leg_run("10:00", "10:20"),
        ]

        self.assertEqual(0, review_rounds.count_review_rounds(runs))

    def test_should_not_count_a_leg_that_crashed_before_its_done_marker_as_finished(self):
        runs = [
            quality_gate_run("09:00", "09:40"),
            leg_run("09:05", "09:20", is_done=False),
        ]

        self.assertEqual(0, review_rounds.count_review_rounds(runs))


def applied_record(sha, *, written_by=QUALITY_GATE, outcome="APPLIED"):
    return {"finding_id": f"finding-{sha[:7]}", "written_by": written_by,
            "outcome": outcome, "sha": sha}


FIX_SHA = "3f9c1d2e7a4b5c60718293a4b5c6d7e8f9012345"
OTHER_SHA = "a1b2c3d4e5f60718293a4b5c6d7e8f9012345678"


class CountAppliedFixesTest(unittest.TestCase):
    def test_should_count_an_applied_finding_whose_fix_commit_is_among_the_PR_s_commits(self):
        records = [applied_record(FIX_SHA)]

        self.assertEqual(
            1, review_rounds.count_applied_fixes(records, [OTHER_SHA, FIX_SHA]))

    def test_should_not_count_an_applied_finding_whose_fix_commit_is_not_among_the_PR_s_commits(self):
        records = [applied_record(FIX_SHA)]

        self.assertEqual(
            0, review_rounds.count_applied_fixes(records, [OTHER_SHA]))

    def test_should_not_count_a_record_that_is_not_an_applied_outcome_of_a_quality_gate_run(self):
        records = [
            applied_record(FIX_SHA, outcome="SKIPPED"),
            applied_record(FIX_SHA, written_by="address-pr-comments"),
        ]

        self.assertEqual(
            0, review_rounds.count_applied_fixes(records, [FIX_SHA]))

    def test_should_leave_applied_fixes_unavailable_not_zero_when_the_PR_s_commit_list_could_not_be_read(self):
        records = [applied_record(FIX_SHA)]

        self.assertIsNone(review_rounds.count_applied_fixes(records, None))


class OutcomeRecordsReaderTest(unittest.TestCase):
    def test_should_read_each_day_file_of_the_learning_folder_once_however_many_PRs_it_is_asked_for(self):
        with tempfile.TemporaryDirectory() as folder:
            (Path(folder) / "2026-11-23.jsonl").write_text(
                json.dumps(applied_record(FIX_SHA) | {
                    "pr": 7, "captured_at": "2026-11-23T10:00:00Z"}) + "\n"
                + json.dumps(applied_record(OTHER_SHA) | {
                    "pr": 8, "captured_at": "2026-11-23T10:00:00Z"}) + "\n")
            read_day_file = learning_sources.read_day_file
            reads = []

            def counting_read_day_file(day_file):
                reads.append(day_file)
                return read_day_file(day_file)

            reader = review_rounds.outcome_records_reader(folder)
            with mock.patch.object(
                    learning_sources, "read_day_file", counting_read_day_file):
                records_of_7 = reader(pr={"url": "https://github.com/o/r/pull/7"})
                records_of_8 = reader(pr={"url": "https://github.com/o/r/pull/8"})

        self.assertEqual(
            ([FIX_SHA], [OTHER_SHA], 1),
            ([r["sha"] for r in records_of_7],
             [r["sha"] for r in records_of_8], len(reads)))


if __name__ == "__main__":
    unittest.main()

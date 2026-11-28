#!/usr/bin/env python3
"""Tests for the finding counts and drop-stage trace a capture
records from a review run's verdict file, and for the report
lines that show them.

Fixtures: a quality-gate transcript and its verdict file in a
temp dir, one merged PR whose comments are injected, stores in
the same temp dir. Nothing here calls gh or reads ~/.claude.

Usage:
  ./run-tests.py <path to this file>
"""

import sys
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).parent.parent
sys.path.insert(0, str(SCRIPTS))
sys.path.insert(0, str(Path(__file__).parent))

load_script = __import__("script_loader").load_script
capture_tests = __import__("test_capture_review_measures")

report = load_script("review_measures_report", "review_measures_report.py")

CACHE_LINE_HASH = "0a33f551e4cd"


def comment_on(url, comment_id, path, cited_line):
    return {**capture_tests.human_comment(url, comment_id),
            "path": path, "cited_line": cited_line}


class ReportedFindingCountsTest(capture_tests.VerdictCaptureFixture, unittest.TestCase):
    def read_report(self):
        inputs = report.read_stores(self.stores, [self.root / "skills"])
        return report.render_report(
            inputs.records, inputs.caps, inputs.pointers, gaps=inputs.gaps)

    def test_should_make_the_run_capture_record_that_run_s_raw_confirmed_and_final_finding_counts_and_the_report_show_them_per_merged_pr_and_review_skill_when_the_capture_reads_a_review_run_s_verdict_file(self):
        self.write_verdict(capture_tests.verdict_text(
            ["Important", "Nit", "Nit", "Nit", "Nit"],
            [capture_tests.dropped_line(
                "Stale cache", "src/cache.ts", 9, "bug hunt", "0123456789ab"),
             capture_tests.dropped_line(
                 "Odd name", "src/a.ts", 3, "confirmation at 0.6", "1123456789ab"),
             capture_tests.dropped_line(
                 "Wrong type", "src/b.ts", 4, "confirmation at 0.7", "2123456789ab"),
             capture_tests.dropped_line(
                 "Unused prop", "src/c.ts", 5, "nit cap", "3123456789ab")]))

        self.capture_run(
            self.write_review_transcript(),
            [capture_tests.human_comment(f"{capture_tests.pr_url(7)}#c1")])

        [quality_gate_line] = [
            line for line in self.read_report().splitlines()
            if line.startswith("  quality-gate:")]
        self.assertIn("findings raw 9, confirmed 6, final 5", quality_gate_line)


class EscapeDropStageTraceTest(capture_tests.VerdictCaptureFixture, unittest.TestCase):
    def test_should_make_the_report_show_the_stage_that_dropped_it_when_a_captured_escape_s_pr_comment_matches_by_path_and_cited_line_content_a_dropped_line_of_a_run_of_the_same_review_skill_done_before_that_comment(self):
        pr = capture_tests.pr_url(7)
        self.write_verdict(capture_tests.verdict_text(
            ["Important"],
            [capture_tests.dropped_line(
                "Cache read skips the key check", "src/cache.ts", 9,
                "confirmation at 0.6", CACHE_LINE_HASH),
             capture_tests.dropped_line(
                 "Cache read can return stale data", "src/cache.ts", 9,
                 "nit cap", CACHE_LINE_HASH)]))

        self.capture_run(self.write_review_transcript(), [
            comment_on(f"{pr}#c1", 2001, "src/cache.ts", "cache.get(key)"),
            comment_on(f"{pr}#c2", 2002, "src/queue.ts", "queue.drain()")])

        record = self.stored_record()
        self.assertEqual(2, record["escapes"])
        self.assertEqual(1, record["escapes_dropped_by_confirmation_quality_gate"])
        self.assertEqual(1, record["escapes_dropped_by_nit_cap_quality_gate"])
        self.assertEqual(0, record["escapes_dropped_by_bug_hunt_quality_gate"])
        inputs = report.read_stores(self.stores, [self.root / "skills"])
        text = report.render_report(
            inputs.records, inputs.caps, inputs.pointers, gaps=inputs.gaps)
        [quality_gate_line] = [
            line for line in text.splitlines() if line.startswith("  quality-gate:")]
        self.assertIn(
            "escapes dropped by bug hunt 0, confirmation 1, nit cap 1",
            quality_gate_line)


if __name__ == "__main__":
    unittest.main()

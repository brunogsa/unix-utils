#!/usr/bin/env python3
"""Tests for review_run_yield.py - the extra-run yield read
from a quality-gate verdict.

Fixtures: verdict text written inline; nothing here reads a
real verdict file.

Usage:
  ./run-tests.py <path to this file>
"""

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

load_script = __import__("script_loader").load_script

review_run_yield = load_script("review_run_yield", "review_run_yield.py")


def verdict(tier, runs, *findings):
    head = f"# Verdict\n\nTier: {tier}\nRuns: {runs}\n\n## Findings\n\n"
    return head + "\n".join(findings)


FAROL = {"Important": "🔴", "Recommended": "🟡", "Nit": "🟢"}


def finding(number, severity, found_by):
    return (f"### {number}. {FAROL[severity]} [{severity}][auto-review] "
            f"`src/handler.py:10-10` ({found_by})\n\nBody text.\n")


class ReviewRunYieldTest(unittest.TestCase):
    def test_should_read_the_tier_from_the_verdicts_tier_line_and_the_run_count_from_its_runs_line(self):
        read = review_run_yield.read_verdict(verdict("High", 3))
        self.assertEqual("High", read.tier)
        self.assertEqual(3, read.runs)

    def test_should_mark_a_3_run_review_as_adding_a_unique_important_finding_when_one_reads_found_by_1_of_3_runs_run_2(self):
        text = verdict("High", 3, finding(
            4, "Important", "found by 1 of 3 runs (run 2)"))
        self.assertTrue(review_run_yield.read_verdict(text).adds_unique_important)

    def test_should_still_mark_a_unique_important_finding_from_run_2_when_its_body_opens_with_an_anchor_line(self):
        anchored = finding(4, "Important", "found by 1 of 3 runs (run 2)").replace(
            "\n\nBody text.", "\n\n**Anchor**: 3f9c2a7e1b4d6058c9e2f7a1d3b5c8e0f2a4b6d8"
            " src/handler.py:10-10 RIGHT\n\nBody text.")
        self.assertTrue(review_run_yield.read_verdict(verdict("High", 3, anchored)).adds_unique_important)

    def test_should_mark_no_unique_finding_when_the_only_found_by_1_of_3_runs_finding_names_run_1_or_the_finding_is_a_nit(self):
        run_1_only = verdict("High", 3, finding(
            4, "Important", "found by 1 of 3 runs (run 1)"))
        nit_from_run_2 = verdict("High", 3, finding(
            4, "Nit", "found by 1 of 3 runs (run 2)"))
        self.assertFalse(
            review_run_yield.read_verdict(run_1_only).adds_unique_important)
        self.assertFalse(
            review_run_yield.read_verdict(nit_from_run_2).adds_unique_important)

    def test_should_leave_a_review_out_of_the_yield_when_a_leg_failures_line_reads_leg_run_1_FAIL_although_run_2_found_an_important_finding(self):
        text = verdict("Medium", 2, finding(
            4, "Important", "found by 1 of 2 runs (run 2)")).replace(
            "## Findings",
            "refactor run 1: FAIL (timed out)\n\n## Findings")

        read = review_run_yield.read_verdict(text)

        self.assertIsNotNone(read.left_out)
        self.assertIn("run 1", read.left_out)

    def test_should_keep_a_review_in_the_yield_when_only_a_later_run_of_a_leg_failed(self):
        text = verdict("Medium", 3, finding(
            4, "Important", "found by 1 of 3 runs (run 2)")).replace(
            "## Findings",
            "refactor run 3: FAIL (timed out)\n\n## Findings")

        read = review_run_yield.read_verdict(text)

        self.assertIsNone(read.left_out)
        self.assertTrue(read.adds_unique_important)

    def test_should_leave_a_review_out_of_the_yield_and_name_its_path_when_its_verdict_file_is_gone(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "verdict_quality-gate_main_2026-11-24_12:13.md"

            read = review_run_yield.read_verdict_file(path)

        self.assertIn(str(path), read.left_out)

    def test_should_leave_a_review_out_of_the_yield_and_name_its_path_when_its_verdict_has_no_tier_or_runs_line(self):
        with tempfile.TemporaryDirectory() as folder:
            no_tier = Path(folder) / "no-tier.md"
            no_tier.write_text("# Verdict\n\nRuns: 2\n")
            no_runs = Path(folder) / "no-runs.md"
            no_runs.write_text("# Verdict\n\nTier: High\n")

            reads = [review_run_yield.read_verdict_file(path)
                     for path in (no_tier, no_runs)]

        self.assertIn(str(no_tier), reads[0].left_out)
        self.assertIn(str(no_runs), reads[1].left_out)

    def test_should_read_a_verdict_file_that_has_a_tier_and_runs_line(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "verdict.md"
            path.write_text(verdict("High", 3, finding(
                4, "Important", "found by 1 of 3 runs (run 3)")))

            read = review_run_yield.read_verdict_file(path)

        self.assertEqual(("High", 3, True, None), tuple(read))


if __name__ == "__main__":
    unittest.main()

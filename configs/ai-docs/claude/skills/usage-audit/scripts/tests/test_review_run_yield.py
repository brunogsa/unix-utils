#!/usr/bin/env python3
"""Tests for review_run_yield.py - the extra-run yield read
from a quality-gate verdict.

Fixtures: verdict text written inline; nothing here reads a
real verdict file.

Usage:
  ./run-tests.py <path to this file>
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

load_script = __import__("script_loader").load_script

review_run_yield = load_script("review_run_yield", "review_run_yield.py")


def verdict(tier, runs, *findings):
    head = f"# Verdict\n\nTier: {tier}\nRuns: {runs}\n\n## Findings\n\n"
    return head + "\n".join(findings)


def finding(number, severity, found_by):
    return (f"### {number}. [{severity}][auto-review] "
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

    def test_should_mark_no_unique_finding_when_the_only_found_by_1_of_3_runs_finding_names_run_1_or_the_finding_is_a_nit(self):
        run_1_only = verdict("High", 3, finding(
            4, "Important", "found by 1 of 3 runs (run 1)"))
        nit_from_run_2 = verdict("High", 3, finding(
            4, "Nit", "found by 1 of 3 runs (run 2)"))
        self.assertFalse(
            review_run_yield.read_verdict(run_1_only).adds_unique_important)
        self.assertFalse(
            review_run_yield.read_verdict(nit_from_run_2).adds_unique_important)


if __name__ == "__main__":
    unittest.main()

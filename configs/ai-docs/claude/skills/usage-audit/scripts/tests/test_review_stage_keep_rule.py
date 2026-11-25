#!/usr/bin/env python3
"""Tests for review_stage_keep_rule.py - the stage keep rule.

Fixtures: synthetic per-skill windows and caps; nothing here
reads a file, the clock, GitHub or ~/.claude.

Usage:
  python3 scripts/tests/test_review_stage_keep_rule.py
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

load_script = __import__("script_loader").load_script

keep_rule = load_script("review_stage_keep_rule", "review_stage_keep_rule.py")

SKILL = "auto-review"
CAPS = {SKILL: {"harness_minutes": 60}}


def _window(escapes, prs, **p90):
    return keep_rule.SkillWindow(escapes=escapes, prs=prs, p90=p90)


def _judge(before, after, caps=CAPS):
    return keep_rule.judge_stage(
        before={SKILL: before}, after={SKILL: after}, caps=caps
    )


class StageKeepTest(unittest.TestCase):
    def test_should_make_the_stage_be_kept_when_s1s_report_shows_a_stages_escape_rate_not_higher_than_before_and_every_cap_of_every_review_skill_it_changes_holding(self):
        before = _window(4, 100, harness_minutes=50)
        after = _window(3, 100, harness_minutes=55)

        self.assertEqual(_judge(before, after), keep_rule.KEPT)

    def test_should_revert_the_stage_when_its_escape_rate_after_is_higher_than_before_even_though_every_cap_holds(self):
        before = _window(3, 100, harness_minutes=50)
        after = _window(4, 100, harness_minutes=50)

        self.assertEqual(_judge(before, after), keep_rule.REVERTED)

    def test_should_compare_escape_rates_unrounded_so_two_rates_in_the_same_whole_percent_still_revert_the_stage(self):
        # 13% before and 13.33% after: both show as 13%.
        before = _window(13, 100, harness_minutes=50)
        after = _window(4, 30, harness_minutes=50)

        self.assertEqual(_judge(before, after), keep_rule.REVERTED)


class CapHoldsTest(unittest.TestCase):
    def test_should_make_that_cap_hold_when_a_stages_after_month_90th_percentile_run_equals_a_cap(self):
        before = _window(3, 100, harness_minutes=50)
        after = _window(3, 100, harness_minutes=60)

        self.assertEqual(_judge(before, after), keep_rule.KEPT)

    def test_should_treat_an_unrounded_60_4_minutes_as_over_a_60_minute_cap_even_though_it_shows_as_60(self):
        before = _window(3, 100, harness_minutes=50)
        after = _window(3, 100, harness_minutes=60.4)

        self.assertEqual(_judge(before, after), keep_rule.REVERTED)


if __name__ == "__main__":
    unittest.main()

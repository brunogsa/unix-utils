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
CAPS = {SKILL: {"developer_minutes": 30, "harness_minutes": 60}}


def _window(escapes, prs, **p90):
    p90.setdefault("developer_minutes", 10)
    return keep_rule.SkillWindow(escapes=escapes, prs=prs, p90=p90)


def _judge(before, after, caps=CAPS, raises=None, exempt=()):
    return keep_rule.judge_stage(
        before={SKILL: before},
        after={SKILL: after},
        caps=caps,
        raises=raises,
        exempt=exempt,
    )


class StageKeepTest(unittest.TestCase):
    def test_should_make_the_stage_be_kept_when_s1s_report_shows_a_stages_escape_rate_not_higher_than_before_and_every_cap_of_every_review_skill_it_changes_holding(self):
        before = _window(4, 100, harness_minutes=50)
        after = _window(3, 100, harness_minutes=55)

        self.assertEqual(_judge(before, after), keep_rule.KEPT)

    def test_should_compare_escape_rates_unrounded_so_two_rates_in_the_same_whole_percent_still_revert_the_stage(self):
        # 13% before and 13.33% after: both show as 13%.
        before = _window(13, 100, harness_minutes=50)
        after = _window(4, 30, harness_minutes=50)

        self.assertEqual(_judge(before, after), keep_rule.REVERTED)


class EscapeRateHigherAfterTest(unittest.TestCase):
    def test_should_make_the_stage_fail_the_keep_rule_if_a_stages_escape_rate_is_higher_after_its_date_than_before(self):
        # Every cap holds; escapes go from 3% to 5% of PRs.
        before = _window(3, 100, harness_minutes=50)
        after = _window(5, 100, harness_minutes=50)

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


def _raise(cap, measured, **overrides):
    fields = dict(
        cap=cap,
        measured=measured,
        by_developer=True,
        own_commit=True,
        reason="the part added to the run is measured at 75 minutes",
    )
    fields.update(overrides)
    return keep_rule.CapRaise(**fields)


def _judge_with_raise(raised, after_minutes=75):
    before = _window(3, 100, harness_minutes=50)
    after = _window(3, 100, harness_minutes=after_minutes)
    return _judge(
        before, after, raises={SKILL: {"harness_minutes": raised}}
    )


class HandRaisedCapTest(unittest.TestCase):
    def test_should_make_the_stage_be_kept_when_a_cap_does_not_hold_and_the_developer_has_raised_it_by_hand_in_its_own_commit_with_a_reason(self):
        # 75 minutes against a shipped cap of 60, raised to 80.
        self.assertEqual(_judge_with_raise(_raise(80, 75)), keep_rule.KEPT)

    def test_should_keep_reverting_the_stage_when_the_raise_has_no_reason_is_bundled_with_other_changes_was_made_by_the_agent_or_is_below_the_run_time_measured_on_its_day(self):
        # The after-month 90th percentile is 65 against a raise
        # to 70, so a raise that counts keeps the stage. A raise
        # made when 75 was measured is below that measure.
        counting_raise = _raise(70, 65)
        no_raise = {
            "no reason": _raise(70, 65, reason=""),
            "bundled with other changes": _raise(70, 65, own_commit=False),
            "made by the agent": _raise(70, 65, by_developer=False),
            "below the run time measured that day": _raise(70, 75),
        }
        self.assertEqual(
            _judge_with_raise(counting_raise, after_minutes=65), keep_rule.KEPT
        )

        for name, raised in no_raise.items():
            with self.subTest(name):
                self.assertEqual(
                    _judge_with_raise(raised, after_minutes=65),
                    keep_rule.REVERTED,
                )


class MissingDollarCapTest(unittest.TestCase):
    def test_should_make_the_stage_still_be_judged_on_its_other_caps_when_a_review_skill_the_stage_changes_has_no_dollar_row_and_omits_cap_usd(self):
        # The skill declares only its minute cap, and its
        # windows carry no dollar value to fail a cap-usd.
        before = _window(3, 100, harness_minutes=50)
        cases = {
            "no dollar row": (
                _window(3, 100, harness_minutes=55),
                keep_rule.KEPT,
            ),
            "slower run": (
                _window(3, 100, harness_minutes=61),
                keep_rule.REVERTED,
            ),
            "more escapes": (
                _window(4, 100, harness_minutes=55),
                keep_rule.REVERTED,
            ),
        }

        for name, (after, expected) in cases.items():
            with self.subTest(name):
                self.assertEqual(_judge(before, after), expected)


class UnraisedCapBreachTest(unittest.TestCase):
    def test_should_make_the_stage_be_reverted_if_a_stages_after_month_90th_percentile_run_is_over_a_cap_and_the_developer_has_not_raised_it(self):
        # 75 minutes against a 60-minute cap, same escape rate.
        before = _window(3, 100, harness_minutes=50)
        after = _window(3, 100, harness_minutes=75)

        verdict = _judge(before, after, raises={})

        self.assertEqual(verdict, keep_rule.REVERTED)


class MissingReportTest(unittest.TestCase):
    def test_should_make_the_stage_fail_the_keep_rule_and_be_reverted_if_s1s_report_for_either_window_of_a_stage_is_missing(self):
        # Every cap holds and escapes drop, so only the missing
        # report can revert the stage.
        present = _window(3, 100, harness_minutes=50)
        better = _window(2, 100, harness_minutes=50)
        cases = {
            "both reports present": (present, better, keep_rule.KEPT),
            "after report missing": (present, None, keep_rule.REVERTED),
            "before report missing": (None, better, keep_rule.REVERTED),
        }

        for name, (before, after, expected) in cases.items():
            with self.subTest(name):
                self.assertEqual(_judge(before, after), expected)

    def test_should_not_treat_a_window_with_no_reviewed_prs_as_a_missing_report(self):
        before = _window(0, 0)
        after = _window(1, 30, harness_minutes=50)

        self.assertEqual(_judge(before, after), keep_rule.KEPT)


class MandatoryCapOmittedTest(unittest.TestCase):
    def test_should_make_the_stage_fail_the_keep_rule_and_be_reverted_if_a_review_skill_the_stage_changes_omits_a_cap_s1_makes_mandatory(self):
        # Escape rate and every declared cap are fine; only the
        # omitted minutes cap can revert the stage.
        before = _window(3, 100, harness_minutes=50)
        after = _window(3, 100, harness_minutes=50)
        cases = {
            "every cap declared": (CAPS, keep_rule.KEPT),
            "no developer cap": (
                {SKILL: {"harness_minutes": 60}},
                keep_rule.REVERTED,
            ),
            "no harness cap": (
                {SKILL: {"developer_minutes": 30}},
                keep_rule.REVERTED,
            ),
        }

        for name, (caps, expected) in cases.items():
            with self.subTest(name):
                self.assertEqual(_judge(before, after, caps), expected)


class ExemptSkillTest(unittest.TestCase):
    def test_should_not_revert_the_stage_for_a_missing_cap_when_the_skill_is_exempt_but_still_revert_for_a_skill_that_is_not(self):
        # The skill declares no caps at all: the mandatory-cap
        # rule alone would revert it.
        before = _window(3, 100, harness_minutes=50)
        after = _window(3, 100, harness_minutes=50)

        self.assertEqual(
            _judge(before, after, caps={}, exempt=()), keep_rule.REVERTED
        )
        self.assertEqual(
            _judge(before, after, caps={}, exempt=(SKILL,)), keep_rule.KEPT
        )


class UnjudgeableAfterWindowTest(unittest.TestCase):
    def test_should_make_the_stage_be_reverted_when_the_after_window_has_no_prs_or_no_escape_count_or_no_90th_percentile_for_a_declared_cap(self):
        # Every other guard passes: only the missing
        # after-window data can revert the stage.
        before = _window(3, 100, harness_minutes=50)
        cases = {
            "no PRs": _window(0, 0, harness_minutes=50),
            "no escape count": _window(None, 100, harness_minutes=50),
            "no 90th percentile for a declared cap": _window(3, 100),
        }

        for name, after in cases.items():
            with self.subTest(name):
                self.assertEqual(_judge(before, after), keep_rule.REVERTED)


if __name__ == "__main__":
    unittest.main()

#!/usr/bin/env python3
"""Tests for review_measures_report.py - the measures report.

Fixtures: synthetic in-memory per-PR records and caps; nothing
here reads a file, the clock, GitHub or ~/.claude.

Usage:
  python3 scripts/tests/test_review_measures_report.py
"""

import importlib.util
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).parent.parent


def _load_report():
    spec = importlib.util.spec_from_file_location(
        "review_measures_report", SCRIPTS / "review_measures_report.py"
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


report = _load_report()

PR_ID = "pr-3f9a1c"
MERGED_AT = "2026-03-02T15:00:00Z"
CAPS = {
    "auto-review": {"developer_minutes": 30, "harness_minutes": 60, "money_usd": 8},
}


def _record(runs, **overrides):
    fields = dict(
        pr_id=PR_ID,
        merged_at=MERGED_AT,
        escapes=2,
        style_suggestions=1,
        invalid_suggestions=1,
        unreviewed_code_bugs=1,
        runs=runs,
    )
    fields.update(overrides)
    return report.PrRecord(**fields)


def _run(
    skill: str = "auto-review",
    developer_minutes: float = 18,
    harness_minutes: float = 41,
    money_usd: float = 6.10,
):
    return report.SkillRun(
        skill=skill,
        developer_minutes=developer_minutes,
        harness_minutes=harness_minutes,
        money_usd=money_usd,
    )


class PerPrRowTest(unittest.TestCase):
    def test_should_show_per_merged_pr_every_measure_with_each_capped_measure_beside_its_cap(self):
        text = report.render_report([_record([_run()])], CAPS)

        self.assertIn(PR_ID, text)
        self.assertIn("escapes 2", text)
        self.assertIn("style suggestions 1", text)
        self.assertIn("invalid suggestions 1", text)
        self.assertIn("unreviewed-code bugs 1", text)
        self.assertIn("developer minutes 18 of 30", text)
        self.assertIn("harness minutes 41 of 60", text)
        self.assertIn("money $6.10 of $8", text)
        self.assertNotIn("BREACH", text)

        # The uncapped counts carry no cap and no warning.
        self.assertNotIn("style suggestions 1 of", text)
        self.assertNotIn("invalid suggestions 1 of", text)
        self.assertNotIn("unreviewed-code bugs 1 of", text)

    def test_should_show_that_measure_with_no_cap_and_flag_no_breach_where_a_skill_declares_no_cap(self):
        caps = {"auto-review": {"developer_minutes": 30, "harness_minutes": 60}}

        text = report.render_report([_record([_run(money_usd=11.37)])], caps)

        self.assertIn("money $11.37 (no cap)", text)
        self.assertNotIn("BREACH", text)

    def test_should_flag_a_breach_on_that_runs_pr_naming_the_skill_measure_value_and_cap(self):
        text = report.render_report([_record([_run(developer_minutes=42)])], CAPS)

        self.assertIn(
            f"BREACH {PR_ID}: auto-review developer minutes 42 exceeds cap 30", text
        )
        self.assertNotIn("harness minutes 41 exceeds", text)


class SeveralRunsTest(unittest.TestCase):
    def test_should_show_their_sum_and_flag_no_breach_when_several_runs_of_one_skill_on_a_pr_each_stay_under_its_cap(self):
        runs = [_run(developer_minutes=m) for m in (28, 29, 27)]

        text = report.render_report([_record(runs)], CAPS)

        self.assertIn("developer minutes 84", text)
        self.assertNotIn("developer minutes 84 of", text)
        self.assertNotIn("BREACH", text)


class CapBoundaryTest(unittest.TestCase):
    def test_should_flag_no_breach_and_it_should_flag_one_for_any_value_above_the_cap_when_a_runs_measure_equals_its_cap(self):
        at_cap = _record([_run(developer_minutes=30.0, money_usd=8.00)])
        above_minutes = _record([_run(developer_minutes=30 + 1 / 60, money_usd=1.0)])
        above_money = _record([_run(developer_minutes=1, money_usd=8.01)])

        self.assertNotIn("BREACH", report.render_report([at_cap], CAPS))

        minutes_text = report.render_report([above_minutes], CAPS)
        self.assertIn("developer minutes 31 of 30", minutes_text)
        self.assertIn("BREACH", minutes_text)
        self.assertIn("developer minutes", minutes_text.split("BREACH", 1)[1])

        money_text = report.render_report([above_money], CAPS)
        self.assertIn("BREACH", money_text)
        self.assertIn("money", money_text.split("BREACH", 1)[1])


class PointersTest(unittest.TestCase):
    OPAQUE_ID = "a1b2c3d4e5f6"
    URL = "https://github.com/example-owner/example-repo/pull/412"

    def _text(self, pointers):
        record = _record([_run()], pr_id=self.OPAQUE_ID, escapes=1)
        return report.render_report([record], CAPS, pointers)

    def test_should_show_that_pr_by_its_opaque_id_where_the_gitignored_pointers_file_is_missing_or_holds_no_entry_for_a_prs_id(self):
        with_entry = self._text(
            {self.OPAQUE_ID: {"id": self.OPAQUE_ID, "pr_url": self.URL}}
        )
        self.assertIn(self.URL, with_entry)

        other = {"ffffffffffff": {"id": "ffffffffffff", "pr_url": self.URL}}
        for pointers in (None, other):
            text = self._text(pointers)
            self.assertIn(f"PR {self.OPAQUE_ID} merged", text)
            self.assertIn("escapes 1", text)
            self.assertNotIn(self.URL, text)


class EscapeRateTest(unittest.TestCase):
    def _rate_text(self, escapes_per_pr):
        records = [
            _record([_run()], pr_id=f"pr-{i}", escapes=escapes)
            for i, escapes in enumerate(escapes_per_pr)
        ]
        return report.render_report(records, CAPS)

    def test_should_round_it_half_up_to_an_integer_when_a_rates_percent_is_not_whole(self):
        self.assertIn("2/3 (67%)", self._rate_text([1, 1, 0]))

        # 12.5 rounds to 13; Python's round() would give 12.
        self.assertIn("1/8 (13%)", self._rate_text([1, 0, 0, 0, 0, 0, 0, 0]))

    def test_should_show_n_a_when_no_pr_is_linked_to_a_run_of_the_skill(self):
        self.assertIn("auto-review: 0/0 (n/a)", self._rate_text([]))


if __name__ == "__main__":
    unittest.main()

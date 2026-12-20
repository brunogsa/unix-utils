"""Tests for code_writing_report.py, the code-writing report.

Fixtures: synthetic in-memory runs, defect counts and caps.
Nothing here reads a file, the clock, GitHub or ~/.claude.
"""

import sys
import unittest
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

load_script = __import__("script_loader").load_script

sys.path.insert(0, str(Path(__file__).parent.parent))

report = load_script("code_writing_report", "code_writing_report.py")

PR_COMMENTS_CAPS = {
    "developer_minutes": 30, "harness_minutes": 60, "money_usd": 5}
TO_SPEC_CAPS = {
    "developer_minutes": 20, "harness_minutes": 40, "money_usd": 8}


def _run(run_id, skill, mode, lines, minutes, money):
    return report.CodeRun(
        run_id=run_id, skill=skill, mode=mode,
        developer_minutes=minutes[0], harness_minutes=minutes[1],
        money_usd=money, changed_lines=lines)


def _row(text, prefix):
    rows = [line for line in text.splitlines()
            if line.startswith(prefix)]
    assert len(rows) == 1, f"{prefix!r} rows in {text!r}"
    return rows[0]


class RenderReportTest(unittest.TestCase):
    def test_shows_defects_rate_and_caps_per_skill_and_mode(self):
        runs = [
            _run("a", "address-pr-comments", "attended", 250,
                 (12, 24), 4.0),
            _run("b", "address-pr-comments", "auto-solve", 125,
                 (3, 9), 1.5),
        ]
        text = report.render_report(
            runs, Counter({"a": 3, "b": 1}),
            {"address-pr-comments": PR_COMMENTS_CAPS})
        attended = _row(text, "  address-pr-comments attended")
        auto = _row(text, "  address-pr-comments auto-solve")
        self.assertIn("3 defects, 1.2 per 100 lines", attended)
        self.assertIn("developer minutes 12 of 30", attended)
        self.assertIn("harness minutes 24 of 60", attended)
        self.assertIn("money $4.00 of $5", attended)
        self.assertIn("1 defect, 0.8 per 100 lines", auto)
        self.assertIn("developer minutes 3 of 30", auto)

    def test_prose_run_shows_three_caps_and_no_defect_value(self):
        runs = [_run("s", "to-spec", None, None, (12, 24), 4.38)]
        text = report.render_report(
            runs, Counter(), {"to-spec": TO_SPEC_CAPS})
        row = _row(text, "  to-spec")
        self.assertIn("developer minutes 12 of 20", row)
        self.assertIn("harness minutes 24 of 40", row)
        self.assertIn("money $4.38 of $8", row)
        self.assertNotIn("defect", row)
        self.assertNotIn("per 100 lines", row)


PLAN_CAPS = {
    "to-plan": {"money_usd": 12},
    "plan-writer": {"money_usd": 9},
    "plan-editor": {"money_usd": 4},
    "plan-reviewer": {"money_usd": 2},
}
SPEC_CAPS = {
    "to-spec": {"money_usd": 8},
    "spec-writer": {"money_usd": 6},
    "spec-editor": {"money_usd": 3},
}


def _agent_run(run_id, skill, money):
    return _run(run_id, skill, None, None, (None, None), money)


def _plan_run(reviewer_money):
    group = _run("p", "to-plan", None, None, (None, None), 0.70)
    agents = [
        _agent_run("pw", "plan-writer", 7.40),
        _agent_run("pe", "plan-editor", 2.10),
        _agent_run("pr", "plan-reviewer", reviewer_money),
    ]
    return group, agents


def _spec_run():
    group = _run("s", "to-spec", None, None, (None, None), 0.90)
    agents = [
        _agent_run("sw", "spec-writer", 4.10),
        _agent_run("se", "spec-editor", 1.30),
        _agent_run("sr", "spec-reviewer", 0.80),
    ]
    return group, agents


class GroupCapTest(unittest.TestCase):
    def test_flags_a_to_plan_run_over_its_group_cap_with_the_reviewer_counted(
            self):
        group, agents = _plan_run(1.90)
        text = report.render_report(
            [group], Counter(), PLAN_CAPS, {"p": agents})
        self.assertIn("money $12.10 of $12", _row(text, "  to-plan"))
        self.assertIn(
            "BREACH p: to-plan money 12.1 exceeds cap 12", text)

    def test_leaves_a_to_spec_run_under_its_group_cap_unflagged(self):
        group, agents = _spec_run()
        text = report.render_report(
            [group], Counter(), SPEC_CAPS, {"s": agents})
        self.assertIn("money $7.10 of $8", _row(text, "  to-spec"))
        self.assertNotIn("BREACH", text)


class GroupWithUnbackfilledPartTest(unittest.TestCase):
    def test_keeps_the_implement_cap_and_names_the_watch_part_in_its_breach(
            self):
        implement = _run("i", "implement", None, 120, (10, 20), 3.20)
        watch = _agent_run("w", "watch-pr", 2.40)
        text = report.render_report(
            [implement], Counter(), {"implement": {"money_usd": 5}},
            {"i": [watch]})
        self.assertIn("money $5.60 of $5", _row(text, "  implement"))
        self.assertIn("money $2.40 (no cap)", _row(text, "  watch-pr"))
        self.assertIn(
            "BREACH i: implement money 5.6 exceeds cap 5"
            " (nested money: watch-pr $2.40)", text)


class AgentCapTest(unittest.TestCase):
    def test_shows_each_agent_against_its_own_cap_where_it_has_one(self):
        group, agents = _spec_run()
        text = report.render_report(
            [group], Counter(), SPEC_CAPS, {"s": agents})
        self.assertIn("money $4.10 of $6", _row(text, "  spec-writer"))
        self.assertIn("money $1.30 of $3", _row(text, "  spec-editor"))
        self.assertIn("money $0.80 (no cap)",
                      _row(text, "  spec-reviewer"))

    def test_flags_an_agent_run_over_its_own_cap_naming_the_agent(self):
        group, agents = _plan_run(2.30)
        text = report.render_report(
            [group], Counter(), PLAN_CAPS, {"p": agents})
        self.assertIn("money $2.30 of $2", _row(text, "  plan-reviewer"))
        self.assertIn(
            "BREACH p: plan-reviewer money 2.3 exceeds cap 2", text)
        self.assertNotIn("BREACH p: plan-writer", text)


class NestedAddressPrCommentsCapTest(unittest.TestCase):
    def _nested_report(self, harness_minutes, money):
        watch = _agent_run("w", "watch-pr", 1.00)
        nested = _run("n", "address-pr-comments", "attended", 40,
                      (3, harness_minutes), money)
        caps = {"address-pr-comments": {
            "harness_minutes": 55, "money_usd": 6}}
        return report.render_report(
            [watch], Counter(), caps, {"w": [nested]})

    def test_checks_the_nested_run_against_the_one_address_pr_comments_cap(
            self):
        text = self._nested_report(10, 2.10)
        rows = [line for line in text.splitlines()
                if "address-pr-comments" in line]
        self.assertEqual(1, len(rows), text)
        self.assertIn("money $2.10 of $6", rows[0])
        self.assertNotIn("BREACH", text)

    def test_leaves_a_slow_nested_run_unflagged_and_shows_its_minutes_on_its_own_row(
            self):
        text = self._nested_report(40, 2.10)
        row = _row(text, "  address-pr-comments attended")
        self.assertIn("harness minutes 40 of 55", row)
        self.assertNotIn("BREACH", text)


class UnavailableSkipsTest(unittest.TestCase):
    def test_shows_skips_from_before_the_invalid_marker_unavailable_and_never_counts_them(
            self):
        implement = _run("i", "implement", None, 100, (5, 10), 2.0)
        verdicts = _run("v", "address-verdicts", "attended", 50,
                        (1, 2), 0.5)._replace(unavailable_skips=2)
        text = report.render_report(
            [implement], Counter({"i": 1, "v": 0}), {},
            {"i": [verdicts]})
        self.assertIn(
            "2 skipped findings unavailable",
            _row(text, "  address-verdicts attended"))
        row = _row(text, "  implement")
        self.assertIn("1 defect, 1.0 per 100 lines", row)
        self.assertNotIn("skipped", row)
        self.assertNotIn("3 defects", text)


class UnknownModeTest(unittest.TestCase):
    def test_shows_a_run_whose_mode_cannot_be_read_under_mode_unknown(
            self):
        runs = [
            _run("a", "address-pr-comments", "attended", 100,
                 (1, 2), 1.0),
            _run("b", "address-pr-comments", "auto-solve", 100,
                 (1, 2), 1.0),
            _run("u", "address-pr-comments", None, 100, (3, 4), 2.0),
        ]
        text = report.render_report(
            runs, Counter({"a": 1, "b": 1, "u": 4}), {})
        unknown = _row(text, "  address-pr-comments mode unknown")
        self.assertIn("4 defects, 4.0 per 100 lines", unknown)
        self.assertIn("money $2.00", unknown)
        for prefix in ("  address-pr-comments attended",
                       "  address-pr-comments auto-solve"):
            self.assertIn("1 defect, 1.0 per 100 lines",
                          _row(text, prefix))

    def test_leaves_a_skill_that_has_no_mode_without_a_mode_label(self):
        runs = [_run("i", "implement", None, 100, (1, 2), 1.0)]
        text = report.render_report(runs, Counter(), {})
        self.assertNotIn("mode unknown", text)


class AddressVerdictsModeTest(unittest.TestCase):
    def test_shows_auto_solve_rows_apart_from_attended_rows(self):
        runs = [
            _run("a", "address-verdicts", "attended", 160,
                 (5, 10), 2.0),
            _run("b", "address-verdicts", "auto-solve", 50,
                 (1, 2), 0.5),
        ]
        text = report.render_report(
            runs, Counter({"a": 2, "b": 1}), {})
        attended = _row(text, "  address-verdicts attended")
        auto = _row(text, "  address-verdicts auto-solve")
        self.assertIn("2 defects, 1.3 per 100 lines", attended)
        self.assertIn("1 defect, 2.0 per 100 lines", auto)


class InlineMoneyTest(unittest.TestCase):
    def test_shows_money_as_measured_with_the_inline_limit_beside_it(self):
        gate = _run("g", "quality-gate", None, None, (None, None), 3.40)
        text = report.render_report(
            [gate._replace(inline=True)], Counter(), {})
        row = _row(text, "  quality-gate")
        self.assertIn("money $3.40", row)
        self.assertIn("run inline, money not reliably isolated", row)

    def test_leaves_an_isolated_run_without_the_inline_note(self):
        gate = _run("g", "quality-gate", None, None, (None, None), 3.40)
        text = report.render_report([gate], Counter(), {})
        self.assertNotIn("inline", _row(text, "  quality-gate"))


class RateTest(unittest.TestCase):
    def test_shows_raw_count_and_rate_n_a_for_a_run_with_no_changed_line(
            self):
        runs = [_run("v", "address-verdicts", "attended", 0,
                     (1, 2), 0.5)]
        text = report.render_report(runs, Counter(), {})
        row = _row(text, "  address-verdicts attended")
        self.assertIn("0 defects, n/a per 100 lines", row)
        self.assertNotIn("0.0", row)

    def test_divides_total_defects_by_total_changed_lines_across_runs(
            self):
        runs = [
            _run("a", "implement", None, 4, (1, 2), 1.0),
            _run("b", "implement", None, 396, (1, 2), 1.0),
        ]
        text = report.render_report(
            runs, Counter({"a": 1, "b": 2}), {})
        row = _row(text, "  implement")
        self.assertIn("3 defects, 0.8 per 100 lines", row)
        self.assertNotIn("12.8", row)


class RateRoundingTest(unittest.TestCase):
    def test_rounds_a_rate_to_one_decimal_half_up(self):
        third = [_run("t", "implement", None, 3, (1, 2), 1.0)]
        tie = [_run("p", "address-pr-comments", "attended", 160,
                    (1, 2), 1.0)]
        text = report.render_report(
            third + tie, Counter({"t": 1, "p": 2}), {})
        self.assertIn("1 defect, 33.3 per 100 lines",
                      _row(text, "  implement"))
        tie_row = _row(text, "  address-pr-comments attended")
        self.assertIn("2 defects, 1.3 per 100 lines", tie_row)
        self.assertNotIn("1.2 per", tie_row)


class NoPrTest(unittest.TestCase):
    def test_shows_no_pr_without_defects_and_still_checks_the_caps_of_a_run_whose_pr_closed_unmerged_or_went_straight_to_the_default_branch(
            self):
        unmerged = _run("u", "implement", None, 80, (10, 20), 6.50)
        direct = _run("d", "address-pr-comments", "attended", 60,
                      (5, 10), 1.00)
        text = report.render_report(
            [unmerged._replace(pr_state=report.PR_NONE),
             direct._replace(pr_state=report.PR_NONE)],
            Counter({"u": 3, "d": 2}),
            {"implement": {"money_usd": 5},
             "address-pr-comments": PR_COMMENTS_CAPS})
        for prefix in ("  implement", "  address-pr-comments attended"):
            row = _row(text, prefix)
            self.assertIn("no PR - defects not counted", row)
            self.assertNotIn("per 100 lines", row)
            self.assertNotRegex(row, r"\d defects?\b")
        self.assertIn(
            "money $6.50 of $5", _row(text, "  implement"))
        self.assertIn(
            "money $1.00 of $5",
            _row(text, "  address-pr-comments attended"))
        self.assertIn("BREACH u: implement money 6.5 exceeds cap 5", text)


class BackfillLinesTest(unittest.TestCase):
    def test_shows_90th_percentile_run_count_and_defects(self):
        brainstorm = [
            _run(f"b{n}", "brainstorm-how", None, None,
                 (n * 10, n * 20), float(n))
            for n in (3, 1, 7, 5, 2, 6, 4)]
        implement = [
            _run(f"i{n}", "implement", None, 100 * n,
                 (n * 4.5, n * 9), n * 2.5)
            for n in (9, 2, 8, 1, 7, 3, 6, 4, 5)]
        text = report.backfill_lines(
            brainstorm + implement, Counter({"i9": 2, "i2": 1}))
        text = "\n".join(text)
        prose = _row(text, "  brainstorm-how")
        self.assertIn("7 runs", prose)
        self.assertIn("no done marker", prose)
        self.assertIn("money p90 $7.00", prose)
        self.assertIn("developer minutes p90 70", prose)
        self.assertIn("harness minutes p90 140", prose)
        self.assertNotIn("defect", prose)
        code = _row(text, "  implement")
        self.assertIn("9 runs", code)
        self.assertIn("no done marker", code)
        self.assertIn("money p90 $22.50", code)
        self.assertIn("developer minutes p90 41", code)
        self.assertIn("harness minutes p90 81", code)
        self.assertIn("3 defects", code)

    def test_counts_the_defects_of_the_runs_it_could_read_and_notes_the_runs_whose_pr_was_unreadable_instead_of_crashing_the_backfill(
            self):
        runs = [
            _run(f"i{n}", "implement", None, 100, (4, 9), 2.5)
            for n in (1, 2, 3)]
        text = "\n".join(report.backfill_lines(
            runs, {"i1": 2, "i2": None, "i3": 1}))
        row = _row(text, "  implement")
        self.assertIn("3 runs", row)
        self.assertIn("3 defects, 1 run defects unavailable", row)

    def test_shows_no_cap_for_each_of_the_three_caps_of_a_skill_with_no_direct_runs(
            self):
        runs = [_run("i1", "implement", None, 100, (4, 9), 2.5)]
        text = "\n".join(report.backfill_lines(
            runs, Counter(), skills=("implement", "to-plan")))
        row = _row(text, "  to-plan")
        self.assertIn("0 runs", row)
        for label in ("developer minutes", "harness minutes", "money"):
            self.assertIn(
                f"{label} no cap - 0 direct runs in the backfill", row)
        self.assertNotIn(
            "no cap - 0 direct runs", _row(text, "  implement"))

class NoIsolatedRunsCapTest(unittest.TestCase):
    def test_should_show_its_cap_usd_as_no_cap_no_isolated_runs_yet_while_address_verdicts_has_no_isolated_runs(
            self):
        runs = [
            _run("a", "address-verdicts", "attended", 100, (5, 10),
                 2.0)._replace(inline=True),
            _run("b", "address-verdicts", "attended", 100, (6, 12),
                 3.0)._replace(inline=True),
        ]
        caps = {"address-verdicts": {
            "developer_minutes": 15, "harness_minutes": 30}}
        text = report.render_report(runs, Counter(), caps)
        row = _row(text, "  address-verdicts attended")
        self.assertIn("cap-usd no cap - no isolated runs yet", row)
        self.assertIn("developer minutes 11", row)
        self.assertIn("harness minutes 22", row)

    def test_should_leave_the_cap_usd_text_off_once_an_isolated_run_exists(
            self):
        runs = [
            _run("a", "address-verdicts", "attended", 100, (5, 10),
                 2.0)._replace(inline=True),
            _run("b", "address-verdicts", "attended", 100, (6, 12),
                 3.0),
        ]
        text = report.render_report(runs, Counter(), {})
        self.assertNotIn("no isolated runs yet", text)


class PartiallyReadPrsTest(unittest.TestCase):
    def test_should_keep_the_prs_already_read_and_mark_the_rest_unavailable_if_the_capture_reads_some_prs_from_github_and_fails_on_others(
            self):
        runs = [
            _run("a", "implement", None, 100, (5, 10), 2.0),
            _run("b", "implement", None, 100, (5, 10), 2.0),
            _run("c", "implement", None, 100, (5, 10), 2.0),
        ]
        text = report.render_report(
            runs, {"a": 2, "b": 1, "c": None}, {})
        row = _row(text, "  implement")
        self.assertIn("3 defects, 1.5 per 100 lines", row)
        self.assertIn("1 run defects unavailable", row)

    def test_should_read_a_skill_whose_every_pr_failed_as_unavailable_never_0(
            self):
        runs = [_run("c", "implement", None, 100, (5, 10), 2.0)]
        text = report.render_report(runs, {"c": None}, {})
        row = _row(text, "  implement")
        self.assertIn("defects unavailable", row)
        self.assertNotIn("0 defects", row)


if __name__ == "__main__":
    unittest.main()

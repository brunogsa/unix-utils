#!/usr/bin/env python3
"""Tests for review_measures_report.py - the measures report.

Fixtures: synthetic in-memory per-PR records and caps; nothing
here reads a file, the clock, GitHub or ~/.claude.

Usage:
  python3 scripts/tests/test_review_measures_report.py
"""

import importlib.util
import json
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

SCRIPTS_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SCRIPTS_DIR))

report = importlib.import_module("review_measures_report")
keep_rule = importlib.import_module("review_stage_keep_rule")

PR_ID = "pr-3f9a1c"
MERGED_AT = "2026-03-02T15:00:00Z"
RUN_END = "2026-03-02T10:00:00Z"
CHANGE_DATE = "2026-12-01"
CAPS = {
    "auto-review": {"developer_minutes": 30, "harness_minutes": 60, "money_usd": 8},
}
STAGE_SKILL_CAPS = {"developer_minutes": 30, "harness_minutes": 60}


def _record(runs, **overrides):
    fields: dict[str, Any] = dict(
        pr_id=PR_ID,
        merged_at=MERGED_AT,
        escapes=2,
        style_suggestions=1,
        invalid_suggestions=1,
        unreviewed_code_bugs=1,
        runs=runs,
    )
    fields.update(overrides)
    if "skill_escapes" not in fields:
        fields["skill_escapes"] = {"auto-review": [RUN_END] * fields["escapes"]}
    return report.PrRecord(**fields)


def _clean_record(ended_at, pr_id, skill="auto-review", harness_minutes=40):
    return _record(
        [_run(skill, harness_minutes=harness_minutes, ended_at=ended_at)],
        pr_id=pr_id,
        escapes=0,
        skill_escapes={skill: []},
    )


def _run(
    skill: str = "auto-review",
    developer_minutes: float = 18,
    harness_minutes: float = 41,
    money_usd: float = 6.10,
    ended_at: str = RUN_END,
):
    return report.SkillRun(
        skill=skill,
        developer_minutes=developer_minutes,
        harness_minutes=harness_minutes,
        money_usd=money_usd,
        ended_at=ended_at,
    )


class PerPrRowTest(unittest.TestCase):
    def test_should_show_per_merged_pr_the_escapes_style_suggestions_invalid_suggestions_unreviewed_code_bugs_developer_minutes_harness_minutes_and_money_each_capped_measure_beside_its_cap_when_the_report_runs(self):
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

    def test_should_show_that_measures_value_with_no_cap_and_flag_no_breach_where_a_skill_declares_no_cap_for_a_measure(self):
        caps = {"auto-review": STAGE_SKILL_CAPS}

        text = report.render_report([_record([_run(money_usd=11.37)])], caps)

        self.assertIn("money $11.37 (no cap)", text)
        self.assertNotIn("BREACH", text)

    def test_should_flag_a_breach_on_that_runs_pr_naming_the_skill_the_measure_the_value_and_the_cap_if_a_skill_runs_measure_exceeds_its_cap(self):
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
    def test_should_flag_no_breach_when_a_runs_measure_equals_its_cap(self):
        at_cap = _record([_run(developer_minutes=30.0, money_usd=8.00)])

        self.assertNotIn("BREACH", report.render_report([at_cap], CAPS))

    def test_should_flag_a_breach_naming_the_measure_when_a_runs_minutes_is_above_its_cap(self):
        above_minutes = _record([_run(developer_minutes=30 + 1 / 60, money_usd=1.0)])

        minutes_text = report.render_report([above_minutes], CAPS)

        self.assertIn("developer minutes 31 of 30", minutes_text)
        self.assertIn("BREACH", minutes_text)
        self.assertIn("developer minutes", minutes_text.split("BREACH", 1)[1])

    def test_should_flag_a_breach_naming_the_measure_when_a_runs_money_is_above_its_cap(self):
        above_money = _record([_run(developer_minutes=1, money_usd=8.01)])

        money_text = report.render_report([above_money], CAPS)

        self.assertIn("BREACH", money_text)
        self.assertIn("money", money_text.split("BREACH", 1)[1])


class PointersTest(unittest.TestCase):
    OPAQUE_ID = "a1b2c3d4e5f6"
    URL = "https://github.com/example-owner/example-repo/pull/412"

    def _text(self, pointers):
        record = _record([_run()], pr_id=self.OPAQUE_ID, escapes=1)
        return report.render_report([record], CAPS, pointers)

    def test_should_show_that_pr_by_its_url_where_the_pointers_file_holds_an_entry_for_a_prs_id(self):
        with_entry = self._text(
            {self.OPAQUE_ID: {"id": self.OPAQUE_ID, "pr_url": self.URL}}
        )

        self.assertIn(self.URL, with_entry)

    def test_should_show_that_pr_by_its_opaque_id_where_the_gitignored_pointers_file_is_missing_or_holds_no_entry_for_a_prs_id(self):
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

    def test_should_round_it_to_an_integer_when_a_rates_percent_is_not_whole(self):
        self.assertIn("2/3 (67%)", self._rate_text([1, 1, 0]))

    def test_should_round_it_half_up_when_a_rates_percent_ends_in_one_half(self):
        # 12.5 rounds to 13; Python's round() would give 12.
        self.assertIn("1/8 (13%)", self._rate_text([1, 0, 0, 0, 0, 0, 0, 0]))

    def test_should_show_n_a_when_no_pr_is_linked_to_a_run_of_the_skill(self):
        self.assertIn("auto-review: 0/0 (n/a)", self._rate_text([]))


class ChangeDateSplitTest(unittest.TestCase):
    BEFORE_END = "2026-11-15T12:00:00Z"
    AFTER_END = "2026-12-10T12:00:00Z"

    # Ends at 01:00 UTC on 2026-12-01, so it is after.
    OFFSET_END = "2026-11-30T22:00:00-03:00"

    def _records(self, minutes_and_ends, escape_count):
        records = []
        for i, (minutes, ended_at) in enumerate(minutes_and_ends):
            escaped = [ended_at] if i < escape_count else []
            records.append(
                _record(
                    [_run(developer_minutes=minutes, ended_at=ended_at)],
                    pr_id=f"pr-{ended_at}-{i}",
                    escapes=len(escaped),
                    skill_escapes={"auto-review": escaped},
                )
            )
        return records

    def test_should_split_each_review_skills_prs_by_the_end_date_of_the_run_that_decides_each_catchs_side_and_show_the_escape_rate_and_each_capped_measures_50th_and_90th_percentiles_before_and_after_that_date_when_the_report_is_given_a_reviewer_change_date(self):
        before = [(10, self.BEFORE_END)] * 20 + [(25, self.BEFORE_END)] * 10
        after = (
            [(5, self.AFTER_END)] * 14
            + [(5, self.OFFSET_END)]
            + [(20, self.AFTER_END)] * 10
        )
        records = self._records(before, 10) + self._records(after, 3)

        text = report.render_report(records, CAPS, change_date=CHANGE_DATE)

        before_line = next(
            line for line in text.splitlines() if "before 2026-12-01" in line
        )
        after_line = next(
            line for line in text.splitlines() if "on or after 2026-12-01" in line
        )
        self.assertIn("escape rate 10/30 (33%)", before_line)
        self.assertIn("developer minutes p50 10, p90 25 (cap 30)", before_line)
        self.assertIn("escape rate 3/25 (12%)", after_line)
        self.assertIn("developer minutes p50 5, p90 20 (cap 30)", after_line)

    def test_should_show_n_a_for_a_period_with_no_pr_linked_to_a_run_of_the_skill(self):
        records = self._records([(10, self.BEFORE_END)], 0)

        text = report.render_report(records, CAPS, change_date=CHANGE_DATE)

        self.assertIn(
            "auto-review on or after 2026-12-01: escape rate 0/0 (n/a)", text
        )

    def test_should_put_the_pr_in_the_before_period_when_a_prs_review_run_ends_before_a_reviewer_change_date_and_the_pr_merges_after_it(self):
        run_end = "2026-11-29T12:00:00Z"
        record = _record(
            [_run(ended_at=run_end)],
            merged_at="2026-12-03T12:00:00Z",
            escapes=1,
            skill_escapes={"auto-review": [run_end]},
        )

        text = report.render_report([record], CAPS, change_date=CHANGE_DATE)

        self.assertIn(
            "auto-review before 2026-12-01: escape rate 1/1 (100%)", text
        )
        self.assertIn(
            "auto-review on or after 2026-12-01: escape rate 0/0 (n/a)", text
        )

    def test_should_count_the_pr_in_both_periods_denominators_when_a_pr_has_runs_of_one_skill_ending_in_both_periods(self):
        record = _record(
            [
                _run(ended_at="2026-11-29T12:00:00Z"),
                _run(ended_at="2026-12-02T12:00:00Z"),
            ],
            escapes=0,
            skill_escapes={"auto-review": []},
        )

        text = report.render_report([record], CAPS, change_date=CHANGE_DATE)

        self.assertIn(
            "auto-review before 2026-12-01: escape rate 0/1 (0%)", text
        )
        self.assertIn(
            "auto-review on or after 2026-12-01: escape rate 0/1 (0%)", text
        )


class UnlinkedRunsTest(unittest.TestCase):
    def test_should_count_it_under_unlinked_runs_when_a_local_review_run_links_to_no_pr(self):
        linked = _record([_run()], escapes=0, skill_escapes={"auto-review": []})
        unlinked = [
            _run(skill="quality-gate", ended_at="2026-03-05T09:00:00Z"),
            _run(skill="auto-review", ended_at="2026-03-06T09:00:00Z"),
        ]

        text = report.render_report(
            [linked],
            CAPS,
            gaps=report.Gaps(unlinked_runs=unlinked),
            change_date=CHANGE_DATE,
        )

        self.assertIn("unlinked runs 2", text)
        self.assertEqual(text.count("PR "), 1)
        self.assertNotIn("quality-gate", text.replace("unlinked runs 2", ""))
        self.assertIn("escape rate auto-review: 0/1 (0%)", text)

    def test_should_flag_a_cap_breach_by_an_unlinked_run_under_unlinked_runs(self):
        linked = _record([_run()], escapes=0, skill_escapes={"auto-review": []})
        over_cap = _run(developer_minutes=31, ended_at="2026-03-06T09:00:00Z")
        at_cap = _run(developer_minutes=30, ended_at="2026-03-06T09:00:00Z")

        breached = report.render_report(
            [linked], CAPS, gaps=report.Gaps(unlinked_runs=[over_cap])
        )
        within = report.render_report(
            [linked], CAPS, gaps=report.Gaps(unlinked_runs=[at_cap])
        )

        breach_lines = [
            line for line in breached.splitlines() if "BREACH unlinked runs" in line
        ]
        self.assertEqual(len(breach_lines), 1)
        breach_line = breach_lines[0]
        self.assertIn("auto-review", breach_line)
        self.assertIn("developer minutes 31 exceeds cap 30", breach_line)
        self.assertEqual(breached.count("PR "), 1)
        self.assertNotIn("BREACH unlinked runs", within)


class LastSuccessTest(unittest.TestCase):
    def test_should_show_each_sources_last_success_date_and_unavailable_for_a_source_that_never_succeeded(self):
        record = _record([_run()], escapes=0, skill_escapes={"auto-review": []})
        last_success = {
            "transcripts": datetime(2026, 11, 23, 10, 0, tzinfo=timezone.utc),
            "github:owner/repo": None,
        }

        text = report.render_report(
            [record], CAPS, gaps=report.Gaps(last_success=last_success)
        )
        unmapped = report.render_report([record], CAPS)

        line = next(
            (l for l in text.splitlines() if l.startswith("last success")), ""
        )
        self.assertIn("transcripts 2026-11-23", line)
        self.assertIn("github:owner/repo unavailable", line)
        unmapped_line = next(
            (l for l in unmapped.splitlines() if l.startswith("last success")), ""
        )
        self.assertEqual(unmapped_line, "last success: unavailable")


class PreTranscriptTest(unittest.TestCase):
    OLDEST_TRANSCRIPT = "2026-10-20"

    def _pre_transcript_record(self, pr_id, min_author_date):
        return _record(
            [_run(ended_at="2026-10-15T09:00:00Z")],
            pr_id=pr_id,
            merged_at="2026-10-25T12:00:00Z",
            escapes=0,
            style_suggestions=2,
            no_review_run=3,
            session_escapes=1,
            skill_escapes={"auto-review": []},
            min_author_date=min_author_date,
        )

    def test_should_show_its_transcript_derived_values_as_unavailable_never_as_0_when_the_minimum_author_date_among_a_prs_commits_predates_the_oldest_transcript_the_backfill_read(self):
        records = [
            self._pre_transcript_record("pr-aaaa01", "2026-09-08"),
            self._pre_transcript_record("pr-bbbb02", "2026-10-14"),
        ]

        text = report.render_report(
            records,
            CAPS,
            gaps=report.Gaps(oldest_transcript=self.OLDEST_TRANSCRIPT),
        )

        for pr_id in ("pr-aaaa01", "pr-bbbb02"):
            block = text.split(f"PR {pr_id}")[1].split("\nPR ")[0]
            self.assertIn("in-session-correction escapes unavailable", block)
            self.assertIn("developer minutes unavailable", block)
            self.assertIn("harness minutes unavailable", block)
            self.assertIn("money unavailable", block)
            self.assertIn("no review run 3", block)
            self.assertIn("style suggestions 2", block)
        self.assertIn("escape rate auto-review: 0/2 (0%)", text)


class InvalidMarkerTest(unittest.TestCase):
    SHIP_DATE = "2026-12-01"

    def _block(self, text, pr_id):
        return text.split(f"PR {pr_id}")[1].split("\nPR ")[0]

    def test_should_show_its_invalid_suggestions_as_unavailable_never_as_0_while_a_pr_has_an_ai_finding_handled_before_s1s_invalid_marker_shipped(self):
        records = [
            _record(
                [_run()],
                pr_id="pr-early01",
                merged_at="2026-11-25T12:00:00Z",
                invalid_suggestions=0,
                first_handled_date="2026-11-24",
            ),
            _record(
                [_run()],
                pr_id="pr-cross02",
                merged_at="2026-12-05T12:00:00Z",
                invalid_suggestions=0,
                first_handled_date="2026-11-28",
            ),
            _record(
                [_run()],
                pr_id="pr-later03",
                merged_at="2026-12-05T12:00:00Z",
                invalid_suggestions=0,
                first_handled_date="2026-12-03",
            ),
        ]

        text = report.render_report(
            records, CAPS, gaps=report.Gaps(invalid_ship_date=self.SHIP_DATE)
        )

        self.assertIn(
            "invalid suggestions unavailable", self._block(text, "pr-early01")
        )
        self.assertIn(
            "invalid suggestions unavailable", self._block(text, "pr-cross02")
        )
        self.assertIn("invalid suggestions 0", self._block(text, "pr-later03"))


class BackfilledReviewTest(unittest.TestCase):
    SUBMITTED_AT = "2026-09-10T14:00:00Z"

    def test_should_show_its_minutes_and_money_as_unavailable_and_key_its_period_on_the_submit_time_when_a_backfilled_pr_review_review_has_no_transcript(self):
        run = report.SkillRun(
            skill="pr-review",
            developer_minutes=None,
            harness_minutes=None,
            money_usd=None,
            submitted_at=self.SUBMITTED_AT,
        )
        record = _record(
            [run],
            escapes=1,
            skill_escapes={"pr-review": [self.SUBMITTED_AT]},
        )

        text = report.render_report(
            [record], CAPS, change_date="2026-09-15"
        )

        block = text.split(f"PR {PR_ID}")[1].split("\nescape rate")[0]
        self.assertIn("pr-review: developer minutes unavailable", block)
        self.assertIn("harness minutes unavailable", block)
        self.assertIn("money unavailable", block)
        self.assertIn(
            "pr-review before 2026-09-15: escape rate 1/1 (100%)", text
        )
        self.assertIn(
            "pr-review on or after 2026-09-15: escape rate 0/0 (n/a)", text
        )


class LostRecordTest(unittest.TestCase):
    LOST_ID = "f6e5d4c3b2a1"
    REVIEW_END = "2026-10-01T10:00:00Z"

    def _lost_record(self):
        return _record(
            [
                _run(skill="auto-review", ended_at=self.REVIEW_END),
                _run(skill="pr-review", ended_at=self.REVIEW_END),
            ],
            pr_id=self.LOST_ID,
            escapes=1,
            style_suggestions=2,
            invalid_suggestions=0,
            unreviewed_code_bugs=0,
            no_review_run=0,
            session_escapes=0,
            skill_escapes={
                "auto-review": [],
                "pr-review": [self.REVIEW_END],
            },
            lost=True,
        )

    def _intact_record(self):
        return _record(
            [
                _run(skill="auto-review", ended_at=self.REVIEW_END),
                _run(skill="pr-review", ended_at=self.REVIEW_END),
            ],
            pr_id="0a1b2c3d4e5f",
            escapes=0,
            session_escapes=0,
            no_review_run=0,
            skill_escapes={"auto-review": [], "pr-review": []},
        )

    def test_should_show_its_transcript_derived_values_as_unavailable_and_keep_it_under_lost_records_after_the_refetch_if_a_prs_record_in_the_counts_file_is_lost_after_its_transcripts_expired(self):
        text = report.render_report(
            [self._lost_record(), self._intact_record()], CAPS
        )

        lost_block = text.split(f"PR {self.LOST_ID}")[1].split("\nPR ")[0]
        for measure in (
            "developer minutes",
            "harness minutes",
            "money",
            "in-session-correction escapes",
            "invalid suggestions",
            "unreviewed-code bugs",
            "no review run",
        ):
            self.assertIn(f"{measure} unavailable", lost_block)
        self.assertIn("escapes 1,", lost_block)
        self.assertIn("style suggestions 2", lost_block)
        self.assertIn("escape rate auto-review: unavailable", text)
        self.assertIn("escape rate pr-review: 1/2 (50%)", text)
        lost_line = next(
            line for line in text.splitlines() if line.startswith("lost records")
        )
        self.assertIn(self.LOST_ID, lost_line)
        self.assertNotIn("0a1b2c3d4e5f", lost_line)


def _load_capture():
    spec = importlib.util.spec_from_file_location(
        "capture_review_measures", SCRIPTS_DIR / "capture-review-measures.py"
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class StoreReaderTest(unittest.TestCase):
    PR_URL = "https://github.com/owner/repo/pull/41"
    STORED_ID = "3f9a1c2b4d5e"

    def _write_stores(
        self, folder: Path, counts_extra=None, run_extra=None
    ):
        counts_path = folder / "review-counts.json"
        pointers_folder = folder / "pointers"
        run_values_folder = folder / "run-values"
        for made in (pointers_folder, run_values_folder):
            made.mkdir()
        counts_path.write_text(
            json.dumps(
                {
                    self.STORED_ID: {
                        "escapes": 1,
                        "no_review_run": 0,
                        "merged_at": MERGED_AT,
                        "lost": False,
                        "repo": "owner/repo",
                        **(counts_extra or {}),
                    }
                }
            )
        )
        (pointers_folder / "pointers.jsonl").write_text(
            json.dumps({"id": self.STORED_ID, "pr_url": self.PR_URL}) + "\n"
        )
        (run_values_folder / "run-values.json").write_text(
            json.dumps(
                {
                    self.PR_URL: {
                        "session-1.jsonl:auto-review": {
                            "skill": "auto-review",
                            "start": "2026-03-02T09:00:00Z",
                            "end": datetime(
                                2026, 3, 2, 10, 0, tzinfo=timezone.utc
                            ).timestamp(),
                            "developer_minutes": 12,
                            "harness_minutes": 41,
                            **(run_extra or {}),
                        }
                    }
                }
            )
        )
        skills = folder / "skills" / "auto-review"
        skills.mkdir(parents=True)
        (skills / "SKILL.md").write_text(
            "---\nname: auto-review\ncap-developer-minutes: 30\n"
            "cap-developer-minutes-runs: 1\n---\n"
        )
        return _load_capture().Stores(
            counts_path=counts_path,
            pointers_folder=pointers_folder,
            run_values_folder=run_values_folder,
        )

    def _render(self, stores, caps_root):
        inputs = report.read_stores(stores, [caps_root])
        return report.render_report(
            inputs.records, inputs.caps, inputs.pointers, gaps=inputs.gaps
        )

    def test_should_place_a_saved_run_in_the_period_before_the_change_date_when_its_end_is_stored_as_epoch_seconds(self):
        with tempfile.TemporaryDirectory() as folder:
            stores = self._write_stores(Path(folder))
            inputs = report.read_stores(stores, [Path(folder) / "skills"])

            text = report.render_report(
                inputs.records, inputs.caps, inputs.pointers,
                change_date=CHANGE_DATE, gaps=inputs.gaps,
            )

        before_line = next(
            line for line in text.splitlines()
            if line.startswith("auto-review before 2026-12-01")
        )
        self.assertIn("developer minutes p50 12", before_line)

    def test_should_read_each_runs_money_and_each_skills_escape_ends_when_the_stores_carry_them_and_keep_both_none_when_they_do_not(self):
        escape_end = "2026-03-02T10:00:00Z"
        with tempfile.TemporaryDirectory() as folder:
            carrying = self._write_stores(
                Path(folder),
                counts_extra={"skill_escapes": {"auto-review": [escape_end]}},
                run_extra={"money_usd": 4.5},
            )
            with_keys = report.read_stores(carrying, [Path(folder) / "skills"])
        with tempfile.TemporaryDirectory() as folder:
            bare = self._write_stores(Path(folder))
            without_keys = report.read_stores(bare, [Path(folder) / "skills"])

        self.assertEqual(
            with_keys.records[0].skill_escapes, {"auto-review": [escape_end]}
        )
        self.assertEqual(with_keys.records[0].runs[0].money_usd, 4.5)
        self.assertIsNone(without_keys.records[0].skill_escapes)
        self.assertIsNone(without_keys.records[0].runs[0].money_usd)

    def _money_text(self, run_extra):
        with tempfile.TemporaryDirectory() as folder:
            stores = self._write_stores(Path(folder), run_extra=run_extra)
            return self._render(stores, Path(folder) / "skills")

    def test_should_show_each_skill_s_cost_from_its_saved_runs_money(self):
        text = self._money_text({"money_usd": 4.5})

        self.assertIn("money $4.50", text)
        self.assertNotIn("money unavailable", text)

    def test_should_show_cost_as_unavailable_never_zero_when_a_saved_run_carries_no_money(self):
        text = self._money_text({"money_usd": None})

        self.assertIn("money unavailable", text)
        self.assertNotIn("money $0", text)

    def test_should_show_a_run_saved_before_the_per_run_measures_existed_as_unavailable_never_zero(self):
        text = self._money_text(None)

        self.assertIn("money unavailable", text)
        self.assertNotIn("money $0", text)

    def test_should_show_a_PR_s_saved_style_suggestions_and_bugs_in_unread_code_and_show_unavailable_for_a_PR_saved_before_those_counts_existed(self):
        with tempfile.TemporaryDirectory() as folder:
            saved = self._write_stores(
                Path(folder),
                counts_extra={"style_suggestions": 3, "unreviewed_code_bugs": 2})
            saved_text = self._render(saved, Path(folder) / "skills")
        with tempfile.TemporaryDirectory() as folder:
            older = self._write_stores(Path(folder))
            older_text = self._render(older, Path(folder) / "skills")

        self.assertIn("style suggestions 3", saved_text)
        self.assertIn("unreviewed-code bugs 2", saved_text)
        self.assertIn("style suggestions unavailable", older_text)
        self.assertIn("unreviewed-code bugs unavailable", older_text)

    def _write_outcome_records(self, folder: Path, records, name="learning"):
        learning = folder / name
        learning.mkdir()
        lines = [
            json.dumps({
                "finding_id": f"finding-{number}",
                "severity": "Important",
                "captured_at": "2026-03-02T11:00:00Z",
                **record,
            })
            for number, record in enumerate(records)
        ]
        (learning / "2026-03-02.jsonl").write_text("\n".join(lines) + "\n")
        return learning

    INVALID_OUTCOMES = [
        {"pr": 41, "outcome": "INVALID", "raised_by": "auto-review"},
        {"pr": 41, "outcome": "INVALID", "raised_by": "auto-review"},
        {"pr": 41, "outcome": "INVALID", "raised_by": "pr-review"},
        {"pr": 41, "outcome": "APPLIED", "raised_by": "auto-review"},
        {"pr": 41, "outcome": "INVALID", "raised_by": "a-teammate"},
        {"pr": 77, "outcome": "INVALID", "raised_by": "auto-review"},
    ]

    def test_should_count_each_review_skills_invalid_records_on_its_own_skill_line(self):
        with tempfile.TemporaryDirectory() as folder:
            stores = self._write_stores(Path(folder))
            learning = self._write_outcome_records(
                Path(folder), self.INVALID_OUTCOMES)
            with_records = stores._replace(learning_folder=learning)
            saved_text = self._render(with_records, Path(folder) / "skills")
            saved = report.read_stores(with_records, [Path(folder) / "skills"])

        self.assertEqual(saved.records[0].invalid_suggestions, 3)
        self.assertIn("invalid suggestions 3", saved_text)
        skill_line = next(
            line for line in saved_text.splitlines()
            if line.startswith("  auto-review:"))
        self.assertIn("invalid suggestions 2", skill_line)

    def test_should_list_a_skill_that_has_an_invalid_record_but_no_saved_run_on_the_PR_with_its_invalid_count_and_its_run_measures_unavailable(self):
        records = [
            _record(
                [_run("auto-review")],
                invalid_suggestions=3,
                invalid_by_skill={"auto-review": 1, "pr-review": 2},
            )
        ]

        text = report.render_report(records, CAPS, None)

        skill_line = next(
            line for line in text.splitlines()
            if line.startswith("  pr-review:"))
        self.assertIn("invalid suggestions 2", skill_line)
        self.assertIn("developer minutes unavailable", skill_line)
        self.assertIn("harness minutes unavailable", skill_line)
        self.assertIn("money unavailable", skill_line)

    def test_should_show_invalid_suggestions_unavailable_for_a_PR_with_no_outcome_record(self):
        with tempfile.TemporaryDirectory() as folder:
            stores = self._write_stores(Path(folder))
            other_pr = self._write_outcome_records(
                Path(folder), self.INVALID_OUTCOMES[-1:],
                name="other-pr-learning")
            elsewhere_text = self._render(
                stores._replace(learning_folder=other_pr),
                Path(folder) / "skills")

        self.assertIn("invalid suggestions unavailable", elsewhere_text)

    def test_should_show_invalid_suggestions_unavailable_when_there_is_no_learning_folder(self):
        with tempfile.TemporaryDirectory() as folder:
            stores = self._write_stores(Path(folder))
            no_folder_text = self._render(stores, Path(folder) / "skills")

        self.assertIn("invalid suggestions unavailable", no_folder_text)

    def test_should_read_the_shipped_stages_and_the_read_time_from_the_stores_so_the_report_prints_each_stages_keep_verdict_when_a_stages_file_sits_beside_the_counts_file(self):
        stages = [
            {
                "name": "one",
                "ship_date": "2026-12-01",
                "skills": ["auto-review"],
            }
        ]
        with tempfile.TemporaryDirectory() as folder:
            stores = self._write_stores(Path(folder))
            stages_path = Path(folder) / "review-stages.json"
            stages_path.write_text(json.dumps(stages))
            inputs = report.read_stores(stores, [Path(folder) / "skills"])
            text = report.render_report(
                inputs.records, inputs.caps, inputs.pointers,
                gaps=inputs.gaps,
            )

        self.assertEqual(
            inputs.gaps.stages,
            [keep_rule.Stage("one", "2026-12-01", ["auto-review"])],
        )
        self.assertIsNotNone(inputs.gaps.as_of)
        self.assertIn("stage one keep verdict: ", text)

    def test_should_keep_that_prs_captured_counts_when_a_transcript_is_deleted_after_its_capture(self):
        with tempfile.TemporaryDirectory() as folder:
            transcript = Path(folder) / "session-1.jsonl"
            transcript.write_text("{}\n")
            stores = self._write_stores(Path(folder))
            caps_root = Path(folder) / "skills"

            before = self._render(stores, caps_root)
            transcript.unlink()
            after = self._render(stores, caps_root)

        self.assertEqual(before, after)
        self.assertIn(f"PR {self.PR_URL} merged {MERGED_AT}", after)
        self.assertIn("escapes 1,", after)
        self.assertIn("developer minutes 12 of 30", after)
        self.assertIn("money unavailable", after)


class StageKeepVerdictTest(unittest.TestCase):
    BEFORE_END = "2026-11-15T12:00:00Z"
    AFTER_END = "2026-12-10T12:00:00Z"
    STAGE_CAPS = {
        "auto-review": STAGE_SKILL_CAPS,
        "code-review-guide": STAGE_SKILL_CAPS,
    }

    AS_OF = "2026-12-31T12:00:00Z"

    def _records(self, skill, after_harness_minutes):
        runs = [(self.BEFORE_END, 40)] + [
            (self.AFTER_END, after_harness_minutes)
        ] * 20
        return [
            _clean_record(
                ended_at,
                f"pr-{skill}-{number}",
                skill=skill,
                harness_minutes=minutes,
            )
            for number, (ended_at, minutes) in enumerate(runs)
        ]

    def test_should_print_the_keep_verdict_from_the_keep_rule_for_each_shipped_review_stage_when_the_report_runs(self):
        records = self._records("auto-review", 55) + self._records(
            "code-review-guide", 70
        )
        stages = [
            keep_rule.Stage("one", CHANGE_DATE, ["auto-review"]),
            keep_rule.Stage("two", CHANGE_DATE, ["code-review-guide"]),
        ]

        text = report.render_report(
            records,
            self.STAGE_CAPS,
            gaps=report.Gaps(stages=stages, as_of=self.AS_OF),
        )

        self.assertIn("stage one keep verdict: kept", text)
        self.assertIn("stage two keep verdict: reverted", text)


def _yield(tier, runs, adds_unique_important=False, left_out=None):
    return {
        "tier": tier,
        "runs": runs,
        "adds_unique_important": adds_unique_important,
        "left_out": left_out,
    }


def _reviewed_record(number, extra_run_yield):
    run = _run("quality-gate")._replace(extra_run_yield=extra_run_yield)
    return _record(
        [run],
        pr_id=f"pr-yield-{number}",
        escapes=0,
        skill_escapes={"quality-gate": []},
    )


def _yield_lines(text):
    return [
        line for line in text.splitlines()
        if line.startswith("extra-run yield")
    ]


def _without_yield_lines(text):
    return [
        line for line in text.splitlines()
        if not line.startswith("extra-run yield")
    ]


class ExtraRunYieldTest(unittest.TestCase):
    def test_should_show_the_high_tiers_extra_run_yield_as_2_of_10_20_percent_when_2_of_10_high_reviews_of_3_runs_hold_an_important_finding_found_by_1_of_3_runs_that_run_1_missed(self):
        entries = (
            [_yield("High", 3, adds_unique_important=True)] * 2
            + [_yield("High", 3)] * 8
            + [_yield("High", 1)]
            + [_yield("High", 3, True, left_out="run 1 failed")]
            + [_yield("Medium", 3, adds_unique_important=True)]
        )
        records = [
            _reviewed_record(number, entry)
            for number, entry in enumerate(entries)
        ]

        text = report.render_report(records, CAPS)

        self.assertIn("extra-run yield High: 2/10 (20%)", _yield_lines(text))
        self.assertIn("extra-run yield Medium: 1/1 (100%)", _yield_lines(text))

    def test_should_show_each_tiers_yield_with_no_cap_beside_it_and_print_the_same_keep_verdicts_with_the_yield_lines_removed_from_the_input(self):
        records = StageKeepVerdictTest()._records("auto-review", 55)
        yielding = [
            record._replace(
                runs=[
                    run._replace(
                        extra_run_yield=_yield("High", 3, True)
                    )
                    for run in record.runs
                ]
            )
            for record in records
        ]
        stages = [keep_rule.Stage("one", CHANGE_DATE, ["auto-review"])]
        gaps = report.Gaps(stages=stages, as_of=StageKeepVerdictTest.AS_OF)
        caps = StageKeepVerdictTest.STAGE_CAPS

        with_yield = report.render_report(yielding, caps, gaps=gaps)
        without_yield = report.render_report(records, caps, gaps=gaps)

        shown = _yield_lines(with_yield)
        self.assertEqual(len(shown), 3)
        for line in shown:
            self.assertNotIn("cap", line)
            self.assertNotIn("BREACH", line)
        self.assertEqual(
            _without_yield_lines(with_yield),
            _without_yield_lines(without_yield),
        )
        self.assertIn("stage one keep verdict:", with_yield)

    def test_should_show_the_low_tiers_extra_run_yield_as_n_a_never_0_when_every_low_review_in_the_window_ran_once(self):
        records = [
            _reviewed_record(number, _yield("Low", 1))
            for number in range(4)
        ]

        text = report.render_report(records, CAPS)

        self.assertIn("extra-run yield Low: N/A", _yield_lines(text))


class PrPlacedOnceTest(unittest.TestCase):
    SHIP = "2026-12-01T00:00:00Z"

    def _straddling_records(self):
        return [
            _record(
                [
                    _run(ended_at="2026-11-30T12:00:00Z"),
                    _run(ended_at="2026-12-02T12:00:00Z"),
                ],
                escapes=0,
                skill_escapes={"auto-review": []},
            )
        ]

    def test_should_count_a_pr_reviewed_on_both_sides_of_the_ship_date_only_in_the_window_holding_its_first_run_of_the_skill(self):
        boundary = report._utc(self.SHIP)
        records = self._straddling_records()

        before = report._skill_window(
            "auto-review", records, lambda end: end < boundary
        )
        after = report._skill_window(
            "auto-review", records, lambda end: end >= boundary
        )

        self.assertEqual(before.prs, 1)
        self.assertEqual(after.prs, 0)
        self.assertEqual(
            report._reviewed_prs_in(
                records, ["auto-review"], lambda end: end < boundary
            ),
            1,
        )
        self.assertEqual(
            report._reviewed_prs_in(
                records, ["auto-review"], lambda end: end >= boundary
            ),
            0,
        )


class LostRecordOutsideWindowsTest(unittest.TestCase):
    AS_OF = "2026-12-31T12:00:00Z"

    def test_should_keep_the_stage_when_a_lost_record_ended_outside_both_windows_because_its_unavailable_escapes_do_not_touch_either_window(self):
        def pr(name, ended_at):
            return _record(
                [_run(ended_at=ended_at)],
                pr_id=name,
                escapes=0,
                skill_escapes={"auto-review": []},
            )

        records = [pr("pr-before", "2026-11-15T12:00:00Z")] + [
            pr(f"pr-after-{number}", "2026-12-10T12:00:00Z")
            for number in range(20)
        ]
        records.append(
            _record(
                [_run(ended_at="2027-02-01T12:00:00Z")],
                pr_id="pr-lost",
                escapes=0,
                skill_escapes={"auto-review": []},
                lost=True,
            )
        )
        stage = keep_rule.Stage("one", CHANGE_DATE, ["auto-review"])

        text = report.render_report(
            records,
            {"auto-review": STAGE_SKILL_CAPS},
            gaps=report.Gaps(stages=[stage], as_of=self.AS_OF),
        )

        self.assertIn("stage one keep verdict: kept", text)


class ExemptSkillWiringTest(unittest.TestCase):
    AS_OF = "2026-12-31T12:00:00Z"
    NO_CAPS = {}

    def _verdict_line(self, direct_runs):
        def pr(name, ended_at):
            return _record(
                [_run(ended_at=ended_at)],
                pr_id=name,
                escapes=0,
                skill_escapes={"auto-review": []},
            )

        records = [pr("pr-before", "2026-11-15T12:00:00Z")] + [
            pr(f"pr-after-{number}", "2026-12-10T12:00:00Z")
            for number in range(20)
        ]
        baseline = {
            "date": "2026-01-01",
            "skills": {
                "auto-review": {
                    "direct_runs": direct_runs,
                    "p90_developer_minutes": None,
                    "p90_harness_minutes": None,
                }
            },
        }
        stage = keep_rule.Stage("one", CHANGE_DATE, ["auto-review"])
        text = report.render_report(
            records,
            self.NO_CAPS,
            gaps=report.Gaps(
                stages=[stage], as_of=self.AS_OF, baseline=baseline
            ),
        )
        return next(
            line for line in text.splitlines() if line.startswith("stage one")
        )

    def test_should_not_revert_a_stage_for_a_missing_cap_when_the_backfill_found_0_direct_runs_of_its_skill_but_still_revert_with_direct_runs(self):
        self.assertTrue(
            self._verdict_line(direct_runs=0).startswith(
                "stage one keep verdict: kept"
            )
        )
        self.assertTrue(
            self._verdict_line(direct_runs=3).startswith(
                "stage one keep verdict: reverted"
            )
        )


class StageWindowGrowthTest(unittest.TestCase):
    SHIP_DATE = "2026-12-01"
    BEFORE_END = "2026-11-20T12:00:00Z"
    CAPS = {"auto-review": STAGE_SKILL_CAPS}

    def _records(self, after_ends):
        ends = [self.BEFORE_END] + after_ends
        return [
            _clean_record(ended_at, f"pr-{number}")
            for number, ended_at in enumerate(ends)
        ]

    def _verdict_line(self, after_ends, read_at):
        stage = keep_rule.Stage("one", self.SHIP_DATE, ["auto-review"])
        text = report.render_report(
            self._records(after_ends),
            self.CAPS,
            gaps=report.Gaps(stages=[stage], as_of=read_at),
        )
        return next(
            line for line in text.splitlines() if line.startswith("stage one")
        )

    def test_should_make_the_window_keep_growing_one_day_at_a_time_and_the_stage_not_be_judged_yet_while_a_stages_window_holds_fewer_than_20_reviewed_prs(self):
        in_first_month = ["2026-12-05T12:00:00Z"] * 19
        twentieth_on_day_31 = in_first_month + ["2026-12-31T06:00:00Z"]
        day_30 = "2026-12-31T00:00:00Z"
        day_31 = "2027-01-01T00:00:00Z"
        day_32 = "2027-01-02T00:00:00Z"
        not_judged = "stage one keep verdict: not judged yet"
        cases = {
            "19 PRs read on day 30": (in_first_month, day_30, not_judged),
            "19 PRs read on day 32": (in_first_month, day_32, not_judged),
            "20th PR on day 31 read on day 31": (
                twentieth_on_day_31,
                day_31,
                "stage one keep verdict: kept (before-month PRs: 1)",
            ),
        }

        for name, (after_ends, read_at, expected) in cases.items():
            with self.subTest(name):
                self.assertEqual(
                    self._verdict_line(after_ends, read_at), expected
                )


class DefaultBranchRepoTest(unittest.TestCase):
    def test_should_make_s2_not_measure_its_commits_when_a_repo_commits_straight_to_its_default_branch(self):
        # Runs in a repo with no PRs link to none, so they reach
        # the report only as unlinked runs, far over the cap.
        stage = keep_rule.Stage("one", "2026-12-01", ["auto-review"])
        before = _clean_record("2026-11-20T12:00:00Z", "pr-before")
        after = [
            _clean_record("2026-12-10T12:00:00Z", f"pr-after-{number}")
            for number in range(20)
        ]
        straight_to_default = [
            _run(harness_minutes=500, ended_at="2026-12-12T12:00:00Z"),
            _run(harness_minutes=500, ended_at="2026-12-13T12:00:00Z"),
        ]

        text = report.render_report(
            [before] + after,
            {"auto-review": STAGE_SKILL_CAPS},
            gaps=report.Gaps(
                stages=[stage],
                unlinked_runs=straight_to_default,
                as_of="2027-01-05T00:00:00Z",
            ),
        )

        self.assertIn("stage one keep verdict: kept", text)
        self.assertIn("unlinked runs 2", text)
        self.assertIn("escape rate auto-review: 0/21 (0%)", text)


class StageBeforeWindowTest(unittest.TestCase):
    PREVIOUS_SHIP = "2026-11-01"
    SHIP_DATE = "2026-12-01"
    AS_OF = "2026-12-31T12:00:00Z"
    CAPS = {"auto-review": STAGE_SKILL_CAPS}

    def _pr(self, name, ended_at, escapes=0):
        return _record(
            [_run(harness_minutes=40, ended_at=ended_at)],
            pr_id=name,
            escapes=escapes,
            skill_escapes={"auto-review": [ended_at] * escapes},
        )

    def _records(self):
        before_previous_stage = [
            self._pr(f"pr-old-{number}", "2026-10-20T12:00:00Z")
            for number in range(19)
        ]
        in_before_month = [self._pr("pr-month", "2026-11-10T12:00:00Z", 1)]
        after = [
            self._pr(f"pr-after-{number}", "2026-12-10T12:00:00Z", number % 2)
            for number in range(20)
        ]
        return before_previous_stage + in_before_month + after

    def _stage_two_line(self):
        stages = [
            keep_rule.Stage("one", self.PREVIOUS_SHIP, ["auto-review"]),
            keep_rule.Stage("two", self.SHIP_DATE, ["auto-review"]),
        ]
        text = report.render_report(
            self._records(),
            self.CAPS,
            gaps=report.Gaps(stages=stages, as_of=self.AS_OF),
        )
        return next(
            line for line in text.splitlines() if line.startswith("stage two")
        )

    def test_should_compare_a_stage_with_runs_since_the_previous_stage_shipped_never_with_runs_from_before_that_when_the_before_month_cannot_grow_back_to_20_prs(self):
        # After: 10 escapes in 20 PRs (50%).
        # Before: 1 in the 1 PR since stage one shipped (100%).
        #
        # The 19 older PRs would dilute the before rate to 5%,
        # which would wrongly revert the stage.
        self.assertTrue(
            self._stage_two_line().startswith("stage two keep verdict: kept")
        )

    def test_should_state_how_many_reviewed_prs_the_before_month_held_in_the_verdict_when_the_previous_stage_bound_stopped_it_short_of_20(self):
        self.assertIn("before-month PRs: 1", self._stage_two_line())


class StageCapRaiseTest(unittest.TestCase):
    SHIP_DATE = "2026-12-01"
    AS_OF = "2026-12-31T12:00:00Z"
    TODAYS_CAPS = {
        "auto-review": {"developer_minutes": 30, "harness_minutes": 90}
    }
    SHIPPED_CAPS = {"auto-review": STAGE_SKILL_CAPS}

    def _records(self):
        ends = ["2026-11-20T12:00:00Z"] + ["2026-12-10T12:00:00Z"] * 20
        minutes = [40] + [75] * 20
        return [
            _clean_record(ended_at, f"pr-{number}", harness_minutes=value)
            for number, (ended_at, value) in enumerate(zip(ends, minutes))
        ]

    def _verdict(self, by_developer):
        raised = keep_rule.CapRaise(
            cap=90,
            measured=70,
            by_developer=by_developer,
            own_commit=True,
            reason="the review reads a larger diff than at launch",
        )
        stage = keep_rule.Stage(
            "one",
            self.SHIP_DATE,
            ["auto-review"],
            shipped_caps=self.SHIPPED_CAPS,
            raises={"auto-review": {"harness_minutes": raised}},
        )
        text = report.render_report(
            self._records(),
            self.TODAYS_CAPS,
            gaps=report.Gaps(stages=[stage], as_of=self.AS_OF),
        )
        return next(
            line for line in text.splitlines() if line.startswith("stage one")
        )

    def test_should_revert_a_stage_whose_cap_was_raised_by_the_agent_even_though_todays_cap_covers_the_run_when_the_stage_is_judged(self):
        self.assertTrue(
            self._verdict(by_developer=False).startswith(
                "stage one keep verdict: reverted"
            )
        )

    def test_should_keep_a_stage_whose_cap_the_developer_raised_by_hand_with_a_reason_when_the_run_is_over_the_cap_the_stage_shipped_with(self):
        self.assertTrue(
            self._verdict(by_developer=True).startswith(
                "stage one keep verdict: kept"
            )
        )


class StageWithoutAsOfTest(unittest.TestCase):
    def test_should_print_not_judged_yet_for_a_stage_when_the_report_has_no_read_time(self):
        stage = keep_rule.Stage("one", CHANGE_DATE, ["auto-review"])

        text = report.render_report(
            [_clean_record(RUN_END, "pr-1")],
            {"auto-review": STAGE_SKILL_CAPS},
            gaps=report.Gaps(stages=[stage]),
        )

        self.assertIn("stage one keep verdict: not judged yet", text)


class SkillWindowMissingMeasureTest(unittest.TestCase):
    def test_should_leave_a_capped_measure_out_of_the_windows_90th_percentiles_when_no_run_in_the_window_has_a_value_for_it(self):
        run = _run()._replace(harness_minutes=None)
        records = [_record([run], pr_id="pr-1")]

        window = report._skill_window("auto-review", records, lambda end: True)

        self.assertNotIn("harness_minutes", window.p90)
        self.assertIn("developer_minutes", window.p90)


class ClassifierVersionTest(unittest.TestCase):
    def _versions_line(self, versions):
        records = [
            _record([_run()], pr_id=f"pr-{position}", classifier_version=version)
            for position, version in enumerate(versions)
        ]
        text = report.render_report(records, CAPS)
        return next(
            (line for line in text.splitlines()
             if line.startswith("classifier versions")),
            "",
        )

    def test_should_name_each_classifier_version_once_in_ascending_order_when_PRs_were_counted_with_several(self):
        line = self._versions_line([3, 2, 3, 10])

        self.assertEqual("classifier versions: 2, 3, 10", line)

    def test_should_show_a_PR_counted_before_the_version_was_stored_as_unversioned_after_the_numbered_versions(self):
        line = self._versions_line([None, 2])

        self.assertEqual("classifier versions: 2, unversioned", line)

    def test_should_say_none_when_the_report_covers_no_PR(self):
        self.assertEqual("classifier versions: none", self._versions_line([]))

    def test_should_read_each_PR_s_stored_classifier_version_from_the_counts_file(self):
        with tempfile.TemporaryDirectory() as folder:
            helper = StoreReaderTest()
            stores = helper._write_stores(
                Path(folder), counts_extra={"classifier_version": 4}
            )
            inputs = report.read_stores(stores, [Path(folder) / "skills"])

        self.assertEqual(4, inputs.records[0].classifier_version)


if __name__ == "__main__":
    unittest.main()

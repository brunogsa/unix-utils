#!/usr/bin/env python3
"""Tests for review_session_catches.py - how in-session catches
count against a PR's review runs.

Fixtures: plain dicts and Run tuples with fixed timestamps; each
catch carries the classification an agent judged outside this
module. Nothing here calls the network; the one transcript read
is a fixture file written to a temporary folder.

Usage:
  python3 scripts/tests/test_review_session_catches.py
"""

import importlib.util
import json
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).parent.parent
sys.path.insert(0, str(SCRIPTS))

review_runs = __import__("review_runs")
parse_ts = __import__("usage_report_core").parse_ts


def _load_review_session_catches():
    spec = importlib.util.spec_from_file_location(
        "review_session_catches", SCRIPTS / "review_session_catches.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


review_session_catches = _load_review_session_catches()

REVIEW_DONE_AT = parse_ts("2026-11-10T14:00:00Z")
CATCH_AT = parse_ts("2026-11-10T14:20:00Z")
MERGED_AT = parse_ts("2026-11-10T16:00:00Z")


def reviewed_run():
    return review_runs.Run(
        parse_ts("2026-11-10T13:00:00Z"), REVIEW_DONE_AT, True, REVIEW_DONE_AT)


def done_run(start, end):
    return review_runs.Run(parse_ts(start), parse_ts(end), True, parse_ts(end))


def catch(changes_behavior, names_stated_requirement=False, **overrides):
    """A catch; overrides may set at, asks_new_requirement,
    is_fixed_only_in_later_pr and code_pushed_at."""
    return {
        "at": CATCH_AT,
        "code_pushed_at": None,
        "asks_new_requirement": False,
        "changes_behavior": changes_behavior,
        "is_fixed_only_in_later_pr": False,
        "names_stated_requirement": names_stated_requirement,
        **overrides,
    }


class ReviewSessionCatchesTest(unittest.TestCase):
    def test_should_count_one_escape_for_that_pr_when_the_developer_corrects_behavior_in_session_after_the_ai_review_said_done_and_before_merge(self):
        counts = review_session_catches.count_catches(
            [catch(changes_behavior=True)], [reviewed_run()], MERGED_AT)

        self.assertEqual(counts["escapes"], 1)

    def test_should_count_one_escape_when_a_catch_after_the_ai_review_said_done_names_a_requirement_the_prs_spec_states_and_the_code_misses(self):
        counts = review_session_catches.count_catches(
            [catch(changes_behavior=False, names_stated_requirement=True)],
            [reviewed_run()], MERGED_AT)

        self.assertEqual(counts["escapes"], 1)

    def test_should_count_it_as_a_style_suggestion_never_as_an_escape_if_a_correction_after_the_ai_review_changes_no_behavior(self):
        counts = review_session_catches.count_catches(
            [catch(changes_behavior=False)], [reviewed_run()], MERGED_AT)

        self.assertEqual(counts["escapes"], 0)
        self.assertEqual(counts["style_suggestions"], 1)

    def test_should_not_count_it_as_an_escape_if_a_correction_happens_before_the_ai_review_said_done_or_after_the_merge(self):
        while_review_ran = parse_ts("2026-11-10T13:30:00Z")
        after_merge = parse_ts("2026-11-10T17:00:00Z")

        counts = review_session_catches.count_catches(
            [catch(changes_behavior=True, at=while_review_ran),
             catch(changes_behavior=True, at=after_merge)],
            [reviewed_run()], MERGED_AT)

        self.assertEqual(counts["escapes"], 0)

    def test_should_count_no_style_suggestion_for_a_review_skill_when_the_developer_asks_for_a_rename_that_changes_no_behavior_while_that_skills_run_is_still_in_progress(self):
        rename_while_review_ran = catch(
            changes_behavior=False, at=parse_ts("2026-11-10T13:40:00Z"))

        counts_by_skill = review_session_catches.count_catches_by_skill(
            [rename_while_review_ran], {"auto-review": [reviewed_run()]},
            MERGED_AT)

        self.assertEqual(counts_by_skill["auto-review"]["style_suggestions"], 0)

    def test_should_count_no_catch_at_all_for_a_behavior_correction_typed_while_a_run_was_in_progress_once_that_run_shows_its_later_done_marker(self):
        run_ended_by_its_done_marker = done_run(
            "2026-11-10T09:00:00Z", "2026-11-10T10:40:00Z")
        correction_before_the_marker = catch(
            changes_behavior=True, at=parse_ts("2026-11-10T10:20:00Z"))

        counts_by_skill = review_session_catches.count_catches_by_skill(
            [correction_before_the_marker],
            {"auto-review": [run_ended_by_its_done_marker]}, MERGED_AT)

        self.assertEqual(counts_by_skill["auto-review"]["escapes"], 0)
        self.assertEqual(counts_by_skill["auto-review"]["style_suggestions"], 0)
        self.assertEqual(counts_by_skill["auto-review"]["unclassified"], 0)

    def test_should_count_each_catch_against_every_review_skill_with_a_run_that_said_done_before_it_once_per_skill_when_a_pr_has_several_review_runs(self):
        runs_by_skill = {
            "auto-review": [
                done_run("2026-11-10T08:30:00Z", "2026-11-10T09:00:00Z"),
                done_run("2026-11-10T09:30:00Z", "2026-11-10T10:00:00Z"),
            ],
            "quality-gate": [
                done_run("2026-11-10T11:30:00Z", "2026-11-10T12:00:00Z"),
            ],
        }
        catches = [
            catch(changes_behavior=True, at=parse_ts("2026-11-10T11:00:00Z")),
            catch(changes_behavior=True, at=parse_ts("2026-11-10T13:00:00Z")),
        ]

        counts = review_session_catches.count_catches_by_skill(
            catches, runs_by_skill, MERGED_AT)

        self.assertEqual(counts["auto-review"]["escapes"], 2)
        self.assertEqual(counts["quality-gate"]["escapes"], 1)

    def test_should_count_each_behavior_bug_once_in_the_prs_own_escape_count_however_many_review_runs_said_done_before_it(self):
        all_review_runs = [
            done_run("2026-11-10T08:30:00Z", "2026-11-10T09:00:00Z"),
            done_run("2026-11-10T09:30:00Z", "2026-11-10T10:00:00Z"),
            done_run("2026-11-10T11:30:00Z", "2026-11-10T12:00:00Z"),
        ]
        caught_between_runs = catch(
            changes_behavior=True, at=parse_ts("2026-11-10T11:00:00Z"))
        caught_after_every_run = catch(
            changes_behavior=True, at=parse_ts("2026-11-10T13:00:00Z"))

        pr_counts = review_session_catches.count_catches(
            [caught_between_runs, caught_after_every_run], all_review_runs,
            MERGED_AT)

        self.assertEqual(pr_counts["escapes"], 2)

    def test_should_count_it_nowhere_neither_as_an_escape_nor_as_a_style_suggestion_if_a_catch_asks_for_a_new_requirement_that_no_spec_plan_or_source_stated(self):
        counts = review_session_catches.count_catches(
            [catch(changes_behavior=True, asks_new_requirement=True)],
            [reviewed_run()], MERGED_AT)

        self.assertEqual(counts["escapes"], 0)
        self.assertEqual(counts["style_suggestions"], 0)

    def test_should_count_each_as_an_escape_on_the_reviewed_pr_flagged_unfixed_when_a_real_defect_reported_in_session_or_in_a_pr_comment_whose_finding_is_deferred_is_fixed_only_in_a_later_pr(self):
        null_due_date_crash = catch(
            changes_behavior=True, is_fixed_only_in_later_pr=True)
        deferred_retry_resend = catch(
            changes_behavior=True, is_fixed_only_in_later_pr=True)
        fixed_in_this_pr = catch(changes_behavior=True)

        counts = review_session_catches.count_catches(
            [null_due_date_crash, deferred_retry_resend, fixed_in_this_pr],
            [reviewed_run()], MERGED_AT)

        self.assertEqual(counts["escapes"], 3)
        self.assertEqual(counts["unfixed_escapes"], 2)

    def test_should_count_catches_only_against_the_outer_runs_end_when_a_review_skill_runs_another_review_skill_as_a_leg(self):
        records = [
            ("2026-11-10T10:00:00Z", "/quality-gate"),
            ("2026-11-10T10:30:00Z", "please also check the retry path"),
            ("2026-11-10T10:40:00Z", "<!-- claude-done: auto-review -->"),
            ("2026-11-10T11:00:00Z", "<!-- claude-done: quality-gate -->"),
        ]
        with tempfile.TemporaryDirectory() as folder:
            transcript = Path(folder) / "outer-run.jsonl"
            transcript.write_text("".join(
                json.dumps({"timestamp": at, "message": {"content": text}})
                + "\n" for at, text in records))
            outer_run = review_runs.find_run(transcript, "quality-gate")

        outer_run_catches = [
            catch(changes_behavior=True,
                  at=parse_ts("2026-11-10T10:50:00Z")),
            catch(changes_behavior=True,
                  at=parse_ts("2026-11-10T11:30:00Z"))]
        counts = review_session_catches.count_catches(
            outer_run_catches, [outer_run], MERGED_AT)
        no_review_run = review_session_catches.count_no_review_run(
            outer_run_catches, [outer_run], MERGED_AT)

        self.assertEqual(counts["escapes"], 1)
        self.assertEqual(no_review_run, 0)

    def test_should_put_it_in_the_no_review_run_bucket_and_out_of_every_escape_rate_when_a_behavior_changing_catch_has_no_linked_review_run_that_said_done_before_it_on_its_pr(self):
        retry_resends_order = [catch(changes_behavior=True)]
        no_runs = []

        no_review_run = review_session_catches.count_no_review_run(
            retry_resends_order, no_runs, MERGED_AT)
        counts = review_session_catches.count_catches(
            retry_resends_order, no_runs, MERGED_AT)
        counts_by_skill = review_session_catches.count_catches_by_skill(
            retry_resends_order, {}, MERGED_AT)

        self.assertEqual(no_review_run, 1)
        self.assertEqual(counts["escapes"], 0)
        self.assertEqual(counts_by_skill, {})

    def test_should_count_no_no_review_run_catch_if_the_behavior_changing_catch_comes_at_or_after_the_merge(self):
        caught_at_merge = [catch(changes_behavior=True, at=MERGED_AT)]

        no_review_run = review_session_catches.count_no_review_run(
            caught_at_merge, [], MERGED_AT)

        self.assertEqual(no_review_run, 0)

    def test_should_count_no_no_review_run_catch_if_the_behavior_changing_catch_comes_while_a_run_later_ended_by_its_done_marker_was_in_progress(self):
        run_ended_by_its_done_marker = done_run(
            "2026-11-10T09:00:00Z", "2026-11-10T10:40:00Z")
        correction_before_the_marker = [catch(
            changes_behavior=True, at=parse_ts("2026-11-10T10:20:00Z"))]

        no_review_run = review_session_catches.count_no_review_run(
            correction_before_the_marker, [run_ended_by_its_done_marker],
            MERGED_AT)

        self.assertEqual(no_review_run, 0)

    def test_should_count_one_unreviewed_code_bug_never_an_escape_when_a_defect_is_found_in_code_pushed_after_every_earlier_review_run(self):
        quality_gate_runs = {
            "quality-gate": [
                done_run("2026-11-10T09:30:00Z", "2026-11-10T10:00:00Z")],
        }
        feature_defect = catch(
            changes_behavior=True, at=parse_ts("2026-11-10T13:00:00Z"),
            code_pushed_at=parse_ts("2026-11-10T12:00:00Z"))

        counts = review_session_catches.count_catches(
            [feature_defect], quality_gate_runs["quality-gate"], MERGED_AT)
        counts_by_skill = review_session_catches.count_catches_by_skill(
            [feature_defect], quality_gate_runs, MERGED_AT)

        self.assertEqual(counts["escapes"], 0)
        self.assertEqual(counts_by_skill["quality-gate"]["escapes"], 0)
        self.assertNotIn(
            "unreviewed_code_bugs", counts_by_skill["quality-gate"])
        self.assertEqual(
            review_session_catches.count_unreviewed_code_bugs(
                [feature_defect], quality_gate_runs["quality-gate"],
                MERGED_AT),
            1)

    def test_should_count_an_escape_for_that_skill_alone_when_only_a_later_review_skills_run_reviewed_the_code_a_catch_lands_on(self):
        runs_by_skill = {
            "auto-review": [
                done_run("2026-11-10T09:30:00Z", "2026-11-10T10:00:00Z")],
            "quality-gate": [
                done_run("2026-11-10T11:30:00Z", "2026-11-10T12:00:00Z")],
        }
        all_runs = [
            run for runs in runs_by_skill.values() for run in runs]
        new_code_bug = catch(
            changes_behavior=True, at=parse_ts("2026-11-10T13:00:00Z"),
            code_pushed_at=parse_ts("2026-11-10T11:00:00Z"))

        counts_by_skill = review_session_catches.count_catches_by_skill(
            [new_code_bug], runs_by_skill, MERGED_AT)
        pr_counts = review_session_catches.count_catches(
            [new_code_bug], all_runs, MERGED_AT)
        unreviewed_code_bugs = (
            review_session_catches.count_unreviewed_code_bugs(
                [new_code_bug], all_runs, MERGED_AT))

        self.assertEqual(counts_by_skill["quality-gate"]["escapes"], 1)
        self.assertEqual(counts_by_skill["auto-review"]["escapes"], 0)
        self.assertEqual(pr_counts["escapes"], 1)
        self.assertEqual(unreviewed_code_bugs, 0)

    def test_should_count_it_only_against_the_run_that_said_done_when_a_catch_comes_after_one_review_run_said_done_and_while_another_run_on_its_pr_is_in_progress(self):
        runs_by_skill = {
            "auto-review": [
                done_run("2026-11-10T09:30:00Z", "2026-11-10T10:00:00Z")],
            "quality-gate": [
                done_run("2026-11-10T10:30:00Z", "2026-11-10T11:30:00Z")],
        }
        all_runs = [
            run for runs in runs_by_skill.values() for run in runs]
        mid_run_bug = catch(
            changes_behavior=True, at=parse_ts("2026-11-10T11:00:00Z"))

        counts_by_skill = review_session_catches.count_catches_by_skill(
            [mid_run_bug], runs_by_skill, MERGED_AT)
        pr_counts = review_session_catches.count_catches(
            [mid_run_bug], all_runs, MERGED_AT)
        no_review_run = review_session_catches.count_no_review_run(
            [mid_run_bug], all_runs, MERGED_AT)

        self.assertEqual(counts_by_skill["auto-review"]["escapes"], 1)
        self.assertEqual(counts_by_skill["quality-gate"]["escapes"], 0)
        self.assertEqual(pr_counts["escapes"], 1)
        self.assertEqual(no_review_run, 0)

    def test_should_judge_it_only_against_that_skills_runs_that_said_done_before_it_when_a_catch_comes_while_a_later_run_of_the_same_skill_is_in_progress(self):
        first_run = done_run("2026-11-10T09:30:00Z", "2026-11-10T10:00:00Z")
        second_run_in_progress = done_run(
            "2026-11-10T11:00:00Z", "2026-11-10T11:30:00Z")
        bug_in_code_pushed_after_run_1 = catch(
            changes_behavior=True, at=parse_ts("2026-11-10T11:15:00Z"),
            code_pushed_at=parse_ts("2026-11-10T10:30:00Z"))
        both_runs = {"auto-review": [first_run, second_run_in_progress]}
        run_1_alone = {"auto-review": [first_run]}

        counts_with_run_2 = review_session_catches.count_catches_by_skill(
            [bug_in_code_pushed_after_run_1], both_runs, MERGED_AT)
        counts_without_run_2 = review_session_catches.count_catches_by_skill(
            [bug_in_code_pushed_after_run_1], run_1_alone, MERGED_AT)

        self.assertEqual(counts_with_run_2, counts_without_run_2)
        self.assertEqual(counts_with_run_2["auto-review"]["escapes"], 0)
        self.assertEqual(
            review_session_catches.count_unreviewed_code_bugs(
                [bug_in_code_pushed_after_run_1],
                both_runs["auto-review"], MERGED_AT),
            1)
        self.assertEqual(
            review_session_catches.count_no_review_run(
                [bug_in_code_pushed_after_run_1],
                both_runs["auto-review"], MERGED_AT),
            0)

    def test_should_charge_each_catch_to_the_latest_run_that_said_done_whose_reviewed_scope_held_the_caught_code_when_a_diff_only_re_review_follows_a_full_run(self):
        full_run = done_run("2026-11-10T10:00:00Z", "2026-11-10T10:20:00Z")
        diff_only_run = done_run(
            "2026-11-10T14:00:00Z", "2026-11-10T14:10:00Z")
        full_scope = None
        diff_scope = {"src/b.py"}
        older_code_bug = catch(
            changes_behavior=True, at=parse_ts("2026-11-10T15:00:00Z"),
            file="src/a.py")
        diff_code_bug = catch(
            changes_behavior=True, at=parse_ts("2026-11-10T15:00:00Z"),
            file="src/b.py",
            code_pushed_at=parse_ts("2026-11-10T13:00:00Z"))

        charges = review_session_catches.charge_catches_to_runs(
            [older_code_bug, diff_code_bug], [full_run, diff_only_run],
            [full_scope, diff_scope], MERGED_AT)

        self.assertEqual(charges["per_run"], [1, 1])
        self.assertEqual(charges["escapes"], 2)
        self.assertEqual(charges["unreviewed_code_bugs"], 0)

    def test_should_record_it_as_unclassified_never_as_a_non_escape_if_the_behavior_change_test_cannot_classify_a_correction_or_a_catchs_match_against_the_ai_findings_cannot_be_decided(self):
        timed_out_behavior_test = catch(changes_behavior=None)
        undecided_finding_match = catch(
            changes_behavior=True, matches_ai_finding=None)
        decided_escape = catch(changes_behavior=True)
        catches = [
            timed_out_behavior_test, undecided_finding_match, decided_escape]
        runs_by_skill = {"auto-review": [reviewed_run()]}

        counts = review_session_catches.count_catches(
            catches, [reviewed_run()], MERGED_AT)
        counts_by_skill = review_session_catches.count_catches_by_skill(
            catches, runs_by_skill, MERGED_AT)

        self.assertEqual(counts["unclassified"], 2)
        self.assertEqual(counts["escapes"], 1)
        self.assertEqual(counts["style_suggestions"], 0)
        self.assertEqual(counts_by_skill["auto-review"], counts)

    def test_should_count_no_no_review_run_catch_if_a_catch_is_unclassified_or_its_finding_match_is_undecided(self):
        no_run_catch = catch(changes_behavior=None)

        no_review_run_count = review_session_catches.count_no_review_run(
            [no_run_catch, catch(changes_behavior=True,
                                 matches_ai_finding=None)],
            [], MERGED_AT)

        self.assertEqual(no_review_run_count, 0)

    def test_should_count_no_unreviewed_code_bug_if_the_catchs_finding_match_is_undecided(self):
        later_code = parse_ts("2026-11-10T14:10:00Z")
        pushed_after_review = [
            {**catch(changes_behavior=True, matches_ai_finding=None),
             "code_pushed_at": later_code}]

        unreviewed_code_bugs = review_session_catches.count_unreviewed_code_bugs(
            pushed_after_review, [reviewed_run()], MERGED_AT)

        self.assertEqual(unreviewed_code_bugs, 0)

    def test_should_charge_each_undecided_catch_as_unclassified_never_as_an_escape_if_the_behavior_test_or_finding_match_is_undecided(self):
        undecided = [
            catch(changes_behavior=None),
            catch(changes_behavior=True, matches_ai_finding=None)]

        charges = review_session_catches.charge_catches_to_runs(
            undecided, [reviewed_run()], [None], MERGED_AT)

        self.assertEqual(charges["per_run"], [0])
        self.assertEqual(charges["escapes"], 0)
        self.assertEqual(charges["unreviewed_code_bugs"], 0)
        self.assertEqual(charges["unclassified"], 2)

    def test_should_record_a_missed_requirement_catch_as_unclassified_if_a_pr_has_no_spec_no_plan_and_no_source_stating_the_requirement(self):
        skipped_records_comment = catch(
            changes_behavior=False, has_requirement_source=False)
        decided_escape = catch(changes_behavior=True)

        counts = review_session_catches.count_catches(
            [skipped_records_comment, decided_escape],
            [reviewed_run()], MERGED_AT)

        self.assertEqual(counts["unclassified"], 1)
        self.assertEqual(counts["escapes"], 1)
        self.assertEqual(counts["style_suggestions"], 0)
        self.assertEqual(
            counts["unclassified_catches"], [skipped_records_comment])

    def test_should_reuse_its_classifications_and_never_ask_the_agent_again_when_a_merged_prs_record_is_already_stored(self):
        stored_pr_id = "a1b2c3d4e5f6"
        other_pr_id = "0f9e8d7c6b5a"
        stored_escapes = [catch(changes_behavior=True) for _ in range(2)]
        learning_store = review_runs.learning_store()
        with tempfile.TemporaryDirectory() as folder:
            learning_store.append_record(folder, {
                "kind": "catch_classifications", "pr_id": stored_pr_id,
                "classifier_version": 3, "catches": stored_escapes})
            learning_store.append_record(folder, {
                "kind": "catch_classifications", "pr_id": other_pr_id,
                "classifier_version": 3,
                "catches": [catch(changes_behavior=True)]})
            asked_about = []

            def agent_classifier(raw_catches):
                asked_about.append(raw_catches)
                return []

            result = review_session_catches.classify_pr_catches(
                pr_id=stored_pr_id, raw_catches=[{"at": CATCH_AT}],
                classifier=agent_classifier, classifier_version=4,
                learning_folder=folder)

        counts = review_session_catches.count_catches(
            result["catches"], [reviewed_run()], MERGED_AT)
        self.assertEqual(asked_about, [])
        self.assertEqual(counts["escapes"], 2)
        self.assertEqual(result["classifier_version"], 3)
        self.assertEqual(
            result["classifier_version_change"], {"from": 3, "to": 4})

    def test_should_ask_the_agent_with_the_raw_catches_and_return_its_classifications_under_the_current_version_when_a_merged_prs_record_is_not_stored(self):
        raw_catches = [{"at": CATCH_AT}]
        classified = [catch(changes_behavior=True)]
        asked_about = []

        def agent_classifier(catches):
            asked_about.append(catches)
            return classified

        with tempfile.TemporaryDirectory() as folder:
            result = review_session_catches.classify_pr_catches(
                pr_id="a1b2c3d4e5f6", raw_catches=raw_catches,
                classifier=agent_classifier, classifier_version=4,
                learning_folder=folder)

        self.assertEqual(asked_about, [raw_catches])
        self.assertEqual(result, {
            "catches": classified,
            "classifier_version": 4,
            "classifier_version_change": None,
        })


if __name__ == "__main__":
    unittest.main()

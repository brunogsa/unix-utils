#!/usr/bin/env python3
"""Tests for review_runs.py - review run bounds and minutes
read from Claude Code transcripts.

Fixtures: synthetic transcript JSONL files written into
tempfile directories; nothing here reads ~/.claude/projects.

Usage:
  python3 scripts/tests/test_review_runs.py
"""

import importlib.util
import json
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

SCRIPTS = Path(__file__).parent.parent
sys.path.insert(0, str(SCRIPTS))

parse_ts = importlib.import_module("usage_report_core").parse_ts


def _load_review_runs():
    spec = importlib.util.spec_from_file_location("review_runs", SCRIPTS / "review_runs.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


review_runs = _load_review_runs()

DAY = "2026-03-02"
PR_URL = "https://github.com/example/repo/pull/101"
DONE_MARKER = "<!-- claude-done: auto-review -->"


def at(clock):
    return f"{DAY}T{clock}:00Z"


def user_message(clock, text):
    return {"type": "user", "timestamp": at(clock),
            "message": {"role": "user", "content": text}}


def assistant_message(clock, text):
    return {"type": "assistant", "timestamp": at(clock),
            "message": {"role": "assistant",
                        "content": [{"type": "text", "text": text}]}}


def write_transcript(folder, name, records):
    path = Path(folder) / name
    path.write_text("".join(json.dumps(record) + "\n" for record in records))
    return path


def priced_message(clock, output_tokens):
    """An assistant turn billed at the haiku output rate, $5 per
    million tokens."""
    return {"type": "assistant", "timestamp": at(clock),
            "message": {"role": "assistant", "model": "claude-haiku-4-5",
                        "content": [{"type": "text", "text": "ok"}],
                        "usage": {"output_tokens": output_tokens}}}


class SavedRunMoneyTest(unittest.TestCase):
    def capture_saved_run(self, records):
        with tempfile.TemporaryDirectory() as folder:
            transcript = write_transcript(folder, "session.jsonl", records)
            run = {"transcript": str(transcript), "skill": "auto-review",
                   "start": parse_ts(at("09:00")), "end": parse_ts(at("09:30"))}
            review_runs.capture_run_values(folder, PR_URL, [run])
            [saved_run] = review_runs.pr_record(folder, PR_URL)
        return saved_run

    def test_should_save_a_run_s_money_summed_only_over_the_messages_between_its_start_and_its_end(self):
        saved_run = self.capture_saved_run([
            priced_message("08:00", 1_000_000),
            user_message("09:00", "/auto-review"),
            priced_message("09:10", 200_000),
            priced_message("09:30", 400_000),
            priced_message("10:00", 1_000_000),
        ])
        self.assertAlmostEqual(3.0, saved_run["money_usd"])

    def test_should_save_no_money_for_a_run_whose_span_holds_no_priced_message(self):
        saved_run = self.capture_saved_run([
            priced_message("08:00", 1_000_000),
            user_message("09:00", "/auto-review"),
            assistant_message("09:30", "done"),
        ])
        self.assertNotIn("money_usd", saved_run)


class ReviewRunMinutesTest(unittest.TestCase):
    def test_should_sum_each_turn_end_to_next_message_gap_as_developer_minutes_treat_every_gap_over_30_minutes_as_idle_and_subtract_every_gap_from_harness_minutes_when_a_runs_minutes_are_computed(self):
        with tempfile.TemporaryDirectory() as folder:
            path = write_transcript(folder, "session.jsonl", [
                user_message("09:50", "/auto-review"),
                assistant_message("10:00", "first pass"),
                user_message("10:04", "continue"),
                assistant_message("10:10", "second pass"),
                user_message("10:55", "looks fine"),
                assistant_message("11:00", "done"),
            ])
            minutes = review_runs.run_minutes(
                path, parse_ts(at("09:50")), parse_ts(at("11:00")))
        self.assertEqual(4, minutes.developer)
        self.assertEqual(21, minutes.harness)


class DeveloperGapBoundaryTest(unittest.TestCase):
    def test_should_keep_it_when_a_developer_minutes_gap_is_exactly_30_minutes(self):
        def developer_minutes(next_message_clock):
            with tempfile.TemporaryDirectory() as folder:
                next_message = user_message("10:30", "continue")
                next_message["timestamp"] = f"{DAY}T{next_message_clock}Z"
                path = write_transcript(folder, "session.jsonl", [
                    user_message("09:50", "/auto-review"),
                    assistant_message("10:00", "first pass"),
                    next_message,
                ])
                return review_runs.run_minutes(
                    path, parse_ts(at("09:50")), parse_ts(at("10:40"))).developer
        self.assertEqual(30, developer_minutes("10:30:00"))
        self.assertEqual(0, developer_minutes("10:30:01"))


class ReviewRunStoreTest(unittest.TestCase):
    def test_should_make_the_prs_record_keep_the_runs_transcript_derived_values_when_a_review_runs_pr_merges_after_the_runs_transcript_expired(self):
        with tempfile.TemporaryDirectory() as folder:
            transcript = write_transcript(folder, "session.jsonl", [
                user_message("09:00", "/auto-review"),
                assistant_message("09:10", "first pass"),
                user_message("09:28", "continue"),
                assistant_message("09:30", "done"),
            ])
            runs = [{"transcript": str(transcript), "skill": "auto-review",
                     "start": parse_ts(at("09:00")), "end": parse_ts(at("09:30"))}]
            review_runs.capture_run_values(folder, PR_URL, runs)
            transcript.unlink()
            review_runs.capture_run_values(folder, PR_URL, runs)
            record = review_runs.pr_record(folder, PR_URL)
        self.assertEqual([18], [run["developer_minutes"] for run in record])

    def test_should_keep_a_code_run_s_catches_mode_and_changed_lines_after_its_transcript_expired_while_its_pr_is_open(self):
        with tempfile.TemporaryDirectory() as folder:
            transcript = write_transcript(folder, "session.jsonl", [
                user_message("09:00", "/implement"),
                assistant_message("09:30", "done"),
            ])
            catches = [{"fix": "a1b2c3d", "caught_at": "2026-03-03T10:00:00Z"}]
            run = {"transcript": str(transcript), "skill": "implement",
                   "start": parse_ts(at("09:00")), "end": parse_ts(at("09:30")),
                   "catches": catches, "mode": "attended", "changed_lines": 160}
            review_runs.capture_run_values(folder, PR_URL, [run])
            transcript.unlink()
            review_runs.capture_run_values(folder, PR_URL, [run])
            [saved_run] = review_runs.pr_record(folder, PR_URL)
        self.assertEqual(
            (catches, "attended", 160),
            (saved_run.get("catches"), saved_run.get("mode"),
             saved_run.get("changed_lines")))


class SavedExtraRunYieldTest(unittest.TestCase):
    COUNTED_YIELD = {"tier": "high", "runs": 2, "adds_unique_important": True, "left_out": None}
    UNREADABLE_YIELD = {"tier": None, "runs": None, "adds_unique_important": False,
                        "left_out": "verdict.md: verdict file cannot be read"}

    def capture_twice(self, first_yield, second_yield):
        with tempfile.TemporaryDirectory() as folder:
            transcript = write_transcript(folder, "session.jsonl", [
                user_message("09:00", "/quality-gate"),
                assistant_message("09:10", "done"),
            ])
            run = {"transcript": str(transcript), "skill": "quality-gate",
                   "start": parse_ts(at("09:00")), "end": parse_ts(at("09:10"))}
            review_runs.capture_run_values(folder, PR_URL, [{**run, "extra_run_yield": first_yield}])
            review_runs.capture_run_values(folder, PR_URL, [{**run, "extra_run_yield": second_yield}])
            [saved_run] = review_runs.pr_record(folder, PR_URL)
        return saved_run["extra_run_yield"]

    def test_should_keep_the_saved_yield_when_a_later_capture_finds_the_verdict_file_deleted(self):
        saved_yield = self.capture_twice(self.COUNTED_YIELD, self.UNREADABLE_YIELD)

        self.assertEqual(self.COUNTED_YIELD, saved_yield)

    def test_should_save_the_new_yield_when_the_earlier_one_was_left_out_too(self):
        later_yield = {**self.UNREADABLE_YIELD, "left_out": "verdict.md: no tier line"}

        saved_yield = self.capture_twice(self.UNREADABLE_YIELD, later_yield)

        self.assertEqual(later_yield, saved_yield)


class ReviewRunEndTest(unittest.TestCase):
    def test_should_end_the_run_at_that_marker_when_a_review_runs_transcript_carries_the_done_marker(self):
        with tempfile.TemporaryDirectory() as folder:
            path = write_transcript(folder, "session.jsonl", [
                user_message("09:00", "/auto-review"),
                assistant_message("09:30", "findings"),
                user_message("09:40", "go on"),
                assistant_message("10:00", "report\n" + DONE_MARKER),
                user_message("10:15", "that is a behavior bug"),
            ])
            run = review_runs.find_run(path, "auto-review")
        self.assertEqual(parse_ts(at("09:00")), run.start)
        self.assertEqual(parse_ts(at("10:00")), run.end)
        self.assertTrue(run.done_marker_found)

    def test_should_end_the_run_at_the_marker_for_minutes_and_at_the_submit_time_for_catches_when_a_pr_review_run_is_submitted_later_than_its_done_marker(self):
        submit_time = parse_ts(at("15:00"))
        with tempfile.TemporaryDirectory() as folder:
            path = write_transcript(folder, "session.jsonl", [
                user_message("09:00", "/pr-review"),
                assistant_message("09:20", "review\n<!-- claude-done: pr-review -->"),
                assistant_message("09:25", "session end"),
            ])
            run = review_runs.find_run(path, "pr-review", submitted_at=submit_time)
            minutes = review_runs.run_minutes(path, run.start, run.end)
        self.assertEqual(parse_ts(at("09:20")), run.end)
        self.assertEqual(submit_time, run.catch_end)
        self.assertEqual(20, minutes.harness)

    def test_should_treat_it_as_that_review_skills_own_run_ended_at_its_own_done_marker_when_a_non_review_skill_runs_a_review_skill(self):
        with tempfile.TemporaryDirectory() as folder:
            path = write_transcript(folder, "session.jsonl", [
                user_message("10:00", "/implement"),
                assistant_message("10:05", "batch-end review: /quality-gate"),
                assistant_message("10:50", "gate report\n<!-- claude-done: quality-gate -->"),
                assistant_message("11:20", "implement final turn"),
            ])
            run = review_runs.find_run(path, "quality-gate")
        self.assertEqual(parse_ts(at("10:05")), run.start)
        self.assertEqual(parse_ts(at("10:50")), run.end)


class EveryRunOfSkillTest(unittest.TestCase):
    def test_should_find_both_runs_when_one_transcript_invokes_a_review_skill_twice_each_ending_at_its_own_done_marker(self):
        with tempfile.TemporaryDirectory() as folder:
            path = write_transcript(folder, "session.jsonl", [
                user_message("09:00", "/auto-review"),
                assistant_message("09:30", "first report\n" + DONE_MARKER),
                user_message("10:00", "/auto-review"),
                assistant_message("10:40", "second report\n" + DONE_MARKER),
            ])
            runs = review_runs.find_runs(path, "auto-review")
        self.assertEqual(
            [(parse_ts(at("09:00")), parse_ts(at("09:30"))),
             (parse_ts(at("10:00")), parse_ts(at("10:40")))],
            [(run.start, run.end) for run in runs])
        self.assertTrue(all(run.done_marker_found for run in runs))


class ReviewRunTimeOffsetTest(unittest.TestCase):
    def test_should_compare_them_in_utc_when_transcript_and_github_timestamps_carry_different_offsets(self):
        run_end = "2026-11-03T14:00:00Z"
        comment_stamp = "2026-11-03T11:30:00-03:00"
        late_run_end = "2026-11-04T01:00:00Z"
        late_comment_stamp = "2026-11-03T23:30:00-03:00"
        self.assertGreater(parse_ts(comment_stamp), parse_ts(run_end))
        self.assertGreater(parse_ts(late_comment_stamp), parse_ts(late_run_end))
        with tempfile.TemporaryDirectory() as folder:
            assistant_turn = assistant_message("11:00", "first pass")
            assistant_turn["timestamp"] = f"{DAY}T11:00:00-03:00"
            path = write_transcript(folder, "session.jsonl", [
                user_message("13:50", "/auto-review"),
                assistant_turn,
                user_message("14:10", "continue"),
            ])
            minutes = review_runs.run_minutes(
                path, parse_ts(at("13:50")), parse_ts(at("14:10")))
        self.assertEqual(10, minutes.developer)


def background_notice(clock):
    return user_message(
        clock, "<task-notification>\n<status>completed</status>\n</task-notification>")


class BackgroundNoticeGapTest(unittest.TestCase):
    def test_should_measure_the_gap_to_the_typed_message_when_a_background_agent_notice_that_starts_no_claude_turn_arrives_between_a_turn_end_and_the_developers_next_typed_message(self):
        compaction_summary = user_message("10:23", "summary of the session")
        compaction_summary["isCompactSummary"] = True
        with tempfile.TemporaryDirectory() as folder:
            path = write_transcript(folder, "session.jsonl", [
                user_message("09:50", "/pr-review"),
                assistant_message("10:00", "handed off to a background agent"),
                background_notice("10:22"),
                compaction_summary,
                user_message("10:25", "what did it find"),
            ])
            minutes = review_runs.run_minutes(
                path, parse_ts(at("09:50")), parse_ts(at("10:25")))
        self.assertEqual(25, minutes.developer)


def queued_prompt(clock, text):
    """The records Claude Code writes for a prompt typed while
    it is still working: a queue operation, and an attachment
    that delivers the prompt inside the running turn."""
    return [
        {"type": "queue-operation", "operation": "enqueue",
         "timestamp": at(clock), "content": text},
        {"type": "attachment", "timestamp": at(clock), "isSidechain": False,
         "attachment": {"type": "queued_command", "prompt": text,
                        "commandMode": "prompt", "origin": {"kind": "human"},
                        "humanTurn": True}},
        {"type": "queue-operation", "operation": "remove",
         "timestamp": at(clock)},
    ]


class QueuedPromptGapTest(unittest.TestCase):
    def test_should_add_no_developer_minutes_for_a_prompt_the_developer_queued_while_claude_was_still_working(self):
        with tempfile.TemporaryDirectory() as folder:
            path = write_transcript(folder, "session.jsonl", [
                user_message("09:50", "/auto-review"),
                assistant_message("10:00", "first pass"),
                *queued_prompt("10:02", "this drops the record when the id is null"),
                assistant_message("10:05", "second pass"),
                user_message("10:10", "looks fine"),
            ])
            minutes = review_runs.run_minutes(
                path, parse_ts(at("09:50")), parse_ts(at("10:10")))
        self.assertEqual(5, minutes.developer)


class CopiedRecordsTest(unittest.TestCase):
    def test_should_count_each_copied_record_once_when_a_resumed_or_forked_session_copies_its_parents_records(self):
        def with_ids(records, first_id):
            for offset, record in enumerate(records):
                record["uuid"] = f"record-{first_id + offset}"
            return records
        parent_records = with_ids([
            user_message("09:50", "/auto-review"),
            assistant_message("10:00", "first pass"),
            user_message("10:10", "continue"),
        ], 1)
        child_records = [dict(record) for record in parent_records] + with_ids([
            assistant_message("10:20", "second pass"),
            user_message("10:25", "looks fine"),
        ], 4)
        with tempfile.TemporaryDirectory() as folder:
            parent = write_transcript(folder, "parent.jsonl", parent_records)
            child = write_transcript(folder, "child.jsonl", child_records)
            minutes = review_runs.run_minutes(
                [parent, child], parse_ts(at("09:50")), parse_ts(at("10:25")))
        self.assertEqual(15, minutes.developer)


class UnparseableLastLineTest(unittest.TestCase):
    def test_should_skip_that_line_and_not_fail_if_the_last_line_of_a_transcript_cannot_be_parsed_whether_the_transcript_is_still_being_written_or_was_cut_off_by_a_crash(self):
        records = [
            user_message("09:50", "/auto-review"),
            assistant_message("10:00", "first pass"),
            user_message("10:12", "continue"),
        ]
        cut_line = json.dumps(assistant_message("10:20", "second pass"))[:40]
        with tempfile.TemporaryDirectory() as folder:
            live = write_transcript(folder, "live.jsonl", records)
            with open(live, "a") as handle:
                handle.write(cut_line)
            crashed = write_transcript(folder, "crashed.jsonl", records)
            with open(crashed, "a") as handle:
                handle.write(cut_line + "\n")
            for path in (live, crashed):
                minutes = review_runs.run_minutes(
                    path, parse_ts(at("09:50")), parse_ts(at("10:30")))
                self.assertEqual(12, minutes.developer)


class InterleavedSubagentEntriesTest(unittest.TestCase):
    def test_should_leave_the_developer_minutes_unchanged_when_subagent_entries_interleave_out_of_order_in_a_transcript(self):
        subagent_turn = assistant_message("10:05", "subagent work")
        subagent_turn["isSidechain"] = True
        subagent_prompt = user_message("10:07", "review the diff")
        subagent_prompt["isSidechain"] = True
        with tempfile.TemporaryDirectory() as folder:
            path = write_transcript(folder, "session.jsonl", [
                user_message("09:50", "/auto-review"),
                assistant_message("10:00", "first pass"),
                user_message("10:14", "continue"),
                assistant_message("10:20", "second pass"),
                subagent_turn,
                subagent_prompt,
                user_message("10:25", "looks fine"),
            ])
            minutes = review_runs.run_minutes(
                path, parse_ts(at("09:50")), parse_ts(at("10:25")))
        self.assertEqual(19, minutes.developer)


class LegMarkerBeforeOwnerMarkerTest(unittest.TestCase):
    def test_should_not_end_the_run_at_the_legs_marker_when_a_leg_skills_done_marker_comes_before_the_owning_skills_marker(self):
        with tempfile.TemporaryDirectory() as folder:
            path = write_transcript(folder, "session.jsonl", [
                user_message("10:00", "/quality-gate"),
                assistant_message("10:30", "leg report\n<!-- claude-done: metrics-review -->"),
                assistant_message("11:00", "gate report\n<!-- claude-done: quality-gate -->"),
            ])
            run = review_runs.find_run(path, "quality-gate")
        self.assertEqual(parse_ts(at("10:00")), run.start)
        self.assertEqual(parse_ts(at("11:00")), run.end)


class ReviewRunStartTest(unittest.TestCase):
    def test_should_keep_the_runs_start_in_the_prs_record_so_a_later_reader_can_rebuild_the_run(self):
        with tempfile.TemporaryDirectory() as folder:
            transcript = write_transcript(folder, "session.jsonl", [
                user_message("09:00", "/auto-review"),
                assistant_message("09:30", "report\n" + DONE_MARKER),
            ])
            review_runs.capture_run_values(folder, PR_URL, [{
                "transcript": str(transcript), "skill": "auto-review",
                "start": parse_ts(at("09:00")), "end": parse_ts(at("09:30"))}])
            [saved_run] = review_runs.pr_record(folder, PR_URL)
        self.assertEqual(parse_ts(at("09:00")), saved_run["start"])


class SavedReviewIdTest(unittest.TestCase):
    def saved_runs_of(self, marker):
        with tempfile.TemporaryDirectory() as folder:
            path = write_transcript(folder, "session.jsonl", [
                user_message("09:00", "/pr-review"),
                assistant_message("09:20", f"review\n{marker}"),
            ])
            run = review_runs.find_run(path, "pr-review")
            review_runs.capture_run_values(folder, PR_URL, [{
                "transcript": str(path), "skill": "pr-review",
                "start": run.start, "end": run.end}])
            return run, review_runs.pr_record(folder, PR_URL)

    def test_should_save_the_review_id_the_done_marker_names_with_the_runs_values_and_none_when_it_names_none(self):
        run, [saved] = self.saved_runs_of(
            "<!-- claude-done: pr-review review=5001 -->")
        self.assertEqual("5001", run.review_id)
        self.assertEqual("pr-review", run.skill)
        self.assertEqual("5001", saved["review_id"])

        _, [unmarked] = self.saved_runs_of(
            "<!-- claude-done: pr-review -->")
        self.assertIsNone(unmarked["review_id"])


class JudgedEndReplacedByMarkerTest(unittest.TestCase):
    def test_should_replace_the_judged_end_with_the_marker_when_a_run_saved_with_a_judged_end_later_shows_its_done_marker(self):
        with tempfile.TemporaryDirectory() as folder:
            transcript = write_transcript(folder, "session.jsonl", [
                user_message("09:00", "/auto-review"),
                assistant_message("09:55", "first pass"),
            ])
            runs = [{"transcript": str(transcript), "skill": "auto-review",
                     "start": parse_ts(at("09:00")), "end": parse_ts(at("09:55"))}]
            review_runs.capture_run_values(folder, PR_URL, runs)
            [saved_run] = review_runs.pr_record(folder, PR_URL)
            self.assertEqual(parse_ts(at("09:55")), saved_run["end"])
            self.assertTrue(saved_run["no_done_marker"])
            self.assertEqual(55, saved_run["harness_minutes"])
            self.assertEqual(0, saved_run["developer_minutes"])
            write_transcript(folder, "session.jsonl", [
                user_message("09:00", "/auto-review"),
                assistant_message("09:55", "first pass"),
                user_message("10:20", "that is a behavior bug"),
                assistant_message("10:40", "report\n" + DONE_MARKER),
            ])
            review_runs.capture_run_values(folder, PR_URL, runs)
            [saved_run] = review_runs.pr_record(folder, PR_URL)
        self.assertEqual(parse_ts(at("10:40")), saved_run["end"])
        self.assertFalse(saved_run["no_done_marker"])
        self.assertEqual(75, saved_run["harness_minutes"])
        self.assertEqual(25, saved_run["developer_minutes"])


def undated_request_copy(text):
    """A copy of an API request the transcript stores with no
    timestamp, replaying earlier message text."""
    return {"type": "api-request-blob", "message": {
        "role": "user", "content": [{"type": "text", "text": text}]}}


class UndatedMarkerCopyTest(unittest.TestCase):
    def test_should_end_the_run_at_the_next_dated_done_marker_when_an_undated_request_copy_replays_the_marker_first(self):
        with tempfile.TemporaryDirectory() as folder:
            transcript = write_transcript(folder, "session.jsonl", [
                user_message("09:00", "/quality-gate"),
                undated_request_copy("<!-- claude-done: quality-gate -->"),
                assistant_message("09:30", "gate report\n<!-- claude-done: quality-gate -->"),
                user_message("10:00", "thanks"),
            ])
            review_runs.capture_run_values(folder, PR_URL, [{
                "transcript": str(transcript), "skill": "quality-gate",
                "start": parse_ts(at("09:00")), "end": parse_ts(at("10:00"))}])
            [saved_run] = review_runs.pr_record(folder, PR_URL)
        self.assertEqual(parse_ts(at("09:30")), saved_run["end"])
        self.assertFalse(saved_run["no_done_marker"])
        self.assertEqual(30, saved_run["harness_minutes"])


class NoticeStartsClaudeTurnTest(unittest.TestCase):
    def test_should_measure_the_gap_from_that_later_turn_end_when_a_notice_starts_a_claude_turn_between_a_turn_end_and_the_developers_next_typed_message(self):
        with tempfile.TemporaryDirectory() as folder:
            path = write_transcript(folder, "session.jsonl", [
                user_message("09:40", "/auto-review"),
                assistant_message("10:00", "handed off to a background agent"),
                background_notice("10:22"),
                assistant_message("10:24", "the background agent finished"),
                user_message("10:25", "what did it find"),
                assistant_message("10:40", "report\n" + DONE_MARKER),
            ])
            run = review_runs.find_run(path, "auto-review")
            minutes = review_runs.run_minutes(path, run.start, run.end)
        self.assertEqual(1, minutes.developer)
        self.assertEqual(59, minutes.harness)


def on_pr_review_day(record):
    record["timestamp"] = record["timestamp"].replace(DAY, "2026-11-12")
    return record


class UnsubmittedPrReviewRunTest(unittest.TestCase):
    def test_should_save_the_done_marker_as_the_end_of_a_never_submitted_pr_review_run_and_count_its_harness_minutes(self):
        with tempfile.TemporaryDirectory() as folder:
            path = write_transcript(folder, "session.jsonl", [
                on_pr_review_day(user_message("09:00", "/pr-review")),
                on_pr_review_day(assistant_message(
                    "09:20", "review\n<!-- claude-done: pr-review -->")),
                on_pr_review_day(user_message("11:00", "a retry resends an order")),
            ])
            run = review_runs.find_run(path, "pr-review")
            review_runs.capture_run_values(folder, PR_URL, [{
                "transcript": str(path), "skill": "pr-review",
                "start": run.start, "end": run.end}])
            [saved_run] = review_runs.pr_record(folder, PR_URL)
        self.assertEqual(run.end, run.catch_end)
        self.assertEqual(20, saved_run["harness_minutes"])
        self.assertEqual(
            "2026-11-12",
            datetime.fromtimestamp(saved_run["end"], timezone.utc).strftime("%Y-%m-%d"))


def question_asked(clock, tool_use_id):
    return {"type": "assistant", "timestamp": at(clock),
            "message": {"role": "assistant", "content": [
                {"type": "tool_use", "id": tool_use_id,
                 "name": "AskUserQuestion", "input": {}}]}}


def question_answered(clock, tool_use_id):
    return {"type": "user", "timestamp": at(clock),
            "message": {"role": "user", "content": [
                {"type": "tool_result", "tool_use_id": tool_use_id,
                 "content": "Answer: yes"}]}}


class AskUserQuestionWaitTest(unittest.TestCase):
    def test_should_treat_the_wait_as_a_developer_message_gap_from_the_questions_tool_call_to_the_answer_when_a_run_waits_on_an_askuserquestion_answer(self):
        with tempfile.TemporaryDirectory() as folder:
            path = write_transcript(folder, "session.jsonl", [
                user_message("09:00", "/auto-review"),
                question_asked("09:10", "toolu_first"),
                question_answered("09:22", "toolu_first"),
                assistant_message("09:30", "continuing the review"),
                question_asked("09:40", "toolu_second"),
                question_answered("10:25", "toolu_second"),
                assistant_message("10:30", "report\n" + DONE_MARKER),
            ])
            run = review_runs.find_run(path, "auto-review")
            minutes = review_runs.run_minutes(path, run.start, run.end)
        self.assertEqual(12, minutes.developer)
        self.assertEqual(33, minutes.harness)


class JudgedEndFlaggedTest(unittest.TestCase):
    def test_should_have_the_agent_judge_the_runs_final_turn_and_flag_the_run_no_done_marker_if_a_review_runs_transcript_lacks_the_done_marker(self):
        with tempfile.TemporaryDirectory() as folder:
            transcript = write_transcript(folder, "session.jsonl", [
                user_message("10:00", "/quality-gate"),
                assistant_message("10:10", "first pass"),
                user_message("10:15", "check the retry path too"),
                assistant_message("10:40", "gate report, no marker"),
            ])
            review_runs.capture_run_values(folder, PR_URL, [{
                "transcript": str(transcript), "skill": "quality-gate",
                "start": parse_ts(at("10:00")), "end": parse_ts(at("10:40"))}])
            [saved_run] = review_runs.pr_record(folder, PR_URL)
        self.assertTrue(saved_run["no_done_marker"])
        self.assertEqual(parse_ts(at("10:40")), saved_run["end"])
        self.assertEqual(5, saved_run["developer_minutes"])
        self.assertEqual(35, saved_run["harness_minutes"])


class JudgedEndWithoutLegClampTest(unittest.TestCase):
    def test_should_judge_its_end_at_the_end_the_caller_passes_even_if_the_run_carries_an_earlier_leg_end_when_a_review_skill_run_by_a_non_review_skill_lacks_the_done_marker(self):
        with tempfile.TemporaryDirectory() as folder:
            transcript = write_transcript(folder, "session.jsonl", [
                user_message("09:50", "/implement"),
                assistant_message("10:00", "batch end: running quality-gate"),
                assistant_message("10:30", "quality-gate returned to implement"),
                assistant_message("11:20", "implement's next step finished"),
            ])
            review_runs.capture_run_values(folder, PR_URL, [{
                "transcript": str(transcript), "skill": "quality-gate",
                "start": parse_ts(at("10:00")), "end": parse_ts(at("11:20")),
                "leg_end": parse_ts(at("10:30"))}])
            [saved_run] = review_runs.pr_record(folder, PR_URL)
        self.assertTrue(saved_run["no_done_marker"])
        self.assertEqual(parse_ts(at("11:20")), saved_run["end"])
        self.assertEqual(80, saved_run["harness_minutes"])


if __name__ == "__main__":
    unittest.main()

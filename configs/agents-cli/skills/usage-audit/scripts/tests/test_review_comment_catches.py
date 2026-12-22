#!/usr/bin/env python3
"""Tests for review_comment_catches.py - how human PR comments
count as escapes against a PR's review runs.

Fixtures: plain dicts and Run tuples with fixed timestamps; each
comment carries the judgment an agent made outside this module.
Nothing here calls the network.

Usage:
  ./run-tests.py <path to this file>
"""

import json
import sys
import tempfile
import unicodedata
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).parent.parent
sys.path.insert(0, str(SCRIPTS))

review_runs = __import__("review_runs")
review_session_catches = __import__("review_session_catches")
review_comment_catches = __import__("review_comment_catches")
parse_ts = __import__("usage_report_core").parse_ts

MERGED_AT = parse_ts("2026-11-10T16:00:00Z")
ADDRESS_SIGNATURES = (
    "_via Claude Code (`address-pr-comments`)_",
    "_via Codex (`address-pr-comments`)_",
    "_via Claude Code (`address-pr-comments --auto`, juiz automático)_",
    "_via Codex (`address-pr-comments --auto`, juiz automático)_",
)


def done_run(start, end):
    return review_runs.Run(parse_ts(start), parse_ts(end), True, parse_ts(end))


def comment(url, at, **overrides):
    """A PR comment as the agent judged it; overrides may set
    author_kind, code_pushed_at, finding_outcome and the judged
    fields."""
    return {
        "url": url,
        "at": parse_ts(at),
        "author_kind": "teammate",
        "code_pushed_at": None,
        "changes_behavior": True,
        "names_stated_requirement": False,
        "asks_new_requirement": False,
        "finding_outcome": None,
        **overrides,
    }


def traced_reply(answered, at, outcome, deferral=False):
    """An address-pr-comments reply whose trace names the
    comment it answers (names) and the outcome kind. deferral
    marks a SKIPPED that is a deferral."""
    return {"names": answered["url"], "at": parse_ts(at),
            "outcome": outcome, "deferral": deferral}


def transcript_record(at, role, text):
    content = text if role == "user" else [{"type": "text", "text": text}]
    return {"type": role, "timestamp": at,
            "message": {"role": role, "content": content}}


class ReviewCommentCatchesTest(unittest.TestCase):
    def test_should_count_one_escape_for_that_pr_when_a_teammate_s_comment_on_the_developer_s_PR_reports_a_behavior_bug_after_the_AI_review_said_done_and_its_finding_ends_APPLIED(self):
        retry_resends_order = comment(
            "https://github.com/example/repo/pull/1#discussion_r1",
            "2026-11-10T14:20:00Z", finding_outcome="APPLIED")
        review_said_done = done_run(
            "2026-11-10T13:00:00Z", "2026-11-10T14:00:00Z")

        counts = review_comment_catches.count_comment_catches(
            [retry_resends_order], [review_said_done], MERGED_AT)

        self.assertEqual(counts["escapes"], 1)
        self.assertEqual(counts["pointers"], [retry_resends_order["url"]])

    def test_should_count_one_escape_when_the_developer_s_PR_comment_on_a_teammate_s_PR_posted_after_pr_review_s_review_was_submitted_reports_a_behavior_bug_no_finding_in_that_review_names(self):
        review_submitted_at_nine = done_run(
            "2026-11-10T08:30:00Z", "2026-11-10T09:00:00Z")
        retry_resends_order = comment(
            "https://github.com/example/repo/pull/2#issuecomment-2",
            "2026-11-10T09:40:00Z", author_kind="developer",
            matches_ai_finding=False)

        counts = review_comment_catches.count_comment_catches(
            [retry_resends_order], [review_submitted_at_nine], MERGED_AT)

        self.assertEqual(counts["escapes"], 1)
        self.assertEqual(counts["pointers"], [retry_resends_order["url"]])

    def test_should_count_one_escape_for_that_pr_when_the_developer_s_own_PR_comment_on_their_own_PR_reports_a_behavior_bug_after_the_AI_review_said_done(self):
        auto_review_done_at_eleven = done_run(
            "2026-11-10T10:30:00Z", "2026-11-10T11:00:00Z")
        null_due_date_crashes_sync = comment(
            "https://github.com/example/repo/pull/3#issuecomment-3",
            "2026-11-10T11:30:00Z", author_kind="developer",
            code_pushed_at=parse_ts("2026-11-10T10:00:00Z"))

        counts = review_comment_catches.count_comment_catches(
            [null_due_date_crashes_sync], [auto_review_done_at_eleven],
            MERGED_AT)

        self.assertEqual(counts["escapes"], 1)
        self.assertEqual(
            counts["pointers"], [null_due_date_crashes_sync["url"]])

    def test_should_count_one_invalid_suggestion_for_the_review_skill_that_owns_the_run_on_that_PR_when_an_address_skill_s_LLM_judge_marks_an_AI_finding_INVALID_why_with_evidence_below_it(self):
        retry_loop_never_ends = comment(
            "https://github.com/example/repo/pull/4#discussion_r4",
            "2026-11-10T14:20:00Z", author_kind="ai",
            run_skill="auto-review", finding_outcome="INVALID",
            evidence="src/sync/retry.ts:42")
        teammate_comment_judged_invalid = comment(
            "https://github.com/example/repo/pull/4#discussion_r5",
            "2026-11-10T14:30:00Z", run_skill="auto-review",
            finding_outcome="INVALID")
        footed_comment_declined_without_auto_solve = comment(
            "https://github.com/example/repo/pull/4#discussion_r6",
            "2026-11-10T14:40:00Z", author_kind="ai",
            run_skill="pr-review", finding_outcome=None)
        auto_review_done = done_run(
            "2026-11-10T13:00:00Z", "2026-11-10T14:00:00Z")

        invalid_by_skill = review_comment_catches.count_invalid_suggestions([
            retry_loop_never_ends, teammate_comment_judged_invalid,
            footed_comment_declined_without_auto_solve])
        counts = review_comment_catches.count_comment_catches(
            [retry_loop_never_ends], [auto_review_done], MERGED_AT)

        self.assertEqual(invalid_by_skill, {"auto-review": 1})
        self.assertEqual(counts["escapes"], 0)

    def test_should_count_it_as_a_catch_against_pr_review_when_the_developer_adds_a_comment_without_the_footer_to_pr_review_s_pending_review_and_submits_it(self):
        pending_review_posted_at_0845_submitted_at_nine = review_runs.Run(
            parse_ts("2026-11-10T08:30:00Z"), parse_ts("2026-11-10T08:45:00Z"),
            True, parse_ts("2026-11-10T09:00:00Z"))
        retry_resends_accepted_order = comment(
            "https://github.com/example/repo/pull/5#discussion_r7",
            "2026-11-10T08:55:00Z", author_kind="developer",
            code_pushed_at=parse_ts("2026-11-10T08:00:00Z"),
            matches_ai_finding=False, in_pending_review=True)

        counts = review_comment_catches.count_comment_catches(
            [retry_resends_accepted_order],
            [pending_review_posted_at_0845_submitted_at_nine], MERGED_AT)

        self.assertEqual(counts["escapes"], 1)
        self.assertEqual(
            counts["pointers"], [retry_resends_accepted_order["url"]])

    def test_should_not_count_it_as_an_escape_if_the_developer_s_PR_comment_on_a_teammate_s_PR_matches_a_finding_in_pr_review_s_submitted_review(self):
        review_submitted_at_nine = done_run(
            "2026-11-10T08:30:00Z", "2026-11-10T09:00:00Z")
        null_id_drops_the_record = comment(
            "https://github.com/example/repo/pull/6#issuecomment-8",
            "2026-11-10T09:40:00Z", author_kind="developer",
            matches_ai_finding=True)

        counts = review_comment_catches.count_comment_catches(
            [null_id_drops_the_record], [review_submitted_at_nine],
            MERGED_AT)

        self.assertEqual(counts["escapes"], 0)
        self.assertEqual(counts["pointers"], [])

    def test_should_not_count_it_as_an_invalid_suggestion_if_a_finding_ends_SKIPPED_whether_the_developer_did_not_apply_it_or_for_any_other_reason(self):
        skipped_with_the_developer_s_note = comment(
            "https://github.com/example/repo/pull/7#discussion_r10",
            "2026-11-10T14:20:00Z", author_kind="ai",
            run_skill="auto-review", finding_outcome="SKIPPED",
            developer_note="the caller already retries")
        skipped_with_no_note = comment(
            "https://github.com/example/repo/pull/7#discussion_r11",
            "2026-11-10T14:21:00Z", author_kind="ai",
            run_skill="auto-review", finding_outcome="SKIPPED")
        skipped_out_of_scope = comment(
            "https://github.com/example/repo/pull/7#discussion_r12",
            "2026-11-10T14:22:00Z", author_kind="ai",
            run_skill="auto-review",
            finding_outcome="SKIPPED (out of scope)")

        invalid_by_skill = review_comment_catches.count_invalid_suggestions([
            skipped_with_the_developer_s_note, skipped_with_no_note,
            skipped_out_of_scope])

        self.assertEqual(invalid_by_skill, {})

    def test_should_treat_it_as_AI_output_never_as_a_human_catch_if_a_comment_carries_pr_review_s_footer_gerado_por_IA_revisado_pelo_usuario(self):
        footer = "gerado por IA, revisado pelo usuário"
        footed_comment = comment(
            "https://github.com/example/repo/pull/8#discussion_r13",
            "2026-11-10T14:20:00Z", code_pushed_at=parse_ts(
                "2026-11-10T12:00:00Z"),
            body=f"A null id drops the record.\n\n{footer}")
        footed_comment_with_decomposed_a = comment(
            "https://github.com/example/repo/pull/8#discussion_r14",
            "2026-11-10T14:25:00Z", code_pushed_at=parse_ts(
                "2026-11-10T12:00:00Z"),
            body="A null id drops the record.\n\n"
                 + unicodedata.normalize("NFD", footer))
        review_said_done = done_run(
            "2026-11-10T13:00:00Z", "2026-11-10T14:00:00Z")

        counts = review_comment_catches.count_comment_catches(
            [footed_comment, footed_comment_with_decomposed_a],
            [review_said_done], MERGED_AT)

        self.assertEqual(
            unicodedata.normalize("NFD", footer) == footer, False)
        self.assertEqual(counts["escapes"], 0)
        self.assertEqual(counts["pointers"], [])

    def test_should_treat_it_as_AI_output_though_it_is_posted_under_the_developer_s_login_if_a_reply_carries_the_AI_signature_of_address_pr_comments(self):
        review_said_done = done_run(
            "2026-11-10T13:00:00Z", "2026-11-10T14:00:00Z")

        for signature in ADDRESS_SIGNATURES:
            with self.subTest(signature=signature):
                signed_reply = comment(
                    "https://github.com/example/repo/pull/9#discussion_r15",
                    "2026-11-10T14:20:00Z", author_kind="developer",
                    code_pushed_at=parse_ts("2026-11-10T12:00:00Z"),
                    body=f"A null due date crashes the sync.\n\n{signature}")

                counts = review_comment_catches.count_comment_catches(
                    [signed_reply], [review_said_done], MERGED_AT)

                self.assertEqual(counts["escapes"], 0)
                self.assertEqual(counts["pointers"], [])

    def test_should_never_count_it_as_a_human_catch_if_a_comment_comes_from_a_bot_account(self):
        failing_null_check_from_bot = comment(
            "https://github.com/example/repo/pull/10#issuecomment-16",
            "2026-11-10T14:20:00Z", author_kind="bot",
            code_pushed_at=parse_ts("2026-11-10T12:00:00Z"))
        review_said_done = done_run(
            "2026-11-10T13:00:00Z", "2026-11-10T14:00:00Z")

        counts = review_comment_catches.count_comment_catches(
            [failing_null_check_from_bot], [review_said_done], MERGED_AT)

        self.assertEqual(counts["escapes"], 0)
        self.assertEqual(counts["pointers"], [])

    def test_should_not_count_it_as_a_catch_if_a_reply_only_acknowledges(self):
        null_id_drops_the_record = comment(
            "https://github.com/example/repo/pull/11#discussion_r17",
            "2026-11-10T14:20:00Z")
        reply_done = comment(
            "https://github.com/example/repo/pull/11#discussion_r18",
            "2026-11-10T14:30:00Z", author_kind="developer",
            changes_behavior=False, body="done")
        reply_fixed_in_commit = comment(
            "https://github.com/example/repo/pull/11#discussion_r19",
            "2026-11-10T14:40:00Z", author_kind="developer",
            changes_behavior=False, body="fixed in abc123")
        review_said_done = done_run(
            "2026-11-10T13:00:00Z", "2026-11-10T14:00:00Z")

        counts = review_comment_catches.count_comment_catches(
            [null_id_drops_the_record, reply_done, reply_fixed_in_commit],
            [review_said_done], MERGED_AT)

        self.assertEqual(counts["escapes"], 1)
        self.assertEqual(
            counts["pointers"], [null_id_drops_the_record["url"]])

    def test_should_count_one_escape_when_two_comments_report_the_same_bug(self):
        teammate_reports_null_id = comment(
            "https://github.com/example/repo/pull/12#discussion_r20",
            "2026-11-10T14:20:00Z", finding_id="finding-1",
            catch_position=1)
        developer_reports_null_id = comment(
            "https://github.com/example/repo/pull/12#discussion_r21",
            "2026-11-10T14:30:00Z", author_kind="developer",
            finding_id="finding-1", catch_position=1)
        review_said_done = done_run(
            "2026-11-10T13:00:00Z", "2026-11-10T14:00:00Z")

        counts = review_comment_catches.count_comment_catches(
            [teammate_reports_null_id, developer_reports_null_id],
            [review_said_done], MERGED_AT)

        self.assertEqual(counts["escapes"], 1)
        self.assertEqual(
            counts["pointers"], [teammate_reports_null_id["url"]])

    def test_should_count_it_and_flag_it_no_evidence_never_drop_it_if_an_INVALID_record_has_no_evidence_below_it(self):
        invalid_with_path_line = comment(
            "https://github.com/example/repo/pull/13#discussion_r22",
            "2026-11-10T14:20:00Z", author_kind="ai",
            run_skill="auto-review", finding_outcome="INVALID",
            evidence="src/sync/record.ts:18")
        invalid_with_nothing_below = comment(
            "https://github.com/example/repo/pull/13#discussion_r23",
            "2026-11-10T14:21:00Z", author_kind="ai",
            run_skill="auto-review", finding_outcome="INVALID",
            evidence=None)

        findings = [invalid_with_path_line, invalid_with_nothing_below]
        invalid_by_skill = review_comment_catches.count_invalid_suggestions(
            findings)
        flagged = review_comment_catches.invalid_without_evidence(findings)

        self.assertEqual(invalid_by_skill, {"auto-review": 2})
        self.assertEqual(flagged, [invalid_with_nothing_below["url"]])

    def test_should_count_two_escapes_when_one_comment_reports_two_bugs(self):
        one_comment_url = "https://github.com/example/repo/pull/14#discussion_r24"
        null_id_drops_the_record = comment(
            one_comment_url, "2026-11-10T14:20:00Z",
            finding_id="finding-2", catch_position=1)
        retry_resends_accepted_order = comment(
            one_comment_url, "2026-11-10T14:20:00Z",
            finding_id="finding-2", catch_position=2)
        review_said_done = done_run(
            "2026-11-10T13:00:00Z", "2026-11-10T14:00:00Z")

        counts = review_comment_catches.count_comment_catches(
            [null_id_drops_the_record, retry_resends_accepted_order],
            [review_said_done], MERGED_AT)

        self.assertEqual(counts["escapes"], 2)
        self.assertEqual(counts["pointers"], [one_comment_url] * 2)

    def test_should_still_count_the_invalid_suggestion_for_the_run_that_raised_it_when_address_ai_comments_marks_a_finding_INVALID_and_then_strips_its_markers(self):
        review_finding_marked_invalid = comment(
            "https://github.com/example/repo/pull/15#discussion_r25",
            "2026-11-10T14:20:00Z", author_kind="ai",
            run_skill="auto-review", finding_outcome="INVALID",
            evidence="src/sync/record.ts:18", marker_stripped=True)
        developer_instruction_marked_invalid = comment(
            "https://github.com/example/repo/pull/15#discussion_r26",
            "2026-11-10T14:21:00Z", author_kind="developer",
            run_skill=None, finding_outcome="INVALID",
            evidence="src/sync/record.ts:18", marker_stripped=True)

        invalid_by_skill = review_comment_catches.count_invalid_suggestions([
            review_finding_marked_invalid,
            developer_instruction_marked_invalid])

        self.assertEqual(invalid_by_skill, {"auto-review": 1})

    def test_should_recognise_the_submitted_review_only_through_pr_review_s_own_mark_when_the_developer_deletes_every_finding_from_pr_review_s_pending_review_before_submitting_it(self):
        merged_in_december = parse_ts("2026-12-10T16:00:00Z")
        before_the_mark_shipped = comment(
            "https://github.com/example/repo/pull/16#issuecomment-27",
            "2026-09-12T10:00:00Z", author_kind="developer",
            matches_ai_finding=False)
        after_the_mark_shipped = comment(
            "https://github.com/example/repo/pull/17#issuecomment-28",
            "2026-12-03T10:30:00Z", author_kind="developer",
            matches_ai_finding=False)
        records = [
            transcript_record(
                "2026-12-03T09:00:00Z", "user", "/pr-review"),
            transcript_record(
                "2026-12-03T09:20:00Z", "assistant",
                "review posted\n"
                "<!-- claude-done: pr-review scope=main..feat/x "
                "review=4242 -->"),
        ]
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "session.jsonl"
            path.write_text("".join(
                json.dumps(record) + "\n" for record in records))
            run_with_every_finding_deleted = review_runs.find_run(
                path, "pr-review",
                submitted_at=parse_ts("2026-12-03T10:00:00Z"))

        self.assertTrue(run_with_every_finding_deleted.done_marker_found)
        no_run_before_the_mark = review_comment_catches.count_comment_catches(
            [before_the_mark_shipped], [], merged_in_december)
        pr_review_run = review_comment_catches.count_comment_catches(
            [after_the_mark_shipped], [run_with_every_finding_deleted],
            merged_in_december)
        self.assertEqual(no_run_before_the_mark["escapes"], 0)
        self.assertEqual(pr_review_run["escapes"], 1)
        self.assertEqual(
            pr_review_run["pointers"], [after_the_mark_shipped["url"]])

    def test_should_keep_the_record_in_unlinked_runs_and_out_of_every_rate_while_an_INVALID_record_s_raising_run_is_unlinked(self):
        field_is_never_null = comment(
            "https://github.com/example/repo/pull/18#discussion_r29",
            "2026-11-10T14:20:00Z", author_kind="ai",
            run_skill="auto-review", finding_outcome="INVALID",
            evidence="src/sync/record.ts:18",
            run={"repo": "example/repo", "branch": "feat/x",
                 "end": parse_ts("2026-11-10T14:00:00Z"),
                 "reviewed_commit": "abc123"})
        pr_open_when_the_run_ended = {
            "url": "https://github.com/example/repo/pull/18",
            "repo": "example/repo", "head_branch": "feat/x",
            "opened_at": parse_ts("2026-11-10T13:00:00Z"),
            "closed_at": None, "commits": ["abc123"]}

        before_any_pr_opens = review_comment_catches.link_invalid_records(
            [field_is_never_null], [])
        once_the_pr_opens = review_comment_catches.link_invalid_records(
            [field_is_never_null], [pr_open_when_the_run_ended])

        self.assertEqual(before_any_pr_opens["linked"], {})
        self.assertEqual(
            before_any_pr_opens["unlinked"], [field_is_never_null["url"]])
        self.assertEqual(once_the_pr_opens["unlinked"], [])
        pr_findings = once_the_pr_opens["linked"][
            pr_open_when_the_run_ended["url"]]
        self.assertEqual(
            review_comment_catches.count_invalid_suggestions(pr_findings),
            {"auto-review": 1})

    def test_should_still_link_a_comment_catch_finding_only_to_a_PR_open_at_its_run_s_end(self):
        field_is_never_null = comment(
            "https://github.com/example/repo/pull/20#discussion_r33",
            "2026-11-10T16:20:00Z", author_kind="ai",
            run_skill="quality-gate", finding_outcome="INVALID",
            evidence="src/sync/record.ts:18",
            run={"repo": "example/repo", "branch": "feat/x",
                 "end": parse_ts("2026-11-10T14:00:00Z"),
                 "reviewed_commit": "abc123"})
        pr_opened_after_the_run_ended = {
            "url": "https://github.com/example/repo/pull/20",
            "repo": "example/repo", "head_branch": "feat/x",
            "opened_at": parse_ts("2026-11-10T15:00:00Z"),
            "closed_at": None, "commits": ["abc123"]}

        linked = review_comment_catches.link_invalid_records(
            [field_is_never_null], [pr_opened_after_the_run_ended])

        self.assertEqual(linked["linked"], {})
        self.assertEqual(linked["unlinked"], [field_is_never_null["url"]])

    def test_should_still_treat_the_comment_as_AI_output_if_a_comment_s_footer_line_carries_surrounding_spaces_or_a_trailing_r_n(self):
        footer = "gerado por IA, revisado pelo usuário"
        footer_with_spaces_and_crlf = comment(
            "https://github.com/example/repo/pull/19#discussion_r30",
            "2026-11-10T14:20:00Z",
            code_pushed_at=parse_ts("2026-11-10T12:00:00Z"),
            body=f"A null id drops the record.\r\n\r\n  {footer}  \r\n")
        footer_followed_by_blank_line = comment(
            "https://github.com/example/repo/pull/19#discussion_r31",
            "2026-11-10T14:25:00Z",
            code_pushed_at=parse_ts("2026-11-10T12:00:00Z"),
            body=f"A null id drops the record.\n\n{footer}\n\n")
        review_said_done = done_run(
            "2026-11-10T13:00:00Z", "2026-11-10T14:00:00Z")

        counts = review_comment_catches.count_comment_catches(
            [footer_with_spaces_and_crlf, footer_followed_by_blank_line],
            [review_said_done], MERGED_AT)

        self.assertEqual(counts["escapes"], 0)
        self.assertEqual(counts["pointers"], [])

    def settle_retry_resend_after_unsubmitted_review(self, pr):
        """The settled counts of one developer comment posted
        after a pr-review run whose review was never submitted,
        and that comment's URL."""
        unsubmitted_review = review_runs.Run(
            parse_ts("2026-11-12T09:00:00Z"), parse_ts("2026-11-12T09:20:00Z"),
            True, parse_ts("2026-11-12T09:20:00Z"))
        retry_resends_accepted_order = comment(
            "https://github.com/example/repo/pull/160#issuecomment-60",
            "2026-11-12T11:00:00Z", author_kind="developer",
            matches_ai_finding=False)
        settled = review_comment_catches.settle_unsubmitted_run_comments(
            [retry_resends_accepted_order], unsubmitted_review, [], pr)
        return settled, retry_resends_accepted_order["url"]

    def test_should_drop_a_comment_after_an_unsubmitted_pr_review_run_when_the_PR_closes(self):
        settled, _ = self.settle_retry_resend_after_unsubmitted_review(
            {"state": "closed"})

        self.assertEqual(settled["held"], [])
        self.assertEqual(settled["no_review_run"], 0)
        self.assertEqual(settled["escapes"], 0)

    def test_should_hold_a_comment_after_an_unsubmitted_pr_review_run_while_the_PR_is_open(self):
        settled, url = self.settle_retry_resend_after_unsubmitted_review(
            {"state": "open"})

        self.assertEqual(settled["held"], [url])
        self.assertEqual(settled["no_review_run"], 0)

    def test_should_count_a_comment_after_an_unsubmitted_pr_review_run_in_no_review_run_when_the_PR_merges(self):
        settled, _ = self.settle_retry_resend_after_unsubmitted_review(
            {"state": "merged", "merged_at": parse_ts("2026-11-12T16:00:00Z")})

        self.assertEqual(settled["held"], [])
        self.assertEqual(settled["no_review_run"], 1)
        self.assertEqual(settled["escapes"], 0)

    def test_should_keep_a_comment_after_an_unsubmitted_pr_review_run_in_no_review_run_when_the_review_is_submitted_after_the_merge(self):
        settled, _ = self.settle_retry_resend_after_unsubmitted_review(
            {"state": "merged", "merged_at": parse_ts("2026-11-12T15:00:00Z"),
             "submitted_at": parse_ts("2026-11-12T17:00:00Z")})

        self.assertEqual(settled["no_review_run"], 1)

    def test_should_judge_the_submit_status_as_of_the_merge_when_the_first_capture_after_a_PR_s_merge_also_sees_a_later_submit_of_its_pr_review_review(self):
        review_with_done_marker_at_0920 = review_runs.Run(
            parse_ts("2026-11-12T09:00:00Z"), parse_ts("2026-11-12T09:20:00Z"),
            True, parse_ts("2026-11-12T09:20:00Z"))
        retry_resends_accepted_order = comment(
            "https://github.com/example/repo/pull/162#issuecomment-62",
            "2026-11-12T11:00:00Z", author_kind="developer",
            matches_ai_finding=False)

        first_capture_after_the_merge = (
            review_comment_catches.settle_unsubmitted_run_comments(
                [retry_resends_accepted_order],
                review_with_done_marker_at_0920, [],
                {"state": "merged",
                 "merged_at": parse_ts("2026-11-12T15:00:00Z"),
                 "submitted_at": parse_ts("2026-11-12T17:00:00Z")}))

        self.assertEqual(first_capture_after_the_merge["no_review_run"], 1)
        self.assertEqual(first_capture_after_the_merge["escapes"], 0)
        self.assertEqual(first_capture_after_the_merge["pointers"], [])
        self.assertFalse(
            first_capture_after_the_merge["pr_review_in_denominator"])

    def test_should_count_catches_from_every_page_when_a_PR_s_comments_span_more_than_one_page_of_GitHub_s_API_results(self):
        review_said_done = done_run(
            "2026-11-10T13:00:00Z", "2026-11-10T14:00:00Z")
        base_url = "https://github.com/example/repo/pull/20#issuecomment-"
        acknowledgements = [
            comment(f"{base_url}{number}", "2026-11-10T14:30:00Z",
                    changes_behavior=False, matches_ai_finding=False)
            for number in range(1, 151)]
        retry_resends_accepted_order = comment(
            f"{base_url}120", "2026-11-10T14:30:00Z",
            matches_ai_finding=False)
        acknowledgements[119] = retry_resends_accepted_order
        first_page = acknowledgements[:100]
        second_page = acknowledgements[100:]

        every_page_loaded = review_comment_catches.count_comment_pages(
            [first_page, second_page], [review_said_done], MERGED_AT)
        second_page_failed_after_its_retries = (
            review_comment_catches.count_comment_pages(
                [first_page, None], [review_said_done], MERGED_AT))

        self.assertEqual(every_page_loaded["escapes"], 1)
        self.assertEqual(
            every_page_loaded["pointers"],
            [retry_resends_accepted_order["url"]])
        self.assertIsNone(second_page_failed_after_its_retries)

    def test_should_count_only_the_APPLIED_one_when_the_address_skill_outcome_of_a_PR_comment_s_finding_is_APPLIED_a_SKIPPED_that_is_no_deferral_or_INVALID(self):
        review_said_done = done_run(
            "2026-11-10T13:00:00Z", "2026-11-10T14:00:00Z")
        null_id_drops_record = comment(
            "https://github.com/example/repo/pull/161#discussion_r71",
            "2026-11-10T14:20:00Z", matches_ai_finding=False)
        retry_resends_accepted_order = comment(
            "https://github.com/example/repo/pull/161#pullrequestreview-72",
            "2026-11-10T14:25:00Z", matches_ai_finding=False)
        timeout_is_too_short = comment(
            "https://github.com/example/repo/pull/161#issuecomment-73",
            "2026-11-10T14:30:00Z", matches_ai_finding=False)
        comments = [null_id_drops_record, retry_resends_accepted_order,
                    timeout_is_too_short]
        replies = [
            traced_reply(null_id_drops_record, "2026-11-10T15:00:00Z",
                         "INVALID"),
            traced_reply(retry_resends_accepted_order,
                         "2026-11-10T15:01:00Z", "APPLIED"),
            traced_reply(timeout_is_too_short, "2026-11-10T15:02:00Z",
                         "SKIPPED"),
        ]

        counts = review_comment_catches.count_own_pr_comment_catches(
            comments, replies, [review_said_done], MERGED_AT)
        counted = review_comment_catches.comments_with_counting_outcome(
            comments, replies)
        counted_by_review = review_session_catches.count_catches(
            counted, [review_said_done], MERGED_AT)
        counted_with_no_run = review_session_catches.count_no_review_run(
            counted, [], MERGED_AT)

        self.assertEqual(counts["escapes"], 1)
        self.assertEqual(
            counts["pointers"], [retry_resends_accepted_order["url"]])
        self.assertEqual(
            [kept["url"] for kept in counted],
            [retry_resends_accepted_order["url"]])
        self.assertEqual(counted_by_review["style_suggestions"], 0)
        self.assertEqual(counted_with_no_run, 1)

    def test_should_count_it_by_its_latest_outcome_only_when_a_PR_comment_s_finding_has_no_outcome_or_a_later_outcome_replaces_it(self):
        review_said_done = done_run(
            "2026-11-10T13:00:00Z", "2026-11-10T14:00:00Z")
        null_id_drops_record = comment(
            "https://github.com/example/repo/pull/162#discussion_r81",
            "2026-11-10T14:20:00Z", matches_ai_finding=False)
        retry_resends_accepted_order = comment(
            "https://github.com/example/repo/pull/162#discussion_r82",
            "2026-11-10T14:25:00Z", matches_ai_finding=False)
        replies = [
            traced_reply(retry_resends_accepted_order,
                         "2026-11-10T15:00:00Z", "SKIPPED"),
            traced_reply(retry_resends_accepted_order,
                         "2026-11-10T15:30:00Z", "APPLIED"),
        ]

        counts = review_comment_catches.count_own_pr_comment_catches(
            [null_id_drops_record, retry_resends_accepted_order],
            replies, [review_said_done], MERGED_AT)

        self.assertEqual(counts["escapes"], 1)
        self.assertEqual(
            counts["pointers"], [retry_resends_accepted_order["url"]])

    def test_should_count_a_backfilled_comment_on_a_PR_merged_before_the_outcome_naming_trace_shipped_as_APPLIED_only_when_its_signed_reply_opens_with_a_commit_URL_of_that_PR(self):
        review_said_done = done_run(
            "2026-11-10T13:00:00Z", "2026-11-10T14:00:00Z")
        pr_url = "https://github.com/example/repo/pull/163"
        null_id_drops_record = comment(
            f"{pr_url}#discussion_r91", "2026-11-10T14:20:00Z",
            matches_ai_finding=False, thread="thread-null-id")
        retry_should_back_off = comment(
            f"{pr_url}#discussion_r92", "2026-11-10T14:25:00Z",
            matches_ai_finding=False, thread="thread-retry")
        cache_never_expires = comment(
            f"{pr_url}#discussion_r93", "2026-11-10T15:10:00Z",
            matches_ai_finding=False, thread="thread-null-id")
        timeout_is_too_short = comment(
            f"{pr_url}#discussion_r94", "2026-11-10T14:30:00Z",
            matches_ai_finding=False, thread="thread-timeout")
        blank_name_crashes = comment(
            f"{pr_url}#discussion_r95", "2026-11-10T14:35:00Z",
            matches_ai_finding=False, thread="thread-name")

        for signature in ADDRESS_SIGNATURES:
            with self.subTest(signature=signature):
                replies = [
                    {"at": parse_ts("2026-11-10T15:00:00Z"),
                     "thread": "thread-null-id",
                     "body": f"Feito {pr_url}/commits/abc123\n\n{signature}"},
                    {"at": parse_ts("2026-11-10T15:05:00Z"),
                     "thread": "thread-retry",
                     "body": "A backoff already exists: the client retries "
                             f"through {pr_url}/commits/def456\n\n{signature}"},
                    {"at": parse_ts("2026-11-10T15:06:00Z"),
                     "thread": "thread-timeout",
                     "body": "Feito https://github.com/example/repo/pull/164/"
                             f"commits/fed789\n\n{signature}"},
                    {"at": parse_ts("2026-11-10T15:07:00Z"),
                     "thread": "thread-name",
                     "body": f"Feito {pr_url}/commits/aaa111"},
                ]

                counts = review_comment_catches.count_own_pr_comment_catches(
                    [null_id_drops_record, retry_should_back_off,
                     cache_never_expires, timeout_is_too_short,
                     blank_name_crashes],
                    replies, [review_said_done], MERGED_AT, pr_url=pr_url)

                self.assertEqual(counts["escapes"], 1)
                self.assertEqual(counts["pointers"], [null_id_drops_record["url"]])

    def test_should_count_an_own_PR_comment_with_no_traced_reply_as_APPLIED_when_its_signed_reply_after_any_re_prefix_is_today_s_Apply_reply_whatever_the_PR_s_merge_date(self):
        review_said_done = done_run(
            "2026-11-10T13:00:00Z", "2026-11-10T14:00:00Z")
        pr_url = "https://github.com/example/repo/pull/164"
        signature = "_via Claude Code (`address-pr-comments`)_"
        null_id_drops_record = comment(
            f"{pr_url}#discussion_r101", "2026-11-10T14:20:00Z",
            matches_ai_finding=False, thread="thread-null-id")
        retry_resends_order = comment(
            f"{pr_url}#issuecomment-102", "2026-11-10T14:25:00Z",
            matches_ai_finding=False, author_login="bob")
        cache_never_expires = comment(
            f"{pr_url}#discussion_r103", "2026-11-10T14:30:00Z",
            matches_ai_finding=False, thread="thread-cache")
        replies = [
            {"at": parse_ts("2026-11-10T15:00:00Z"),
             "thread": "thread-null-id",
             "body": f"Good catch, fixed it {pr_url}/commits/abc123"
                     f"\n\n{signature}"},
            {"at": parse_ts("2026-11-10T15:05:00Z"),
             "body": f"@bob re: {retry_resends_order['url']} - "
                     f"{pr_url}/commits/def456\n\n{signature}"},
            {"at": parse_ts("2026-11-10T15:10:00Z"),
             "thread": "thread-cache",
             "body": f"Good catch, fixed it, thanks {pr_url}/commits/"
                     f"fed789\n\n{signature}"},
        ]

        counts = review_comment_catches.count_own_pr_comment_catches(
            [null_id_drops_record, retry_resends_order,
             cache_never_expires],
            replies, [review_said_done], MERGED_AT, pr_url=pr_url)

        self.assertEqual(counts["escapes"], 2)
        self.assertEqual(
            counts["pointers"],
            [null_id_drops_record["url"], retry_resends_order["url"]])

    def test_should_count_each_comment_by_the_traced_reply_that_names_it_when_an_inline_thread_holds_a_later_comment_with_its_own_finding(self):
        review_said_done = done_run(
            "2026-11-10T13:00:00Z", "2026-11-10T14:00:00Z")
        null_id_drops_record = comment(
            "https://github.com/example/repo/pull/165#discussion_r111",
            "2026-11-10T14:20:00Z", matches_ai_finding=False,
            thread="thread-null-id")
        timeout_is_too_short = comment(
            "https://github.com/example/repo/pull/165#discussion_r112",
            "2026-11-10T14:40:00Z", matches_ai_finding=False,
            thread="thread-null-id")
        replies = [
            traced_reply(null_id_drops_record,
                         "2026-11-10T14:30:00Z", "APPLIED"),
            traced_reply(timeout_is_too_short,
                         "2026-11-10T14:50:00Z", "INVALID"),
        ]

        counts = review_comment_catches.count_own_pr_comment_catches(
            [null_id_drops_record, timeout_is_too_short],
            replies, [review_said_done], MERGED_AT)

        self.assertEqual(counts["escapes"], 1)
        self.assertEqual(counts["pointers"], [null_id_drops_record["url"]])

    def test_should_count_its_comment_by_a_later_Apply_reply_until_someone_else_comments_when_the_developer_re_runs_a_teammate_s_inline_thread_before_the_outcome_naming_trace_shipped(self):
        review_said_done = done_run(
            "2026-11-10T13:00:00Z", "2026-11-10T14:00:00Z")
        pr_url = "https://github.com/example/repo/pull/166"
        signature = "_via Claude Code (`address-pr-comments`)_"

        def reply(at, thread, body, author="developer"):
            """A thread entry after its opening comment: author
            is developer for a note, and a signed reply's body
            ends with the signature."""
            return {"at": parse_ts(at), "thread": thread,
                    "author": author, "body": body}

        def signed(at, thread, body):
            return reply(at, thread, f"{body}\n\n{signature}")

        null_id_drops_record = comment(
            f"{pr_url}#discussion_r121", "2026-11-10T14:20:00Z",
            matches_ai_finding=False, thread="thread-null-id")
        timeout_is_too_short = comment(
            f"{pr_url}#discussion_r122", "2026-11-10T14:50:00Z",
            matches_ai_finding=False, thread="thread-timeout")
        retry_should_back_off = comment(
            f"{pr_url}#discussion_r123", "2026-11-10T15:05:00Z",
            matches_ai_finding=False, thread="thread-timeout")
        blank_name_crashes = comment(
            f"{pr_url}#discussion_r124", "2026-11-10T15:20:00Z",
            author_kind="developer", matches_ai_finding=False,
            thread="thread-blank-name")
        log_level_is_wrong = comment(
            f"{pr_url}#discussion_r125", "2026-11-10T15:30:00Z",
            author_kind="developer", matches_ai_finding=False,
            thread="thread-blank-name")
        replies = [
            reply("2026-11-10T14:25:00Z", "thread-null-id",
                  "AI?: is this a bug?"),
            signed("2026-11-10T14:30:00Z", "thread-null-id",
                   "A null id makes the sync drop the record."),
            reply("2026-11-10T14:40:00Z", "thread-null-id", "AI!: apply"),
            signed("2026-11-10T14:45:00Z", "thread-null-id",
                   f"{pr_url}/commits/aaa111"),
            reply("2026-11-10T14:55:00Z", "thread-timeout", "AI!: apply"),
            signed("2026-11-10T15:00:00Z", "thread-timeout",
                   "The timeout matches the upstream limit."),
            reply("2026-11-10T15:10:00Z", "thread-timeout", "AI!: apply"),
            signed("2026-11-10T15:15:00Z", "thread-timeout",
                   f"{pr_url}/commits/bbb222"),
            signed("2026-11-10T15:25:00Z", "thread-blank-name",
                   "A blank name is rejected before it reaches here."),
            signed("2026-11-10T15:35:00Z", "thread-blank-name",
                   f"{pr_url}/commits/ccc333"),
        ]

        counts = review_comment_catches.count_own_pr_comment_catches(
            [null_id_drops_record, timeout_is_too_short,
             retry_should_back_off, blank_name_crashes,
             log_level_is_wrong],
            replies, [review_said_done], MERGED_AT, pr_url=pr_url)

        self.assertEqual(counts["escapes"], 3)
        self.assertEqual(
            counts["pointers"],
            [null_id_drops_record["url"], retry_should_back_off["url"],
             log_level_is_wrong["url"]])


if __name__ == "__main__":
    unittest.main()

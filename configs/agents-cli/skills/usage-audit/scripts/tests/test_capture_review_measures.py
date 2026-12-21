#!/usr/bin/env python3
"""Tests for capture-review-measures.py - the runner that
every report read and every batch /improve-from-user run
calls.

Fixtures: synthetic PRs, comments and transcripts in a temp dir.
GitHub, the transcripts folder and the clock are injected fakes,
so nothing here calls the network or a real gh.

Usage:
  ./run-tests.py <path to this file>
"""

import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from collections.abc import Callable
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock
from urllib.parse import parse_qs, urlparse

SCRIPTS = Path(__file__).parent.parent
REPO_ROOT = SCRIPTS.parents[4]
sys.path.insert(0, str(SCRIPTS))
sys.path.insert(0, str(Path(__file__).parent))

load_script = __import__("script_loader").load_script

review_runs = __import__("review_runs")
review_session_catches = __import__("review_session_catches")
parse_ts = __import__("usage_report_core").parse_ts
learning_store = review_runs.learning_store()
RETENTION_DAYS = __import__("retention").RETENTION_DAYS


capture = load_script("capture_review_measures", "capture-review-measures.py")

NOW = datetime(2026, 11, 24, 12, 0, tzinfo=timezone.utc)
REPO = "example/repo"
PR_URL_PREFIX = f"https://github.com/{REPO}/pull/"
MERGED_AT = parse_ts("2026-11-23T16:00:00Z")
MERGED_SHA = "9f2c4e7a1b3d5f60718293a4b5c6d7e8f9012345"
APPLIED_FIX_SHA = "3f9c1d2e7a4b5c60718293a4b5c6d7e8f9012345"
RECENT = NOW - timedelta(days=1)
LONG_AGO = NOW - timedelta(days=10)


def pr_url(number):
    return f"{PR_URL_PREFIX}{number}"


def search_merged_pr_7(repo, since):
    return [{"url": pr_url(7), "number": 7, "merged_at": MERGED_AT,
             "merged_sha": MERGED_SHA}]


def done_run():
    return review_runs.Run(
        parse_ts("2026-11-22T09:00:00Z"), parse_ts("2026-11-22T09:30:00Z"),
        True, parse_ts("2026-11-22T09:30:00Z"))


def human_comment(url, comment_id=2001):
    """A teammate's comment, judged an escape, posted after the
    review run said done and before the merge. comment_id is
    GitHub's id field, and a comment with no in_reply_to_id
    starts its thread."""
    return {
        "id": comment_id,
        "url": url,
        "body": "The retry never stops when the queue is empty.",
        "at": parse_ts("2026-11-22T10:00:00Z"),
        "author_kind": "teammate",
        "code_pushed_at": None,
        "changes_behavior": True,
        "names_stated_requirement": False,
        "asks_new_requirement": False,
        "finding_outcome": None,
    }


def identity_classifier(*, pr, pages):
    """The classifier for fixtures whose comments are already
    judged: it returns the pages as they are."""
    return pages


def undecided(comment):
    """The comment as GitHub reads it before any classifier
    ran: every judged field None."""
    return {**comment, "code_pushed_at": None, "changes_behavior": None,
            "names_stated_requirement": None, "asks_new_requirement": None,
            "finding_outcome": None}


def transcript_record(role, clock, content):
    return {"type": role, "timestamp": f"2026-11-22T{clock}:00Z",
            "message": {"role": role, "content": content}}


class FakeGitHub:
    """Answers a PR search only with the PRs updated after
    since, and records every search and every PR whose comments
    it served."""

    def __init__(self, updated_at_by_number, comments_by_number,
                 unreadable_numbers=(), is_authentication_failing=False):
        self.updated_at_by_number = updated_at_by_number
        self.comments_by_number = comments_by_number
        self.unreadable_numbers = set(unreadable_numbers)
        self.is_authentication_failing = is_authentication_failing
        self.searches = []
        self.comment_reads = []

    def search_prs(self, repo, since):
        self.searches.append((repo, since))
        if self.is_authentication_failing:
            raise capture.SourceUnreadable("GitHub authentication failed")
        return [
            {"url": pr_url(number), "number": number, "merged_at": MERGED_AT,
             "merged_sha": MERGED_SHA}
            for number, updated_at in self.updated_at_by_number.items()
            if since is None or updated_at > since]

    def fetch_comment_pages(self, pr):
        self.comment_reads.append(pr["url"])
        if pr["number"] in self.unreadable_numbers:
            raise capture.SourceUnreadable("GitHub answered 502")
        return [[human_comment(f"{pr['url']}#comment-{index}")
                 for index in range(self.comments_by_number[pr["number"]])]]


class CaptureRunnerTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        root = Path(folder.name)
        self.counts_path = root / "counts.json"
        self.pointers_folder = root / "review-pointers"
        self.run_values_folder = root / "run-values"
        for made in (self.pointers_folder, self.run_values_folder):
            made.mkdir()
        self.learning_folder = root / learning_store.LEARNING_FOLDER_NAME
        self.transcripts_folder = root / "transcripts"
        self.transcripts_folder.mkdir()
        self.secret_path = self.pointers_folder / learning_store.SECRET_FILE_NAME

    def write_transcript(self, name):
        path = self.transcripts_folder / name
        records = [
            transcript_record("user", "09:00", "/auto-review"),
            transcript_record("assistant", "09:10", [{"type": "text", "text": "first pass"}]),
            transcript_record("user", "09:28", "continue"),
            transcript_record("assistant", "09:30", [{"type": "text", "text": "done"}]),
        ]
        path.write_text("".join(json.dumps(record) + "\n" for record in records))
        return path

    def write_marked_transcript(self, name):
        """A transcript whose run ends at its done marker."""
        path = self.transcripts_folder / name
        records = [
            transcript_record("user", "09:00", "/auto-review"),
            transcript_record("assistant", "09:30", [
                {"type": "text", "text": "report\n<!-- claude-done: auto-review -->"}]),
        ]
        path.write_text("".join(json.dumps(record) + "\n" for record in records))
        return path

    def run_capture(self, github, transcripts_updated_at,
                    is_transcripts_unreadable=False,
                    **overrides):
        """Run the capture over the fakes; the dict maps each
        transcript to when it last changed. overrides may hold
        repos, now, is_headroom_go, runs_for_pr, or
        fetch_comment_pages, search_prs and classify_comments to
        replace the fake GitHub's readers; classify_comments
        defaults to identity_classifier."""
        self.transcript_reads = []
        self.transcript_prs = []

        def changed_transcripts(since):
            if is_transcripts_unreadable:
                raise capture.SourceUnreadable("transcripts folder unreadable")
            return [path for path, updated_at in transcripts_updated_at.items()
                    if since is None or updated_at > since]

        def runs_in_transcript(path, prs):
            self.transcript_reads.append(path)
            self.transcript_prs.append(prs)
            return [{"pr_url": pr_url(7), "transcript": str(path),
                     "skill": "auto-review",
                     "start": parse_ts("2026-11-22T09:00:00Z"),
                     "end": parse_ts("2026-11-22T09:30:00Z")}]

        return capture.run_capture(
            repos=list(overrides.get("repos", (REPO,))),
            stores=overrides.get("stores", capture.Stores(
                counts_path=self.counts_path,
                pointers_folder=self.pointers_folder,
                run_values_folder=self.run_values_folder,
                learning_folder=self.learning_folder)),
            readers=capture.Readers(
                search_prs=overrides.get("search_prs", github.search_prs),
                fetch_comment_pages=overrides.get(
                    "fetch_comment_pages", github.fetch_comment_pages),
                runs_for_pr=overrides.get("runs_for_pr", lambda pr: [done_run()]),
                changed_transcripts=changed_transcripts,
                runs_in_transcript=overrides.get(
                    "runs_in_transcript", runs_in_transcript),
                is_headroom_go=overrides.get("is_headroom_go", lambda: True),
                classify_comments=overrides.get(
                    "classify_comments", identity_classifier),
                fetch_review_submit=overrides.get("fetch_review_submit")),
            now=overrides.get("now", NOW))

    def test_should_read_only_the_activity_since_each_source_s_last_success_count_every_event_in_it_and_never_hold_up_a_session_start_whatever_starts_a_capture(self):
        github_source = capture.github_source(REPO)
        four_days_ago = NOW - timedelta(days=4)
        two_days_ago = NOW - timedelta(days=2)
        capture.write_last_success(self.pointers_folder, {
            github_source: four_days_ago, capture.TRANSCRIPTS_SOURCE: two_days_ago})
        github = FakeGitHub(
            updated_at_by_number={
                number: RECENT if number in (7, 23) else LONG_AGO
                for number in range(1, 41)},
            comments_by_number={number: 2 if number == 7 else 1 for number in range(1, 41)})
        changed = self.write_transcript("changed.jsonl")
        unchanged = [self.write_transcript("older-1.jsonl"), self.write_transcript("older-2.jsonl")]
        transcripts_updated_at = {changed: RECENT, unchanged[0]: LONG_AGO, unchanged[1]: LONG_AGO}

        self.run_capture(github, transcripts_updated_at)

        self.assertEqual([(REPO, four_days_ago)], github.searches)
        self.assertEqual([pr_url(7), pr_url(23)], github.comment_reads)
        self.assertEqual([changed], self.transcript_reads)
        secret = learning_store.read_secret(self.secret_path)
        counts = learning_store.read_counts(self.counts_path)
        escapes_by_id = {pr_id: record["escapes"] for pr_id, record in counts.items()}
        self.assertEqual({
            learning_store.id_for_pr(pr_url(7), secret): 2,
            learning_store.id_for_pr(pr_url(23), secret): 1,
        }, escapes_by_id)
        self.assertEqual({github_source: NOW, capture.TRANSCRIPTS_SOURCE: NOW},
                         capture.read_last_success(self.pointers_folder))

    def test_should_fail_naming_that_source_and_the_affected_PRs_and_record_no_0_in_their_place_if_a_source_cannot_be_read(self):
        github_source = capture.github_source(REPO)
        four_days_ago = NOW - timedelta(days=4)
        two_days_ago = NOW - timedelta(days=2)
        capture.write_last_success(self.pointers_folder, {
            github_source: four_days_ago, capture.TRANSCRIPTS_SOURCE: two_days_ago})
        github = FakeGitHub(
            updated_at_by_number={7: RECENT, 12: LONG_AGO, 23: RECENT},
            comments_by_number={7: 2, 12: 1, 23: 1},
            unreadable_numbers={7})
        changed = self.write_transcript("changed.jsonl")
        transcripts_updated_at = {changed: RECENT}

        failed_run = self.run_capture(github, transcripts_updated_at)

        self.assertNotEqual(0, failed_run.exit_code)
        self.assertEqual(
            [capture.SourceFailure(source=github_source, pr_urls=[pr_url(7)])],
            failed_run.failures)
        self.assertIn(github_source, failed_run.message)
        self.assertIn(pr_url(7), failed_run.message)
        secret = learning_store.read_secret(self.secret_path)
        unreadable_id = learning_store.id_for_pr(pr_url(7), secret)
        readable_id = learning_store.id_for_pr(pr_url(23), secret)
        self.assertEqual(
            {readable_id: 1},
            {pr_id: record["escapes"]
             for pr_id, record in learning_store.read_counts(self.counts_path).items()})
        self.assertEqual([changed], self.transcript_reads)
        [saved_run] = review_runs.pr_record(self.run_values_folder, pr_url(7))
        self.assertEqual(18, saved_run["developer_minutes"])
        self.assertEqual({github_source: four_days_ago, capture.TRANSCRIPTS_SOURCE: NOW},
                         capture.read_last_success(self.pointers_folder))

        github.unreadable_numbers.clear()
        retried_run = self.run_capture(github, transcripts_updated_at)

        self.assertEqual(0, retried_run.exit_code)
        counts = learning_store.read_counts(self.counts_path)
        self.assertEqual(2, counts[unreadable_id]["escapes"])
        self.assertEqual(NOW, capture.read_last_success(self.pointers_folder)[github_source])

    def test_should_name_a_PR_whose_comment_page_failed_as_not_read_with_no_count_and_no_learning_while_the_other_PRs_still_count(self):
        github_source = capture.github_source(REPO)
        github = FakeGitHub(
            updated_at_by_number={7: RECENT, 23: RECENT},
            comments_by_number={7: 2, 23: 1})

        def fetch_comment_pages(pr):
            if pr["number"] == 7:
                return [[human_comment(f"{pr['url']}#comment-0")], None]
            return github.fetch_comment_pages(pr)

        failed_run = self.run_capture(
            github, {}, fetch_comment_pages=fetch_comment_pages)

        self.assertEqual(
            [capture.SourceFailure(source=github_source, pr_urls=[pr_url(7)])],
            failed_run.failures)
        secret = learning_store.read_secret(self.secret_path)
        self.assertEqual(
            {learning_store.id_for_pr(pr_url(23), secret): 1},
            {pr_id: record["escapes"]
             for pr_id, record in learning_store.read_counts(self.counts_path).items()})
        records = learning_store.read_learning_records(
            self.learning_folder / "2026-11-24.jsonl")
        [record] = records
        self.assertIn(pr_url(23), record.values())
        self.assertNotIn(pr_url(7), record.values())

    def test_should_leave_each_PR_s_counts_unchanged_when_the_capture_runs_again_over_the_same_PRs(self):
        github = FakeGitHub(
            updated_at_by_number={7: RECENT},
            comments_by_number={7: 2})
        changed = self.write_transcript("changed.jsonl")
        transcripts_updated_at = {changed: RECENT}
        self.run_capture(github, transcripts_updated_at)
        counts_after_first = learning_store.read_counts(self.counts_path)
        record_after_first = review_runs.pr_record(self.run_values_folder, pr_url(7))

        self.run_capture(github, transcripts_updated_at)

        counts = learning_store.read_counts(self.counts_path)
        self.assertEqual(counts_after_first, counts)
        [pr_counts] = counts.values()
        self.assertEqual(2, pr_counts["escapes"])
        record = review_runs.pr_record(self.run_values_folder, pr_url(7))
        self.assertEqual(record_after_first, record)
        self.assertEqual(18, record[0]["developer_minutes"])

    def test_should_still_save_the_transcript_extracts_if_GitHub_authentication_fails(self):
        github_source = capture.github_source(REPO)
        three_days_two_hours_ago = NOW - timedelta(days=3, hours=2)
        capture.write_last_success(self.pointers_folder, {
            github_source: three_days_two_hours_ago,
            capture.TRANSCRIPTS_SOURCE: RECENT})
        github = FakeGitHub(
            updated_at_by_number={7: RECENT},
            comments_by_number={7: 2},
            is_authentication_failing=True)
        changed = self.write_transcript("changed.jsonl")

        failed_run = self.run_capture(github, {changed: NOW - timedelta(hours=1)})

        self.assertEqual(1, failed_run.exit_code)
        self.assertEqual(
            [capture.SourceFailure(source=github_source, pr_urls=[],
                                   reason="GitHub authentication failed")],
            failed_run.failures)
        self.assertEqual([changed], self.transcript_reads)
        [saved_run] = review_runs.pr_record(self.run_values_folder, pr_url(7))
        self.assertEqual(18, saved_run["developer_minutes"])

    def test_should_name_the_cause_in_the_failure_when_the_transcripts_cannot_be_read(self):
        github = FakeGitHub(updated_at_by_number={}, comments_by_number={})

        failed_run = self.run_capture(github, {}, is_transcripts_unreadable=True)

        self.assertEqual(
            [capture.SourceFailure(source=capture.TRANSCRIPTS_SOURCE, pr_urls=[],
                                   reason="transcripts folder unreadable")],
            failed_run.failures)
        self.assertIn("transcripts folder unreadable", failed_run.message)

    def test_should_log_the_failure_leave_each_failed_source_s_last_success_unchanged_and_the_report_should_show_each_source_s_last_success_date_if_a_capture_run_fails(self):
        github_source = capture.github_source(REPO)
        seventeenth = datetime(2026, 11, 17, 9, 0, tzinfo=timezone.utc)
        capture.write_last_success(self.pointers_folder, {
            github_source: seventeenth, capture.TRANSCRIPTS_SOURCE: seventeenth})
        github = FakeGitHub(
            updated_at_by_number={7: RECENT},
            comments_by_number={7: 2},
            is_authentication_failing=True)
        changed = self.write_transcript("changed.jsonl")
        transcripts_updated_at = {changed: RECENT}

        failed_run = self.run_capture(
            github, transcripts_updated_at, is_transcripts_unreadable=True)

        self.assertEqual(1, failed_run.exit_code)
        [log_file] = self.learning_folder.glob("capture-*.log")
        self.assertEqual("capture-2026-11-24.log", log_file.name)
        log_text = log_file.read_text()
        self.assertIn(github_source, log_text)
        self.assertIn(capture.TRANSCRIPTS_SOURCE, log_text)
        self.assertEqual(
            {github_source: seventeenth, capture.TRANSCRIPTS_SOURCE: seventeenth},
            capture.read_last_success(self.pointers_folder))

        retried_run = self.run_capture(github, transcripts_updated_at)

        self.assertEqual([(REPO, seventeenth), (REPO, seventeenth)], github.searches)
        self.assertEqual([changed], self.transcript_reads)
        self.assertEqual(1, retried_run.exit_code)

    def test_should_leave_the_transcripts_last_success_unchanged_and_record_no_gap_if_a_repo_search_fails_because_the_runs_read_meanwhile_could_not_link(self):
        github_source = capture.github_source(REPO)
        sixty_days_ago = NOW - timedelta(days=60)
        capture.write_last_success(self.pointers_folder, {
            github_source: NOW - timedelta(days=3, hours=2),
            capture.TRANSCRIPTS_SOURCE: sixty_days_ago})
        github = FakeGitHub(
            updated_at_by_number={7: RECENT},
            comments_by_number={7: 2},
            is_authentication_failing=True)
        changed = self.write_transcript("changed.jsonl")

        self.run_capture(github, {changed: NOW - timedelta(hours=1)})

        last_success = capture.read_last_success(self.pointers_folder)
        self.assertEqual(sixty_days_ago, last_success[capture.TRANSCRIPTS_SOURCE])
        self.assertEqual([], capture.read_transcript_gaps(self.pointers_folder))

    def test_should_record_no_failure_if_GitHub_answers_a_429_and_the_retry_succeeds(self):
        github = FakeGitHub(
            updated_at_by_number={7: RECENT},
            comments_by_number={7: 2})
        changed = self.write_transcript("changed.jsonl")
        comments_path = f"repos/{REPO}/issues/7/comments"
        answers = [(429, None), (200, [human_comment(f"{pr_url(7)}#comment-{index}")
                                       for index in range(2)])]
        asked_paths = []

        def runner(path):
            asked_paths.append(path)
            return answers.pop(0)

        def fetch_comment_pages(pr):
            return [capture.github_get(
                runner=runner, path=f"repos/{REPO}/issues/{pr['number']}/comments",
                sleep=lambda seconds: None)]

        capture_run = self.run_capture(
            github, {changed: RECENT}, fetch_comment_pages=fetch_comment_pages)

        self.assertEqual([comments_path, comments_path], asked_paths)
        self.assertEqual(0, capture_run.exit_code)
        self.assertEqual([], capture_run.failures)
        self.assertEqual([], list(self.learning_folder.glob("capture-*.log")))
        secret = learning_store.read_secret(self.secret_path)
        escapes_by_id = {
            pr_id: record["escapes"]
            for pr_id, record in learning_store.read_counts(self.counts_path).items()}
        self.assertEqual(
            {learning_store.id_for_pr(pr_url(7), secret): 2}, escapes_by_id)

    def test_should_leave_the_GitHub_source_s_last_success_unchanged_if_GitHub_authentication_fails(self):
        github_source = capture.github_source(REPO)
        three_days_two_hours_ago = NOW - timedelta(days=3, hours=2)
        capture.write_last_success(self.pointers_folder, {
            github_source: three_days_two_hours_ago,
            capture.TRANSCRIPTS_SOURCE: RECENT})
        github = FakeGitHub(
            updated_at_by_number={7: RECENT},
            comments_by_number={7: 2},
            is_authentication_failing=True)
        changed = self.write_transcript("changed.jsonl")

        self.run_capture(github, {changed: NOW - timedelta(hours=1)})

        last_success = capture.read_last_success(self.pointers_folder)
        self.assertEqual(three_days_two_hours_ago, last_success[github_source])

    def test_should_record_a_second_repo_s_GitHub_source_that_failed_since_its_first_capture_as_never_read_while_keeping_the_other_sources_last_success(self):
        second_repo = "example-org/second-repo"
        second_source = capture.github_source(second_repo)
        first_source = capture.github_source(REPO)
        github = FakeGitHub(
            updated_at_by_number={7: RECENT},
            comments_by_number={7: 2})
        changed = self.write_transcript("changed.jsonl")

        def search_prs(repo, since):
            if repo == second_repo:
                raise capture.SourceUnreadable("GitHub authentication failed")
            return github.search_prs(repo=repo, since=since)

        self.run_capture(
            github, {changed: RECENT}, repos=(REPO, second_repo),
            search_prs=search_prs)

        saved = json.loads(
            (self.pointers_folder / "last-success.json").read_text())
        self.assertIsNone(saved[second_source])
        self.assertEqual(
            {second_source: None, first_source: NOW},
            capture.read_last_success(self.pointers_folder))

    def test_should_count_it_as_unreadable_and_still_capture_the_other_repos_if_one_repo_returns_a_GitHub_404(self):
        archived_repo = "example/archived"
        archived_source = capture.github_source(archived_repo)
        other_source = capture.github_source(REPO)
        four_days_ago = NOW - timedelta(days=4)
        capture.write_last_success(self.pointers_folder, {
            archived_source: four_days_ago, other_source: four_days_ago,
            capture.TRANSCRIPTS_SOURCE: four_days_ago})
        github = FakeGitHub(
            updated_at_by_number={7: RECENT},
            comments_by_number={7: 2})
        changed = self.write_transcript("changed.jsonl")
        github_answers = {f"search/issues?repo={archived_repo}": (404, None)}

        def search_prs(repo, since):
            if repo != archived_repo:
                return github.search_prs(repo=repo, since=since)
            return capture.github_get(
                runner=lambda path: github_answers[path],
                path=f"search/issues?repo={repo}")

        capture_run = self.run_capture(
            github, {changed: RECENT}, repos=(archived_repo, REPO),
            search_prs=search_prs)

        self.assertEqual(1, capture_run.exit_code)
        self.assertEqual(
            [capture.SourceFailure(
                source=archived_source, pr_urls=[],
                reason=f"GitHub answered 404 for search/issues?repo={archived_repo}")],
            capture_run.failures)
        self.assertIn(archived_source, capture_run.message)
        self.assertIn("could not be read", capture_run.message)
        self.assertNotIn("gone", capture_run.message)
        secret = learning_store.read_secret(self.secret_path)
        escapes_by_id = {
            pr_id: record["escapes"]
            for pr_id, record in learning_store.read_counts(self.counts_path).items()}
        self.assertEqual(
            {learning_store.id_for_pr(pr_url(7), secret): 2}, escapes_by_id)
        self.assertEqual(
            {archived_source: four_days_ago, other_source: NOW,
             capture.TRANSCRIPTS_SOURCE: four_days_ago},
            capture.read_last_success(self.pointers_folder))

    def test_should_search_every_repo_before_saving_transcript_runs_so_a_run_links_to_a_PR_found_in_the_same_capture(self):
        found_pr = {
            "url": pr_url(7), "number": 7, "merged_at": MERGED_AT,
            "merged_sha": MERGED_SHA, "state": "open", "head_branch": HEAD_BRANCH,
            "repo": REPO, "opened_at": parse_ts("2026-11-22T08:00:00Z"),
            "closed_at": None}
        events = []

        def search_prs(repo, since):
            events.append("search")
            return [found_pr]

        real_readers = capture.transcript_readers(
            projects_folder=self.transcripts_folder,
            repo_of_cwd=lambda cwd: REPO)

        def runs_in_transcript(path, prs):
            events.append("read transcript")
            return real_readers.runs_in_transcript(path=path, prs=prs)

        changed = self.transcripts_folder / "branch-run.jsonl"
        records = [
            {**transcript_record("user", "09:00", "/auto-review"),
             "gitBranch": HEAD_BRANCH, "cwd": "/work/retry"},
            transcript_record("assistant", "09:30", [
                {"type": "text", "text": "report\n<!-- claude-done: auto-review -->"}])]
        changed.write_text("".join(json.dumps(record) + "\n" for record in records))
        github = FakeGitHub(updated_at_by_number={}, comments_by_number={7: 1})

        self.run_capture(
            github, {changed: RECENT}, search_prs=search_prs,
            runs_in_transcript=runs_in_transcript)

        self.assertEqual(["search", "read transcript"], events)
        [saved_run] = review_runs.pr_record(self.run_values_folder, pr_url(7))
        self.assertEqual("auto-review", saved_run["skill"])

    def stored_files(self):
        """Each file a capture may write, as {path: bytes}."""
        paths = [self.counts_path]
        for folder in (self.pointers_folder, self.run_values_folder):
            paths.extend(path for path in folder.rglob("*") if path.is_file())
        return {path: path.read_bytes() for path in paths if path.exists()}

    def test_should_keep_a_run_no_PR_claims_out_of_the_run_values_and_link_it_when_a_later_capture_finds_the_PR_open_on_its_branch_at_the_run_s_end(self):
        changed = self.write_transcript("changed.jsonl")
        unlinked_run = {
            "pr_url": None, "transcript": str(changed), "skill": "auto-review",
            "start": parse_ts("2026-11-22T09:00:00Z"),
            "end": parse_ts("2026-11-22T09:30:00Z"),
            "repo": REPO, "branch": HEAD_BRANCH}
        github = FakeGitHub(updated_at_by_number={}, comments_by_number={7: 1})
        branch_pr = {
            "url": pr_url(7), "number": 7, "merged_at": MERGED_AT,
            "merged_sha": MERGED_SHA, **open_pr(7)}

        self.run_capture(
            github, {changed: RECENT}, search_prs=lambda repo, since: [],
            runs_in_transcript=lambda path, prs: [unlinked_run])

        self.assertEqual([], review_runs.pr_record(self.run_values_folder, pr_url(7)))
        self.assertEqual({}, review_runs.read_run_values(
            self.run_values_folder / review_runs.RUN_VALUES_FILE_NAME))

        self.run_capture(
            github, {changed: RECENT}, search_prs=lambda repo, since: [branch_pr],
            runs_in_transcript=lambda path, prs: [])

        [saved_run] = review_runs.pr_record(self.run_values_folder, pr_url(7))
        self.assertEqual(18, saved_run["developer_minutes"])
        self.assertEqual("auto-review", saved_run["skill"])

    def test_should_exit_without_doing_anything_leaving_the_timestamp_file_run_values_counts_and_pointers_unchanged_when_a_capture_starts_while_another_capture_holds_the_store_lock(self):
        github_source = capture.github_source(REPO)
        four_days_ago = NOW - timedelta(days=4)
        two_days_ago = NOW - timedelta(days=2)
        capture.write_last_success(self.pointers_folder, {
            github_source: four_days_ago, capture.TRANSCRIPTS_SOURCE: two_days_ago})
        github = FakeGitHub(
            updated_at_by_number={7: RECENT},
            comments_by_number={7: 2})
        changed = self.write_transcript("changed.jsonl")

        with learning_store.locked(self.pointers_folder, wait=False) as is_lock_held:
            self.assertTrue(is_lock_held)
            files_before = self.stored_files()

            overlapping_run = self.run_capture(github, {changed: RECENT})

            files_after = self.stored_files()

        self.assertEqual(files_before, files_after)
        self.assertEqual(
            {github_source: four_days_ago, capture.TRANSCRIPTS_SOURCE: two_days_ago},
            capture.read_last_success(self.pointers_folder))
        self.assertEqual([], overlapping_run.failures)
        self.assertEqual(0, overlapping_run.exit_code)

    def test_should_skip_without_failing_and_leave_the_timestamp_file_unchanged_if_the_headroom_check_is_not_GO(self):
        github_source = capture.github_source(REPO)
        four_days_ago = NOW - timedelta(days=4)
        two_days_ago = NOW - timedelta(days=2)
        capture.write_last_success(self.pointers_folder, {
            github_source: four_days_ago, capture.TRANSCRIPTS_SOURCE: two_days_ago})
        github = FakeGitHub(
            updated_at_by_number={7: RECENT},
            comments_by_number={7: 2})
        changed = self.write_transcript("changed.jsonl")
        files_before = self.stored_files()

        skipped_run = self.run_capture(
            github, {changed: RECENT}, is_headroom_go=lambda: False)

        self.assertEqual([], github.searches)
        self.assertEqual([], github.comment_reads)
        self.assertEqual([], self.transcript_reads)
        self.assertEqual(files_before, self.stored_files())
        self.assertEqual(
            {github_source: four_days_ago, capture.TRANSCRIPTS_SOURCE: two_days_ago},
            capture.read_last_success(self.pointers_folder))
        self.assertEqual([], list(self.learning_folder.glob("capture-*.log")))
        self.assertEqual([], skipped_run.failures)
        self.assertEqual(0, skipped_run.exit_code)

    def test_should_fail_that_source_alone_like_a_5xx_if_GitHub_keeps_answering_429_until_the_retries_give_up(self):
        other_repo = "example/other"
        limited_source = capture.github_source(REPO)
        other_source = capture.github_source(other_repo)
        four_days_ago = NOW - timedelta(days=4)
        capture.write_last_success(self.pointers_folder, {
            limited_source: four_days_ago, other_source: four_days_ago,
            capture.TRANSCRIPTS_SOURCE: four_days_ago})
        github = FakeGitHub(updated_at_by_number={}, comments_by_number={})
        changed = self.write_transcript("changed.jsonl")
        pr_numbers_by_repo = {REPO: 7, other_repo: 9}
        asked_paths = []

        def search_prs(repo, since):
            return [{"url": pr_url(pr_numbers_by_repo[repo]),
                     "number": pr_numbers_by_repo[repo], "merged_at": MERGED_AT,
                     "merged_sha": MERGED_SHA}]

        def runner(path):
            asked_paths.append(path)
            if "/issues/7/" in path:
                return 429, None
            return 200, [human_comment(f"{pr_url(9)}#comment-0")]

        def fetch_comment_pages(pr):
            return [capture.github_get(
                runner=runner, path=f"repos/{REPO}/issues/{pr['number']}/comments",
                sleep=lambda seconds: None)]

        capture_run = self.run_capture(
            github, {changed: RECENT}, repos=(REPO, other_repo),
            search_prs=search_prs, fetch_comment_pages=fetch_comment_pages)

        self.assertEqual(
            capture.GITHUB_RATE_LIMIT_RETRIES + 1,
            asked_paths.count(f"repos/{REPO}/issues/7/comments"))
        self.assertEqual(1, capture_run.exit_code)
        self.assertEqual(
            [capture.SourceFailure(source=limited_source, pr_urls=[pr_url(7)])],
            capture_run.failures)
        self.assertIn(limited_source, capture_run.message)
        self.assertIn(pr_url(7), capture_run.message)
        secret = learning_store.read_secret(self.secret_path)
        escapes_by_id = {
            pr_id: record["escapes"]
            for pr_id, record in learning_store.read_counts(self.counts_path).items()}
        self.assertEqual(
            {learning_store.id_for_pr(pr_url(9), secret): 1}, escapes_by_id)
        self.assertEqual([changed], self.transcript_reads)
        self.assertEqual(
            {limited_source: four_days_ago, other_source: NOW,
             capture.TRANSCRIPTS_SOURCE: NOW},
            capture.read_last_success(self.pointers_folder))

    def test_should_make_every_PR_whose_life_overlaps_the_gap_from_that_success_to_45_days_before_the_read_show_its_transcript_derived_values_as_unavailable_never_as_0_if_a_repo_s_transcript_source_last_succeeded_more_than_45_days_before_a_capture_s_read_starts(self):
        last_transcripts_success = datetime(2026, 9, 1, 9, 0, tzinfo=timezone.utc)
        read_starts_at = datetime(2026, 11, 20, 12, 0, tzinfo=timezone.utc)
        capture.write_last_success(self.pointers_folder, {
            capture.TRANSCRIPTS_SOURCE: last_transcripts_success})
        no_run_number, run_kept_number = 3, 7
        github = FakeGitHub(
            updated_at_by_number={no_run_number: RECENT, run_kept_number: RECENT},
            comments_by_number={no_run_number: 1, run_kept_number: 1})
        changed = self.write_transcript("still-kept.jsonl")

        capture_run = self.run_capture(
            github, {changed: read_starts_at - timedelta(days=1)},
            now=read_starts_at,
            runs_for_pr=lambda pr: [] if pr["number"] == no_run_number else [done_run()])

        self.assertEqual(0, capture_run.exit_code)
        self.assertEqual(
            [(last_transcripts_success, read_starts_at - timedelta(days=RETENTION_DAYS))],
            capture.read_transcript_gaps(self.pointers_folder))
        self.assertEqual([], review_runs.pr_record(self.run_values_folder, pr_url(no_run_number)))
        [kept_run] = review_runs.pr_record(self.run_values_folder, pr_url(run_kept_number))
        self.assertEqual(18, kept_run["developer_minutes"])
        secret = learning_store.read_secret(self.secret_path)
        escapes_by_id = {
            pr_id: record["escapes"]
            for pr_id, record in learning_store.read_counts(self.counts_path).items()}
        self.assertEqual({
            learning_store.id_for_pr(pr_url(no_run_number), secret): 0,
            learning_store.id_for_pr(pr_url(run_kept_number), secret): 1,
        }, escapes_by_id)

    def test_should_add_one_to_the_counts_file_and_append_one_learning_store_record_carrying_the_catch_s_exact_words_the_PR_link_and_the_merged_commit_SHA_when_the_capture_counts_an_escape(self):
        exact_words = "This loop skips the last item, so the final row is never saved."
        github = FakeGitHub(updated_at_by_number={}, comments_by_number={})
        changed = self.write_transcript("changed.jsonl")

        def fetch_comment_pages(pr):
            return [[{**human_comment(f"{pr['url']}#comment-0"), "body": exact_words}]]

        def capture_again():
            return self.run_capture(
                github, {changed: RECENT},
                search_prs=search_merged_pr_7,
                fetch_comment_pages=fetch_comment_pages)

        capture_again()

        secret = learning_store.read_secret(self.secret_path)
        counts = learning_store.read_counts(self.counts_path)
        self.assertEqual(
            {learning_store.id_for_pr(pr_url(7), secret): 1},
            {pr_id: record["escapes"] for pr_id, record in counts.items()})
        day_file = self.learning_folder / "2026-11-24.jsonl"
        [record] = learning_store.read_learning_records(day_file)
        self.assertIn(exact_words, record.values())
        self.assertIn(pr_url(7), record.values())
        self.assertIn(MERGED_SHA, record.values())
        counts_text = self.counts_path.read_text()
        for kept_out in (exact_words, pr_url(7), MERGED_SHA):
            self.assertNotIn(kept_out, counts_text)
        for record_counts in counts.values():
            self.assertLessEqual(set(record_counts), learning_store.COUNT_KEYS)

        capture_again()

        self.assertEqual(counts, learning_store.read_counts(self.counts_path))
        self.assertEqual([record], learning_store.read_learning_records(day_file))

    def capture_one_comment_and_read_its_counts(self, comment_fields):
        github = FakeGitHub(updated_at_by_number={}, comments_by_number={})
        changed = self.write_transcript("changed.jsonl")

        def fetch_comment_pages(pr):
            return [[{**human_comment(f"{pr['url']}#comment-0"), **comment_fields}]]

        self.run_capture(
            github, {changed: RECENT},
            search_prs=search_merged_pr_7,
            fetch_comment_pages=fetch_comment_pages)

        secret = learning_store.read_secret(self.secret_path)
        return learning_store.read_counts(self.counts_path)[
            learning_store.id_for_pr(pr_url(7), secret)]

    def test_should_save_a_style_suggestion_in_the_PR_s_counts_beside_its_escapes_when_a_human_comment_after_the_review_asks_for_no_behavior_change(self):
        saved = self.capture_one_comment_and_read_its_counts({
            "changes_behavior": False, "names_stated_requirement": False})

        self.assertEqual(
            (0, 1, 0),
            (saved["escapes"], saved["style_suggestions"], saved["unreviewed_code_bugs"]))

    def test_should_save_a_bug_found_in_code_no_review_read_in_the_PR_s_counts_when_the_code_was_pushed_after_the_review_started(self):
        saved = self.capture_one_comment_and_read_its_counts({
            "code_pushed_at": parse_ts("2026-11-22T09:15:00Z")})

        self.assertEqual(
            (0, 0, 1),
            (saved["escapes"], saved["style_suggestions"], saved["unreviewed_code_bugs"]))

    def test_should_save_the_PR_s_review_rounds_in_its_counts_when_a_quality_gate_run_had_a_leg_finish(self):
        gate_run = review_runs.Run(
            parse_ts("2026-11-22T09:00:00Z"), parse_ts("2026-11-22T09:40:00Z"),
            True, parse_ts("2026-11-22T09:40:00Z"), "quality-gate")
        leg_run = review_runs.Run(
            parse_ts("2026-11-22T09:05:00Z"), parse_ts("2026-11-22T09:20:00Z"),
            True, parse_ts("2026-11-22T09:20:00Z"), "auto-review")
        github = FakeGitHub(updated_at_by_number={}, comments_by_number={})
        changed = self.write_transcript("changed.jsonl")

        self.run_capture(
            github, {changed: RECENT},
            search_prs=search_merged_pr_7,
            fetch_comment_pages=lambda pr: [[human_comment(f"{pr['url']}#comment-0")]],
            runs_for_pr=lambda pr: [gate_run, leg_run])

        secret = learning_store.read_secret(self.secret_path)
        saved = learning_store.read_counts(self.counts_path)[
            learning_store.id_for_pr(pr_url(7), secret)]
        self.assertEqual(1, saved["review_rounds"])

    def capture_pr_7_with_applied_fix_record(self, commit_shas):
        """Capture PR 7 whose commits are commit_shas, with one
        quality-gate APPLIED record for it in the learning
        folder; returns the PR's saved counts."""
        self.learning_folder.mkdir(exist_ok=True)
        fix_record = {
            "finding_id": "finding-3f9c1d2", "written_by": "quality-gate",
            "outcome": "APPLIED", "sha": APPLIED_FIX_SHA, "pr": 7,
            "captured_at": "2026-11-23T10:00:00Z"}
        (self.learning_folder / "2026-11-23.jsonl").write_text(
            json.dumps(fix_record) + "\n")
        github = FakeGitHub(updated_at_by_number={}, comments_by_number={})
        changed = self.write_transcript("changed.jsonl")

        self.run_capture(
            github, {changed: RECENT},
            search_prs=lambda repo, since: [
                {**search_merged_pr_7(repo, since)[0], "commit_shas": commit_shas}],
            fetch_comment_pages=lambda pr: [[human_comment(f"{pr['url']}#comment-0")]])

        secret = learning_store.read_secret(self.secret_path)
        return learning_store.read_counts(self.counts_path)[
            learning_store.id_for_pr(pr_url(7), secret)]

    def test_should_save_the_PR_s_applied_fixes_in_its_counts_when_a_quality_gate_fix_commit_is_among_the_PR_s_commits(self):
        saved = self.capture_pr_7_with_applied_fix_record(
            ["a1b2c3d4e5f60718293a4b5c6d7e8f9012345678", APPLIED_FIX_SHA])

        self.assertEqual(1, saved["applied_fixes"])

    def test_should_leave_applied_fixes_out_of_the_PR_s_counts_never_zero_when_the_PR_s_commit_list_could_not_be_read(self):
        saved = self.capture_pr_7_with_applied_fix_record(None)

        self.assertNotIn("applied_fixes", saved)

    def test_should_leave_applied_fixes_out_of_the_PR_s_counts_never_zero_when_there_is_no_learning_folder(self):
        github = FakeGitHub(updated_at_by_number={}, comments_by_number={})
        changed = self.write_transcript("changed.jsonl")

        self.run_capture(
            github, {changed: RECENT},
            search_prs=lambda repo, since: [
                {**search_merged_pr_7(repo, since)[0],
                 "commit_shas": [APPLIED_FIX_SHA]}],
            fetch_comment_pages=lambda pr: [[human_comment(f"{pr['url']}#comment-0")]])

        secret = learning_store.read_secret(self.secret_path)
        saved = learning_store.read_counts(self.counts_path)[
            learning_store.id_for_pr(pr_url(7), secret)]
        self.assertNotIn("applied_fixes", saved)

    def test_should_write_only_the_counts_file_s_fixed_keys_each_value_a_number_an_ISO_8601_UTC_time_or_an_opaque_id(self):
        github = FakeGitHub(updated_at_by_number={}, comments_by_number={})
        changed = self.write_transcript("changed.jsonl")

        def fetch_comment_pages(pr):
            return [[human_comment(f"{pr['url']}#comment-0")]]

        self.run_capture(
            github, {changed: RECENT},
            search_prs=search_merged_pr_7,
            fetch_comment_pages=fetch_comment_pages)

        saved = json.loads(self.counts_path.read_text())
        self.assertTrue(saved)
        for pr_id, record_counts in saved.items():
            self.assertRegex(pr_id, learning_store.OPAQUE_ID_PATTERN)
            self.assertLessEqual(set(record_counts), learning_store.COUNT_KEYS)
            for value in record_counts.values():
                is_number = isinstance(value, (int, float)) and not isinstance(value, bool)
                is_time_or_id = isinstance(value, str) and (
                    learning_store.UTC_TIME_PATTERN.fullmatch(value)
                    or learning_store.OPAQUE_ID_PATTERN.fullmatch(value))
                self.assertTrue(is_number or is_time_or_id, f"{value!r} is none of the allowed kinds")

    def counted_through_github_api(self, answers):
        """Run the capture with the real GitHub readers over a
        fake runner holding answers; returns the counts file."""
        api = FakeGitHubApi(answers)
        readers = capture.github_readers(runner=api, login=DEVELOPER_LOGIN)
        github = FakeGitHub(updated_at_by_number={}, comments_by_number={})
        changed = self.write_transcript("changed.jsonl")
        self.run_capture(
            github, {changed: RECENT}, search_prs=readers.search_prs,
            fetch_comment_pages=lambda pr: [[human_comment(f"{pr['url']}#comment-0")]])
        return learning_store.read_counts(self.counts_path)

    def test_should_record_each_PR_s_minimum_commit_author_date_in_the_counts_file_as_min_author_at(self):
        counts = self.counted_through_github_api({
            ("/search/issues", 1): (200, search_body([search_item(7)])),
            (f"/repos/{REPO}/pulls/7", 1): (200, merged_pull(7)),
            (f"/repos/{REPO}/pulls/7/commits", 1): (200, [
                commit_authored("2026-10-17T08:00:00Z"),
                commit_authored("2026-10-14T07:30:00Z"),
                commit_authored("2026-10-19T21:15:00Z")])})

        secret = learning_store.read_secret(self.secret_path)
        pr_id = learning_store.id_for_pr(pr_url(7), secret)
        self.assertEqual("2026-10-14T07:30:00Z", counts[pr_id].get("min_author_at"))

    def test_should_store_the_classifier_version_as_a_number_with_each_PR_s_counts(self):
        counts = self.counted_through_github_api({
            ("/search/issues", 1): (200, search_body([search_item(7)])),
            (f"/repos/{REPO}/pulls/7", 1): (200, merged_pull(7)),
            (f"/repos/{REPO}/pulls/7/commits", 1): (200, [
                commit_authored("2026-10-14T07:30:00Z")])})

        secret = learning_store.read_secret(self.secret_path)
        pr_id = learning_store.id_for_pr(pr_url(7), secret)
        self.assertEqual(
            capture.comment_classifier.CLASSIFIER_VERSION,
            counts[pr_id].get("classifier_version"))

    def counts_after_classifying(self, classify_comments, comment_count=2):
        """Run the capture over one merged PR whose comments
        the given classifier judges; returns its stored
        counts."""
        github = FakeGitHub(
            updated_at_by_number={7: RECENT},
            comments_by_number={7: comment_count})
        self.run_capture(
            github, {}, classify_comments=classify_comments)
        [pr_counts] = learning_store.read_counts(self.counts_path).values()
        return pr_counts

    def test_should_store_how_many_of_a_merged_PR_s_comments_stayed_undecided_instead_of_reading_them_as_no_escape(self):
        def leave_the_second_comment_undecided(*, pr, pages):
            first, second = pages[0]
            return [[first, undecided(second)]]

        pr_counts = self.counts_after_classifying(leave_the_second_comment_undecided)

        self.assertEqual(1, pr_counts["unclassified"])
        self.assertEqual(1, pr_counts["escapes"])

    def test_should_store_zero_unclassified_comments_for_a_PR_whose_comments_the_classifier_all_decided(self):
        pr_counts = self.counts_after_classifying(identity_classifier)

        self.assertEqual(0, pr_counts["unclassified"])

    def test_should_not_count_an_undecided_bot_comment_as_an_unclassified_comment(self):
        def leave_a_bot_comment_undecided(*, pr, pages):
            [first] = pages[0]
            return [[first, {**undecided(first), "author_kind": "bot"}]]

        pr_counts = self.counts_after_classifying(
            leave_a_bot_comment_undecided, comment_count=1)

        self.assertEqual(0, pr_counts["unclassified"])

    def test_should_leave_a_PR_with_no_count_instead_of_guessing_a_minimum_author_date_when_its_commits_page_cannot_be_read_while_the_other_PRs_still_count(self):
        counts = self.counted_through_github_api({
            ("/search/issues", 1): (200, search_body([search_item(7), search_item(8)])),
            (f"/repos/{REPO}/pulls/7", 1): (200, merged_pull(7)),
            (f"/repos/{REPO}/pulls/7/commits", 1): (502, {"message": "Bad Gateway"}),
            (f"/repos/{REPO}/pulls/8", 1): (200, merged_pull(8)),
            (f"/repos/{REPO}/pulls/8/commits", 1): (200, [
                commit_authored("2026-10-18T10:00:00Z")])})

        secret = learning_store.read_secret(self.secret_path)
        self.assertEqual(
            {learning_store.id_for_pr(pr_url(8), secret)}, set(counts))

    def test_should_not_call_the_classifier_for_a_PR_whose_commits_page_cannot_be_read_because_the_PR_gets_no_count_anyway(self):
        classifier_calls = []

        def spying_classifier(*, pr, pages):
            classifier_calls.append(pr["url"])
            return pages

        unreadable_commits_pr = {
            "url": pr_url(7), "number": 7, "merged_at": None,
            "min_author_at": None}

        with self.assertRaises(capture.SourceUnreadable):
            capture.count_pr_escapes(
                pr=unreadable_commits_pr,
                fetch_comment_pages=lambda pr: [[]],
                runs_for_pr=lambda pr: [],
                classify_comments=spying_classifier)

        self.assertEqual([], classifier_calls)

    def test_should_give_each_escape_s_learning_record_the_proof_key_of_its_repo_and_thread_root_comment_id_and_catch_position_1_for_a_thread_root_comment_holding_one_bug(self):
        github = FakeGitHub(updated_at_by_number={}, comments_by_number={})
        changed = self.write_transcript("changed.jsonl")

        def fetch_comment_pages(pr):
            return [[human_comment(
                f"{pr['url']}#discussion_r2001", comment_id=2001)]]

        self.run_capture(
            github, {changed: RECENT},
            search_prs=search_merged_pr_7,
            fetch_comment_pages=fetch_comment_pages)

        [record] = learning_store.read_learning_records(
            self.learning_folder / "2026-11-24.jsonl")
        self.assertEqual(["gh:example/repo:2001", 1], record["proof_key"])

    def test_should_still_count_the_escape_and_write_the_opaque_id_of_the_escape_whose_learning_record_could_not_be_appended_to_the_capture_log_when_the_learning_store_append_fails(self):
        github = FakeGitHub(updated_at_by_number={}, comments_by_number={})
        changed = self.write_transcript("changed.jsonl")

        def fetch_comment_pages(pr):
            return [[human_comment(f"{pr['url']}#comment-0")]]

        with mock.patch.object(
                learning_store, "append_record",
                side_effect=learning_store.StoreError(self.learning_folder, "disk full")):
            result = self.run_capture(
                github, {changed: RECENT},
                search_prs=search_merged_pr_7,
                fetch_comment_pages=fetch_comment_pages)

        secret = learning_store.read_secret(self.secret_path)
        escape_id = learning_store.id_for_pr(pr_url(7), secret)
        self.assertEqual(
            {escape_id: 1},
            {pr_id: record["escapes"]
             for pr_id, record in learning_store.read_counts(self.counts_path).items()})
        self.assertIn(escape_id, result.message)
        self.assertEqual(0, result.exit_code)
        [log_file] = self.learning_folder.glob("capture-*.log")
        self.assertIn(escape_id, log_file.read_text())

    def write_file_last_written(self, path, days_before_now):
        path.write_text("{}\n")
        written_at = (NOW - timedelta(days=days_before_now)).timestamp()
        os.utime(path, (written_at, written_at))
        return path

    def test_should_delete_a_learning_store_day_file_and_a_capture_log_last_written_46_days_ago_at_the_start_of_a_capture_and_keep_the_timestamp_file_and_saved_run_values_last_written_60_days_ago(self):
        self.learning_folder.mkdir()
        old_day_file = self.write_file_last_written(
            self.learning_folder / "2026-10-09.jsonl", 46)
        old_capture_log = self.write_file_last_written(
            self.learning_folder / "capture-2026-10-09.log", 46)
        recent_day_file = self.write_file_last_written(
            self.learning_folder / "2026-11-23.jsonl", 1)
        other_source = capture.github_source("example-org/other-repo")
        capture.write_last_success(
            self.pointers_folder, {other_source: NOW - timedelta(days=60)})
        old_timestamp_file = self.pointers_folder / capture.LAST_SUCCESS_FILE_NAME
        sixty_days_ago = (NOW - timedelta(days=60)).timestamp()
        os.utime(old_timestamp_file, (sixty_days_ago, sixty_days_ago))
        run_values = self.write_file_last_written(
            self.run_values_folder / review_runs.RUN_VALUES_FILE_NAME, 60)
        github = FakeGitHub(updated_at_by_number={}, comments_by_number={})

        self.run_capture(github, {})

        self.assertFalse(old_day_file.exists())
        self.assertFalse(old_capture_log.exists())
        self.assertTrue(recent_day_file.exists())
        self.assertEqual(
            NOW - timedelta(days=60),
            capture.read_last_success(self.pointers_folder)[other_source])
        self.assertEqual(sixty_days_ago, run_values.stat().st_mtime)

    def test_should_report_a_learning_store_file_the_capture_cannot_delete_in_its_warnings_and_still_finish_the_capture(self):
        self.learning_folder.mkdir()
        stuck_day_file = self.write_file_last_written(
            self.learning_folder / "2026-10-09.jsonl", 46)
        github = FakeGitHub(updated_at_by_number={}, comments_by_number={})
        real_remove = os.remove

        def remove_except_stuck(path, *args, **kwargs):
            if Path(path) == stuck_day_file:
                raise PermissionError(13, "Permission denied", str(path))
            return real_remove(path, *args, **kwargs)

        with mock.patch.object(os, "remove", side_effect=remove_except_stuck):
            result = self.run_capture(github, {})

        self.assertEqual(0, result.exit_code)
        self.assertEqual(1, len(result.warnings))
        self.assertIn(str(stuck_day_file), result.warnings[0])
        self.assertIn("Permission denied", result.warnings[0])
        self.assertEqual(NOW, capture.read_last_success(self.pointers_folder)[
            capture.TRANSCRIPTS_SOURCE])
        [log_file] = self.learning_folder.glob("capture-*.log")
        self.assertIn(str(stuck_day_file), log_file.read_text())

    def git(self, root, *args):
        return subprocess.run(
            ["git", "-C", str(root), "-c", "user.name=Example Dev",
             "-c", "user.email=dev@example.com", *args],
            check=True, capture_output=True, text=True).stdout

    def capture_into_scratch_git_repo(self, **overrides):
        """Run one capture over one escaping PR into the default
        store paths of a scratch git repo that carries the real
        repo's ignore lines for the store's gitignored paths;
        overrides go to run_capture. Returns the repo root and
        the stores."""
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        root = Path(folder.name)
        real_stores = capture.default_stores(REPO_ROOT)
        ignored_lines = [
            f"{Path(ignored).relative_to(REPO_ROOT)}/"
            for ignored in (real_stores.pointers_folder,
                            real_stores.run_values_folder,
                            real_stores.learning_folder)]
        ignored_lines.append(f"{Path(real_stores.counts_path).relative_to(REPO_ROOT)}.tmp-*")
        real_lines = (REPO_ROOT / ".gitignore").read_text().splitlines()
        self.assertEqual(ignored_lines, [line for line in ignored_lines if line in real_lines])
        self.git(root, "init", "-q")
        (root / ".gitignore").write_text("".join(f"{line}\n" for line in ignored_lines))
        self.git(root, "add", ".gitignore")
        self.git(root, "commit", "-q", "-m", "init")
        stores = capture.default_stores(root)
        for made in (Path(stores.counts_path).parent, stores.pointers_folder,
                     stores.run_values_folder, stores.learning_folder):
            Path(made).mkdir(parents=True)
        github = FakeGitHub(updated_at_by_number={7: RECENT}, comments_by_number={7: 1})
        changed = self.write_transcript("changed.jsonl")
        self.run_capture(github, {changed: RECENT}, stores=stores, **overrides)
        return root, stores

    def test_should_leave_the_counts_file_as_the_only_new_or_changed_file_that_git_status_shows_in_unix_utils(self):
        root, stores = self.capture_into_scratch_git_repo()

        status = self.git(root, "status", "--porcelain", "--untracked-files=all")

        counts_relative = Path(stores.counts_path).relative_to(root)
        self.assertEqual(f"?? {counts_relative}\n", status)

    def test_should_write_the_pointers_file_the_timestamp_file_the_capture_log_the_run_values_kept_until_merge_and_the_store_s_temporary_files_only_to_paths_git_check_ignore_matches(self):
        other_repo = "example/other"
        written_temp_files = []
        real_replace = learning_store.os.replace

        def record_temp_file(source, target):
            written_temp_files.append(Path(source))
            real_replace(source, target)

        def search_prs(repo, since):
            if repo == other_repo:
                raise capture.SourceUnreadable("GitHub authentication failed")
            return [{"url": pr_url(7), "number": 7, "merged_at": MERGED_AT,
                     "merged_sha": MERGED_SHA}]

        with mock.patch.object(learning_store.os, "replace", record_temp_file):
            root, stores = self.capture_into_scratch_git_repo(
                repos=(REPO, other_repo), search_prs=search_prs)

        counts_path = Path(stores.counts_path)
        written_files = [
            path for path in root.rglob("*")
            if path.is_file() and ".git" not in path.relative_to(root).parts[:1]
            and path.name != ".gitignore" and path != counts_path]
        written_names = {path.name for path in written_files}
        for expected in (learning_store.POINTERS_FILE_NAME, capture.LAST_SUCCESS_FILE_NAME,
                         "capture-2026-11-24.log", review_runs.RUN_VALUES_FILE_NAME,
                         "2026-11-24.jsonl"):
            self.assertIn(expected, written_names)
        self.assertTrue(written_temp_files)
        checked_paths = sorted(
            str(path.relative_to(root)) for path in written_files + written_temp_files)
        check_ignore = subprocess.run(
            ["git", "-C", str(root), "check-ignore", "--no-index", "--stdin"],
            input="".join(f"{path}\n" for path in checked_paths),
            capture_output=True, text=True, check=False)
        self.assertEqual(checked_paths, sorted(check_ignore.stdout.splitlines()))


    def test_should_fail_every_GitHub_repo_source_with_no_PR_count_and_an_unchanged_last_success_but_still_read_the_transcripts_when_no_comment_classifier_is_configured(self):
        github_source = capture.github_source(REPO)
        four_days_ago = NOW - timedelta(days=4)
        capture.write_last_success(self.pointers_folder, {
            github_source: four_days_ago, capture.TRANSCRIPTS_SOURCE: four_days_ago})
        github = FakeGitHub(
            updated_at_by_number={7: RECENT}, comments_by_number={7: 2})
        changed = self.write_transcript("changed.jsonl")

        unclassified_run = self.run_capture(
            github, {changed: RECENT}, classify_comments=None)

        self.assertEqual(1, unclassified_run.exit_code)
        self.assertEqual(
            [capture.SourceFailure(source=github_source, pr_urls=[],
                                   reason="no comment classifier is configured")],
            unclassified_run.failures)
        self.assertIn("no comment classifier is configured", unclassified_run.message)
        self.assertEqual({}, learning_store.read_counts(self.counts_path))
        self.assertEqual(
            {github_source: four_days_ago, capture.TRANSCRIPTS_SOURCE: NOW},
            capture.read_last_success(self.pointers_folder))
        self.assertEqual([changed], self.transcript_reads)
        [saved_run] = review_runs.pr_record(self.run_values_folder, pr_url(7))
        self.assertEqual(18, saved_run["developer_minutes"])
        self.assertEqual([(REPO, four_days_ago)], github.searches)
        self.assertEqual(
            [[pr_url(7)]], [[pr["url"] for pr in prs] for prs in self.transcript_prs])

    def test_should_count_the_escapes_among_the_comments_the_classifier_judged_when_GitHub_returned_every_comment_undecided(self):
        github = FakeGitHub(
            updated_at_by_number={7: RECENT}, comments_by_number={7: 2})
        classified_pr_urls = []

        def fetch_undecided_pages(pr):
            return [[undecided(comment) for comment in page]
                    for page in github.fetch_comment_pages(pr)]

        def classify_every_comment_as_a_behavior_bug(*, pr, pages):
            classified_pr_urls.append(pr["url"])
            return [[{**comment, "changes_behavior": True,
                      "names_stated_requirement": False,
                      "asks_new_requirement": False}
                     for comment in page] for page in pages]

        self.run_capture(
            github, {}, fetch_comment_pages=fetch_undecided_pages,
            classify_comments=classify_every_comment_as_a_behavior_bug)

        self.assertEqual([pr_url(7)], classified_pr_urls)
        [pr_counts] = learning_store.read_counts(self.counts_path).values()
        self.assertEqual(2, pr_counts["escapes"])

    def test_should_write_no_counts_for_a_PR_whose_classifier_call_failed_so_the_next_capture_asks_again(self):
        github_source = capture.github_source(REPO)
        four_days_ago = NOW - timedelta(days=4)
        capture.write_last_success(self.pointers_folder, {
            github_source: four_days_ago})
        github = FakeGitHub(
            updated_at_by_number={7: RECENT, 23: RECENT},
            comments_by_number={7: 2, 23: 1})

        def classifier_failing_on_pr_7(*, pr, pages):
            return None if pr["number"] == 7 else pages

        failed_run = self.run_capture(
            github, {}, classify_comments=classifier_failing_on_pr_7)

        self.assertEqual(
            [capture.SourceFailure(source=github_source, pr_urls=[pr_url(7)])],
            failed_run.failures)
        secret = learning_store.read_secret(self.secret_path)
        unclassified_id = learning_store.id_for_pr(pr_url(7), secret)
        classified_id = learning_store.id_for_pr(pr_url(23), secret)
        self.assertEqual(
            {classified_id: 1},
            {pr_id: record["escapes"]
             for pr_id, record in learning_store.read_counts(self.counts_path).items()})
        self.assertEqual(
            four_days_ago, capture.read_last_success(self.pointers_folder)[github_source])

        retried_run = self.run_capture(github, {})

        self.assertEqual(0, retried_run.exit_code)
        self.assertEqual(
            2, learning_store.read_counts(self.counts_path)[unclassified_id]["escapes"])

    def test_should_judge_comments_with_the_default_readers_so_a_GitHub_source_no_longer_fails_for_lack_of_a_classifier(self):
        comment_classifier = __import__("comment_classifier")
        github = FakeGitHub(
            updated_at_by_number={7: RECENT}, comments_by_number={7: 2})

        def fetch_undecided_pages(pr):
            return [[{**undecided(comment), "path": "src/queue/worker.py",
                      "cited_line": "    return retries",
                      "in_reply_to_id": None} for comment in page]
                    for page in github.fetch_comment_pages(pr)]

        reply = json.dumps({"comments": [
            {"url": f"{pr_url(7)}#comment-{index}", "changes_behavior": True,
             "names_stated_requirement": False, "asks_new_requirement": False,
             "matches_ai_finding": False} for index in range(2)]})
        scratch = self.pointers_folder / "classifier-scratch"
        defaults = capture.default_readers()

        with mock.patch.object(comment_classifier, "SCRATCH_FOLDER", scratch), \
                mock.patch.object(
                    comment_classifier.claude_cli, "call_claude",
                    return_value=reply) as call:
            run = self.run_capture(
                github, {}, classify_comments=defaults.classify_comments,
                fetch_comment_pages=fetch_undecided_pages)

        self.assertEqual(comment_classifier.classify_comments, defaults.classify_comments)
        self.assertEqual(0, run.exit_code)
        call.assert_called_once()
        [pr_counts] = learning_store.read_counts(self.counts_path).values()
        self.assertEqual(2, pr_counts["escapes"])

    def test_should_count_a_comment_as_an_escape_when_the_run_it_follows_was_saved_from_a_transcript_in_the_same_capture(self):
        github = FakeGitHub(
            updated_at_by_number={7: RECENT}, comments_by_number={7: 1})
        marked = self.write_marked_transcript("marked.jsonl")

        def runs_from_saved_run_values(pr):
            return [
                review_runs.Run(parse_ts("2026-11-22T09:00:00Z"), saved["end"], True, saved["end"])
                for saved in review_runs.pr_record(self.run_values_folder, pr["url"])]

        self.run_capture(
            github, {marked: RECENT}, runs_for_pr=runs_from_saved_run_values)

        [pr_counts] = learning_store.read_counts(self.counts_path).values()
        self.assertEqual(1, pr_counts["escapes"])


    def test_should_judge_a_comment_against_the_run_values_saved_in_the_stores_when_no_runs_for_pr_reader_is_injected(self):
        github = FakeGitHub(
            updated_at_by_number={7: RECENT, 9: RECENT},
            comments_by_number={7: 1, 9: 1})
        marked = self.write_marked_transcript("marked.jsonl")

        self.run_capture(github, {marked: RECENT}, runs_for_pr=None)

        # The transcript's run belongs to PR 7 only, so PR 9's
        # comment follows no run and escapes nothing.
        secret = learning_store.read_secret(self.secret_path)
        escapes_by_id = {
            pr_id: record["escapes"]
            for pr_id, record in learning_store.read_counts(self.counts_path).items()}
        self.assertEqual(
            {learning_store.id_for_pr(pr_url(7), secret): 1,
             learning_store.id_for_pr(pr_url(9), secret): 0},
            escapes_by_id)

    def test_should_settle_a_pr_whose_saved_runs_include_a_pr_review_run_through_settle_unsubmitted_run_comments(self):
        pr_review_run = review_runs.Run(
            parse_ts("2026-11-22T09:00:00Z"), parse_ts("2026-11-22T09:30:00Z"),
            True, parse_ts("2026-11-22T09:30:00Z"), "pr-review", "5001")
        auto_review_run = done_run()._replace(skill="auto-review")
        runs_by_number = {
            7: [pr_review_run], 8: [pr_review_run], 9: [pr_review_run],
            10: [auto_review_run], 11: [pr_review_run]}
        submitted_by_number = {9: parse_ts("2026-11-22T09:30:00Z")}

        def search_prs(repo, since):
            return [
                {"url": pr_url(number), "number": number,
                 "merged_at": None if number == 8 else MERGED_AT,
                 "merged_sha": MERGED_SHA,
                 "state": "open" if number == 8 else "closed"}
                for number in runs_by_number]

        def fetch_comment_pages(pr):
            comment = human_comment(f"{pr['url']}#comment-0")
            return [[comment], None] if pr["number"] == 11 else [[comment]]

        self.run_capture(
            FakeGitHub({}, {}), {}, search_prs=search_prs,
            fetch_comment_pages=fetch_comment_pages,
            runs_for_pr=lambda pr: runs_by_number[pr["number"]],
            fetch_review_submit=lambda pr, run: submitted_by_number.get(pr["number"]))

        secret = learning_store.read_secret(self.secret_path)
        counts = learning_store.read_counts(self.counts_path)

        def counted(number):
            return counts[learning_store.id_for_pr(pr_url(number), secret)]

        def buckets(number):
            record = counted(number)
            return record["escapes"], record["no_review_run"]

        # PR 7: never submitted, merged: no review run.
        self.assertEqual((0, 1), buckets(7))

        # PR 8: never submitted, still open: the comment held.
        self.assertEqual((0, 0), buckets(8))

        # PR 9: submitted at 09:30, so the 10:00 one escaped.
        self.assertEqual((1, 0), buckets(9))

        # PR 10: no pr-review run, so today's count.
        self.assertNotIn("no_review_run", counted(10))
        self.assertEqual(1, counted(10)["escapes"])

        # PR 11: a failed comment page leaves no count at all.
        failed_id = learning_store.id_for_pr(pr_url(11), secret)
        self.assertNotIn(failed_id, counts)

    def read_repo_names(self, repos_text):
        """Run main over a repo list holding repos_text and
        fake stores and readers; returns (exit code, stdout,
        the repos searched, the transcripts read)."""
        repos_path = self.pointers_folder / "review-repos.txt"
        repos_path.write_text(repos_text)
        return self.run_main(repos_path)

    def run_main(self, repos_path):
        searched = []
        transcripts_read = []
        transcript = self.write_transcript("main.jsonl")

        def search_prs(repo, since):
            searched.append(repo)
            if repo == "example/unreadable":
                raise capture.SourceUnreadable("GitHub answered 502")
            return []

        def changed_transcripts(since):
            transcripts_read.append(transcript)
            return [transcript]

        readers = capture.Readers(
            search_prs=search_prs, fetch_comment_pages=lambda pr: [],
            changed_transcripts=changed_transcripts,
            runs_in_transcript=lambda path, prs: [],
            is_headroom_go=lambda: True, classify_comments=identity_classifier)
        stores = capture.Stores(
            counts_path=self.counts_path, pointers_folder=self.pointers_folder,
            run_values_folder=self.run_values_folder,
            learning_folder=self.learning_folder)
        stdout = io.StringIO()
        with contextlib.redirect_stdout(stdout):
            exit_code = capture.main(
                [], stores=stores, readers=readers, repos_path=repos_path, now=NOW)
        return exit_code, stdout.getvalue(), searched, transcripts_read

    def test_should_run_the_capture_from_the_command_line_over_the_repos_listed_in_review_pointers_review_repos_txt(self):
        exit_code, output, searched, _ = self.read_repo_names(
            "# repos to read\n\nexample/repo\n   \nexample/unreadable\n")

        self.assertEqual(["example/repo", "example/unreadable"], searched)
        self.assertEqual(1, exit_code)
        self.assertIn("github:example/unreadable could not be read", output)
        self.assertNotIn("github:example/repo could not be read", output)

        exit_code, output, _, _ = self.read_repo_names("example/repo\n")

        self.assertEqual((0, ""), (exit_code, output))

    def test_should_warn_naming_the_path_and_still_read_transcripts_with_zero_repos_when_the_repo_list_is_missing(self):
        missing_path = self.pointers_folder / "review-repos.txt"

        exit_code, output, searched, transcripts_read = self.run_main(missing_path)

        self.assertEqual(0, exit_code)
        self.assertEqual([], searched)
        self.assertEqual(1, len(transcripts_read))
        self.assertIn(str(missing_path), output)


DEVELOPER_LOGIN = "dev-login"
HEAD_BRANCH = "feature/retry-queue"
MERGED_AT_TEXT = "2026-11-23T16:00:00Z"
OPENED_AT_TEXT = "2026-11-20T08:00:00Z"
GITHUB_PAGE_SIZE = 100


class FakeGitHubApi:
    """The injected runner: answers each GitHub path from a
    table keyed by (path without query, page number), and
    records every path it was asked. A path with no table
    entry answers 404."""

    def __init__(self, answers):
        self.answers = answers
        self.paths = []

    def __call__(self, path):
        self.paths.append(path)
        parsed = urlparse(path)
        page = int(parse_qs(parsed.query).get("page", ["1"])[0])
        key = (f"/{parsed.path.lstrip('/')}", page)
        return self.answers.get(key, (404, {"message": "Not Found"}))

    def query_of(self, index):
        return parse_qs(urlparse(self.paths[index]).query)


def merged_pull(number):
    return {"number": number, "merged_at": MERGED_AT_TEXT, "merge_commit_sha": MERGED_SHA,
            "state": "closed", "head": {"ref": HEAD_BRANCH},
            "created_at": OPENED_AT_TEXT, "closed_at": MERGED_AT_TEXT}


def commit_authored(date_text):
    return {"sha": "c0ffee" * 6 + "1234", "commit": {"author": {"date": date_text}}}


def search_item(number):
    return {"number": number, "html_url": pr_url(number)}


def search_body(items, total_count=None):
    """A search page body; total_count is the number of PRs the
    whole search matched, the length of items unless given."""
    return {"items": items,
            "total_count": len(items) if total_count is None else total_count}


class GitHubSearchReaderTest(unittest.TestCase):
    def readers_over(self, answers):
        """Readers over a fake runner. A pull with no commits
        answer of its own gets one commit authored at
        OPENED_AT_TEXT."""
        pull_paths = [path for path, _ in answers if "/pulls/" in path]
        default_commits = {
            (f"{path}/commits", 1): (200, [commit_authored(OPENED_AT_TEXT)])
            for path in pull_paths}
        api = FakeGitHubApi({**default_commits, **answers})
        return api, capture.github_readers(runner=api, login=DEVELOPER_LOGIN)

    def test_should_search_once_per_repo_for_PRs_the_developer_is_involved_in_updated_since_the_checkpoint(self):
        api, readers = self.readers_over({
            ("/search/issues", 1): (200, search_body([search_item(7)])),
            (f"/repos/{REPO}/pulls/7", 1): (200, merged_pull(7))})

        found = readers.search_prs(repo=REPO, since=NOW - timedelta(days=4))

        self.assertEqual(1, len([path for path in api.paths if "search/issues" in path]))
        self.assertEqual(
            [f"repo:{REPO} is:pr involves:{DEVELOPER_LOGIN} updated:>=2026-11-20T12:00:00Z"],
            api.query_of(0)["q"])
        self.assertEqual([str(GITHUB_PAGE_SIZE)], api.query_of(0)["per_page"])
        self.assertEqual([pr_url(7)], [pr["url"] for pr in found])

    def test_should_leave_out_the_updated_qualifier_when_the_source_has_no_checkpoint(self):
        api, readers = self.readers_over({("/search/issues", 1): (200, search_body([]))})

        readers.search_prs(repo=REPO, since=None)

        self.assertEqual(
            [f"repo:{REPO} is:pr involves:{DEVELOPER_LOGIN}"], api.query_of(0)["q"])

    def test_should_follow_search_pages_until_one_returns_fewer_than_100_items(self):
        full_page = [search_item(number) for number in range(1, GITHUB_PAGE_SIZE + 1)]
        last_page = [search_item(number)
                     for number in range(GITHUB_PAGE_SIZE + 1, GITHUB_PAGE_SIZE + 4)]
        answers = {
            ("/search/issues", 1): (
                200, search_body(full_page, GITHUB_PAGE_SIZE + 3)),
            ("/search/issues", 2): (
                200, search_body(last_page, GITHUB_PAGE_SIZE + 3))}
        for number in range(1, GITHUB_PAGE_SIZE + 4):
            answers[(f"/repos/{REPO}/pulls/{number}", 1)] = (200, merged_pull(number))
        api, readers = self.readers_over(answers)

        found = readers.search_prs(repo=REPO, since=None)

        search_paths = [path for path in api.paths if "search/issues" in path]
        self.assertEqual(2, len(search_paths))
        self.assertEqual(GITHUB_PAGE_SIZE + 3, len(found))

    def test_should_read_a_merged_PR_s_merge_time_merge_commit_state_and_head_branch_from_its_pull(self):
        _, readers = self.readers_over({
            ("/search/issues", 1): (200, search_body([search_item(7)])),
            (f"/repos/{REPO}/pulls/7", 1): (200, merged_pull(7))})

        [pr] = readers.search_prs(repo=REPO, since=None)

        self.assertEqual({
            "url": pr_url(7), "number": 7, "merged_at": MERGED_AT,
            "merged_sha": MERGED_SHA, "state": "closed", "head_branch": HEAD_BRANCH,
            "repo": REPO, "opened_at": parse_ts(OPENED_AT_TEXT),
            "closed_at": MERGED_AT, "min_author_at": parse_ts(OPENED_AT_TEXT),
            "commit_shas": [commit_authored(OPENED_AT_TEXT)["sha"]]}, pr)

    def test_should_record_the_sha_of_every_commit_on_the_PR_s_commits_page_from_the_one_read_it_already_makes(self):
        first_sha, second_sha = "a1b2c3" * 6 + "d4e5", "f6e5d4" * 6 + "c3b2"
        api, readers = self.readers_over({
            ("/search/issues", 1): (200, search_body([search_item(7)])),
            (f"/repos/{REPO}/pulls/7", 1): (200, merged_pull(7)),
            (f"/repos/{REPO}/pulls/7/commits", 1): (200, [
                {**commit_authored(OPENED_AT_TEXT), "sha": first_sha},
                {**commit_authored(OPENED_AT_TEXT), "sha": second_sha}])})

        [pr] = readers.search_prs(repo=REPO, since=None)

        self.assertEqual([first_sha, second_sha], pr["commit_shas"])
        self.assertEqual(
            1, len([path for path in api.paths if "/pulls/7/commits" in path]))

    def test_should_record_an_empty_commit_list_for_a_PR_whose_commits_page_is_empty_apart_from_unknown_commits(self):
        _, readers = self.readers_over({
            ("/search/issues", 1): (200, search_body([search_item(7)])),
            (f"/repos/{REPO}/pulls/7", 1): (200, merged_pull(7)),
            (f"/repos/{REPO}/pulls/7/commits", 1): (200, [])})

        [pr] = readers.search_prs(repo=REPO, since=None)

        self.assertEqual([], pr["commit_shas"])

    def test_should_mark_a_PR_s_commits_as_unknown_when_its_commits_page_cannot_be_read(self):
        _, readers = self.readers_over({
            ("/search/issues", 1): (200, search_body([search_item(7)])),
            (f"/repos/{REPO}/pulls/7", 1): (200, merged_pull(7)),
            (f"/repos/{REPO}/pulls/7/commits", 1): (404, {"message": "Not Found"})})

        [pr] = readers.search_prs(repo=REPO, since=None)

        self.assertIsNone(pr["commit_shas"])

    def test_should_read_an_unmerged_PR_with_no_merge_time_and_no_merge_commit(self):
        open_pull = {"number": 9, "merged_at": None,
                     "merge_commit_sha": "0a1b2c3d4e5f60718293a4b5c6d7e8f901234567",
                     "state": "open", "head": {"ref": HEAD_BRANCH},
                     "created_at": OPENED_AT_TEXT, "closed_at": None}
        _, readers = self.readers_over({
            ("/search/issues", 1): (200, search_body([search_item(9)])),
            (f"/repos/{REPO}/pulls/9", 1): (200, open_pull)})

        [pr] = readers.search_prs(repo=REPO, since=None)

        self.assertIsNone(pr["merged_at"])
        self.assertIsNone(pr["merged_sha"])
        self.assertEqual("open", pr["state"])
        self.assertIsNone(pr["closed_at"])

    def test_should_fail_the_search_naming_the_repo_and_the_match_count_when_it_matches_more_PRs_than_the_search_can_return(self):
        over_cap = capture.GITHUB_SEARCH_RESULT_CAP + 1
        full_page = [search_item(number) for number in range(1, GITHUB_PAGE_SIZE + 1)]
        api, readers = self.readers_over({
            ("/search/issues", 1): (200, search_body(full_page, over_cap))})

        with self.assertRaises(capture.SourceUnreadable) as raised:
            readers.search_prs(repo=REPO, since=None)

        self.assertIn(REPO, str(raised.exception))
        self.assertIn(str(over_cap), str(raised.exception))
        self.assertEqual([], [path for path in api.paths if "/pulls/" in path])

    def test_should_fail_the_search_when_GitHub_answers_401_because_authentication_is_failing(self):
        _, readers = self.readers_over({
            ("/search/issues", 1): (401, {"message": "Bad credentials"})})

        with self.assertRaises(capture.SourceUnreadable):
            readers.search_prs(repo=REPO, since=None)

    def test_should_look_up_the_developer_login_at_run_time_when_none_is_given(self):
        api = FakeGitHubApi({
            ("/user", 1): (200, {"login": DEVELOPER_LOGIN}),
            ("/search/issues", 1): (200, search_body([]))})
        readers = capture.github_readers(runner=api)

        readers.search_prs(repo=REPO, since=None)

        search_path = next(path for path in api.paths if "search/issues" in path)
        self.assertIn(f"involves:{DEVELOPER_LOGIN}", parse_qs(urlparse(search_path).query)["q"][0])


def review_comment_json(comment_id, user_type="User", in_reply_to_id=None):
    comment = {
        "id": comment_id, "html_url": f"{pr_url(7)}#discussion_r{comment_id}",
        "body": "The retry never stops when the queue is empty.",
        "created_at": "2026-11-22T10:00:00Z", "path": "src/cache.ts",
        "diff_hunk": "@@ -4,2 +4,3 @@ class Cache {\n   const key = 1;\n+cache.get(key)",
        "user": {"login": "teammate-login", "type": user_type}}
    if in_reply_to_id is not None:
        comment["in_reply_to_id"] = in_reply_to_id
    return comment


def issue_comment_json(comment_id):
    return {
        "id": comment_id, "html_url": f"{pr_url(7)}#issuecomment-{comment_id}",
        "body": "Looks good overall.", "created_at": "2026-11-22T11:00:00Z",
        "user": {"login": "teammate-login", "type": "User"}}


class GitHubCommentReaderTest(unittest.TestCase):
    PR = {"url": pr_url(7), "number": 7}
    REVIEW_PATH = f"/repos/{REPO}/pulls/7/comments"
    ISSUE_PATH = f"/repos/{REPO}/issues/7/comments"

    def pages_over(self, answers):
        api = FakeGitHubApi(answers)
        readers = capture.github_readers(runner=api, login=DEVELOPER_LOGIN)
        return api, readers.fetch_comment_pages(pr=self.PR)

    def test_should_map_review_and_conversation_comments_to_the_fields_the_counters_read(self):
        _, pages = self.pages_over({
            (self.REVIEW_PATH, 1): (200, [
                review_comment_json(501), review_comment_json(502, in_reply_to_id=501),
                review_comment_json(503, user_type="Bot")]),
            (self.ISSUE_PATH, 1): (200, [issue_comment_json(601)])})

        [review_page, issue_page] = pages

        self.assertEqual({
            "id": 501, "url": f"{pr_url(7)}#discussion_r501",
            "body": "The retry never stops when the queue is empty.",
            "at": parse_ts("2026-11-22T10:00:00Z"), "in_reply_to_id": None,
            "author_login": "teammate-login", "author_kind": "teammate",
            "path": "src/cache.ts", "cited_line": "cache.get(key)",
            "code_pushed_at": None, "finding_outcome": None,
            **{judged: None for judged in review_session_catches.JUDGED_FIELDS}},
            review_page[0])
        self.assertEqual(501, review_page[1]["in_reply_to_id"])
        self.assertEqual("bot", review_page[2]["author_kind"])
        self.assertIsNone(issue_page[0]["in_reply_to_id"])
        self.assertIsNone(issue_page[0]["cited_line"])
        self.assertEqual(f"{pr_url(7)}#issuecomment-601", issue_page[0]["url"])

    def test_should_count_a_real_comment_as_unclassified_never_as_an_escape_nor_a_0(self):
        _, pages = self.pages_over({
            (self.REVIEW_PATH, 1): (200, [review_comment_json(501)]),
            (self.ISSUE_PATH, 1): (200, [])})
        [comment] = [comment for page in pages for comment in page]

        self.assertTrue(review_session_catches.is_undecided(comment))

    def test_should_return_one_list_per_page_and_stop_each_endpoint_at_the_first_short_page(self):
        full_page = [review_comment_json(number) for number in range(1, GITHUB_PAGE_SIZE + 1)]
        api, pages = self.pages_over({
            (self.REVIEW_PATH, 1): (200, full_page),
            (self.REVIEW_PATH, 2): (200, [review_comment_json(900)]),
            (self.ISSUE_PATH, 1): (200, [issue_comment_json(601)])})

        self.assertEqual([GITHUB_PAGE_SIZE, 1, 1], [len(page) for page in pages])
        self.assertEqual(3, len(api.paths))
        self.assertEqual([str(GITHUB_PAGE_SIZE)], api.query_of(0)["per_page"])

    def test_should_fail_the_PR_when_a_comment_page_cannot_be_read(self):
        api = FakeGitHubApi({
            (self.REVIEW_PATH, 1): (200, [review_comment_json(501)]),
            (self.ISSUE_PATH, 1): (502, {"message": "Bad Gateway"})})
        readers = capture.github_readers(runner=api, login=DEVELOPER_LOGIN)

        with self.assertRaises(capture.SourceUnreadable):
            readers.fetch_comment_pages(pr=self.PR)


class ReviewSubmitReaderTest(unittest.TestCase):
    REVIEWS_PATH = f"/repos/{REPO}/pulls/7/reviews"

    def reviews_api(self, reviews):
        return FakeGitHubApi({(self.REVIEWS_PATH, 1): (200, reviews)})

    def submit_of(self, api, review_id):
        pr = {"url": pr_url(7), "number": 7}
        return capture.fetch_review_submit(
            pr=pr, review_id=review_id, runner=api)

    def three_reviews_api(self):
        return self.reviews_api([
            {"id": 4999, "submitted_at": "2026-11-22T08:00:00Z"},
            {"id": 5001, "submitted_at": "2026-11-22T09:31:00Z"},
            {"id": 5002, "submitted_at": None}])

    def test_should_read_a_pr_review_runs_submit_time_as_the_submitted_at_github_gives_the_review_its_done_marker_names(self):
        api = self.three_reviews_api()

        self.assertEqual(
            parse_ts("2026-11-22T09:31:00Z"), self.submit_of(api, "5001"))

    def test_should_read_no_submit_time_for_a_pending_review_because_it_has_no_submitted_at(self):
        api = self.three_reviews_api()

        self.assertIsNone(self.submit_of(api, "5002"))

    def test_should_read_no_submit_time_for_a_pending_review_github_lists_without_a_submitted_at_field(self):
        api = self.reviews_api([
            {"id": 5001, "submitted_at": "2026-11-22T09:31:00Z"},
            {"id": 5003, "state": "PENDING"}])

        self.assertIsNone(self.submit_of(api, "5003"))

    def test_should_read_no_submit_time_for_a_review_github_does_not_list(self):
        api = self.three_reviews_api()

        self.assertIsNone(self.submit_of(api, "6000"))

    def test_should_read_the_submit_time_of_the_review_a_run_names_through_the_readers(self):
        api = self.three_reviews_api()
        readers = capture.github_readers(runner=api, login=DEVELOPER_LOGIN)
        run = review_runs.Run(None, None, True, None, "pr-review", "5001")
        pr = {"url": pr_url(7), "number": 7}

        self.assertEqual(
            parse_ts("2026-11-22T09:31:00Z"),
            readers.fetch_review_submit(pr=pr, run=run))

    def test_should_read_a_run_with_no_review_id_as_never_submitted_without_asking_github(self):
        api = self.three_reviews_api()
        readers = capture.github_readers(runner=api, login=DEVELOPER_LOGIN)
        no_id_run = review_runs.Run(
            None, None, True, None, "pr-review", None)
        pr = {"url": pr_url(7), "number": 7}

        self.assertIsNone(readers.fetch_review_submit(pr=pr, run=no_id_run))
        self.assertEqual([], api.paths)


class TranscriptGapBoundaryTest(unittest.TestCase):
    READ_STARTS_AT = datetime(2026, 11, 20, 12, 0, tzinfo=timezone.utc)

    def gaps_after_recording(self, last_read_at):
        with tempfile.TemporaryDirectory() as pointers_folder:
            capture.record_transcript_gap(
                pointers_folder=pointers_folder, last_read_at=last_read_at,
                now=self.READ_STARTS_AT)
            return capture.read_transcript_gaps(pointers_folder)

    def test_should_record_no_transcript_gap_when_the_transcripts_last_success_is_exactly_45_days_before_the_read_starts(self):
        last_read_at = self.READ_STARTS_AT - timedelta(days=RETENTION_DAYS)

        self.assertEqual([], self.gaps_after_recording(last_read_at))

    def test_should_record_a_gap_from_the_last_success_to_45_days_before_the_read_when_the_transcripts_last_success_is_46_days_before_the_read_starts(self):
        last_read_at = self.READ_STARTS_AT - timedelta(days=RETENTION_DAYS + 1)

        self.assertEqual(
            [(last_read_at, self.READ_STARTS_AT - timedelta(days=RETENTION_DAYS))],
            self.gaps_after_recording(last_read_at))


class HeadroomScriptTest(unittest.TestCase):
    def test_should_name_an_executable_headroom_script_in_the_store_scripts_folder(self):
        script = review_runs.STORE_SCRIPTS / capture.HEADROOM_SCRIPT_NAME

        self.assertTrue(script.is_file(), f"{script} is not a file")
        self.assertTrue(os.access(script, os.X_OK), f"{script} is not executable")


HEADROOM_GO_EXIT, HEADROOM_NO_GO_EXIT, HEADROOM_UNKNOWN_EXIT = 0, 1, 2


class DefaultHeadroomCheckTest(unittest.TestCase):
    """The default is_headroom_go reader, with the headroom
    script call stubbed so no real headroom check or wait
    runs."""

    def headroom_with(self, **stub):
        with mock.patch.object(capture.subprocess, "run", **stub) as run:
            return capture.machine_has_headroom(), run

    def exited(self, returncode):
        return subprocess.CompletedProcess(args=[], returncode=returncode)

    def test_should_run_the_store_scripts_headroom_script_with_no_arguments(self):
        _, run = self.headroom_with(return_value=self.exited(HEADROOM_GO_EXIT))

        [call] = run.call_args_list
        self.assertEqual(
            [str(review_runs.STORE_SCRIPTS / capture.HEADROOM_SCRIPT_NAME)],
            call.args[0])

    def test_should_read_headroom_only_when_the_headroom_script_answers_GO_and_none_on_a_NO_GO_or_UNKNOWN(self):
        for returncode, expected in (
                (HEADROOM_GO_EXIT, True),
                (HEADROOM_NO_GO_EXIT, False),
                (HEADROOM_UNKNOWN_EXIT, False)):
            with self.subTest(returncode=returncode):
                has_headroom, _ = self.headroom_with(
                    return_value=self.exited(returncode))
                self.assertIs(expected, has_headroom)

    def test_should_read_no_headroom_when_the_headroom_script_cannot_run(self):
        has_headroom, _ = self.headroom_with(
            side_effect=PermissionError("headroom script is not executable"))

        self.assertIs(False, has_headroom)


class GhRunnerTest(unittest.TestCase):
    def answer(self, stdout, returncode=0):
        calls = []

        def run(command, **kwargs):
            calls.append(command)
            return subprocess.CompletedProcess(command, returncode, stdout, "")

        return calls, run

    def test_should_return_the_HTTP_status_and_parsed_body_gh_prints_with_its_headers(self):
        calls, run = self.answer(
            'HTTP/2.0 404 Not Found\r\nContent-Type: application/json\r\n\r\n'
            '{"message": "Not Found"}', returncode=1)

        status, body = capture.gh_runner("repos/example/repo/pulls/7", run=run)

        self.assertEqual((404, {"message": "Not Found"}), (status, body))
        self.assertEqual(
            [["gh", "api", "--include", "repos/example/repo/pulls/7"]], calls)

    def test_should_return_the_HTTP_status_and_parsed_body_when_gh_output_reaches_python_with_LF_line_ends(self):
        # text=True turns gh's CRLF into LF before Python
        # reads it.
        _, run = self.answer(
            'HTTP/2.0 200 OK\nContent-Type: application/json; charset=utf-8\n'
            'X-Github-Request-Id: C0A1:3F2B:1A2B3C:1D2E3F:6745A1B2\n\n'
            '{"login": "octocat", "id": 583231}')

        status, body = capture.gh_runner("user", run=run)

        self.assertEqual(
            (200, {"login": "octocat", "id": 583231}), (status, body))

    def test_should_fail_the_source_when_the_gh_binary_is_missing(self):
        def run(command, **kwargs):
            raise FileNotFoundError("gh")

        with self.assertRaises(capture.SourceUnreadable):
            capture.gh_runner("user", run=run)

    def test_should_fail_the_source_when_gh_prints_output_that_is_not_a_response(self):
        _, run = self.answer("not an HTTP response")

        with self.assertRaises(capture.SourceUnreadable):
            capture.gh_runner("user", run=run)

    def test_should_pass_a_timeout_to_subprocess_run(self):
        timeouts = []

        def run(command, **kwargs):
            timeouts.append(kwargs.get("timeout"))
            return subprocess.CompletedProcess(
                command, 0, 'HTTP/2.0 200 OK\r\n\r\n{"login": "dev"}', "")

        capture.gh_runner("user", run=run)

        self.assertEqual(
            [capture.github_reader.GITHUB_READ_TIMEOUT_SECONDS], timeouts)

    def test_should_return_the_answer_when_the_run_fake_times_out_once_and_then_answers(self):
        attempts = []

        def run(command, **kwargs):
            attempts.append(command)
            if len(attempts) == 1:
                raise subprocess.TimeoutExpired(command, kwargs["timeout"])
            return subprocess.CompletedProcess(
                command, 0, 'HTTP/2.0 200 OK\r\n\r\n{"login": "dev"}', "")

        status, body = capture.gh_runner("user", run=run)

        self.assertEqual((200, {"login": "dev"}), (status, body))
        self.assertEqual(2, len(attempts))

    def test_should_raise_SourceUnreadable_naming_the_path_when_the_run_fake_raises_TimeoutExpired_twice(self):
        def run(command, **kwargs):
            raise subprocess.TimeoutExpired(command, kwargs["timeout"])

        with self.assertRaisesRegex(
                capture.SourceUnreadable, "repos/example/repo/pulls/7"):
            capture.gh_runner("repos/example/repo/pulls/7", run=run)


def touch_at(path, moment):
    """An empty file last modified at moment."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.touch()
    os.utime(path, (moment.timestamp(), moment.timestamp()))
    return path


class ChangedTranscriptsReaderTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.projects_folder = Path(folder.name) / "projects"

    def test_should_list_the_transcript_files_changed_since_the_transcripts_source_s_last_success_in_every_project_folder(self):
        fresh = touch_at(self.projects_folder / "project-a/fresh.jsonl", RECENT)
        nested = touch_at(self.projects_folder / "project-b/sub/nested.jsonl", RECENT)
        touch_at(self.projects_folder / "project-a/stale.jsonl", LONG_AGO)
        touch_at(self.projects_folder / "project-a/notes.txt", RECENT)
        readers = capture.transcript_readers(projects_folder=self.projects_folder)

        changed = readers.changed_transcripts(since=NOW - timedelta(days=3))

        self.assertEqual({fresh, nested}, set(changed))

    def test_should_list_every_transcript_when_the_source_has_no_last_success(self):
        old = touch_at(self.projects_folder / "project-a/old.jsonl", LONG_AGO)
        readers = capture.transcript_readers(projects_folder=self.projects_folder)

        self.assertEqual([old], readers.changed_transcripts(since=None))

    def test_should_never_read_a_transcript_that_the_classifier_s_own_agent_call_wrote(self):
        scratch = Path("/Users/reviewer/.cache/usage-audit/comment-classifier")
        classifier_project = "-Users-reviewer--cache-usage-audit-comment-classifier"
        real = touch_at(self.projects_folder / "project-a/real.jsonl", RECENT)
        touch_at(self.projects_folder / classifier_project / "own-call.jsonl", RECENT)
        readers = capture.transcript_readers(projects_folder=self.projects_folder)

        with mock.patch.object(capture.comment_classifier, "SCRATCH_FOLDER", scratch):
            changed = readers.changed_transcripts(since=None)

        self.assertEqual([real], changed)

    def test_should_never_read_a_transcript_the_classifier_wrote_when_its_scratch_folder_path_holds_a_non_ascii_letter(self):
        # Claude Code keeps only ASCII letters and digits,
        # so "ã" becomes "-".
        scratch = Path("/Users/joão/.cache/usage-audit/comment-classifier")
        classifier_project = "-Users-jo-o--cache-usage-audit-comment-classifier"
        real = touch_at(self.projects_folder / "project-a/real.jsonl", RECENT)
        touch_at(self.projects_folder / classifier_project / "own-call.jsonl", RECENT)
        readers = capture.transcript_readers(projects_folder=self.projects_folder)

        with mock.patch.object(capture.comment_classifier, "SCRATCH_FOLDER", scratch):
            changed = readers.changed_transcripts(since=None)

        self.assertEqual([real], changed)

    def test_should_fail_the_transcripts_source_when_the_projects_folder_cannot_be_read(self):
        readers = capture.transcript_readers(projects_folder=self.projects_folder)

        with self.assertRaises(capture.SourceUnreadable):
            readers.changed_transcripts(since=None)


RUN_START = parse_ts("2026-11-22T09:00:00Z")
RUN_END = parse_ts("2026-11-22T09:30:00Z")


def open_pr(number=7, repo=REPO, head_branch=HEAD_BRANCH, closed_at=None):
    """A PR opened before the fixture run started."""
    return {"url": pr_url(number), "repo": repo, "head_branch": head_branch,
            "opened_at": parse_ts("2026-11-22T08:00:00Z"), "closed_at": closed_at}


class RunsInTranscriptReaderTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.transcript = Path(folder.name) / "session.jsonl"

    def write_run(self, invocation, skill="auto-review", branch=HEAD_BRANCH):
        records = [
            {**transcript_record("user", "09:00", invocation),
             "gitBranch": branch, "cwd": "/work/retry"},
            transcript_record("assistant", "09:30", [
                {"type": "text", "text": f"report\n<!-- claude-done: {skill} -->"}])]
        self.transcript.write_text(
            "".join(json.dumps(record) + "\n" for record in records))

    def runs_for(self, prs, repo_of_cwd=lambda cwd: REPO):
        readers = capture.transcript_readers(
            projects_folder=self.transcript.parent, repo_of_cwd=repo_of_cwd)
        return readers.runs_in_transcript(path=self.transcript, prs=prs)

    def test_should_link_a_local_review_run_to_the_PR_open_on_its_branch_in_its_repo_at_the_run_s_end(self):
        self.write_run("/auto-review")

        runs = self.runs_for([open_pr()])

        self.assertEqual([{
            "pr_url": pr_url(7), "transcript": str(self.transcript),
            "skill": "auto-review", "start": RUN_START, "end": RUN_END}], runs)

    def unlinked_run(self):
        """The run as the reader returns it when no PR claims
        it: no PR URL, and the repo and branch a later capture
        links it by."""
        return {
            "pr_url": None, "transcript": str(self.transcript),
            "skill": "auto-review", "start": RUN_START, "end": RUN_END,
            "repo": REPO, "branch": HEAD_BRANCH}

    def test_should_return_a_run_unlinked_with_its_repo_and_branch_when_the_PR_on_its_branch_belongs_to_another_repo(self):
        self.write_run("/auto-review")

        runs = self.runs_for([open_pr(repo="example/other")])

        self.assertEqual([self.unlinked_run()], runs)

    def test_should_return_a_run_unlinked_with_its_repo_and_branch_when_the_PR_on_its_branch_was_closed_before_the_run_ended(self):
        self.write_run("/auto-review")

        runs = self.runs_for([open_pr(closed_at=parse_ts("2026-11-22T09:10:00Z"))])

        self.assertEqual([self.unlinked_run()], runs)

    def test_should_leave_a_run_unlinked_when_its_folder_has_no_origin_remote(self):
        self.write_run("/auto-review")

        runs = self.runs_for([open_pr()], repo_of_cwd=lambda cwd: None)

        self.assertEqual([], runs)

    def test_should_link_a_pr_review_run_to_the_PR_URL_passed_to_it_whatever_the_branch(self):
        self.write_run(f"/pr-review {pr_url(12)}", skill="pr-review", branch="main")

        runs = self.runs_for([])

        self.assertEqual(
            [pr_url(12)], [run["pr_url"] for run in runs])

    def test_should_parse_a_transcript_that_invokes_no_review_skill_in_one_pass(self):
        self.transcript.write_text(json.dumps(
            transcript_record("user", "09:00", "fix the build")) + "\n")
        parsed_paths = []
        real_iter_records = review_runs.iter_records

        def counting_iter_records(path):
            parsed_paths.append(path)
            return real_iter_records(path)

        with mock.patch.object(
                capture.usage_report_core, "iter_records", counting_iter_records), \
                mock.patch.object(review_runs, "iter_records", counting_iter_records):
            runs = self.runs_for([open_pr()])

        self.assertEqual([], runs)
        self.assertEqual([self.transcript], parsed_paths)

    def test_should_save_a_run_that_has_no_done_marker_ending_at_the_transcript_s_last_record(self):
        records = [
            {**transcript_record("user", "09:00", "/quality-gate"),
             "gitBranch": HEAD_BRANCH, "cwd": "/work/retry"},
            transcript_record("assistant", "09:20", [{"type": "text", "text": "working"}])]
        self.transcript.write_text(
            "".join(json.dumps(record) + "\n" for record in records))

        [run] = self.runs_for([open_pr()])

        self.assertEqual(parse_ts("2026-11-22T09:20:00Z"), run["end"])

    def write_quality_gate_run(self, cwd, final_report):
        records = [
            {**transcript_record("user", "09:00", "/quality-gate"),
             "gitBranch": HEAD_BRANCH, "cwd": str(cwd)},
            transcript_record("assistant", "09:30", [
                {"type": "text", "text": final_report}])]
        self.transcript.write_text(
            "".join(json.dumps(record) + "\n" for record in records))

    def test_should_record_each_quality_gate_run_s_tier_run_count_and_whether_runs_2_to_N_added_a_unique_important_finding_when_it_reads_the_verdict_file_that_run_s_transcript_names(self):
        verdict_name = "review_quality-gate_main_2026-11-22_09:30.md"
        with tempfile.TemporaryDirectory() as cwd:
            (Path(cwd) / verdict_name).write_text(
                "# Verdict\n\nTier: High\nRuns: 3\n\n## Findings\n\n"
                "### 1. 🔴 [Important][auto-review] `src/retry.py:10-10` "
                "(found by 1 of 3 runs (run 2))\n\nBody text.\n")
            self.write_quality_gate_run(
                cwd, f"Verdict written to {verdict_name}")

            [run] = self.runs_for([open_pr()])

            self.assertEqual({
                "tier": "High", "runs": 3, "adds_unique_important": True,
                "left_out": None}, run["extra_run_yield"])
            runs_folder = Path(cwd) / "run-values"
            runs_folder.mkdir()
            review_runs.capture_run_values(runs_folder, pr_url(7), [run])
            [saved] = review_runs.pr_record(runs_folder, pr_url(7))

        self.assertEqual(run["extra_run_yield"], saved["extra_run_yield"])

    def test_reads_the_last_quality_gate_report_even_when_another_review_mentions_the_skill_in_its_branch(self):
        cwd = "/work/retry"
        for folder in ("", "reports/", "/tmp/reports/"):
            with self.subTest(folder=folder):
                report = f"{folder}review_quality-gate_main_2026-11-22_09:30.md"
                self.write_quality_gate_run(
                    cwd, f"review_quality-gate_earlier.md {report} review_auto-review_quality-gate_main.md")
                self.assertEqual(Path(cwd) / report, capture.verdict_path_named_in(self.transcript, cwd))

    def test_should_record_the_run_as_left_out_of_the_yield_naming_the_verdict_path_when_the_verdict_file_the_transcript_names_is_gone(self):
        verdict_name = "review_quality-gate_main_2026-11-22_09:30.md"
        with tempfile.TemporaryDirectory() as cwd:
            self.write_quality_gate_run(cwd, f"Verdict written to {verdict_name}")

            [run] = self.runs_for([open_pr()])

        left_out = run["extra_run_yield"]["left_out"]
        self.assertIn(str(Path(cwd) / verdict_name), left_out)

    def test_should_record_the_run_as_left_out_of_the_yield_when_the_transcript_names_no_verdict_file(self):
        with tempfile.TemporaryDirectory() as cwd:
            self.write_quality_gate_run(cwd, "report with no verdict path")

            [run] = self.runs_for([open_pr()])

        self.assertIn("verdict", run["extra_run_yield"]["left_out"])


VERDICT_NAME = "review_quality-gate_main_2026-11-22_09:30.md"
SEVERITY_MARKS = {"Important": "🔴", "Recommended": "🟡", "Nit": "🟢"}


def verdict_text(severities, dropped_lines):
    """A quality-gate verdict: one finding heading per severity,
    then the Dropped section the pipeline writes, with a skipped
    line and an off-diff count line beside the dropped ones."""
    findings = "".join(
        f"### {number}. {SEVERITY_MARKS[severity]} [{severity}][auto-review] "
        f"`src/retry.py:{number}-{number}`\n\nBody text.\n\n"
        for number, severity in enumerate(severities, start=1))
    dropped = "".join(f"{line}\n" for line in dropped_lines)
    return (
        "# Verdict\n\nTier: Medium\nRuns: 1\n\n## Findings\n\n" + findings
        + "## Dropped\n\n"
        + "- Candidate at sixty-five - dropped by the protect self-drop\n"
        + dropped + "- 3 off-diff issues not raised\n")


def dropped_line(title, path, line, stage, line_hash):
    return f"- {title} - {path}:{line} - dropped by the {stage} - line {line_hash}"


class VerdictCaptureFixture:
    """A capture over one quality-gate transcript that names a
    verdict file, with stores in a temp dir. Mixed into a
    TestCase."""

    # Declared for the type checker only; unittest.TestCase
    # supplies it at runtime through the mixed-in class.
    addCleanup: Callable[..., None]

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.work = self.root / "work"
        self.work.mkdir()
        self.stores = capture.Stores(
            counts_path=self.root / "counts.json",
            pointers_folder=self.root / "review-pointers",
            run_values_folder=self.root / "run-values",
            learning_folder=self.root / "learning")
        self.stores.pointers_folder.mkdir()
        self.stores.run_values_folder.mkdir()

    def write_verdict(self, text):
        (self.work / VERDICT_NAME).write_text(text)

    def write_review_transcript(self):
        path = self.root / "session-1.jsonl"
        records = [
            {**transcript_record("user", "09:00", "/quality-gate"),
             "gitBranch": HEAD_BRANCH, "cwd": str(self.work)},
            transcript_record("assistant", "09:30", [
                {"type": "text", "text": f"Verdict written to {VERDICT_NAME}\n"
                 "<!-- claude-done: quality-gate -->"}])]
        path.write_text("".join(json.dumps(record) + "\n" for record in records))
        return path

    def capture_run(self, transcripts, comments=()):
        """One capture over the transcripts and the merged PR 7
        whose comment page holds comments."""
        def runs_in_transcript(path, prs):
            return capture.runs_in_transcript(
                path=path, prs=[open_pr()], repo_of_cwd=lambda cwd: REPO)

        return capture.run_capture(
            repos=[REPO], stores=self.stores, readers=capture.Readers(
                search_prs=search_merged_pr_7,
                fetch_comment_pages=lambda pr: [list(comments)],
                changed_transcripts=lambda since: list(transcripts),
                runs_in_transcript=runs_in_transcript,
                is_headroom_go=lambda: True,
                classify_comments=identity_classifier),
            now=NOW)

    def stored_record(self):
        [record] = learning_store.read_counts(self.stores.counts_path).values()
        return record


class VerdictFindingCountsTest(VerdictCaptureFixture, unittest.TestCase):
    def test_should_write_each_review_run_s_raw_confirmed_and_final_finding_counts_when_a_capture_run_reads_that_run_s_verdict_file(self):
        self.write_verdict(verdict_text(
            ["Important", "Nit", "Nit", "Nit", "Nit"],
            [dropped_line("Stale cache", "src/cache.ts", 9, "bug hunt", "0123456789ab"),
             dropped_line("Odd name", "src/a.ts", 3, "confirmation at 0.6", "1123456789ab"),
             dropped_line("Wrong type", "src/b.ts", 4, "confirmation at 0.7", "2123456789ab"),
             dropped_line("Unused prop", "src/c.ts", 5, "nit cap", "3123456789ab")]))

        self.capture_run(
            [self.write_review_transcript()], [human_comment(f"{pr_url(7)}#c1")])

        record = self.stored_record()
        self.assertEqual(9, record["raw_findings_quality_gate"])
        self.assertEqual(6, record["confirmed_findings_quality_gate"])
        self.assertEqual(5, record["final_findings_quality_gate"])


class TwoRunsOneTranscriptTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.run_values_folder = self.root / "run-values"
        self.run_values_folder.mkdir()
        self.transcript = self.root / "session.jsonl"

    def write_two_runs(self, skill="auto-review",
                       branches=(HEAD_BRANCH, HEAD_BRANCH)):
        marker = f"report\n<!-- claude-done: {skill} -->"
        records = [
            {**transcript_record("user", "09:00", f"/{skill}"),
             "gitBranch": branches[0], "cwd": "/work/retry"},
            transcript_record("assistant", "09:30", [{"type": "text", "text": marker}]),
            {**transcript_record("user", "10:00", f"/{skill}"),
             "gitBranch": branches[1], "cwd": "/work/retry"},
            transcript_record("assistant", "10:20", [{"type": "text", "text": marker}]),
        ]
        self.transcript.write_text(
            "".join(json.dumps(record) + "\n" for record in records))

    def runs_in_transcript(self, path, prs):
        return capture.runs_in_transcript(
            path=path, prs=prs, repo_of_cwd=lambda cwd: REPO)

    def test_should_save_two_runs_of_one_skill_in_one_transcript_as_two_runs_each_with_its_own_start_and_minutes(self):
        self.write_two_runs()

        capture.save_transcript_runs(
            path=self.transcript, run_values_folder=self.run_values_folder,
            runs_in_transcript=self.runs_in_transcript, prs=[open_pr()])

        first, second = sorted(
            review_runs.pr_record(self.run_values_folder, pr_url(7)),
            key=lambda run: run["start"])
        self.assertEqual(
            [(parse_ts("2026-11-22T09:00:00Z"), 30),
             (parse_ts("2026-11-22T10:00:00Z"), 20)],
            [(run["start"], run["developer_minutes"] + run["harness_minutes"])
             for run in (first, second)])

    def test_should_keep_two_unlinked_runs_of_one_skill_each_with_the_branch_of_its_own_invocation(self):
        self.write_two_runs(branches=("feature/first", "feature/second"))

        capture.save_transcript_runs(
            path=self.transcript, run_values_folder=self.run_values_folder,
            runs_in_transcript=self.runs_in_transcript, prs=[])

        kept = capture.read_unlinked_runs(self.run_values_folder)
        self.assertEqual(
            {"session.jsonl:auto-review:1795338000.0": "feature/first",
             "session.jsonl:auto-review:1795341600.0": "feature/second"},
            {key: run["branch"] for key, run in kept.items()})

    def test_should_keep_the_verdict_counts_an_earlier_capture_saved_for_the_transcript_s_first_run_under_the_old_key_counted_once(self):
        self.write_two_runs()
        first_start = parse_ts("2026-11-22T09:00:00Z")
        counts = {"raw": 9, "confirmed": 6, "final": 5}
        old_values = {pr_url(7): {"session.jsonl:auto-review": {
            "skill": "auto-review", "start": first_start,
            "finding_counts": counts, "drops": [{"reason": "nit cap"}]}}}
        (self.run_values_folder / review_runs.RUN_VALUES_FILE_NAME).write_text(
            json.dumps(old_values))

        capture.save_transcript_runs(
            path=self.transcript, run_values_folder=self.run_values_folder,
            runs_in_transcript=self.runs_in_transcript, prs=[open_pr()])

        saved = sorted(review_runs.pr_record(self.run_values_folder, pr_url(7)),
                       key=lambda run: run["start"])
        self.assertEqual(
            [(counts, [{"reason": "nit cap"}]), (None, None)],
            [(run.get("finding_counts"), run.get("drops")) for run in saved])


class InnerLegMarkTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.run_values_folder = self.root / "run-values"
        self.run_values_folder.mkdir()
        self.session_folder = self.root / "-work-retry"
        self.session_folder.mkdir()
        self.main_transcript = self.session_folder / "session-1.jsonl"

    def invocation(self, skill, clock):
        return {**transcript_record("user", clock, f"/{skill}"),
                "gitBranch": HEAD_BRANCH, "cwd": "/work/retry"}

    def done(self, skill, clock):
        return transcript_record("assistant", clock, [
            {"type": "text", "text": f"report\n<!-- claude-done: {skill} -->"}])

    def write_records(self, path, records):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("".join(json.dumps(record) + "\n" for record in records))

    def saved_runs(self, path):
        capture.save_transcript_runs(
            path=path, run_values_folder=self.run_values_folder,
            runs_in_transcript=lambda path, prs: capture.runs_in_transcript(
                path=path, prs=prs, repo_of_cwd=lambda cwd: REPO),
            prs=[open_pr()])
        return {run["skill"]: run for run in review_runs.pr_record(
            self.run_values_folder, pr_url(7))}

    def test_should_mark_an_auto_review_run_that_starts_while_a_quality_gate_run_is_open_in_the_same_transcript_as_an_inner_leg(self):
        self.write_records(self.main_transcript, [
            self.invocation("quality-gate", "09:00"),
            self.invocation("auto-review", "09:10"),
            self.done("auto-review", "09:20"),
            self.done("quality-gate", "09:30")])

        saved = self.saved_runs(self.main_transcript)

        self.assertTrue(saved["auto-review"]["inner_leg"])
        self.assertNotIn("inner_leg", saved["quality-gate"])

    def test_should_leave_a_review_run_direct_when_the_earlier_review_run_in_the_transcript_had_already_ended(self):
        self.write_records(self.main_transcript, [
            self.invocation("quality-gate", "09:00"),
            self.done("quality-gate", "09:30"),
            self.invocation("auto-review", "10:00"),
            self.done("auto-review", "10:20")])

        saved = self.saved_runs(self.main_transcript)

        self.assertNotIn("inner_leg", saved["auto-review"])

    def test_should_mark_a_review_run_in_a_subagent_transcript_as_an_inner_leg_while_its_session_s_main_transcript_has_a_review_run_open(self):
        subagent_transcript = (
            self.session_folder / "session-1" / "subagents" / "agent-7.jsonl")
        self.write_records(self.main_transcript, [
            self.invocation("quality-gate", "09:00"),
            self.done("quality-gate", "09:30")])
        self.write_records(subagent_transcript, [
            self.invocation("auto-review", "09:10"),
            self.done("auto-review", "09:20")])

        saved = self.saved_runs(subagent_transcript)

        self.assertTrue(saved["auto-review"]["inner_leg"])


class RepoOfFolderTest(unittest.TestCase):
    def repo_for(self, remote_url, returncode=0):
        def fake_run(command, **kwargs):
            return subprocess.CompletedProcess(command, returncode, remote_url + "\n", "")
        return capture.repo_of_cwd("/work/retry", run=fake_run)

    def test_should_read_owner_and_name_from_an_https_origin(self):
        self.assertEqual(REPO, self.repo_for(f"https://github.com/{REPO}.git"))

    def test_should_read_owner_and_name_from_an_ssh_origin(self):
        self.assertEqual(REPO, self.repo_for(f"git@github.com:{REPO}.git"))

    def test_should_return_none_when_git_fails_in_that_folder(self):
        self.assertIsNone(self.repo_for("", returncode=128))


class CaptureModuleLoadTest(unittest.TestCase):
    def test_should_load_by_file_path_from_a_folder_outside_its_own_with_an_isolated_interpreter(self):
        loader = (
            "import importlib.util, sys\n"
            "spec = importlib.util.spec_from_file_location(\n"
            "    'capture_review_measures', sys.argv[1])\n"
            "module = importlib.util.module_from_spec(spec)\n"
            "spec.loader.exec_module(module)\n")
        with tempfile.TemporaryDirectory() as elsewhere:
            result = subprocess.run(
                [sys.executable, "-I", "-c", loader,
                 str(SCRIPTS / "capture-review-measures.py")],
                cwd=elsewhere, capture_output=True, text=True, timeout=60)

        self.assertEqual(0, result.returncode, result.stderr)


if __name__ == "__main__":
    unittest.main()

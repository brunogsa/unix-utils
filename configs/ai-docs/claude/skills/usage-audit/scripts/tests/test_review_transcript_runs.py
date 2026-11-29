#!/usr/bin/env python3
"""Tests for review_transcript_runs.py - which PR a review run
in a transcript belongs to.

Fixtures: plain dicts shaped like the PR data a gh call
returns and like a transcript record; nothing here calls gh
or the network.

Usage:
  python3 scripts/tests/test_review_transcript_runs.py
"""

import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).parent.parent
sys.path.insert(0, str(SCRIPTS))

review_transcript_runs = __import__("review_transcript_runs")
parse_ts = __import__("usage_report_core").parse_ts

REPO = "example/repo"
BRANCH = "feat/sync-retry"
RUN_END = parse_ts("2026-11-10T14:00:00Z")


def invocation():
    return {"cwd": "/work/repo", "gitBranch": BRANCH, "message": {"content": ""}}


def repo_of_cwd(_cwd):
    return REPO


def pr_opened_after_the_run_ended():
    return {
        "url": "https://github.com/example/repo/pull/31",
        "repo": REPO, "head_branch": BRANCH,
        "opened_at": parse_ts("2026-11-10T15:30:00Z"),
        "closed_at": None}


def linked_url(skill):
    return review_transcript_runs.linked_pr_url(
        skill=skill, invocation=invocation(), run_end=RUN_END,
        prs=[pr_opened_after_the_run_ended()], repo_of_cwd=repo_of_cwd)


class ReviewTranscriptRunsTest(unittest.TestCase):
    def test_should_link_a_quality_gate_run_that_ended_before_its_PR_opened_to_that_PR(self):
        self.assertEqual(
            linked_url(review_transcript_runs.QUALITY_GATE_SKILL),
            pr_opened_after_the_run_ended()["url"])

    def test_should_leave_an_auto_review_run_unlinked_when_it_ended_before_its_PR_opened(self):
        self.assertIsNone(linked_url("auto-review"))


class MainTranscriptParsedOnceTest(unittest.TestCase):
    def test_should_parse_a_session_s_main_transcript_once_however_many_of_its_subagent_transcripts_ask_for_its_runs(self):
        with tempfile.TemporaryDirectory() as folder:
            session = Path(folder) / "session-7f3a"
            (session / "subagents").mkdir(parents=True)
            main = Path(folder) / "session-7f3a.jsonl"
            main.write_text("{}\n")
            subagents = [session / "subagents" / f"agent-{n}.jsonl"
                         for n in range(3)]
            parsed = []

            def fake_found_runs_of(path):
                parsed.append(path)
                return [("quality-gate", "run")]

            original = review_transcript_runs.found_runs_of
            review_transcript_runs.found_runs_of = fake_found_runs_of
            try:
                results = [
                    review_transcript_runs.found_runs_of_main_transcript(each)
                    for each in subagents]
            finally:
                review_transcript_runs.found_runs_of = original

        self.assertEqual(1, len(parsed))
        self.assertEqual([[("quality-gate", "run")]] * 3, results)


if __name__ == "__main__":
    unittest.main()

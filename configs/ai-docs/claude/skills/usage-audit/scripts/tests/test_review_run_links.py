#!/usr/bin/env python3
"""Tests for review_run_links.py - which PR a local review run
belongs to.

Fixtures: plain dicts shaped like the PR data a gh call returns;
nothing here calls gh or the network.

Usage:
  python3 scripts/tests/test_review_run_links.py
"""

import importlib.util
import sys
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).parent.parent
sys.path.insert(0, str(SCRIPTS))

parse_ts = importlib.import_module("usage_report_core").parse_ts


def _load_review_run_links():
    spec = importlib.util.spec_from_file_location(
        "review_run_links", SCRIPTS / "review_run_links.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


review_run_links = _load_review_run_links()

REPO = "example/repo"
OTHER_REPO = "example/other"


def day(date):
    return parse_ts(f"{date}T09:00:00Z")


def pull_request(number, head_branch, opened, closed=None, commits=()):
    return {
        "number": number,
        "repo": REPO,
        "head_branch": head_branch,
        "opened_at": day(opened),
        "closed_at": None if closed is None else day(closed),
        "commits": list(commits),
    }


def review_run(branch, ended, reviewed_commit="c1"):
    return {
        "repo": REPO,
        "branch": branch,
        "end": day(ended),
        "reviewed_commit": reviewed_commit,
    }


class LinkLocalReviewRunsToPrs(unittest.TestCase):

    # Happy cases
    def test_should_link_the_run_to_the_pr_open_on_that_branch_in_that_repo_at_the_runs_end_when_a_local_review_runs_branch_name_was_reused(self):
        prs = [
            pull_request(101, "feat-a", "2026-10-28", closed="2026-11-02"),
            pull_request(140, "feat-a", "2026-11-10"),
            {**pull_request(7, "feat-a", "2026-11-05"), "repo": OTHER_REPO},
        ]

        linked = review_run_links.link_run(review_run("feat-a", "2026-11-12"), prs)

        self.assertEqual(linked["number"], 140)

    # Corner cases
    def test_should_keep_the_run_in_unlinked_runs_when_the_only_pr_on_its_branch_opened_after_the_run_ended_even_if_that_prs_commits_include_the_commit_the_run_reviewed(self):
        prs = [
            pull_request(101, "feat-a", "2026-10-28", closed="2026-11-02"),
            pull_request(140, "feat-a", "2026-11-10", commits=["c1", "c2"]),
        ]

        linked = review_run_links.link_run(review_run("feat-a", "2026-11-08"), prs)

        self.assertIsNone(linked)

    def test_should_link_the_run_only_to_the_pr_whose_head_branch_is_exactly_equal_when_a_local_review_runs_branch_name_holds_a_slash(self):
        prs = [
            pull_request(31, "feat-abc-sync", "2026-11-01"),
            pull_request(30, "feat/feat-abc-sync", "2026-11-01"),
        ]

        linked = review_run_links.link_run(
            review_run("feat/feat-abc-sync", "2026-11-12"), prs)

        self.assertEqual(linked["number"], 30)

    def test_should_link_a_quality_gate_run_that_ended_before_its_branchs_pr_opened_to_the_first_pr_opened_from_that_branch_afterwards(self):
        prs = [
            pull_request(160, "feat-d", "2026-11-20"),
            pull_request(120, "feat-d", "2026-11-10", closed="2026-11-12"),
            pull_request(140, "feat-d", "2026-11-15"),
            {**pull_request(130, "feat-d", "2026-11-09"), "repo": OTHER_REPO},
            pull_request(135, "feat-e", "2026-11-09"),
        ]

        linked = review_run_links.link_run_before_open(
            review_run("feat-d", "2026-11-08"), prs)

        self.assertEqual(linked["number"], 120)

    def test_should_leave_a_run_unlinked_when_every_pr_from_its_branch_had_closed_before_the_run_ended(self):
        prs = [
            pull_request(101, "feat-f", "2026-10-28", closed="2026-11-02"),
            pull_request(102, "feat-f", "2026-11-03", closed="2026-11-06"),
        ]

        linked = review_run_links.link_run_before_open(
            review_run("feat-f", "2026-11-08"), prs)

        self.assertIsNone(linked)

    def test_should_link_a_run_to_the_pr_still_open_when_the_run_ended_even_if_a_later_pr_opened_from_the_same_branch(self):
        prs = [
            pull_request(150, "feat-g", "2026-11-20"),
            pull_request(140, "feat-g", "2026-11-05"),
        ]

        linked = review_run_links.link_run_before_open(
            review_run("feat-g", "2026-11-08"), prs)

        self.assertEqual(linked["number"], 140)

    # Failure scenarios
    def test_should_keep_the_run_in_unlinked_runs_when_a_later_unrelated_pr_reuses_a_local_review_runs_branch_without_the_commit_the_run_reviewed(self):
        prs = [pull_request(150, "feat-b", "2026-12-01", commits=["c3", "c4"])]

        linked = review_run_links.link_run(
            review_run("feat-b", "2026-11-08", reviewed_commit="c1"), prs)

        self.assertIsNone(linked)

    def test_should_keep_the_run_in_unlinked_runs_if_a_branch_is_rebased_between_a_local_review_run_and_its_prs_opening(self):
        prs = [pull_request(170, "feat-c", "2026-11-10", commits=["c2"])]

        linked = review_run_links.link_run(
            review_run("feat-c", "2026-11-08", reviewed_commit="c1"), prs)

        self.assertIsNone(linked)


if __name__ == "__main__":
    unittest.main()

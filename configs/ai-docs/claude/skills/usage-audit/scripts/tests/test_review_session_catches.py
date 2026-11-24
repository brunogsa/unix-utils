#!/usr/bin/env python3
"""Tests for review_session_catches.py - how in-session catches
count against a PR's review runs.

Fixtures: plain dicts and Run tuples with fixed timestamps; each
catch carries the classification an agent judged outside this
module. Nothing here reads a transcript or calls the network.

Usage:
  python3 scripts/tests/test_review_session_catches.py
"""

import importlib.util
import sys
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


def catch(changes_behavior, names_stated_requirement=False, at=CATCH_AT):
    return {
        "at": at,
        "changes_behavior": changes_behavior,
        "names_stated_requirement": names_stated_requirement,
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


if __name__ == "__main__":
    unittest.main()

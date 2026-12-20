#!/usr/bin/env python3
"""Tests for review_store_invalid.py - the invalid suggestions
per review skill and PR that the learning store's records add
up to.

Fixtures: a learning store in a temp dir, filled through
learning_store.append_record. Nothing here calls gh or reads
~/.claude.

Usage:
  ./run-tests.py <path to this file>
"""

import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

SCRIPTS = Path(__file__).parent.parent
sys.path.insert(0, str(SCRIPTS))
sys.path.insert(0, str(SCRIPTS.parents[2] / "scripts"))

review_store_invalid = __import__("review_store_invalid")
learning_store = __import__("learning_store")

PR_URL = "https://github.com/acme/orders/pull/412"
CAPTURED_AT = datetime(2026, 12, 2, 9, 30, tzinfo=timezone.utc)


def append_record(folder, **fields):
    record = {
        "finding_id": "finding-retry-resend", "raised_by": "quality-gate",
        "outcome": "INVALID", "severity": "Important", "pr": PR_URL,
        "written_by": "address-verdicts",
        "captured_at": "2026-12-02T09:30:00Z", **fields}
    learning_store.append_record(folder, record, now=CAPTURED_AT)


class InvalidSuggestionsOfOneFindingTest(unittest.TestCase):
    def test_should_count_one_invalid_finding_once_however_many_records_of_it_the_store_holds(self):
        with tempfile.TemporaryDirectory() as folder:
            append_record(folder)
            append_record(
                folder, learning_outcome="change landed",
                captured_at="2026-12-03T09:30:00Z")
            append_record(
                folder, learning_outcome="change landed",
                landed_at="2026-12-04T09:30:00Z",
                captured_at="2026-12-04T09:30:00Z")

            invalid = review_store_invalid.read_invalid_by_pr(folder)

        self.assertEqual({PR_URL: {"quality-gate": 1}}, invalid)

    def test_should_count_two_different_invalid_findings_of_one_PR_separately(self):
        with tempfile.TemporaryDirectory() as folder:
            append_record(folder)
            append_record(folder, finding_id="finding-late-ack")

            invalid = review_store_invalid.read_invalid_by_pr(folder)

        self.assertEqual({PR_URL: {"quality-gate": 2}}, invalid)

    def test_should_keep_invalid_findings_of_two_repos_PR_12_apart(self):
        repo_a = "https://github.com/owner/repo-a/pull/12"
        repo_b = "https://github.com/owner/repo-b/pull/12"
        with tempfile.TemporaryDirectory() as folder:
            append_record(folder, pr=repo_a)
            append_record(folder, pr=repo_b, finding_id="finding-late-ack")
            append_record(folder, pr=repo_b, finding_id="finding-third")

            invalid = review_store_invalid.read_invalid_by_pr(folder)

        self.assertEqual(
            [{"quality-gate": 1}, {"quality-gate": 2}],
            [review_store_invalid.invalid_for_pr(invalid, repo_a),
             review_store_invalid.invalid_for_pr(invalid, repo_b)])


if __name__ == "__main__":
    unittest.main()

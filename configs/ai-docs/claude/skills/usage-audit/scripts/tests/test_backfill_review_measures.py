#!/usr/bin/env python3
"""Tests for backfill-review-measures.py and the baseline it
writes and the report reads.

Fixtures: synthetic run values, transcripts and skills in a temp
dir. Every reader, both stores, the clock and the repo list are
injected, so nothing here calls gh, reads ~/.claude or touches a
real repo.

Usage:
  ./run-tests.py <path to this file>
"""

import contextlib
import importlib.util
import io
import json
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

SCRIPTS = Path(__file__).parent.parent
sys.path.insert(0, str(SCRIPTS))

review_runs = __import__("review_runs")
learning_store = review_runs.learning_store()


def _load(module_name, file_name):
    spec = importlib.util.spec_from_file_location(module_name, SCRIPTS / file_name)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


capture = _load("capture_review_measures", "capture-review-measures.py")
backfill = _load("backfill_review_measures", "backfill-review-measures.py")
report = _load("review_measures_report", "review_measures_report.py")

NOW = datetime(2026, 11, 24, 12, 0, tzinfo=timezone.utc)
REPO = "example/repo"
HARNESS_MINUTES = 20


def identity_classifier(*, pr, pages):
    return pages


class BackfillFixture(unittest.TestCase):
    """The injected stores, readers and clock; holds no test."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        history = self.root / "usage-history"
        history.mkdir()
        self.stores = capture.Stores(
            counts_path=history / "review-counts.json",
            pointers_folder=self.root / "review-pointers",
            run_values_folder=self.root / "run-values",
            learning_folder=self.root / learning_store.LEARNING_FOLDER_NAME,
        )
        for made in (self.stores.pointers_folder, self.stores.run_values_folder):
            made.mkdir()
        self.baseline_path = history / "review-baseline.json"
        self.transcripts = self.root / "transcripts"
        self.transcripts.mkdir()
        self.repos_path = self.root / "repos.txt"
        self.repos_path.write_text("")
        patched_secret = mock.patch.object(
            learning_store, "SECRET_PATH", self.stores.pointers_folder / "hmac-secret"
        )
        patched_secret.start()
        self.addCleanup(patched_secret.stop)

    def write_transcript(self, name, first_timestamp):
        path = self.transcripts / name
        records = [
            {"type": "summary", "summary": "no timestamp on this record"},
            {"type": "user", "timestamp": first_timestamp,
             "message": {"role": "user", "content": "/auto-review"}},
        ]
        path.write_text("".join(json.dumps(record) + "\n" for record in records))
        return path

    def save_runs(self, minutes_by_skill):
        """Write saved run values: one run per listed developer
        minutes value, each under its own PR, as an earlier
        capture saves them."""
        saved = {}
        for skill, developer_minutes in minutes_by_skill.items():
            for index, minutes in enumerate(developer_minutes):
                pr_url = f"https://github.com/{REPO}/pull/{skill}-{index}"
                saved[pr_url] = {f"session-{index}.jsonl:{skill}": {
                    "skill": skill, "start": "2026-11-01T09:00:00Z",
                    "end": "2026-11-01T10:00:00Z",
                    "developer_minutes": minutes,
                    "harness_minutes": HARNESS_MINUTES}}
        (self.stores.run_values_folder / review_runs.RUN_VALUES_FILE_NAME).write_text(
            json.dumps(saved))

    def readers(self, transcripts, classify_comments=identity_classifier):
        return capture.Readers(
            search_prs=lambda repo, since: [],
            fetch_comment_pages=lambda pr: [],
            runs_for_pr=lambda pr: [],
            changed_transcripts=lambda since: list(transcripts),
            runs_in_transcript=lambda path, prs: [],
            is_headroom_go=lambda: True,
            classify_comments=classify_comments,
            fetch_review_submit=None)

    def run_backfill(self, readers):
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            exit_code = backfill.main(
                [], stores=self.stores, readers=readers,
                repos_path=self.repos_path, now=NOW)
        return exit_code, output.getvalue()

    def read_baseline(self):
        return json.loads(self.baseline_path.read_text())


class BackfillTest(BackfillFixture):
    def test_should_write_the_oldest_transcript_s_date_to_the_baseline_file_once_and_keep_it_on_a_later_backfill_while_recomputing_each_skill_s_percentiles(self):
        oldest = self.write_transcript("oldest.jsonl", "2026-09-01T23:30:00Z")
        newer = self.write_transcript("newer.jsonl", "2026-11-20T08:00:00Z")
        self.save_runs({"auto-review": [10] * 8 + [40] * 2})

        first_exit_code, _ = self.run_backfill(self.readers([newer, oldest]))
        first = self.read_baseline()
        self.save_runs({"auto-review": [10] * 18 + [40] * 2})
        second_exit_code, _ = self.run_backfill(self.readers([newer]))
        second = self.read_baseline()

        self.assertEqual((0, 0), (first_exit_code, second_exit_code))
        self.assertEqual("2026-09-01", first["oldest_transcript_date"])
        self.assertEqual("2026-09-01", second["oldest_transcript_date"])
        self.assertEqual(set(capture.REVIEW_SKILLS), set(first["skills"]))
        self.assertEqual(
            {"p90_developer_minutes": 40, "p90_harness_minutes": HARNESS_MINUTES,
             "direct_runs": 10}, first["skills"]["auto-review"])
        self.assertEqual(
            {"p90_developer_minutes": 10, "p90_harness_minutes": HARNESS_MINUTES,
             "direct_runs": 20}, second["skills"]["auto-review"])
        self.assertEqual(
            {"p90_developer_minutes": None, "p90_harness_minutes": None,
             "direct_runs": 0}, second["skills"]["metrics-review"])

    def test_should_not_write_the_baseline_file_when_a_source_of_the_backfill_s_capture_failed(self):
        self.repos_path.write_text(f"{REPO}\n")
        transcript = self.write_transcript("only.jsonl", "2026-10-01T08:00:00Z")
        self.save_runs({"auto-review": [10]})
        no_classifier = self.readers([transcript], classify_comments=None)

        exit_code, output = self.run_backfill(no_classifier)
        written_when_absent = self.baseline_path.exists()
        self.baseline_path.write_text('{"oldest_transcript_date": "2026-08-01"}\n')
        before = self.baseline_path.read_bytes()
        self.run_backfill(no_classifier)

        self.assertEqual(1, exit_code)
        self.assertIn(f"github:{REPO}", output.replace(" ", ""))
        self.assertIn("could not be read", output)
        self.assertFalse(written_when_absent)
        self.assertEqual(before, self.baseline_path.read_bytes())


if __name__ == "__main__":
    unittest.main()

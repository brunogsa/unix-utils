"""Prove check-review-capture-freshness warns at session start
when a capture source has gone more than 3 days without a
successful read.

Each test runs the real hook as a subprocess, the way Claude
Code runs a SessionStart hook. Two variables only tests set pin
the inputs: CAPTURE_STALENESS_NOW (ISO-8601 UTC "now") and
CAPTURE_STALENESS_POINTERS_FOLDER (the folder holding the
timestamp file).
"""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

HOOK = Path(__file__).resolve().parent.parent / "check-review-capture-freshness.py"
UTC_TIME_FORMAT = "%Y-%m-%dT%H:%M:%SZ"
NOW = datetime(2026, 11, 24, 12, 0, 0, tzinfo=timezone.utc)
WORK_REPO_SOURCE = "github:example-org/example-repo"
STALE_DAYS = 3


def stamp(moment):
    return moment.strftime(UTC_TIME_FORMAT)


class CaptureStalenessHookTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.pointers_folder = Path(folder.name)

    def write_last_success(self, saved):
        (self.pointers_folder / "last-success.json").write_text(json.dumps(saved))

    def run_hook(self):
        env = {
            **os.environ,
            "CAPTURE_STALENESS_NOW": stamp(NOW),
            "CAPTURE_STALENESS_POINTERS_FOLDER": str(self.pointers_folder),
        }
        return subprocess.run(
            [sys.executable, str(HOOK)],
            input="{}", capture_output=True, text=True, timeout=30, env=env)

    def test_should_warn_that_the_work_repo_s_GitHub_source_is_stale_when_its_last_success_is_more_than_3_days_old_as_at_72_hours_plus_one_second(self):
        last_success = NOW - timedelta(days=STALE_DAYS, seconds=1)
        self.write_last_success({WORK_REPO_SOURCE: stamp(last_success)})

        result = self.run_hook()

        self.assertEqual(0, result.returncode)
        [warning] = result.stdout.splitlines()
        self.assertIn(WORK_REPO_SOURCE, warning)

    def test_should_warn_at_session_start_naming_a_second_repo_s_GitHub_source_that_has_never_been_read_successfully_while_a_recent_source_gets_no_warning(self):
        second_repo_source = "github:example-org/second-repo"
        self.write_last_success({
            second_repo_source: None,
            WORK_REPO_SOURCE: stamp(NOW - timedelta(hours=1))})

        result = self.run_hook()

        self.assertEqual(0, result.returncode)
        [warning] = result.stdout.splitlines()
        self.assertIn(second_repo_source, warning)
        self.assertIn("never", warning)

    def test_should_not_warn_when_the_work_repo_s_GitHub_source_last_succeeded_exactly_3_days_ago(self):
        last_success = NOW - timedelta(days=STALE_DAYS)
        self.write_last_success({WORK_REPO_SOURCE: stamp(last_success)})

        result = self.run_hook()

        self.assertEqual(0, result.returncode)
        self.assertEqual("", result.stdout)

    def test_should_print_a_skip_line_on_stderr_and_exit_0_when_the_last_success_file_is_not_valid_json(self):
        (self.pointers_folder / "last-success.json").write_text("{not json")

        result = self.run_hook()

        self.assertEqual(0, result.returncode)
        self.assertEqual("", result.stdout)
        self.assertIn("capture staleness check skipped", result.stderr)

    def test_should_run_the_real_capture_module_instead_of_skipping_the_check_when_started_from_a_folder_outside_the_scripts_folder(self):
        env = {
            key: value for key, value in os.environ.items()
            if key != "PYTHONPATH"}
        env["CAPTURE_STALENESS_NOW"] = stamp(NOW)
        env["CAPTURE_STALENESS_POINTERS_FOLDER"] = str(self.pointers_folder)
        with tempfile.TemporaryDirectory() as elsewhere:
            result = subprocess.run(
                [sys.executable, "-I", str(HOOK)], input="{}",
                capture_output=True, text=True, timeout=30, env=env,
                cwd=elsewhere)

        self.assertEqual(0, result.returncode)
        self.assertNotIn("capture staleness check skipped", result.stderr)


if __name__ == "__main__":
    unittest.main()

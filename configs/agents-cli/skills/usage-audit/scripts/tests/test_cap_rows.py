"""Tests for cap_rows.py, the cap rows of the counts file.

Fixtures: a counts file in a temp dir. Nothing here reads the
real counts file, GitHub or ~/.claude.
"""

import importlib
import json
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).parent.parent
sys.path.insert(0, str(SCRIPTS))

cap_rows = importlib.import_module("cap_rows")
code_writing_report = importlib.import_module("code_writing_report")

EXISTING_COUNTS = {"aaaaaaaaaaaa": {"escapes": 2, "merged_at": "2026-11-02T10:00:00Z"}}


class CapRowTest(unittest.TestCase):
    def test_writes_one_cap_row_under_the_run_id_with_its_period_inside_the_counts_file_when_a_caps_only_skill_run_with_no_pr_is_captured(
            self):
        run = code_writing_report.CodeRun(
            run_id="0a1b2c3d4e5f", skill="to-spec", mode=None,
            developer_minutes=12, harness_minutes=30, money_usd=4.5,
            changed_lines=None,
            pr_state=code_writing_report.PR_NONE)
        with tempfile.TemporaryDirectory() as folder:
            counts_path = Path(folder) / "review-counts.json"
            counts_path.write_text(json.dumps(EXISTING_COUNTS) + "\n")
            cap_rows.write_cap_row(
                counts_path, run, "2026-11-23T00:00:00Z")
            counts = json.loads(counts_path.read_text())
        self.assertEqual(
            {**EXISTING_COUNTS,
             "0a1b2c3d4e5f": {
                 "developer_minutes": 12, "harness_minutes": 30,
                 "money_usd": 4.5,
                 "period_start": "2026-11-23T00:00:00Z"}},
            counts)


if __name__ == "__main__":
    unittest.main()

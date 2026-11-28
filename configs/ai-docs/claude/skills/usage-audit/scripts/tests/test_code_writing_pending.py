"""Tests for the pending defects of code_writing_report.py.

Fixtures: synthetic in-memory runs. Nothing here reads a file,
the clock, GitHub or ~/.claude.
"""

import sys
import unittest
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

load_script = __import__("script_loader").load_script

sys.path.insert(0, str(Path(__file__).parent.parent))

report = load_script("code_writing_report", "code_writing_report.py")


class PendingTest(unittest.TestCase):
    def test_shows_a_run_with_an_open_pr_as_pending_never_no_pr_and_still_checks_its_caps(
            self):
        run = report.CodeRun(
            run_id="p", skill="implement", mode=None,
            developer_minutes=10, harness_minutes=20, money_usd=6.5,
            changed_lines=80, pending=True)
        text = report.render_report(
            [run], Counter({"p": 3}), {"implement": {"money_usd": 5}})
        row = next(line for line in text.splitlines()
                   if line.startswith("  implement"))
        self.assertIn("pending", row)
        self.assertNotIn("no PR", row)
        self.assertNotIn("per 100 lines", row)
        self.assertIn("money $6.50 of $5", row)
        self.assertIn("BREACH p: implement money 6.5 exceeds cap 5", text)


if __name__ == "__main__":
    unittest.main()

"""Blackbox CLI tests for run-legacy-cli-cleanup.py.

Every run uses a temp home and a fake npm written by the test,
so no test touches the real home folders or the real npm.

Usage:
  ./run-tests.py <this file>
"""

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).parent.parent / "run-legacy-cli-cleanup.py"

# Appends its arguments to a log file next to itself.
FAKE_NPM = """#!/bin/sh
echo "$@" >> "$(dirname "$0")/npm-calls.log"
"""


class LegacyCliCleanupTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root = Path(self.tmp.name)
        self.home = root / "home"
        self.home.mkdir()
        self.targets = root / "targets"
        self.targets.mkdir()
        self.fake_npm = root / "npm"
        self.fake_npm.write_text(FAKE_NPM, encoding="utf-8")
        self.fake_npm.chmod(0o755)
        self.npm_log = root / "npm-calls.log"

    def link(self, relative):
        path = self.home / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        target = self.targets / relative.replace("/", "_")
        target.write_text("linked", encoding="utf-8")
        path.symlink_to(target)
        return path

    def run_script(self):
        return subprocess.run(
            [
                sys.executable, str(SCRIPT),
                "--home", str(self.home),
                "--npm-cmd", str(self.fake_npm),
            ],
            capture_output=True, text=True,
        )

    def test_removes_each_symlink_to_the_old_cli_config(self):
        paths = [
            self.link(".opencode/skills"),
            self.link(".gemini/GEMINI.md"),
            self.link(".gemini/skills"),
        ]
        result = self.run_script()
        self.assertEqual(result.returncode, 0, result.stderr)
        for path in paths:
            self.assertFalse(path.is_symlink(), f"{path} remains")

    def test_uninstalls_the_gemini_and_opencode_npm_globals(self):
        result = self.run_script()
        self.assertEqual(result.returncode, 0, result.stderr)
        calls = self.npm_log.read_text(encoding="utf-8").splitlines()
        self.assertEqual(
            calls, ["uninstall -g @google/gemini-cli opencode-ai"]
        )

    def test_keeps_the_opencode_and_gemini_folders(self):
        self.link(".opencode/skills")
        self.link(".gemini/GEMINI.md")
        self.link(".gemini/skills")
        result = self.run_script()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue((self.home / ".opencode").is_dir())
        self.assertTrue((self.home / ".gemini").is_dir())

    def test_keeps_a_regular_gemini_md_and_prints_it_as_a_manual_step(self):
        gemini_md = self.home / ".gemini" / "GEMINI.md"
        gemini_md.parent.mkdir()
        gemini_md.write_text("my own notes", encoding="utf-8")
        result = self.run_script()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(
            gemini_md.read_text(encoding="utf-8"), "my own notes"
        )
        manual_steps = [
            line for line in result.stdout.splitlines()
            if line.startswith("manual step:")
        ]
        self.assertEqual(len(manual_steps), 1, result.stdout)
        self.assertIn(str(gemini_md), manual_steps[0])


if __name__ == "__main__":
    unittest.main()

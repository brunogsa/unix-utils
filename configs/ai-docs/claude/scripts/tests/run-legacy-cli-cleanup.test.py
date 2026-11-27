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

INSTALLED_PACKAGES = ["@google/gemini-cli", "opencode-ai"]

# Keeps the installed packages in a state file next to itself.
# `ls` prints them as npm's JSON; `uninstall` logs the call and
# drops the named packages from the state.
FAKE_NPM = """#!/bin/sh
dir="$(dirname "$0")"
state="$dir/npm-installed.txt"
case "$1" in
ls)
  printf '{"dependencies":{'
  sep=""
  while read -r pkg; do
    printf '%s"%s":{}' "$sep" "$pkg"
    sep=","
  done < "$state"
  printf '}}\\n'
  ;;
uninstall)
  echo "$@" >> "$dir/npm-calls.log"
  shift 2
  for pkg in "$@"; do
    grep -vx -- "$pkg" "$state" > "$state.new"
    mv "$state.new" "$state"
  done
  ;;
esac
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
        (root / "npm-installed.txt").write_text(
            "\n".join(INSTALLED_PACKAGES) + "\n", encoding="utf-8"
        )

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

    def test_changes_nothing_on_a_second_run(self):
        self.link(".opencode/skills")
        self.link(".gemini/GEMINI.md")
        self.link(".gemini/skills")
        self.assertEqual(self.run_script().returncode, 0)
        tree_after_first = sorted(
            str(path) for path in self.home.rglob("*")
        )
        npm_calls_after_first = self.npm_log.read_text(encoding="utf-8")
        second = self.run_script()
        self.assertEqual(second.returncode, 0, second.stderr)
        self.assertEqual(
            sorted(str(path) for path in self.home.rglob("*")),
            tree_after_first,
        )
        self.assertEqual(
            self.npm_log.read_text(encoding="utf-8"),
            npm_calls_after_first,
        )

    def test_exits_one_when_npm_ls_prints_no_json(self):
        self.fake_npm.write_text(
            "#!/bin/sh\necho 'npm ERR! not json'\n", encoding="utf-8"
        )
        result = self.run_script()
        self.assertEqual(result.returncode, 1, result.stdout)
        self.assertIn("cannot read npm ls output", result.stderr)

    def test_exits_one_and_prints_npm_stderr_when_the_uninstall_fails(self):
        self.fake_npm.write_text(
            FAKE_NPM.replace(
                "uninstall)\n",
                "uninstall)\n  echo 'npm ERR! EACCES' >&2\n  exit 1\n",
            ),
            encoding="utf-8",
        )
        result = self.run_script()
        self.assertEqual(result.returncode, 1, result.stdout)
        self.assertIn("npm ERR! EACCES", result.stderr)
        self.assertNotIn("uninstalled npm globals", result.stdout)

    def test_exits_zero_on_a_second_run(self):
        self.link(".gemini/skills")
        self.assertEqual(self.run_script().returncode, 0)
        second = self.run_script()
        self.assertEqual(second.returncode, 0, second.stderr)


if __name__ == "__main__":
    unittest.main()

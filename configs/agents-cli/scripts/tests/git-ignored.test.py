"""Tests for the ignored-path filter, scripts/git_ignored.py.

Every branch where the filter cannot ask git a clean question
must keep the paths, so a broken filter never hides a suite or
a skill from the tools that call it. Fixtures are throwaway
folders under tmp_path.

Usage:
  ./run-tests.py <this file>
"""

import importlib
import subprocess
import sys
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SCRIPTS_DIR))
git_ignored = importlib.import_module("git_ignored")

GIT_USAGE_ERROR_EXIT_CODE = 128


def make_work_tree(folder):
    folder.mkdir()
    subprocess.run(["git", "init", "-q", str(folder)], check=True)
    return folder


def test_keeps_every_path_when_none_sits_inside_a_git_work_tree(tmp_path):
    paths = [str(tmp_path / "suite-a.py"), str(tmp_path / "suite-b.py")]

    assert git_ignored.drop_ignored(paths) == paths


def test_keeps_every_path_when_none_sits_inside_the_given_work_tree(tmp_path):
    work_tree = make_work_tree(tmp_path / "repo")
    (work_tree / ".gitignore").write_text("ignored-suite.py\n")
    outside = tmp_path / "ignored-suite.py"
    paths = [str(outside)]

    assert git_ignored.drop_ignored(paths, worktree=work_tree.resolve()) == paths


def test_keeps_every_path_when_git_check_ignore_exits_with_an_error(tmp_path, monkeypatch):
    work_tree = make_work_tree(tmp_path / "repo")
    (work_tree / ".gitignore").write_text("ignored-suite.py\n")
    paths = [str(work_tree / "ignored-suite.py"), str(work_tree / "kept-suite.py")]
    real_run = subprocess.run

    def failing_check_ignore(command, **options):
        if "check-ignore" in command:
            return subprocess.CompletedProcess(command, GIT_USAGE_ERROR_EXIT_CODE, "", "fatal: bad index")
        return real_run(command, **options)

    monkeypatch.setattr(git_ignored.subprocess, "run", failing_check_ignore)

    assert git_ignored.drop_ignored(paths) == paths

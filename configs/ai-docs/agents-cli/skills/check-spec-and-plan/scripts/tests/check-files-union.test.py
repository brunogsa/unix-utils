"""Blackbox CLI tests for check-files-union.py.

Fixtures: each case writes its plan to tmp_path and runs the
checker with a private HOME and LC_ALL=C.

Usage:
  pytest scripts/tests/check-files-union.test.py
"""

import importlib.util
import os
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).parent.parent / "check-files-union.py"
CLI_SCRIPT = SCRIPT.parent.parent / SCRIPT.name if SCRIPT.parent.name == "mutants" else SCRIPT


@pytest.fixture
def run_checker(tmp_path, monkeypatch, checker_runner):
    spec = importlib.util.spec_from_file_location("check-files-union", SCRIPT)
    assert spec is not None and spec.loader is not None
    checker = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(checker)
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("LC_ALL", "C")

    return checker_runner(checker.main)


def write_plan(tmp_path, details, union):
    path = tmp_path / "plan.md"
    path.write_text(
        f"# Appendix\n\n## Task Breakdown\n\n{details}\n\n## Files to Create or Modify\n\n{union}\n\n"
        "## Next Section\n\n- `not/in/union.txt`\n"
    )
    return path


def write_raw(tmp_path, text):
    path = tmp_path / "plan.md"
    path.write_text(text)
    return path


def test_help_describes_the_required_plan_file_union(run_checker):
    result = run_checker("--help")

    assert result.returncode == 0
    assert "Usage: check-files-union.py <plan-file>" in result.stdout
    assert "Files to Create or Modify" in result.stdout
    assert result.stderr == ""


def test_should_exit_non_zero_and_name_each_missing_path_when_a_per_task_files_entry_is_absent(tmp_path, run_checker):
    details = (
        "### 1. First\n\n**Files (logical order)**:\n- `a/one.sh`\n- `a/missing-one.sh`\n\n"
        "### 2. Second\n\n**Files (logical order)**:\n- `b/two.sh`\n- `b/missing-two.sh`"
    )
    result = run_checker(write_plan(tmp_path, details, "- `a/one.sh`\n- `b/two.sh`"))
    assert result.returncode == 1
    assert "a/missing-one.sh" in result.stderr
    assert "b/missing-two.sh" in result.stderr


def test_should_exit_zero_when_every_per_task_files_entry_is_in_the_files_union(tmp_path, run_checker):
    details = (
        "### 1. First\n\n**Files (logical order)**:\n- `a/one.sh`\n- N/A - nothing else\n\n"
        "### 2. Second\n\n**Files (logical order)**:\n- `a/one.sh`\n- `b/two.sh`"
    )
    union = "<details>\n\n- `a/one.sh`\n- `b/two.sh` (edited, then deleted)\n\n</details>"
    result = run_checker(write_plan(tmp_path, details, union))
    assert result.returncode == 0, result.stderr


def test_should_exit_two_when_the_plan_file_is_missing_or_arg_count_is_wrong(tmp_path, run_checker):
    assert run_checker().returncode == 2
    assert run_checker(tmp_path / "nope.md").returncode == 2


def test_cli_reports_usage_when_called_without_a_plan(tmp_path, child_process_env):
    home = tmp_path / "home"
    home.mkdir()
    env = child_process_env({"PATH": os.environ["PATH"], "LC_ALL": "C", "HOME": str(home)})
    result = subprocess.run([str(CLI_SCRIPT)], capture_output=True, text=True, env=env)

    assert result.returncode == 2
    assert "usage: check-files-union.py <plan-file>" in result.stderr


def test_should_check_the_files_each_appendix_task_breakdown_entry_lists_against_the_files_union(tmp_path, run_checker):
    details = (
        "### 1. First\n\n**Brief Description**: slice\n\n**Files (logical order)**:\n- `a/one.sh`\n\n"
        "**Commits (sketch, minimum)**:\n- `unix-utils` - `fix(a): one`\n\n"
        "### 2. Second\n\n**Files (logical order)**:\n- `b/two.sh`"
    )
    result = run_checker(write_plan(tmp_path, details, "- `a/one.sh`"))
    assert result.returncode == 1
    assert "missing from files union: b/two.sh" in result.stderr
    assert "unix-utils" not in result.stderr


def test_should_exit_two_when_the_plan_has_no_task_breakdown_section(tmp_path, run_checker):
    result = run_checker(write_raw(tmp_path, "## Files to Create or Modify\n\n- `a/one.sh`\n"))
    assert result.returncode == 2


def test_should_exit_two_when_the_plan_has_no_files_union_section(tmp_path, run_checker):
    result = run_checker(write_raw(tmp_path, "## Task Breakdown\n\n**Files (logical order)**:\n- `a/one.sh`\n"))
    assert result.returncode == 2


def test_should_exit_zero_when_the_files_union_entry_is_not_the_first_bullet_token(tmp_path, run_checker):
    details = "### 1. First\n\n**Files (logical order)**:\n- `a/one.sh` (new)"
    result = run_checker(write_plan(tmp_path, details, "- `a/one.sh`"))
    assert result.returncode == 0, result.stderr


def test_should_exit_zero_when_the_only_entry_is_an_na_line(tmp_path, run_checker):
    details = "### 1. First\n\n**Files (logical order)**:\n- N/A - `/tmp`-scoped, no source files"
    result = run_checker(write_plan(tmp_path, details, "- `a/one.sh`"))
    assert result.returncode == 0, result.stderr


def test_should_fail_when_a_union_row_joins_two_task_paths_with_a_space(tmp_path, run_checker):
    details = "### 1. First\n\n**Files (logical order)**:\n- `a.md`\n- `b.md`\n- `c.md`"
    result = run_checker(write_plan(tmp_path, details, "- `a b.md`\n- `c.md`"))
    assert result.returncode == 1
    assert "missing from files union: a.md" in result.stderr
    assert "missing from files union: b.md" in result.stderr

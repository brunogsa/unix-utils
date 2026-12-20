"""Blackbox CLI tests for get-fix-anchor-range.py.

Usage:
  ./run-tests.py <this file>
"""

import importlib
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from child_process_env import with_coverage_collector_variables

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tests"))
run_python_cli = importlib.import_module("python_cli").run_python_cli

SCRIPT = Path(__file__).resolve().parent.parent / "get-fix-anchor-range.py"

FEES = "src/billing/fees.py"

# Ten numbered lines, so every expected range below can be
# read off the line text.
BASELINE = "".join(f"line {number}\n" for number in range(1, 11))


def _git_env(tmp_path):
    """An allowlist environment: no caller git config, hooks or
    identity leak into the fixture repo."""
    return {
        "PATH": os.environ["PATH"],
        "HOME": str(tmp_path),
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_AUTHOR_NAME": "Fixture Author",
        "GIT_AUTHOR_EMAIL": "fixture@example.com",
        "GIT_COMMITTER_NAME": "Fixture Author",
        "GIT_COMMITTER_EMAIL": "fixture@example.com",
    }


def _git(repo, *args):
    completed = subprocess.run(
        ["git", "-C", str(repo), "-c", "maintenance.auto=false", *args],
        check=True, capture_output=True, text=True, env=_git_env(repo.parent),
    )
    return completed.stdout.strip()


def _write(repo, relative_path, content):
    path = repo / relative_path
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def _snapshot(repo, message):
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", message)
    return _git(repo, "rev-parse", "HEAD")


@pytest.fixture(scope="module")
def baseline_template(tmp_path_factory):
    repo = tmp_path_factory.mktemp("anchor-baseline") / "repo"
    repo.mkdir()
    _git(repo, "init", "-q", "--template=")
    _write(repo, FEES, BASELINE)
    _write(repo, "README.md", "Billing module\n")
    _snapshot(repo, "baseline")
    return repo


@pytest.fixture
def repo(tmp_path, baseline_template):
    return shutil.copytree(baseline_template, tmp_path / "repo", symlinks=True)


def _lines_with(replacements, dropped=()):
    """BASELINE with line N replaced by `replacements[N]` and
    the line numbers in `dropped` removed."""
    kept = []
    for number in range(1, 11):
        if number in dropped:
            continue
        kept.append(replacements.get(number, f"line {number}") + "\n")
    return "".join(kept)


def _run_subprocess_cli(script, *args, cwd, env):
    return subprocess.run(
        [sys.executable, str(script), *args],
        capture_output=True, text=True, cwd=cwd,
        env=env,
    )


def _run(repo, *args, runner=run_python_cli):
    return runner(SCRIPT, *args, cwd=repo, env=with_coverage_collector_variables(_git_env(repo.parent)))


def _range_of(repo, fix_sha, path=FEES, *, runner=run_python_cli):
    completed = _run(repo, fix_sha, path, runner=runner)
    assert completed.returncode == 0, completed.stderr
    return completed.stdout


class TestChangedLineRange:
    def test_fix_changing_one_block_anchors_exactly_its_changed_lines(self, repo):
        _write(repo, FEES, _lines_with({4: "fee = rate / 100", 5: "total += fee"}))
        fix_sha = _snapshot(repo, "fix the rate unit")
        assert _range_of(repo, fix_sha, runner=_run_subprocess_cli) == "4-5\n"

    def test_fix_changing_two_separate_blocks_spans_the_first_to_the_last_changed_line(self, repo):
        _write(repo, FEES, _lines_with({2: "import decimal", 9: "return round(total, 2)"}))
        fix_sha = _snapshot(repo, "fix rounding")
        assert _range_of(repo, fix_sha) == "2-9\n"

    def test_fix_that_only_deletes_lines_anchors_the_line_left_just_before_the_deletion(self, repo):
        _write(repo, FEES, _lines_with({}, dropped=(6, 7)))
        fix_sha = _snapshot(repo, "drop the double charge")
        assert _range_of(repo, fix_sha) == "5-5\n"

    def test_fix_that_only_deletes_the_first_lines_anchors_the_new_first_line(self, repo):
        _write(repo, FEES, _lines_with({}, dropped=(1, 2)))
        fix_sha = _snapshot(repo, "drop the stale header")
        assert _range_of(repo, fix_sha) == "1-1\n"

    def test_fix_that_adds_a_new_file_anchors_every_line_of_that_file(self, repo):
        _write(repo, "src/billing/rates.py", "PERCENT = 100\nMAX_RATE = 0.2\nMIN_RATE = 0.01\n")
        fix_sha = _snapshot(repo, "add rate constants")
        assert _range_of(repo, fix_sha, "src/billing/rates.py") == "1-3\n"

    def test_range_counts_only_the_findings_own_path_when_the_fix_touches_other_files(self, repo):
        _write(repo, FEES, _lines_with({8: "total = subtotal + fee"}))
        _write(repo, "README.md", "Billing module\n\nFees are percentages.\n")
        fix_sha = _snapshot(repo, "fix the total")
        assert _range_of(repo, fix_sha) == "8-8\n"


class TestUnusableInput:
    def test_path_the_fix_commit_left_unchanged_exits_one_naming_the_path(self, repo):
        _write(repo, "README.md", "Billing module, v2\n")
        fix_sha = _snapshot(repo, "docs only")
        completed = _run(repo, fix_sha, FEES)
        assert completed.returncode == 1
        assert completed.stdout == ""
        assert FEES in completed.stderr

    def test_fix_that_deletes_the_whole_file_exits_one_since_no_line_is_left_to_anchor(self, repo):
        (repo / FEES).unlink()
        fix_sha = _snapshot(repo, "remove the fee module")
        completed = _run(repo, fix_sha, FEES)
        assert completed.returncode == 1
        assert "no line" in completed.stderr

    def test_unknown_commit_exits_two_with_gits_reason_on_stderr(self, repo):
        completed = _run(repo, "0" * 40, FEES, runner=_run_subprocess_cli)
        assert completed.returncode == 2
        assert completed.stdout == ""
        assert completed.stderr.strip()

    def test_missing_path_argument_exits_two_with_usage_on_stderr(self, repo):
        completed = _run(repo, "HEAD", runner=_run_subprocess_cli)
        assert completed.returncode == 2
        assert "usage" in completed.stderr.lower()

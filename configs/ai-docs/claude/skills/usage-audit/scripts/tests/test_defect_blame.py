"""Tests for defect_blame.py - an injected defect charged to the
skill run whose commits wrote the lines its fix changed.

Fixtures: throwaway git repos under tmp_path, never the real
repo's history.
"""

import importlib
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).parent.parent
sys.path.insert(0, str(SCRIPTS))

defect_blame = importlib.import_module("defect_blame")
RunKey = defect_blame.RunKey

IMPLEMENT_RUN = RunKey("implement", "a1b2c3d4e5f6")
ADDRESS_RUN_B = RunKey("address-pr-comments", "b2c3d4e5f6a1")
ADDRESS_RUN_C = RunKey("address-pr-comments", "c3d4e5f6a1b2")
QUALITY_GATE_RUN = RunKey("quality-gate", "d4e5f6a1b2c3")


@pytest.fixture(autouse=True)
def isolated_git(monkeypatch):
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", "/dev/null")
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    for role in ("AUTHOR", "COMMITTER"):
        monkeypatch.setenv(f"GIT_{role}_NAME", "Dev Example")
        monkeypatch.setenv(f"GIT_{role}_EMAIL", "dev@example.test")


def git(repo, *args):
    return subprocess.run(
        ["git", *args], cwd=repo, check=True,
        capture_output=True, text=True).stdout.strip()


def make_repo(path):
    path.mkdir()
    git(path, "init", "-q")
    return path


def trailer(run):
    return f"\n\nClaude-Run: {run.skill} {run.run_id}" if run else ""


def commit_file(repo, name, lines, subject, run=None):
    """Write the whole file and commit it, carrying the run's
    trailer when a run is given. Returns the commit sha."""
    target = repo / name
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text("\n".join(lines) + "\n")
    git(repo, "add", name)
    git(repo, "commit", "-q", "-m", subject + trailer(run))
    return git(repo, "rev-parse", "HEAD")


def numbered(prefix, first, last):
    return [f"{prefix} line {number};" for number in range(first, last + 1)]


def test_should_count_one_injected_defect_against_that_implement_run_when_a_quality_gate_run_nested_in_an_implement_run_raises_a_valid_behavior_changing_finding_on_lines_that_implement_run_wrote(
        tmp_path):
    repo = make_repo(tmp_path / "repo")
    seed = numbered("seed", 1, 211)
    written_by_implement = numbered("sync", 212, 219)
    commit_file(repo, "src/invoice-sync.ts", seed, "seed file")
    commit_file(repo, "src/invoice-sync.ts", seed + written_by_implement,
                "sync invoices", IMPLEMENT_RUN)
    fixed = seed + written_by_implement
    fixed[213] = "sync line 214 fixed;"
    fix = commit_file(repo, "src/invoice-sync.ts", fixed,
                      "fix the invoice total", QUALITY_GATE_RUN)

    charges = defect_blame.charge_fix(repo, fix)

    assert charges == {IMPLEMENT_RUN: 1}

"""Blackbox CLI tests for find-change-coupling.py.

Every case builds a throwaway git repo under tmp_path with fixed
author, committer and dates, then reads stdout and the exit code
back, so nothing touches the real repo's history or any real git
config.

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

SCRIPT = Path(__file__).parent.parent / "find-change-coupling.py"
sys.path.insert(0, str(SCRIPT.parents[3] / "scripts" / "tests"))
run_python_cli = importlib.import_module("python_cli").run_python_cli

PRICES = "src/prices.ts"
PRICES_SCHEMA = "src/prices-schema.json"
README = "README.md"

GIT_ENV = {
    **os.environ,
    "GIT_AUTHOR_NAME": "Test Author",
    "GIT_AUTHOR_EMAIL": "author@example.com",
    "GIT_COMMITTER_NAME": "Test Committer",
    "GIT_COMMITTER_EMAIL": "committer@example.com",
    "GIT_AUTHOR_DATE": "2026-01-15T10:00:00+0000",
    "GIT_COMMITTER_DATE": "2026-01-15T10:00:00+0000",
    "GIT_CONFIG_GLOBAL": os.devnull,
    "GIT_CONFIG_NOSYSTEM": "1",
}


def _git(repo, *args):
    result = subprocess.run(
        ["git", "-c", "maintenance.auto=false", "-C", str(repo), *args],
        env=GIT_ENV, capture_output=True, text=True,
    )
    assert result.returncode == 0, result.stderr
    return result.stdout.strip()


def _commit(repo, paths, revision):
    for path in paths:
        target = Path(repo) / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(f"{path} revision {revision}\n")
    _git(repo, "add", "--", *paths)
    _git(repo, "commit", "-q", "-m", f"change {', '.join(paths)} (r{revision})")


def _init_repo(path):
    path.mkdir()
    _git(path, "init", "--template=", "-q", "-b", "main")
    return path


@pytest.fixture(scope="module")
def co_changed_pair_template(tmp_path_factory):
    """Pair co-changed in 3 of the 4 commits touching it."""
    repo = _init_repo(tmp_path_factory.mktemp("co-changed-pair") / "repo")
    _commit(repo, [PRICES, PRICES_SCHEMA, README], 1)
    _commit(repo, [PRICES, PRICES_SCHEMA], 2)
    _commit(repo, [PRICES], 3)
    _commit(repo, [PRICES, PRICES_SCHEMA], 4)
    return repo


@pytest.fixture
def repo_with_co_changed_pair(tmp_path, co_changed_pair_template):
    return Path(shutil.copytree(co_changed_pair_template, tmp_path / "repo"))


def _coupling_args(repo, base, head):
    return ["--repo", str(repo), "--base", base, "--head", head]


def _run(repo, base, head="HEAD"):
    return run_python_cli(SCRIPT, *_coupling_args(repo, base, head))


def _run_subprocess(repo, base, head="HEAD"):
    return subprocess.run(
        [sys.executable, str(SCRIPT), *_coupling_args(repo, base, head)],
        capture_output=True, text=True,
    )


def test_should_raise_a_finding_when_only_one_file_of_a_historically_co_changed_pair_changes(repo_with_co_changed_pair):
    repo = repo_with_co_changed_pair
    base = _git(repo, "rev-parse", "HEAD")
    _commit(repo, [PRICES], 5)

    result = _run_subprocess(repo, base)

    assert result.returncode == 0, result.stderr
    finding_lines = [
        line for line in result.stdout.splitlines()
        if PRICES_SCHEMA in line
    ]
    assert len(finding_lines) == 1
    assert PRICES in finding_lines[0]


def test_should_raise_no_finding_for_that_pair_when_both_files_of_a_historically_co_changed_pair_change(repo_with_co_changed_pair):
    repo = repo_with_co_changed_pair
    base = _git(repo, "rev-parse", "HEAD")
    _commit(repo, [PRICES, PRICES_SCHEMA], 5)

    result = _run(repo, base)

    assert result.returncode == 0, result.stderr
    assert PRICES_SCHEMA not in result.stdout
    assert "no findings" in result.stdout


def test_should_say_so_in_its_output_and_never_pass_silently_if_the_repo_has_no_usable_git_history(tmp_path, repo_with_co_changed_pair):
    source = repo_with_co_changed_pair
    clone = tmp_path / "shallow-clone"
    subprocess.run(
        ["git", "clone", "-q", "--depth", "1", f"file://{source}", str(clone)],
        env=GIT_ENV, check=True, capture_output=True,
    )
    base = _git(clone, "rev-parse", "HEAD")
    _commit(clone, [PRICES], 5)

    result = _run_subprocess(clone, base)

    assert result.returncode == 3
    assert "no usable git history" in result.stdout


def test_should_raise_a_finding_for_a_partner_the_base_branch_changed_after_this_branch_forked_from_it(repo_with_co_changed_pair):
    repo = repo_with_co_changed_pair
    _git(repo, "checkout", "-q", "-b", "feature")
    _commit(repo, [PRICES], 5)
    _git(repo, "checkout", "-q", "main")
    _commit(repo, [PRICES_SCHEMA], 6)

    result = _run(repo, "main", "feature")

    assert result.returncode == 0, result.stderr
    finding_lines = [
        line for line in result.stdout.splitlines()
        if PRICES_SCHEMA in line
    ]
    assert len(finding_lines) == 1
    assert PRICES in finding_lines[0]


def test_should_raise_no_finding_for_a_partner_that_was_deleted_before_the_base(repo_with_co_changed_pair):
    repo = repo_with_co_changed_pair
    _git(repo, "rm", "-q", "--", PRICES_SCHEMA)
    _git(repo, "commit", "-q", "-m", "delete the prices schema")
    base = _git(repo, "rev-parse", "HEAD")
    _commit(repo, [PRICES], 5)

    result = _run(repo, base)

    assert result.returncode == 0, result.stderr
    assert PRICES_SCHEMA not in result.stdout
    assert "no findings" in result.stdout


def test_should_fail_with_the_git_error_when_the_base_ref_does_not_exist(repo_with_co_changed_pair):
    repo = repo_with_co_changed_pair

    result = _run_subprocess(repo, "no-such-ref")

    assert result.returncode == 2
    assert "no-such-ref" in result.stderr
    assert result.stdout == ""


def test_should_raise_no_finding_when_a_pair_changed_together_in_exactly_half_of_the_commits_touching_either(tmp_path):
    repo = _init_repo(tmp_path / "repo")
    commits = [[PRICES, PRICES_SCHEMA], [PRICES, PRICES_SCHEMA], [PRICES], [PRICES_SCHEMA]]
    for revision, paths in enumerate(commits, 1):
        _commit(repo, paths, revision)
    base = _git(repo, "rev-parse", "HEAD")
    _commit(repo, [PRICES], 5)

    result = _run(repo, base)

    assert result.returncode == 0, result.stderr
    assert "no findings" in result.stdout


def test_should_raise_no_finding_for_a_lockfile_that_usually_changes_with_the_changed_file(tmp_path):
    repo = _init_repo(tmp_path / "repo")
    _commit(repo, ["package.json", "yarn.lock"], 1)
    _commit(repo, ["package.json", "yarn.lock"], 2)
    _commit(repo, ["package.json", "yarn.lock"], 3)
    base = _git(repo, "rev-parse", "HEAD")
    _commit(repo, ["package.json"], 4)

    result = _run(repo, base)

    assert result.returncode == 0, result.stderr
    assert "yarn.lock" not in result.stdout
    assert "no findings" in result.stdout


def test_should_raise_no_finding_for_a_file_the_repo_marks_linguist_generated(tmp_path):
    repo = _init_repo(tmp_path / "repo")
    (repo / ".gitattributes").write_text("src/*.gen.ts linguist-generated\n")
    _commit(repo, [PRICES, "src/prices.gen.ts"], 1)
    _commit(repo, [PRICES, "src/prices.gen.ts"], 2)
    _commit(repo, [PRICES, "src/prices.gen.ts"], 3)
    base = _git(repo, "rev-parse", "HEAD")
    _commit(repo, [PRICES], 4)

    result = _run(repo, base)

    assert result.returncode == 0, result.stderr
    assert "prices.gen.ts" not in result.stdout
    assert "no findings" in result.stdout


def test_should_raise_no_finding_when_a_pair_changed_together_only_once(tmp_path):
    repo = _init_repo(tmp_path / "repo")
    _commit(repo, [PRICES, PRICES_SCHEMA], 1)
    _commit(repo, [README], 2)
    base = _git(repo, "rev-parse", "HEAD")
    _commit(repo, [PRICES], 3)

    result = _run(repo, base)

    assert result.returncode == 0, result.stderr
    assert "no findings" in result.stdout

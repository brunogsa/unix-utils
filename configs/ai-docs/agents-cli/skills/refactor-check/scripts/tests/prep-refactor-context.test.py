"""Blackbox CLI tests for prep-refactor-context.py.

Fixtures: each case builds a scratch git repo under tmp_path,
so results never depend on this repo's own history, and runs
the real script end to end from inside it with a private HOME.
The repo has no origin remote: base resolution falls back to
resolve-base-ref.py's local "master" lookup.

Usage:
  pytest scripts/tests/prep-refactor-context.test.py
"""

import importlib
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from child_process_env import with_coverage_collector_variables

sys.path.insert(0, str(Path(__file__).resolve().parents[4] / "scripts" / "tests"))
run_python_cli = importlib.import_module("python_cli").run_python_cli

SCRIPT = Path(__file__).parent.parent / "prep-refactor-context.py"
OUTPUT_FILES = ("diff", "changed-files.txt", "untracked-files.txt", "commit-messages.txt")


def private_env(home):
    return with_coverage_collector_variables({"PATH": os.environ["PATH"], "LC_ALL": "C", "HOME": str(home)})


@pytest.fixture
def env(tmp_path):
    home = tmp_path / "home"
    home.mkdir()
    return private_env(home)


def git(repo, *args, env):
    command = [
        "git", "-C", str(repo), "-c", "user.email=test@example.com", "-c", "user.name=Test User",
        "-c", "maintenance.auto=false", *args,
    ]
    subprocess.run(command, check=True, capture_output=True, env=env)


def commit(repo, path, text, message, env):
    target = repo / path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text)
    git(repo, "add", path, env=env)
    git(repo, "commit", "-q", "-m", message, env=env)


def init_repo(repo, env):
    repo.mkdir()
    git(repo, "init", "-q", "--template=", "-b", "master", env=env)
    return repo


@pytest.fixture(scope="module")
def scratch_template(tmp_path_factory):
    env = private_env(tmp_path_factory.mktemp("scratch-home"))
    repo = init_repo(tmp_path_factory.mktemp("scratch-template") / "repo", env)
    commit(repo, "tracked.txt", "tracked line 1\n", "initial commit", env)
    return repo


@pytest.fixture
def scratch_repo(tmp_path, scratch_template):
    return shutil.copytree(scratch_template, tmp_path / "repo", symlinks=True)


@pytest.fixture
def diverged_repo(tmp_path, env):
    """master: C0 -> C1 (base-only.txt); feature: C0 -> C2
    (feature-only.txt), checked out. A diff from master's tip
    instead of the merge-base would show C1 reversed."""
    repo = init_repo(tmp_path / "repo", env)
    commit(repo, "shared.txt", "shared\n", "common ancestor commit", env)
    git(repo, "checkout", "-q", "-b", "feature", env=env)
    commit(repo, "feature-only.txt", "feature-only\n", "feature-only commit", env)
    git(repo, "checkout", "-q", "master", env=env)
    commit(repo, "base-only.txt", "base-only\n", "base-only commit", env)
    git(repo, "checkout", "-q", "feature", env=env)
    return repo


@pytest.fixture(scope="module")
def tracking_template(tmp_path_factory, scratch_template):
    """master C0 -> develop C1 (develop-only.txt) -> feature C2
    (feature-only.txt), with feature tracking develop."""
    env = private_env(tmp_path_factory.mktemp("tracking-home"))
    repo = shutil.copytree(scratch_template, tmp_path_factory.mktemp("tracking-template") / "repo", symlinks=True)
    git(repo, "checkout", "-q", "-b", "develop", env=env)
    commit(repo, "develop-only.txt", "develop\n", "develop-only commit", env)
    git(repo, "checkout", "-q", "-b", "feature", "--track", "develop", env=env)
    commit(repo, "feature-only.txt", "feature\n", "feature-only commit", env)
    return repo


@pytest.fixture
def tracking_repo(tmp_path, tracking_template):
    return shutil.copytree(tracking_template, tmp_path / "repo", symlinks=True)


def run_script(cwd, *args, env):
    return subprocess.run(
        [sys.executable, str(SCRIPT), *map(str, args)], cwd=cwd, capture_output=True, text=True, env=env
    )


def read(path):
    return path.read_text() if path.exists() else ""


def test_should_write_all_four_output_files_creating_a_not_yet_existing_work_dir_on_the_happy_path(
    tmp_path, scratch_repo, env
):
    (scratch_repo / "tracked.txt").write_text("tracked line 1 modified\n")
    work_dir = tmp_path / "out" / "nested" / "output"
    result = run_script(scratch_repo, work_dir, env=env)
    missing = [name for name in OUTPUT_FILES if not (work_dir / name).exists()]
    assert missing == [], result.stdout + result.stderr
    assert (work_dir / "diff").stat().st_size > 0


def test_should_list_an_untracked_file_in_both_untracked_and_changed_but_contribute_no_diff_lines(
    tmp_path, scratch_repo, env
):
    (scratch_repo / "new-untracked.txt").write_text("brand new\n")
    work_dir = tmp_path / "work"
    run_python_cli(SCRIPT, work_dir, cwd=scratch_repo, env=env)
    assert "new-untracked.txt" in read(work_dir / "untracked-files.txt")
    assert "new-untracked.txt" in read(work_dir / "changed-files.txt")
    assert "new-untracked.txt" not in read(work_dir / "diff")


def test_should_capture_a_staged_but_uncommitted_change_in_the_diff(tmp_path, scratch_repo, env):
    with open(scratch_repo / "tracked.txt", "a") as tracked:
        tracked.write("staged modification\n")
    git(scratch_repo, "add", "tracked.txt", env=env)
    work_dir = tmp_path / "work"
    run_python_cli(SCRIPT, work_dir, cwd=scratch_repo, env=env)
    assert "staged modification" in read(work_dir / "diff")


def test_should_scope_all_outputs_to_a_pathspec_argument_excluding_files_outside_it(tmp_path, scratch_repo, env):
    for scope in ("in-scope", "out-of-scope"):
        (scratch_repo / scope).mkdir()
    (scratch_repo / "in-scope" / "file.txt").write_text("in scope\n")
    (scratch_repo / "out-of-scope" / "file.txt").write_text("out of scope\n")
    git(scratch_repo, "add", "in-scope/file.txt", "out-of-scope/file.txt", env=env)
    git(scratch_repo, "commit", "-q", "-m", "add scoped files", env=env)
    (scratch_repo / "in-scope" / "file.txt").write_text("in scope modified\n")
    (scratch_repo / "out-of-scope" / "file.txt").write_text("out of scope modified\n")
    work_dir = tmp_path / "work"
    run_python_cli(SCRIPT, work_dir, "in-scope", cwd=scratch_repo, env=env)
    changed = read(work_dir / "changed-files.txt")
    assert "in-scope/file.txt" in changed
    assert "out-of-scope/file.txt" not in changed


def test_should_fail_naming_the_empty_scope_when_nothing_changed_and_nothing_is_untracked(
    tmp_path, scratch_repo, env
):
    result = run_script(scratch_repo, tmp_path / "work", env=env)
    assert result.returncode != 0
    assert "nothing to refactor" in result.stdout + result.stderr


def test_should_fail_naming_the_problem_when_run_outside_a_git_repository(tmp_path, env):
    non_repo = tmp_path / "non-repo"
    non_repo.mkdir()
    result = run_script(non_repo, tmp_path / "work", env=env)
    assert result.returncode != 0
    assert "git repository" in result.stdout + result.stderr


def test_should_fail_naming_work_dir_when_called_with_zero_arguments(scratch_repo, env):
    result = run_script(scratch_repo, env=env)
    assert result.returncode != 0
    output = result.stdout + result.stderr
    assert "sage" in output
    assert "work_dir" in output[output.index("sage"):]


def test_should_print_the_usage_header_and_exit_zero_on_help_flag(tmp_path, env):
    result = run_script(tmp_path, "--help", env=env)
    assert result.returncode == 0
    output = result.stdout + result.stderr
    assert "prep-refactor-context.py" in output
    assert "Usage" in output


def test_should_diff_from_the_merge_base_excluding_the_base_branchs_own_newer_commits(tmp_path, diverged_repo, env):
    work_dir = tmp_path / "work"
    run_python_cli(SCRIPT, work_dir, cwd=diverged_repo, env=env)
    diff = read(work_dir / "diff")
    assert "feature-only.txt" in diff
    assert "base-only.txt" not in diff


def test_should_diff_from_an_explicit_base_ref_even_when_an_upstream_is_configured(tmp_path, tracking_repo, env):
    root_sha = subprocess.run(
        ["git", "-C", str(tracking_repo), "rev-list", "--max-parents=0", "HEAD"],
        check=True,
        capture_output=True,
        text=True,
        env=env,
    ).stdout.strip()
    work_dir = tmp_path / "work"
    run_python_cli(SCRIPT, "--base-ref", root_sha, work_dir, cwd=tracking_repo, env=env)
    diff = read(work_dir / "diff")
    assert "develop-only.txt" in diff
    assert "feature-only.txt" in diff


def test_should_diff_from_the_upstream_when_no_base_ref_is_given(tmp_path, tracking_repo, env):
    work_dir = tmp_path / "work"
    run_python_cli(SCRIPT, work_dir, cwd=tracking_repo, env=env)
    diff = read(work_dir / "diff")
    assert "feature-only.txt" in diff
    assert "develop-only.txt" not in diff

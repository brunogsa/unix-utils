"""Blackbox CLI tests for resolve-base-ref.py.

The script prints the base branch ref the five skill docs diff
against: origin/HEAD's remote-tracking branch, else local main,
else local master, else nothing and exit 1.

Fixtures: every test builds its own throwaway git repo under
tmp_path and runs the script with that repo as CWD. The live
repo and the user's git config are never touched.

Usage:
  ./run-tests.py <this file>
"""

import importlib
import os
import shutil
import subprocess
import sys
from functools import cache
from pathlib import Path

import pytest
from child_process_env import with_coverage_collector_variables

sys.path.insert(0, str(Path(__file__).resolve().parent))
run_python_cli = importlib.import_module("python_cli").run_python_cli

SCRIPT = Path(__file__).parent.parent / "resolve-base-ref.py"

# Isolated identity and no global/system config, so a fixture
# never depends on the machine's real git settings.
GIT_ENV = with_coverage_collector_variables({
    "PATH": os.environ["PATH"],
    "GIT_CONFIG_GLOBAL": os.devnull,
    "GIT_CONFIG_NOSYSTEM": "1",
    "GIT_ALLOW_PROTOCOL": "file",
    "GIT_AUTHOR_NAME": "Test",
    "GIT_AUTHOR_EMAIL": "test@example.com",
    "GIT_COMMITTER_NAME": "Test",
    "GIT_COMMITTER_EMAIL": "test@example.com",
})


def _git(repo, *args):
    return subprocess.run(
        ["git", "-C", str(repo), *args],
        check=True,
        capture_output=True,
        text=True,
        env=GIT_ENV,
    )


@pytest.fixture(scope="module")
def repo_template(tmp_path_factory):
    @cache
    def template_for(branch):
        repo = tmp_path_factory.mktemp(branch)
        _git(repo, "init", "-q", "--template=", f"--initial-branch={branch}")
        _git(
            repo, "-c", "maintenance.auto=false",
            "commit", "-q", "--allow-empty", "-m", f"commit on {branch}",
        )
        return repo

    return template_for


@pytest.fixture
def repo_on_branch(tmp_path, repo_template):
    def copy_repo(branch):
        return shutil.copytree(repo_template(branch), tmp_path / "repo")

    return copy_repo


def _commit_on(repo, branch):
    """Create or switch to branch and add one empty commit."""
    _git(repo, "checkout", "-q", "-B", branch)
    _git(repo, "commit", "-q", "--allow-empty", "-m", f"commit on {branch}")


def _set_fake_origin_head(repo, branch):
    """Point origin/HEAD at an existing origin/<branch>."""
    _git(repo, "update-ref", f"refs/remotes/origin/{branch}", "HEAD")
    _git(
        repo,
        "symbolic-ref",
        "refs/remotes/origin/HEAD",
        f"refs/remotes/origin/{branch}",
    )


def _set_dangling_origin_head(repo, branch):
    """Point origin/HEAD at a missing origin/<branch>."""
    _git(
        repo,
        "symbolic-ref",
        "refs/remotes/origin/HEAD",
        f"refs/remotes/origin/{branch}",
    )


def _clone_with_lagging_local_main(tmp_path):
    """Clone whose local main lags origin/main by one commit."""
    origin = tmp_path / "origin.git"
    seed = tmp_path / "seed"
    clone = tmp_path / "clone"
    subprocess.run(
        ["git", "init", "-q", "--bare", "--initial-branch=main", str(origin)],
        check=True,
        capture_output=True,
        env=GIT_ENV,
    )
    subprocess.run(
        ["git", "init", "-q", "--initial-branch=main", str(seed)],
        check=True,
        capture_output=True,
        env=GIT_ENV,
    )
    _git(seed, "commit", "-q", "--allow-empty", "-m", "first commit on main")
    _git(seed, "push", "-q", str(origin), "main")
    subprocess.run(
        ["git", "clone", "-q", str(origin), str(clone)],
        check=True,
        capture_output=True,
        env=GIT_ENV,
    )
    _git(
        seed,
        "commit",
        "-q",
        "--allow-empty",
        "-m",
        "upstream commit the clone's local main lacks",
    )
    _git(seed, "push", "-q", str(origin), "main")
    _git(clone, "fetch", "-q", "origin")
    _git(clone, "remote", "set-head", "origin", "-a")
    return clone


def _resolve(repo):
    result = run_python_cli(SCRIPT, cwd=repo, env=GIT_ENV)
    return result.stdout.rstrip("\n"), result.returncode


def _resolve_subprocess(repo):
    result = subprocess.run(
        [str(SCRIPT)],
        cwd=repo,
        capture_output=True,
        text=True,
        env=GIT_ENV,
    )
    return result.stdout.rstrip("\n"), result.returncode


class TestResolveBaseRefHappy:
    def test_should_print_origin_head_remote_tracking_branch_when_it_is_set(
        self, repo_on_branch
    ):
        repo = repo_on_branch("trunk")
        _set_fake_origin_head(repo, "trunk")

        # main also exists, so origin/HEAD must win over it.
        _commit_on(repo, "main")

        assert _resolve_subprocess(repo) == ("origin/trunk", 0)

    def test_should_print_origin_main_not_the_lagging_local_main_when_origin_head_points_at_main(
        self, tmp_path
    ):
        clone = _clone_with_lagging_local_main(tmp_path)

        assert _resolve(clone) == ("origin/main", 0)


class TestResolveBaseRefFallback:
    def test_resolves_the_local_main_branch_when_a_tag_shares_its_name(self, repo_on_branch):
        repo = repo_on_branch("trunk")
        _git(repo, "tag", "main")
        _commit_on(repo, "main")

        ref, status = _resolve(repo)

        assert status == 0
        assert _git(repo, "rev-parse", "--verify", ref).stdout == _git(
            repo, "rev-parse", "--verify", "refs/heads/main"
        ).stdout
        assert _git(repo, "rev-parse", "--symbolic-full-name", "--verify", ref).stdout == (
            "refs/heads/main\n"
        )

    def test_uses_main_when_origin_head_points_to_a_local_branch(self, repo_on_branch):
        repo = repo_on_branch("main")
        _commit_on(repo, "trunk")
        _git(repo, "symbolic-ref", "refs/remotes/origin/HEAD", "refs/heads/trunk")

        assert _resolve(repo) == ("main", 0)

    def test_should_print_local_main_when_origin_head_points_at_a_remote_branch_that_no_longer_exists(
        self, repo_on_branch
    ):
        repo = repo_on_branch("main")
        _set_dangling_origin_head(repo, "trunk")

        assert _resolve(repo) == ("main", 0)

    def test_should_print_local_main_when_origin_head_is_unset(self, repo_on_branch):
        repo = repo_on_branch("main")

        assert _resolve(repo) == ("main", 0)

    def test_should_print_local_master_when_origin_head_and_main_are_both_absent(
        self, repo_on_branch
    ):
        repo = repo_on_branch("master")

        assert _resolve(repo) == ("master", 0)

    def test_should_prefer_main_over_master_when_both_exist(self, repo_on_branch):
        repo = repo_on_branch("master")
        _commit_on(repo, "main")

        assert _resolve(repo) == ("main", 0)


class TestResolveBaseRefFailure:
    def test_should_exit_1_with_empty_stdout_when_origin_head_main_and_master_all_miss(
        self, tmp_path
    ):
        # A repo with no commits has no resolvable ref at all.
        repo = tmp_path / "repo"
        _git(tmp_path, "init", "-q", str(repo))

        assert _resolve_subprocess(repo) == ("", 1)


def _resolve_cli(repo, *args, path=GIT_ENV["PATH"]):
    return subprocess.run(
        [sys.executable, str(SCRIPT), *args],
        cwd=repo,
        capture_output=True,
        text=True,
        env={**GIT_ENV, "PATH": path},
    )


@pytest.fixture
def repo_with_main(repo_on_branch):
    return repo_on_branch("main")


class TestResolveBaseRefCli:
    @pytest.mark.parametrize("help_flag", ["-h", "--help"])
    def test_prints_usage_on_stdout_and_exits_zero_for_help(self, repo_with_main, help_flag):
        result = _resolve_cli(repo_with_main, help_flag)

        assert result.returncode == 0
        assert "Usage:\n  resolve-base-ref.py\n" in result.stdout
        assert result.stderr == ""

    def test_rejects_an_unexpected_argument_with_only_a_stderr_diagnostic(self, repo_with_main):
        result = _resolve_cli(repo_with_main, "--unexpected")

        assert result.returncode == 2
        assert result.stdout == ""
        assert "Expected no arguments" in result.stderr

    def test_exits_one_without_output_when_git_is_missing(self, repo_with_main, tmp_path):
        empty_path = tmp_path / "empty-path"
        empty_path.mkdir()

        result = _resolve_cli(repo_with_main, path=str(empty_path))

        assert result.returncode == 1
        assert result.stdout == ""
        assert result.stderr == ""

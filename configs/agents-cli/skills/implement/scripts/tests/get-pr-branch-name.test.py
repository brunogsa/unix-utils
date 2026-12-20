import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from child_process_env import with_coverage_collector_variables

SCRIPT = Path(__file__).resolve().parent.parent / "get-pr-branch-name.py"

GIT_IDENTITY = ["-c", "user.name=Test Runner", "-c", "user.email=test@example.com"]
GIT_ENV = with_coverage_collector_variables({
    "PATH": os.environ["PATH"],
    "GIT_CONFIG_GLOBAL": os.devnull,
    "GIT_CONFIG_NOSYSTEM": "1",
    "GIT_ALLOW_PROTOCOL": "file",
})


def git(repo, *args, check=False):
    return subprocess.run(
        ["git", *GIT_IDENTITY, "-c", "maintenance.auto=false", *args],
        cwd=repo,
        capture_output=True,
        text=True,
        check=check,
        env=GIT_ENV,
    )


def make_pushed_repo(tmp_path, branch):
    origin = tmp_path / "origin.git"
    repo = tmp_path / "repo"
    git(tmp_path, "init", "--quiet", "--bare", str(origin), check=True)
    git(tmp_path, "init", "--quiet", str(repo), check=True)
    git(origin, "config", "receive.autogc", "false", check=True)
    git(repo, "checkout", "--quiet", "-b", branch, check=True)
    git(repo, "commit", "--quiet", "--allow-empty", "-m", "Root PR work", check=True)
    git(repo, "remote", "add", "origin", "../origin.git", check=True)
    git(repo, "push", "--quiet", "origin", branch, check=True)
    return repo


@pytest.fixture(scope="module")
def pushed_repo_template(tmp_path_factory):
    template = tmp_path_factory.mktemp("pushed-repo")
    make_pushed_repo(template, "project/new-account")
    return template


@pytest.fixture
def pushed_repo(tmp_path, pushed_repo_template):
    shutil.copytree(pushed_repo_template / "origin.git", tmp_path / "origin.git")
    return shutil.copytree(pushed_repo_template / "repo", tmp_path / "repo")


def run_script(repo, *args):
    return subprocess.run(
        [sys.executable, str(SCRIPT), *args],
        cwd=repo,
        capture_output=True,
        text=True,
        env=GIT_ENV,
    )


class TestHappyPath:
    def test_should_let_a_dependent_pr_branch_be_created_while_the_root_pr_feature_branch_exists(self, pushed_repo):
        result = run_script(pushed_repo, "PR-2")
        checkout = git(pushed_repo, "checkout", "--quiet", "-b", result.stdout.strip())

        assert result.returncode == 0
        assert checkout.returncode == 0, checkout.stderr

    def test_should_let_a_dependent_pr_branch_be_pushed_while_the_root_pr_feature_branch_is_on_the_remote(self, pushed_repo):
        dependent_branch = run_script(pushed_repo, "PR-2").stdout.strip()
        git(pushed_repo, "branch", dependent_branch, check=True)

        push = git(pushed_repo, "push", "--quiet", "origin", dependent_branch)

        assert push.returncode == 0, push.stderr


class TestCornerCases:
    def test_should_name_the_next_pr_after_the_feature_branch_when_head_sits_on_the_previous_pr_stacked_task_layer(self, tmp_path):
        repo = make_pushed_repo(tmp_path, "project/new-account-pr2-t4")

        result = run_script(repo, "PR-3")

        assert result.stdout.strip() == "project/new-account-pr3"

    def test_should_name_the_next_pr_after_the_feature_branch_when_head_sits_on_a_pr_branch_named_under_the_old_nested_scheme(self, tmp_path):
        repo = make_pushed_repo(tmp_path, "project/new-account/pr2")

        result = run_script(repo, "PR-3")

        assert result.stdout.strip() == "project/new-account-pr3"


class TestFailureScenarios:
    def test_should_refuse_to_name_a_branch_when_head_is_detached(self, pushed_repo):
        git(pushed_repo, "checkout", "--quiet", "--detach", check=True)

        result = run_script(pushed_repo, "PR-2")

        assert (result.returncode, result.stdout) == (2, "")

    @pytest.mark.parametrize("label", ["4", "pr-2", "PR-", "PR-2a"])
    def test_should_refuse_a_label_that_is_not_a_pr_n_label(self, pushed_repo, label):
        result = run_script(pushed_repo, label)

        assert (result.returncode, result.stdout) == (2, "")

    def test_should_refuse_a_call_with_no_label(self, pushed_repo):
        result = run_script(pushed_repo)

        assert (result.returncode, result.stdout) == (2, "")

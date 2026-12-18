"""Tests for scripts/check-green-revert.py, which proves a GREEN
commit is what makes its tests pass and that the RED tests fail
on an assertion without it.

Each test builds a small git repo under tmp_path holding a
python module and its pytest suite, then runs the script in a
subprocess whose environment is an explicit allowlist, so the
caller's git config and credentials never reach it.

Usage:
  ./run-tests.py <this file>
"""

import importlib.util
import json
import os
import subprocess
import sys
import time
import tempfile
from pathlib import Path
from unittest.mock import patch

import pytest

SCRIPTS = Path(__file__).resolve().parents[1]
CHECKOUT_SCRIPTS = SCRIPTS.parent if SCRIPTS.name == "mutants" else SCRIPTS
SCRIPT = CHECKOUT_SCRIPTS / "check-green-revert.py"
TEST_COMMAND = f"{sys.executable} -m pytest -p no:cacheprovider test_invoice.py"

STUB_SOURCE = "def get_invoice_total(line_amounts):\n    return 0\n"
NOT_IMPLEMENTED_SOURCE = "def get_invoice_total(line_amounts):\n    raise NotImplementedError\n"
REAL_SOURCE = "def get_invoice_total(line_amounts):\n    return round(sum(line_amounts), 2)\n"
WRONG_SOURCE = "def get_invoice_total(line_amounts):\n    return round(sum(line_amounts))\n"
TEST_SOURCE = (
    "from invoice import get_invoice_total\n\n\n"
    "def test_should_sum_every_line_amount_to_the_cent():\n"
    "    assert get_invoice_total([1058.33, 33.33, 12.5]) == 1104.16\n"
)


@pytest.fixture
def environment(tmp_path):
    home = tmp_path / "home"
    scratch = tmp_path / "scratch"
    home.mkdir()
    scratch.mkdir()
    environment = {
        "PATH": "/usr/bin:/bin:/usr/local/bin:/opt/homebrew/bin",
        "HOME": str(home),
        "TMPDIR": str(scratch),
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_AUTHOR_NAME": "Ana Souza",
        "GIT_AUTHOR_EMAIL": "ana.souza@example.com",
        "GIT_COMMITTER_NAME": "Ana Souza",
        "GIT_COMMITTER_EMAIL": "ana.souza@example.com",
    }
    if "COVERAGE_PROCESS_CONFIG" in os.environ:
        environment["COVERAGE_PROCESS_CONFIG"] = os.environ["COVERAGE_PROCESS_CONFIG"]
    return environment


@pytest.fixture
def repo(tmp_path, environment):
    path = tmp_path / "repo"
    path.mkdir()
    run_git(path, environment, "init", "-q", "-b", "main")
    return path


def run_git(repo_path, environment, *arguments):
    result = subprocess.run(
        ["git", "-C", str(repo_path), *arguments], env=environment, capture_output=True, text=True, check=True
    )
    return result.stdout.strip()


def record(repo_path, environment, files, message):
    for name, source in files.items():
        (repo_path / name).write_text(source, encoding="utf-8")
    run_git(repo_path, environment, "add", "-A")
    run_git(repo_path, environment, "commit", "-q", "-m", message)
    return run_git(repo_path, environment, "rev-parse", "HEAD")


def build_red_green(repo_path, environment, *, red_stub, green_source):
    red = record(repo_path, environment, {"invoice.py": red_stub, "test_invoice.py": TEST_SOURCE}, "test: RED")
    green = record(repo_path, environment, {"invoice.py": green_source}, "feat: GREEN")
    return red, green


def run_script(environment, arguments):
    result = subprocess.run(
        [sys.executable, str(SCRIPT), *arguments], env=environment, capture_output=True, text=True, check=False
    )
    return result, json.loads(result.stdout.strip().splitlines()[-1])


def check(repo_path, environment, red, green, command=TEST_COMMAND):
    return run_script(environment, ["--repo", str(repo_path), "--red", red, "--green", green, "--", command])


@pytest.fixture
def green_revert(monkeypatch):
    monkeypatch.syspath_prepend(str(SCRIPTS))
    spec = importlib.util.spec_from_file_location("check-green-revert", SCRIPTS / SCRIPT.name)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    module.__file__ = str(SCRIPT)
    spec.loader.exec_module(module)
    return module


def test_main_proves_green_with_installed_dependencies_and_prunes_the_worktree(
    green_revert, repo, environment, capsys, monkeypatch
):
    install_ignored_test_runner(repo, environment)
    red, green = build_red_green(repo, environment, red_stub=STUB_SOURCE, green_source=REAL_SOURCE)
    arguments = ["--repo", str(repo), "--red", red, "--green", green, "--", IGNORED_RUNNER_COMMAND]
    monkeypatch.chdir(environment["HOME"])

    with patch.dict(os.environ, environment, clear=True), patch.object(tempfile, "tempdir", environment["TMPDIR"]):
        status = green_revert.main(arguments)

    output = capsys.readouterr()
    assert status == 0
    assert output.err == ""
    assert json.loads(output.out) == {
        "red_commit": red, "green_commit": green, "reverted_exit": 1,
        "reverted_is_intent_failure": True, "green_exit": 0, "verdict": "PASS",
    }
    assert len(run_git(repo, environment, "worktree", "list").splitlines()) == 1
    assert list(Path(environment["TMPDIR"]).iterdir()) == []


def test_main_prints_help_without_requiring_a_repo(green_revert, capsys):
    assert green_revert.main(["--help"]) == 0
    output = capsys.readouterr()
    assert "Usage:" in output.out
    assert "--timeout" in output.out
    assert output.err == ""


def test_main_rejects_missing_arguments(green_revert, capsys):
    assert green_revert.main([]) == 2
    output = capsys.readouterr()
    assert output.out == ""
    assert "required" in output.err


IGNORED_RUNNER_COMMAND = "node_modules/.bin/invoice-test-runner"


def install_ignored_test_runner(repo_path, environment):
    """Commit a .gitignore listing node_modules, then install a
    test runner only the working tree's node_modules holds, the
    way `npm install` leaves vitest under node_modules/.bin."""
    record(repo_path, environment, {".gitignore": "node_modules/\n"}, "chore: ignore installed dependencies")
    runner = repo_path / IGNORED_RUNNER_COMMAND
    runner.parent.mkdir(parents=True)
    runner.write_text(f"#!/bin/sh\nexec {sys.executable} -m pytest -p no:cacheprovider test_invoice.py\n", encoding="utf-8")
    runner.chmod(0o755)
    package = repo_path / "node_modules" / "invoice-test-runner" / "package.json"
    package.parent.mkdir(parents=True)
    package.write_text('{"name": "invoice-test-runner", "version": "1.4.2"}\n', encoding="utf-8")


def snapshot_files(directory):
    return {
        str(path.relative_to(directory)): path.read_bytes() for path in sorted(directory.rglob("*")) if path.is_file()
    }


HUNG_SECONDS = 6
HUNG_COMMAND = f"sleep {HUNG_SECONDS}; {TEST_COMMAND}"
SHORT_TIMEOUT_SECONDS = 1


def check_hung_command(repo_path, environment, red, green):
    arguments = ["--repo", str(repo_path), "--red", red, "--green", green, "--timeout", str(SHORT_TIMEOUT_SECONDS)]
    return run_script(environment, [*arguments, "--", HUNG_COMMAND])


class TestProvenGreen:
    def test_should_pass_when_reverting_green_brings_back_the_assertion_failure_and_green_makes_it_pass(
        self, repo, environment
    ):
        red, green = build_red_green(repo, environment, red_stub=STUB_SOURCE, green_source=REAL_SOURCE)

        result, report = check(repo, environment, red, green)

        assert report["verdict"] == "PASS"
        assert result.returncode == 0

    def test_should_report_both_runs_exit_codes_and_the_intent_failure_beside_the_commits(self, repo, environment):
        red, green = build_red_green(repo, environment, red_stub=STUB_SOURCE, green_source=REAL_SOURCE)

        _, report = check(repo, environment, red, green)

        assert report == {
            "red_commit": red,
            "green_commit": green,
            "reverted_exit": 1,
            "reverted_is_intent_failure": True,
            "green_exit": 0,
            "verdict": "PASS",
        }


class TestUnprovenGreen:
    def test_should_fail_when_the_tests_without_green_fail_on_a_not_implemented_throw_before_asserting(
        self, repo, environment
    ):
        red, green = build_red_green(repo, environment, red_stub=NOT_IMPLEMENTED_SOURCE, green_source=REAL_SOURCE)

        result, report = check(repo, environment, red, green)

        assert (report["reverted_is_intent_failure"], report["verdict"]) == (False, "FAIL")
        assert result.returncode == 1

    def test_should_fail_when_the_tests_already_pass_with_green_reverted(self, repo, environment):
        red = record(repo, environment, {"invoice.py": REAL_SOURCE, "test_invoice.py": TEST_SOURCE}, "test: RED")
        green = record(repo, environment, {"README.md": "Invoice totals.\n"}, "docs: readme")

        _, report = check(repo, environment, red, green)

        assert (report["reverted_exit"], report["verdict"]) == (0, "FAIL")

    def test_should_fail_when_the_tests_still_fail_with_green_applied(self, repo, environment):
        red, green = build_red_green(repo, environment, red_stub=STUB_SOURCE, green_source=WRONG_SOURCE)

        _, report = check(repo, environment, red, green)

        assert (report["green_exit"], report["verdict"]) == (1, "FAIL")

    def test_should_fail_when_the_failing_output_comes_from_no_runner_the_commit_hook_reads(self, repo, environment):
        red, green = build_red_green(repo, environment, red_stub=STUB_SOURCE, green_source=REAL_SOURCE)
        command = "test -n \"$(grep -l 'round(sum' invoice.py)\" || { echo 'totals differ'; exit 1; }"

        _, report = check(repo, environment, red, green, command)

        assert (report["reverted_exit"], report["reverted_is_intent_failure"], report["verdict"]) == (1, False, "FAIL")

    def test_should_fail_when_the_test_command_cannot_run(self, repo, environment):
        red, green = build_red_green(repo, environment, red_stub=STUB_SOURCE, green_source=REAL_SOURCE)

        _, report = check(repo, environment, red, green, "no-such-test-runner test_invoice.py")

        assert (report["reverted_is_intent_failure"], report["verdict"]) == (False, "FAIL")


class TestUnusableCommits:
    def test_should_fail_with_a_report_line_when_the_green_commit_does_not_exist(self, repo, environment):
        red, _ = build_red_green(repo, environment, red_stub=STUB_SOURCE, green_source=REAL_SOURCE)
        missing = "0123456789abcdef0123456789abcdef01234567"

        result, report = check(repo, environment, red, missing)

        assert (report["green_commit"], report["verdict"], result.returncode) == (missing, "FAIL", 1)

    def test_should_fail_when_the_red_commit_is_not_in_the_green_commit_history(self, repo, environment):
        base = record(repo, environment, {"invoice.py": STUB_SOURCE, "test_invoice.py": TEST_SOURCE}, "test: RED")
        green = record(repo, environment, {"invoice.py": REAL_SOURCE}, "feat: GREEN")
        run_git(repo, environment, "checkout", "-q", "-b", "side", base)
        unrelated = record(repo, environment, {"notes.md": "side work\n"}, "docs: side")

        _, report = check(repo, environment, unrelated, green)

        assert report["verdict"] == "FAIL"


class TestThrowawayCheckout:
    def test_should_run_the_tests_in_a_temp_checkout_that_is_gone_afterwards(self, tmp_path, repo, environment):
        red, green = build_red_green(repo, environment, red_stub=STUB_SOURCE, green_source=REAL_SOURCE)
        marker = tmp_path / "checkout-path.txt"

        check(repo, environment, red, green, f"pwd >> {marker}; {TEST_COMMAND}")

        checkout_paths = marker.read_text(encoding="utf-8").split() if marker.exists() else []
        assert len(checkout_paths) == 2
        assert all(path.startswith(environment["TMPDIR"]) for path in checkout_paths)
        assert [Path(path).exists() for path in checkout_paths] == [False, False]

    def test_should_leave_the_real_working_tree_and_its_worktree_list_unchanged_after_a_passing_check(
        self, repo, environment
    ):
        red, green = build_red_green(repo, environment, red_stub=STUB_SOURCE, green_source=REAL_SOURCE)

        _, report = check(repo, environment, red, green)

        assert report["verdict"] == "PASS"
        assert run_git(repo, environment, "status", "--porcelain") == ""
        assert len(run_git(repo, environment, "worktree", "list").splitlines()) == 1

    def test_should_fail_and_still_remove_the_temp_checkout_when_reverting_green_errors(self, repo, environment):
        red = record(repo, environment, {"invoice.py": STUB_SOURCE, "test_invoice.py": TEST_SOURCE}, "test: RED")
        run_git(repo, environment, "checkout", "-q", "-b", "fix")
        record(repo, environment, {"invoice.py": REAL_SOURCE}, "feat: GREEN")
        run_git(repo, environment, "checkout", "-q", "main")
        record(repo, environment, {"README.md": "Invoice totals.\n"}, "docs: readme")
        run_git(repo, environment, "merge", "-q", "--no-ff", "-m", "merge fix", "fix")
        merge = run_git(repo, environment, "rev-parse", "HEAD")

        _, report = check(repo, environment, red, merge)

        assert report["verdict"] == "FAIL"
        assert len(run_git(repo, environment, "worktree", "list").splitlines()) == 1
        assert list(Path(environment["TMPDIR"]).iterdir()) == []


class TestInstalledDependencies:
    def test_should_pass_when_the_test_command_needs_a_tool_from_the_working_trees_gitignored_node_modules(
        self, repo, environment
    ):
        install_ignored_test_runner(repo, environment)
        red, green = build_red_green(repo, environment, red_stub=STUB_SOURCE, green_source=REAL_SOURCE)

        _, report = check(repo, environment, red, green, IGNORED_RUNNER_COMMAND)

        assert (report["green_exit"], report["reverted_exit"], report["verdict"]) == (0, 1, "PASS")

    def test_should_leave_the_real_repos_node_modules_untouched_after_linking_it_into_the_checkout(
        self, repo, environment
    ):
        install_ignored_test_runner(repo, environment)
        red, green = build_red_green(repo, environment, red_stub=STUB_SOURCE, green_source=REAL_SOURCE)
        node_modules_before = snapshot_files(repo / "node_modules")

        check(repo, environment, red, green, IGNORED_RUNNER_COMMAND)

        assert snapshot_files(repo / "node_modules") == node_modules_before
        assert run_git(repo, environment, "status", "--porcelain") == ""


class TestHungTestCommand:
    def test_should_fail_with_exit_1_naming_the_timeout_when_the_test_command_outruns_it(self, repo, environment):
        red, green = build_red_green(repo, environment, red_stub=STUB_SOURCE, green_source=REAL_SOURCE)

        result, report = check_hung_command(repo, environment, red, green)

        assert (report["verdict"], result.returncode) == ("FAIL", 1)
        assert f"timed out after {SHORT_TIMEOUT_SECONDS} s" in result.stderr

    def test_should_stop_the_child_processes_the_test_command_started_once_it_times_out(self, repo, environment):
        red, green = build_red_green(repo, environment, red_stub=STUB_SOURCE, green_source=REAL_SOURCE)
        started = time.monotonic()

        check_hung_command(repo, environment, red, green)

        assert time.monotonic() - started < HUNG_SECONDS

    def test_should_remove_the_temp_checkout_after_the_test_command_times_out(self, repo, environment):
        red, green = build_red_green(repo, environment, red_stub=STUB_SOURCE, green_source=REAL_SOURCE)

        check_hung_command(repo, environment, red, green)

        assert len(run_git(repo, environment, "worktree", "list").splitlines()) == 1
        assert list(Path(environment["TMPDIR"]).iterdir()) == []


class TestCommandReachingTheRealTree:
    def test_should_refuse_without_running_a_command_that_changes_into_the_real_repo(self, repo, environment):
        red, green = build_red_green(repo, environment, red_stub=STUB_SOURCE, green_source=REAL_SOURCE)

        result, report = check(repo, environment, red, green, f"cd {repo} && touch ran-in-real-tree")

        assert (report["verdict"], result.returncode) == ("FAIL", 1)
        assert not (repo / "ran-in-real-tree").exists()

    @pytest.mark.parametrize(
        "command_template",
        [
            "cd {repo} && " + TEST_COMMAND,
            f"{sys.executable} -m pytest -p no:cacheprovider {{repo}}/test_invoice.py",
        ],
        ids=["changes into the real repo", "names a real repo test file"],
    )
    def test_should_explain_that_a_command_naming_a_path_inside_the_real_repo_would_run_outside_the_worktree(
        self, repo, environment, command_template
    ):
        red, green = build_red_green(repo, environment, red_stub=STUB_SOURCE, green_source=REAL_SOURCE)

        result, _ = check(repo, environment, red, green, command_template.format(repo=repo))

        assert "would run outside the throwaway worktree" in result.stderr

    def test_should_still_run_a_command_naming_a_sibling_path_that_only_shares_the_repo_name_prefix(
        self, repo, environment
    ):
        red, green = build_red_green(repo, environment, red_stub=STUB_SOURCE, green_source=REAL_SOURCE)

        _, report = check(repo, environment, red, green, f"pwd >> {repo}-notes.txt; {TEST_COMMAND}")

        assert report["verdict"] == "PASS"

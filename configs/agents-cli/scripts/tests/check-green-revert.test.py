"""Tests for scripts/check-green-revert.py, which proves a GREEN
commit is what makes its tests pass and that the RED tests fail
on an assertion without it.

Usage:
  ./run-tests.py <this file>
"""

import importlib.util
import json
import os
import shutil
import subprocess
import sys
import time
import tempfile
from pathlib import Path
from unittest.mock import patch

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from ab_eval_test_support import git_environment as git_environment
from ab_eval_test_support import private_git_environment
from python_cli import run_python_cli
from worktree_test_support import CAPACITY, assert_slot_reusable, lifecycle, reserve, reserve_last_slot, track_instructions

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
def environment(tmp_path, git_environment):
    scratch = tmp_path / "scratch"
    scratch.mkdir()
    return {**git_environment, "TMPDIR": str(scratch)}


@pytest.fixture
def repo(tmp_path, environment):
    path = tmp_path / "repo"
    path.mkdir()
    run_git(path, environment, "init", "--template=", "-q", "-b", "main")
    return path


@pytest.fixture
def invoice_repo(repo, environment):
    return repo, environment


def run_git(repo_path, environment, *arguments):
    result = subprocess.run(
        ["git", "-C", str(repo_path), *arguments], env=environment, capture_output=True, text=True, check=True
    )
    return result.stdout.strip()


def record(repo_path, environment, files, message):
    for name, source in files.items():
        (repo_path / name).write_text(source, encoding="utf-8")
    run_git(repo_path, environment, "add", "-A")
    run_git(repo_path, environment, "-c", "maintenance.auto=false", "commit", "-q", "-m", message)
    return run_git(repo_path, environment, "rev-parse", "HEAD")


def build_red_green(repo_path, environment, *, red_stub, green_source):
    red = record(repo_path, environment, {"invoice.py": red_stub, "test_invoice.py": TEST_SOURCE}, "test: RED")
    green = record(repo_path, environment, {"invoice.py": green_source}, "feat: GREEN")
    return red, green


@pytest.fixture(scope="module")
def red_green_template(tmp_path_factory):
    root = tmp_path_factory.mktemp("red-green-template")
    environment = private_git_environment(root)
    path = root / "repo"
    path.mkdir()
    run_git(path, environment, "init", "--template=", "-q", "-b", "main")
    red, green = build_red_green(path, environment, red_stub=STUB_SOURCE, green_source=REAL_SOURCE)
    return path, red, green


@pytest.fixture
def red_green_repo(tmp_path, red_green_template):
    template, red, green = red_green_template
    path = tmp_path / "repo"
    shutil.copytree(template, path)
    return path, red, green


def run_script(environment, arguments):
    result = subprocess.run(
        [sys.executable, str(SCRIPT), *arguments], env=environment, capture_output=True, text=True, check=False
    )
    return result, json.loads(result.stdout.strip().splitlines()[-1])


def check_arguments(repo_path, red, green, command):
    return ["--repo", str(repo_path), "--red", red, "--green", green, "--", command]


def check(repo_path, environment, red, green, command=TEST_COMMAND):
    result = run_python_cli(SCRIPT, *check_arguments(repo_path, red, green, command), env=environment)
    return result, json.loads(result.stdout.strip().splitlines()[-1])


def check_cli(repo_path, environment, red, green, command=TEST_COMMAND):
    return run_script(environment, check_arguments(repo_path, red, green, command))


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
    def test_should_report_a_pass_with_both_commit_outcomes_when_green_fixes_the_assertion_failure(
        self, red_green_repo, environment
    ):
        repo, red, green = red_green_repo

        result, report = check_cli(repo, environment, red, green)

        assert result.returncode == 0
        assert report == {
            "red_commit": red,
            "green_commit": green,
            "reverted_exit": 1,
            "reverted_is_intent_failure": True,
            "green_exit": 0,
            "verdict": "PASS",
        }


@pytest.fixture
def pytest_launcher(tmp_path, environment):
    launcher = tmp_path / "pytest"
    launcher.write_text(
        f"#!{sys.executable} -E\n"
        "import sys\n"
        "from pytest import console_main\n"
        "assert sys.flags.ignore_environment\n"
        "sys.exit(console_main())\n",
        encoding="utf-8",
    )
    launcher.chmod(0o755)
    environment["PATH"] = f"{tmp_path}{os.pathsep}{environment['PATH']}"
    return launcher


class TestPytestCaches:
    @pytest.mark.usefixtures("pytest_launcher")
    @pytest.mark.parametrize("runner", [f"{sys.executable} -m pytest", "pytest"])
    def test_should_replay_both_invoice_runs_with_the_caller_options_and_release_the_slot(
        self, invoice_repo, runner, green_revert, capsys
    ):
        repo, environment = invoice_repo
        options_check = (
            "def pytest_configure(config):\n"
            "    assert config.cache is not None\n"
            "    assert config.option.strict_markers\n"
            "    assert config.invocation_params.args == ('-q', 'test_invoice.py')\n"
        )
        record(repo, environment, {"conftest.py": options_check}, "test: require invoice runner options")
        red, green = build_red_green(repo, environment, red_stub=STUB_SOURCE, green_source=REAL_SOURCE)
        environment.update(reserve_last_slot(repo), PYTEST_ADDOPTS="--strict-markers")
        command = f"{runner} -q test_invoice.py"
        arguments = check_arguments(repo, red, green, command)

        with patch.dict(os.environ, environment, clear=True), patch.object(tempfile, "tempdir", environment["TMPDIR"]):
            status = green_revert.main(arguments)
            caller_environment = os.environ.copy()

        output = capsys.readouterr()
        assert status == 0, output.err
        assert json.loads(output.out) == {
            "red_commit": red, "green_commit": green, "reverted_exit": 1,
            "reverted_is_intent_failure": True, "green_exit": 0, "verdict": "PASS",
        }
        assert arguments[-1] == command
        assert caller_environment == environment
        assert list(Path(environment["TMPDIR"]).iterdir()) == []
        assert len(run_git(repo, environment, "worktree", "list").splitlines()) == 1
        assert_slot_reusable(repo, environment)

    def test_should_hold_the_slot_and_preserve_unknown_files_under_pytest_cache(
        self, red_green_repo, environment, pytest_launcher
    ):
        repo, red, green = red_green_repo
        reserve(repo, "batch", CAPACITY - 1)
        command = "pytest test_invoice.py && mkdir -p .pytest_cache && echo notes > .pytest_cache/review"

        result, report = check_cli(repo, environment, red, green, command)

        assert (result.returncode, report["verdict"], report["reverted_exit"]) == (1, "FAIL", None)
        checkout, = (repo / ".worktrees").iterdir()
        assert (checkout / ".pytest_cache/review").read_text() == "notes\n"
        assert ".pytest_cache/review" in result.stderr
        assert run_git(checkout, environment, "diff", "--cached", "--name-only") == ""
        assert reserve(repo, "waiting")["status"] == "queued"
        assert list(Path(environment["TMPDIR"]).iterdir()) == []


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

    def test_should_fail_when_the_failing_output_comes_from_no_runner_the_commit_hook_reads(
        self, red_green_repo, environment
    ):
        repo, red, green = red_green_repo
        command = "test -n \"$(grep -l 'round(sum' invoice.py)\" || { echo 'totals differ'; exit 1; }"

        _, report = check(repo, environment, red, green, command)

        assert (report["reverted_exit"], report["reverted_is_intent_failure"], report["verdict"]) == (1, False, "FAIL")

    def test_should_fail_when_the_test_command_cannot_run(self, red_green_repo, environment):
        repo, red, green = red_green_repo

        _, report = check(repo, environment, red, green, "no-such-test-runner test_invoice.py")

        assert (report["reverted_is_intent_failure"], report["verdict"]) == (False, "FAIL")


class TestUnusableCommits:
    def test_should_fail_with_a_report_line_when_the_green_commit_does_not_exist(self, red_green_repo, environment):
        repo, red, _ = red_green_repo
        missing = "0123456789abcdef0123456789abcdef01234567"

        result, report = check(repo, environment, red, missing)

        assert (report["green_commit"], report["verdict"], result.returncode) == (missing, "FAIL", 1)

    def test_should_fail_when_the_red_commit_is_not_in_the_green_commit_history(self, red_green_repo, environment):
        repo, base, green = red_green_repo
        run_git(repo, environment, "checkout", "-q", "-b", "side", base)
        unrelated = record(repo, environment, {"notes.md": "side work\n"}, "docs: side")

        _, report = check(repo, environment, unrelated, green)

        assert report["verdict"] == "FAIL"


class TestThrowawayCheckout:
    def test_should_run_both_commands_in_one_managed_checkout_and_release_the_last_slot(
        self, tmp_path, red_green_repo, environment
    ):
        repo, red, green = red_green_repo
        marker = tmp_path / "checkout-path.txt"

        reserve(repo, "batch", CAPACITY - 1)
        stale = tmp_path / "stale"
        run_git(repo, environment, "worktree", "add", "--detach", str(stale))
        shutil.rmtree(stale)
        before = run_git(repo, environment, "worktree", "list", "--porcelain")

        result, report = check_cli(repo, environment, red, green, f"pwd >> {marker}; {TEST_COMMAND}")

        assert report["verdict"] == "PASS", result.stderr
        checkout_paths = marker.read_text(encoding="utf-8").splitlines()
        assert len(checkout_paths) == 2
        assert checkout_paths[0] == checkout_paths[1]
        assert all(Path(path).parent == repo.resolve() / ".worktrees" for path in checkout_paths)
        assert [Path(path).exists() for path in checkout_paths] == [False, False]
        assert run_git(repo, environment, "worktree", "list", "--porcelain") == before
        assert reserve(repo, "next")["status"] == "reserved"
        assert reserve(repo, "overflow")["status"] == "queued"

    def test_should_queue_before_running_either_command_when_the_repository_is_full(
        self, tmp_path, red_green_repo, environment
    ):
        repo, red, green = red_green_repo
        marker = tmp_path / "ran"
        reserve(repo, "batch", CAPACITY)
        before = snapshot_files(repo)

        result, report = check_cli(repo, environment, red, green, f"touch {marker}; {TEST_COMMAND}")

        assert not marker.exists()
        assert (result.returncode, report["verdict"], report["green_exit"]) == (1, "FAIL", None)
        assert "queued" in result.stderr
        assert snapshot_files(repo) == before

    def test_should_reuse_the_last_delegated_slot_twice_without_passing_ownership_to_test_commands(
        self, tmp_path, repo, environment
    ):
        track_instructions(repo)
        install_ignored_test_runner(repo, environment)
        red, green = build_red_green(repo, environment, red_stub=STUB_SOURCE, green_source=REAL_SOURCE)
        delegation = reserve_last_slot(repo)
        marker = tmp_path / "runs"
        command = (
            f'pwd >> {marker}; test -z "$HARNESS_WORKTREE_SLOT" && test -L CLAUDE.md && '
            f'test -L node_modules && {IGNORED_RUNNER_COMMAND}'
        )

        for _ in range(2):
            result, report = check_cli(repo, {**environment, **delegation}, red, green, command)
            assert report["verdict"] == "PASS", result.stderr
            assert_slot_reusable(repo, delegation)

        assert marker.read_text().splitlines() == [str(repo.resolve() / ".worktrees/autumn-verification")] * 4
        assert (repo / "CLAUDE.md").readlink() == Path("AGENTS.md")
        assert (repo / "AGENTS.md").read_text() == "Keep the invoice totals precise.\n"
        assert (repo / IGNORED_RUNNER_COMMAND).is_file()

    @pytest.mark.parametrize(("change", "retained", "content"), [
        ("echo notes > draft", "draft", "notes\n"),
        ("echo private > .env.local", ".env.local", "private\n"),
        ("echo later >> invoice.py", "invoice.py", REAL_SOURCE + "later\n"),
        ("echo local > CLAUDE.md", "AGENTS.md", "local\n"),
    ])
    def test_should_stop_before_reverting_and_keep_the_slot_and_unexpected_edits(
        self, invoice_repo, change, retained, content
    ):
        repo, environment = invoice_repo
        track_instructions(repo)
        record(repo, environment, {".gitignore": ".env*\n"}, "ignore local settings")
        red, green = build_red_green(repo, environment, red_stub=STUB_SOURCE, green_source=REAL_SOURCE)
        reserve(repo, "batch", CAPACITY - 1)

        result, report = check_cli(repo, environment, red, green, f"{TEST_COMMAND} && {change}")

        assert (result.returncode, report["verdict"]) == (1, "FAIL")
        held = list((repo / ".worktrees").glob("*"))
        assert len(held) == 1
        checkout = held[0]
        assert str(checkout) in result.stderr
        assert (checkout / retained).read_text() == content
        assert run_git(checkout, environment, "diff", "--cached", "--name-only") == ""
        assert reserve(repo, "waiting")["status"] == "queued"

    @pytest.mark.parametrize(("phase", "source"), [
        pytest.param("before-revert", REAL_SOURCE, id="before-revert"),
        pytest.param("before-restore", STUB_SOURCE, id="before-restore"),
    ])
    def test_should_keep_the_delegated_checkout_and_slot_when_a_clean_filter_hides_edits(
        self, invoice_repo, tmp_path, phase, source,
    ):
        repo, environment = invoice_repo
        run_git(repo, environment, "config", "filter.invoice.clean", "sed '/^private_amount = 17$/d'")
        record(repo, environment, {".gitattributes": "invoice.py filter=invoice\n"}, "Normalize invoice drafts")
        red, green = build_red_green(repo, environment, red_stub=STUB_SOURCE, green_source=REAL_SOURCE)
        delegation = reserve_last_slot(repo)
        marker = tmp_path / "clean-diff"
        condition = "git diff --cached --quiet" if phase == "before-revert" else "! git diff --cached --quiet"
        command = (
            f"if {condition}; then echo 'private_amount = 17' >> invoice.py && "
            f"git diff --quiet -- invoice.py && git add invoice.py && git show :invoice.py > {marker}; fi; "
            f"{TEST_COMMAND}"
        )

        result, report = check_cli(repo, {**environment, **delegation}, red, green, command)

        assert marker.read_text() == source
        assert (result.returncode, report["verdict"]) == (1, "FAIL")
        checkout = repo / ".worktrees/autumn-verification"
        assert str(checkout) in result.stderr
        assert (checkout / "invoice.py").read_bytes() == (source + "private_amount = 17\n").encode()
        assert run_git(checkout, environment, "show", ":invoice.py") == source.strip()
        assert reserve(repo, "waiting")["status"] == "queued"

    def test_should_retain_a_staged_replacement_made_after_the_exact_revert(self, repo, environment, tmp_path):
        red, green = build_red_green(repo, environment, red_stub=STUB_SOURCE, green_source=REAL_SOURCE)
        marker = tmp_path / "staged"
        command = (
            f"git show :invoice.py >> {marker}; "
            "if ! git diff --cached --quiet; then echo review > invoice.py && git add invoice.py; fi; "
            f"{TEST_COMMAND}"
        )

        result, report = check_cli(repo, environment, red, green, command)

        assert marker.read_text() == REAL_SOURCE + STUB_SOURCE
        assert (result.returncode, report["verdict"]) == (1, "FAIL")
        held = list((repo / ".worktrees").glob("*"))
        assert len(held) == 1
        assert str(held[0]) in result.stderr
        assert run_git(held[0], environment, "show", ":invoice.py") == "review"
        assert run_git(repo, environment, "show", ":invoice.py") == REAL_SOURCE.strip()

    @pytest.mark.parametrize(("replacement", "link", "target"), [
        ("ln -s invoice.py other", "other", "invoice.py"),
        ("unlink node_modules && ln -s invoice.py node_modules", "node_modules", "invoice.py"),
    ])
    def test_should_keep_unrelated_links_and_replaced_dependencies_for_inspection(
        self, invoice_repo, replacement, link, target
    ):
        repo, environment = invoice_repo
        install_ignored_test_runner(repo, environment)
        red, green = build_red_green(repo, environment, red_stub=STUB_SOURCE, green_source=REAL_SOURCE)
        before = snapshot_files(repo / "node_modules")

        result, report = check_cli(repo, environment, red, green, f"{TEST_COMMAND} && {replacement}")

        assert (result.returncode, report["verdict"]) == (1, "FAIL")
        held = list((repo / ".worktrees").glob("*"))
        assert len(held) == 1
        assert str(held[0]) in result.stderr
        assert (held[0] / link).readlink() == Path(target)
        assert snapshot_files(repo / "node_modules") == before

    def test_should_leave_the_real_working_tree_and_its_worktree_list_unchanged_after_a_passing_check(
        self, red_green_repo, environment
    ):
        repo, red, green = red_green_repo

        _, report = check_cli(repo, environment, red, green)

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

        _, report = check_cli(repo, environment, red, merge)

        assert report["verdict"] == "FAIL"
        assert len(run_git(repo, environment, "worktree", "list").splitlines()) == 1
        assert list(Path(environment["TMPDIR"]).iterdir()) == []


class TestInstalledDependencies:
    def test_green_runs_the_tasks_provisioned_dependency_and_preserves_the_primary_installation(
        self, repo, environment
    ):
        install_ignored_test_runner(repo, environment)
        red, green = build_red_green(repo, environment, red_stub=STUB_SOURCE, green_source=REAL_SOURCE)
        installed = repo / "node_modules"
        before = snapshot_files(installed)
        slot, = reserve(repo, "invoice")["slots"]
        task = lifecycle(
            repo, "create", "invoice", "--slot", slot, "--base", green, "--branch", "invoice",
            "--require", "node_modules",
        )
        checkout = Path(task["path"])
        link = checkout / "node_modules"
        assert link.readlink() == installed.resolve()

        result, report = check_cli(checkout, environment, red, green, IGNORED_RUNNER_COMMAND)

        assert result.returncode == 0, result.stderr
        assert (report["green_exit"], report["reverted_exit"], report["verdict"]) == (0, 1, "PASS")
        assert snapshot_files(installed) == before
        assert link.readlink() == installed.resolve()

    def test_should_pass_with_a_tool_from_gitignored_node_modules_without_modifying_the_original_checkout(
        self, repo, environment
    ):
        install_ignored_test_runner(repo, environment)
        red, green = build_red_green(repo, environment, red_stub=STUB_SOURCE, green_source=REAL_SOURCE)
        node_modules_before = snapshot_files(repo / "node_modules")

        _, report = check_cli(repo, environment, red, green, IGNORED_RUNNER_COMMAND)

        assert (report["green_exit"], report["reverted_exit"], report["verdict"]) == (0, 1, "PASS")
        assert snapshot_files(repo / "node_modules") == node_modules_before
        assert run_git(repo, environment, "status", "--porcelain") == ""


class TestHungTestCommand:
    def test_should_report_the_timeout_stop_the_children_and_remove_the_temporary_checkout(
        self, red_green_repo, environment
    ):
        repo, red, green = red_green_repo
        started = time.monotonic()

        result, report = check_hung_command(repo, environment, red, green)
        elapsed = time.monotonic() - started

        assert (report["verdict"], result.returncode) == ("FAIL", 1)
        assert f"timed out after {SHORT_TIMEOUT_SECONDS} s" in result.stderr
        assert elapsed < HUNG_SECONDS
        assert len(run_git(repo, environment, "worktree", "list").splitlines()) == 1
        assert list(Path(environment["TMPDIR"]).iterdir()) == []


class TestCommandReachingTheRealTree:
    def test_should_refuse_without_running_a_command_that_changes_into_the_real_repo(self, red_green_repo, environment):
        repo, red, green = red_green_repo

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
        self, red_green_repo, environment, command_template
    ):
        repo, red, green = red_green_repo

        result, _ = check(repo, environment, red, green, command_template.format(repo=repo))

        assert "would run outside the throwaway worktree" in result.stderr

    def test_should_still_run_a_command_naming_a_sibling_path_that_only_shares_the_repo_name_prefix(
        self, red_green_repo, environment
    ):
        repo, red, green = red_green_repo

        _, report = check(repo, environment, red, green, f"pwd >> {repo}-notes.txt; {TEST_COMMAND}")

        assert report["verdict"] == "PASS"

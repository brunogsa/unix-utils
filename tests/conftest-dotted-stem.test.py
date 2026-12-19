# conftest-dotted-stem.test.py - pytest suite for the repo-root
# conftest.py, whose finder makes a failed assert in a
# `<stem>.test.py` file print pytest's operand diff.
#
# Each scenario builds a throwaway rootdir holding copies of
# the real conftest.py and pytest.ini, so pytest names the
# test module from its path under that rootdir exactly as it
# does in this repo.
#
# Uses the pipx pytest that run-tests.py calls, because the
# runner runs under `python -E` and ignores PYTHONPATH.

import shutil
import subprocess
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
REAL_PYTEST = Path.home() / ".local" / "bin" / "pytest"
GIT_IGNORED_HELPER = "configs/ai-docs/agents-cli/scripts/git_ignored.py"
OPERAND_DIFF_LINE = "At index 0 diff"
PASSING_TEST_BODY = "def test_should_pass():\n    assert True\n"
FAILING_TEST_BODY = (
    "def test_should_show_the_operand_diff():\n    assert [1] == [2]\n"
)


def run_pytest_on(rootdir, relative_test_path, *extra_args):
    return subprocess.run(
        [
            str(REAL_PYTEST),
            "-n",
            "0",
            "--basetemp",
            str(rootdir / "pytest-tmp"),
            "-p",
            "no:cacheprovider",
            *extra_args,
            relative_test_path,
        ],
        cwd=rootdir,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        timeout=60,
    ).stdout


@pytest.fixture
def rootdir(tmp_path):
    for name in ("conftest.py", "pytest.ini", GIT_IGNORED_HELPER):
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(REPO_ROOT / name, tmp_path / name)
    return tmp_path


def write_failing_test(rootdir, relative_test_path):
    test_file = rootdir / relative_test_path
    test_file.parent.mkdir(parents=True, exist_ok=True)
    test_file.write_text(FAILING_TEST_BODY)


class TestDottedTestFileAssertDiff:
    def test_should_print_the_operand_diff_for_a_failed_assert_in_a_nested_test_file(
        self, rootdir
    ):
        relative_path = "a/b/x-y.test.py"
        write_failing_test(rootdir, relative_path)

        output = run_pytest_on(rootdir, relative_path)

        assert OPERAND_DIFF_LINE in output

    def test_should_print_the_operand_diff_for_a_failed_assert_in_a_test_file_at_the_rootdir(
        self, rootdir
    ):
        relative_path = "x-y.test.py"
        write_failing_test(rootdir, relative_path)

        output = run_pytest_on(rootdir, relative_path)

        assert OPERAND_DIFF_LINE in output


class TestGitignoredFolders:
    def test_should_never_let_the_pytest_leg_collect_an_x_test_py_inside_a_gitignored_folder(
        self, rootdir
    ):
        (rootdir / ".gitignore").write_text("ignored-folder/\n")
        subprocess.run(["git", "init", "-q"], cwd=rootdir, check=True)
        for relative_path in ("ignored-folder/x.test.py", "kept-folder/y.test.py"):
            test_file = rootdir / relative_path
            test_file.parent.mkdir(parents=True, exist_ok=True)
            test_file.write_text(PASSING_TEST_BODY)

        output = run_pytest_on(rootdir, ".", "--collect-only", "-q")

        assert "kept-folder/y.test.py::test_should_pass" in output
        assert "ignored-folder" not in output

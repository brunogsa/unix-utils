"""Failure contract shared by every doc-standards checker.

A checker that cannot do its job must say so: exit 2, print
nothing on stdout, name itself and the input on stderr, and
leave the file alone. Callers run the checkers with stderr
discarded and read any exit code other than 0 or 1 as "no
signal", so an exit 1 on unreadable input reads as a false
finding and an exit 0 reads as a clean file.

Checkers are discovered by glob rather than listed by hand, so a
new checker is held to the contract the moment it lands.
"""

import importlib
import os
import shutil
import subprocess
import sys
from functools import lru_cache
from pathlib import Path

import pytest

from document_checker_support import empty_repo_template

SCRIPTS_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SCRIPTS_DIR.parents[1] / "scripts" / "tests"))
run_python_cli_bytes = importlib.import_module("python_cli").run_python_cli_bytes

INTERPRETERS = {".py": sys.executable, ".sh": "bash", ".js": "node"}


def discover_checkers():
    checkers = sorted(SCRIPTS_DIR.glob("check-*")) + sorted(SCRIPTS_DIR.glob("fix-*"))
    unknown = [c.name for c in checkers if c.suffix not in INTERPRETERS]
    if unknown:
        raise RuntimeError(f"no interpreter known for checker(s): {', '.join(unknown)}")
    return [pytest.param(c, id=c.name) for c in checkers]


CHECKERS = discover_checkers()

C_LOCALE_ENV = {**os.environ, "LC_ALL": "C"}


# Shaped so each fixer's rewrite branch fires on the UTF-8
# twin (0xE9 as C3 A9), or "bytes unchanged" proves nothing.
def build_fixture_bytes(accented_e):
    return (
        b"# caf" + accented_e + b" note that runs well past the sixty-four character comment cap here\n"
        + (
            'NOTES = """\n'
            "- The release checklist asks every reviewer to confirm the migration ran "
            "on staging, that the rollback script was rehearsed once, and that the "
            "on-call engineer for the week has read the runbook entry before merging\n"
            "- Rollback steps live beside the migration.\n"
            "- Before merging, confirm these:\n"
            "- The wording follows writing-style.md's \"Hard wrap budget\".\n"
            "- Each nightly export writes one compressed archive per region to the "
            "shared bucket, keeping thirty days of history for the finance team to "
            "audit - the cleanup job deletes anything older and logs every removed "
            "archive name so a missing file can be traced back to its deletion\n"
            '"""\n'
        ).encode("utf-8")
    )


def write_non_utf8_fixture(tmp_path):
    path = tmp_path / "latin1.py"
    path.write_bytes(build_fixture_bytes(b"\xe9"))
    return path


# The fixture cites a rule this sibling doc never authors.
#
# A citation of a missing file is skipped, not reported.
def write_violating_fixture(tmp_path):
    (tmp_path / "writing-style.md").write_text("## Bullets\n", encoding="utf-8")
    path = tmp_path / "violating.py"
    path.write_bytes(build_fixture_bytes("é".encode("utf-8")))
    return path


def missing_path(tmp_path):
    return tmp_path / "missing.py"


def directory_path(tmp_path):
    path = tmp_path / "dir.py"
    path.mkdir()
    return path


UNREADABLE_INPUTS = [
    pytest.param(missing_path, id="missing-path"),
    pytest.param(directory_path, id="directory"),
    pytest.param(write_non_utf8_fixture, id="non-utf8-file"),
]

CHECK_AND_FIX_MODES = [
    pytest.param([], id="default-mode"),
    pytest.param(["--fix"], id="fix-mode"),
]


def write_plain_fixture(tmp_path):
    path = tmp_path / "plain.py"
    path.write_text("TIMEOUT_SECONDS = 30\n", encoding="utf-8")
    return path


def run(checker, *args, env=C_LOCALE_ENV):
    return subprocess.run(
        [INTERPRETERS[checker.suffix], str(checker), *args],
        capture_output=True,
        env=env,
    )


def run_with_unreadable_input(checker, *args, make_input):
    if checker.suffix == ".py" and make_input in (missing_path, directory_path):
        return run_python_cli_bytes(checker, *args, env=C_LOCALE_ENV)
    return run(checker, *args)


def prefixed_stderr_lines(result, checker):
    stderr_lines = result.stderr.decode("utf-8", errors="replace").splitlines()
    return [line for line in stderr_lines if line.startswith(f"{checker.name}: ")]


@pytest.fixture(scope="module")
def unreadable_run(tmp_path_factory):
    @lru_cache(maxsize=None)
    def observe(checker, mode_args, make_input):
        path = make_input(tmp_path_factory.mktemp("unreadable"))
        before = path.read_bytes() if make_input is write_non_utf8_fixture else None
        result = run_with_unreadable_input(checker, *mode_args, str(path), make_input=make_input)
        after = path.read_bytes() if make_input is write_non_utf8_fixture else None
        return path, result, before, after

    return observe


@pytest.fixture(scope="module")
def later_unreadable_run(tmp_path_factory):
    @lru_cache(maxsize=None)
    def observe(checker, mode_args, make_unreadable):
        directory = tmp_path_factory.mktemp("later-unreadable")
        violating = write_violating_fixture(directory)
        before = violating.read_bytes()
        unreadable = make_unreadable(directory)
        result = run_with_unreadable_input(
            checker, *mode_args, str(violating), str(unreadable), make_input=make_unreadable,
        )
        return result, before, violating.read_bytes()

    return observe


@pytest.mark.parametrize("make_input", UNREADABLE_INPUTS)
@pytest.mark.parametrize("checker", CHECKERS)
def test_exits_2_naming_itself_and_the_file_when_the_file_cannot_be_read(
    unreadable_run, checker, make_input
):
    path, result, _, _ = unreadable_run(checker, (), make_input)

    stderr_lines = result.stderr.decode("utf-8", errors="replace").splitlines()
    assert result.returncode == 2
    assert result.stdout == b""
    assert any(
        line.startswith(f"{checker.name}: ") and str(path) in line
        for line in stderr_lines
    ), stderr_lines


# The OS error text repeats the path it failed on, so a reason
# passed through verbatim names the input twice on one line.
@pytest.mark.parametrize(
    "make_input",
    [
        pytest.param(missing_path, id="missing-path"),
        pytest.param(directory_path, id="directory"),
    ],
)
@pytest.mark.parametrize("checker", CHECKERS)
def test_names_the_unreadable_path_exactly_once_on_its_stderr_line(
    unreadable_run, checker, make_input
):
    path, result, _, _ = unreadable_run(checker, (), make_input)

    naming_lines = [line for line in prefixed_stderr_lines(result, checker) if str(path) in line]
    assert [line.count(str(path)) for line in naming_lines] == [1], naming_lines


@pytest.mark.parametrize("mode_args", CHECK_AND_FIX_MODES)
@pytest.mark.parametrize("checker", CHECKERS)
def test_leaves_a_non_utf8_file_byte_for_byte_unchanged(unreadable_run, checker, mode_args):
    _, _, before, after = unreadable_run(checker, tuple(mode_args), write_non_utf8_fixture)

    assert before == build_fixture_bytes(b"\xe9")
    assert after == before


# Findings already printed for an earlier file would read as a
# result, although the run as a whole could not do its job.
@pytest.mark.parametrize("make_unreadable", UNREADABLE_INPUTS)
@pytest.mark.parametrize("mode_args", CHECK_AND_FIX_MODES)
@pytest.mark.parametrize("checker", CHECKERS)
def test_exits_2_with_nothing_on_stdout_when_a_later_file_cannot_be_read(
    later_unreadable_run, checker, mode_args, make_unreadable
):
    result, _, _ = later_unreadable_run(checker, tuple(mode_args), make_unreadable)

    assert result.returncode == 2
    assert result.stdout == b""


@pytest.mark.parametrize("make_unreadable", UNREADABLE_INPUTS)
@pytest.mark.parametrize("mode_args", CHECK_AND_FIX_MODES)
@pytest.mark.parametrize("checker", CHECKERS)
def test_leaves_an_earlier_violating_file_unchanged_when_a_later_file_cannot_be_read(
    later_unreadable_run, checker, mode_args, make_unreadable
):
    _, before, after = later_unreadable_run(checker, tuple(mode_args), make_unreadable)
    assert after == before


# A checker with no --fix mode refuses the flag through its
# unknown-option path, so naming the flag satisfies the contract
# as well as naming the file.
@pytest.mark.parametrize("checker", CHECKERS)
def test_exits_2_naming_itself_and_the_file_or_flag_when_asked_to_fix_a_non_utf8_file(
    unreadable_run, checker
):
    path, result, _, _ = unreadable_run(checker, ("--fix",), write_non_utf8_fixture)

    named_lines = prefixed_stderr_lines(result, checker)
    assert result.returncode == 2
    assert result.stdout == b""
    assert any(str(path) in line or "--fix" in line for line in named_lines), named_lines


@pytest.mark.parametrize("checker", CHECKERS)
def test_exits_2_naming_itself_and_the_option_when_given_an_unknown_option(
    tmp_path, checker
):
    path = write_plain_fixture(tmp_path)

    result = run(checker, "--no-such-option", str(path))

    named_lines = prefixed_stderr_lines(result, checker)
    assert result.returncode == 2
    assert result.stdout == b""
    assert any("--no-such-option" in line for line in named_lines), named_lines


# Stopping git's repository search at the fixture directory's
# parent keeps the file outside any work tree, wherever the
# temporary directory happens to live.
@pytest.mark.parametrize("checker", CHECKERS)
def test_exits_2_naming_itself_and_the_file_when_changed_only_runs_outside_a_git_work_tree(
    tmp_path, checker
):
    path = write_plain_fixture(tmp_path)
    outside_git_env = {**C_LOCALE_ENV, "GIT_CEILING_DIRECTORIES": str(tmp_path.parent)}

    result = run(checker, "--changed-only", str(path), env=outside_git_env)

    named_lines = prefixed_stderr_lines(result, checker)
    assert result.returncode == 2
    assert result.stdout == b""
    assert any(str(path) in line for line in named_lines), named_lines


CHANGED_ONLY_MODES = [
    pytest.param(["--changed-only"], id="default-mode"),
    pytest.param(["--fix", "--changed-only"], id="fix-mode"),
]


def initialize_repo(repo):
    subprocess.run(["git", "init", "-q", str(repo)], check=True)


# The earlier file sits in a fresh repo, untracked, so every
# line of it is in scope; the later file sits outside any work
# tree, so its changed lines cannot be determined.
def write_scoped_then_unscopable_fixtures(tmp_path):
    repo = tmp_path / "repo"
    shutil.copytree(empty_repo_template(tmp_path.parent, initialize_repo), repo, symlinks=True)
    outside = tmp_path / "outside"
    outside.mkdir()
    env = {**C_LOCALE_ENV, "GIT_CEILING_DIRECTORIES": str(tmp_path)}
    return write_violating_fixture(repo), write_plain_fixture(outside), env


@pytest.fixture(scope="module")
def later_unscopable_run(tmp_path_factory):
    @lru_cache(maxsize=None)
    def observe(checker, mode_args):
        directory = tmp_path_factory.mktemp("later-unscopable")
        violating, unscopable, env = write_scoped_then_unscopable_fixtures(directory)
        before = violating.read_bytes()
        result = run(checker, *mode_args, str(violating), str(unscopable), env=env)
        return result, before, violating.read_bytes()

    return observe


@pytest.mark.parametrize("mode_args", CHANGED_ONLY_MODES)
@pytest.mark.parametrize("checker", CHECKERS)
def test_exits_2_with_nothing_on_stdout_when_a_later_files_changed_lines_cannot_be_determined(
    later_unscopable_run, checker, mode_args
):
    result, _, _ = later_unscopable_run(checker, tuple(mode_args))

    assert result.returncode == 2
    assert result.stdout == b""


@pytest.mark.parametrize("mode_args", CHANGED_ONLY_MODES)
@pytest.mark.parametrize("checker", CHECKERS)
def test_leaves_an_earlier_violating_file_unchanged_when_a_later_files_changed_lines_cannot_be_determined(
    later_unscopable_run, checker, mode_args
):
    _, before, after = later_unscopable_run(checker, tuple(mode_args))
    assert after == before

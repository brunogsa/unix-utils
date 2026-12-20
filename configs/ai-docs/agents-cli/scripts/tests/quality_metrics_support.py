"""Temp-git-repo and measure-script helpers the quality-metrics
suites share.

Named without a `.test.py` or `test_` marker, so pytest
imports it and never collects it.
"""

import importlib.machinery
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import types
from contextlib import redirect_stderr, redirect_stdout
from functools import cache
from pathlib import Path
from unittest.mock import patch

import pytest

from python_cli import run_with_fresh_package
from shell_stub import write_shell_stub

SCRIPTS_DIR = Path(__file__).resolve().parent.parent
MEASURE_SCRIPT = SCRIPTS_DIR / "measure-quality-metrics.py"
SHIPPED_DECLARATION = SCRIPTS_DIR / "quality-metrics.yaml"

GIT_ENV = {
    **os.environ,
    "GIT_CONFIG_GLOBAL": "/dev/null",
    "GIT_CONFIG_NOSYSTEM": "1",
    "GIT_AUTHOR_NAME": "Fixture Author",
    "GIT_AUTHOR_EMAIL": "fixture.author@example.com",
    "GIT_COMMITTER_NAME": "Fixture Author",
    "GIT_COMMITTER_EMAIL": "fixture.author@example.com",
}


# A jest dying on an internal error: a stack trace, no report.
JEST_CRASH_STUB = """#!/bin/bash
echo "TypeError: Cannot read properties of undefined (reading 'config')" >&2
echo "    at Object.run (/repo/node_modules/jest-cli/build/run.js:31:18)" >&2
exit 1
"""


# 25 coverable lines, 23 run: 92% changed-line coverage.
CART_LCOV = "SF:src/cart.js\n" + "".join(
    f"DA:{line},{1 if line <= 23 else 0}\n" for line in range(1, 26)
) + "end_of_record\n"

# Writes an lcov report where it is told to, then fails the
# repo's own 95% threshold the way jest words it.
#
# A `--listTests` call lists no related spec and is no
# coverage attempt, so it logs nothing.
JEST_STUB = """#!/bin/bash
case " $* " in *" --listTests "*) exit 0;; esac
echo attempt >> "$ATTEMPT_LOG"
for argument in "$@"; do
  case "$argument" in
    --coverageDirectory=*) report_dir="${argument#--coverageDirectory=}";;
  esac
done
cp "$LCOV_FIXTURE" "$report_dir/lcov.info"
echo 'Jest: "global" coverage threshold for lines (95%) not met: 92%' >&2
exit 1
"""

# A c8 that passes yet writes no coverage report.
C8_NO_REPORT_STUB = """#!/bin/bash
exit 0
"""


def install_jest_reporting_cart_coverage(tmp_path, monkeypatch, lcov_text=CART_LCOV):
    lcov_fixture = tmp_path / "cart.lcov"
    lcov_fixture.write_text(lcov_text)
    monkeypatch.setenv("LCOV_FIXTURE", str(lcov_fixture))
    monkeypatch.setenv("ATTEMPT_LOG", str(tmp_path / "attempts.log"))
    install_stub_tool(tmp_path, monkeypatch, "jest", JEST_STUB)


def attempts_in(tmp_path):
    attempt_log = tmp_path / "attempts.log"
    return len(attempt_log.read_text().splitlines()) if attempt_log.exists() else 0


def attempt_timeouts_in(tmp_path):
    """The timeout, in seconds, each logged attempt was
    given."""
    attempt_log = tmp_path / "attempts.log"
    return [float(line.split("timeout=")[1]) for line in attempt_log.read_text().splitlines()]


def install_repo_tool_that_always_times_out(tmp_path, monkeypatch):
    """Make every repo coverage tool run end in a timeout.

    The run raises the timeout itself, so the outcome never
    depends on how long a stub takes to start under load. It
    logs one line in the attempt log per tool run, as a stub
    would, naming the timeout the run was given. Git calls pass
    through to the real runner.
    """
    from quality_metrics import tools

    def run_command(command, *args, timeout=None, **options):
        if command[0] == "git":
            return tools.run_command(command, *args, timeout=timeout, **options)
        with (tmp_path / "attempts.log").open("a") as attempt_log:
            attempt_log.write(f"attempt timeout={timeout}\n")
        assert timeout is not None
        raise subprocess.TimeoutExpired(command, timeout)

    monkeypatch.setattr("quality_metrics.sourcing.run_command", run_command)


# What the stubbed global collector reports: 2 of 2 lines run.
GLOBAL_COVERAGE_PERCENT = 100


def assert_fell_through_to_global(tmp_path, measured, source_entry, repo_attempts):
    """The repo tool failed, so the global collector measured
    once.

    `measured` is (coverage_run, records, global_calls); the
    repo tool ran `repo_attempts` times before the
    fall-through.
    """
    coverage_run, records, global_calls = measured
    assert coverage_run.sources == [source_entry]
    assert [record["value"] for record in records] == [GLOBAL_COVERAGE_PERCENT]
    assert attempts_in(tmp_path) == repo_attempts
    assert len(global_calls) == 1


def path_without_tool(tool_name, path=None):
    """`path` (default: the current PATH) with every directory
    that holds `tool_name` removed, so the tool is absent while
    the other tools on those directories stay reachable."""
    kept = [
        directory
        for directory in (path or os.environ["PATH"]).split(os.pathsep)
        if not (Path(directory) / tool_name).exists()
    ]
    return os.pathsep.join(kept)


def stubbed_env():
    """The environment a script subprocess needs to see stub
    tools.

    GIT_ENV froze its PATH at import, so a stub installed by
    `install_stub_tool` is only on os.environ's PATH.
    """
    return {**os.environ, **GIT_ENV, "PATH": os.environ["PATH"]}


class NothingDeferredToolMap:
    """A tool map whose batch has deferred no tool, for a test
    that needs a run to ask without a real repo to map."""

    def entry(self):
        return {"deferred": []}


def install_stub_tool(tmp_path, monkeypatch, name, script):
    """Put an executable `name` first on PATH, standing in for
    a real tool.
    """
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir(exist_ok=True)
    write_shell_stub(bin_dir / name, script)
    monkeypatch.setenv("PATH", f"{bin_dir}{os.pathsep}{os.environ['PATH']}")


def load_script(script_path, module_name):
    """A hyphen-named script as a module, so a test can call its
    functions.

    SCRIPTS_DIR must already be on sys.path for the script's
    own imports.
    """
    loader = importlib.machinery.SourceFileLoader(module_name, str(script_path))
    module = types.ModuleType(loader.name)
    module.__file__ = str(script_path)
    loader.exec_module(module)
    return module


def load_measure_script():
    return load_script(MEASURE_SCRIPT, "measure_quality_metrics")


def git(repo, *args):
    subprocess.run(
        ["git", "-c", "maintenance.auto=false", *args],
        cwd=repo, env=GIT_ENV, check=True, capture_output=True,
    )


@cache
def _empty_repo_seed(tmp_root):
    repo = Path(tempfile.mkdtemp(prefix="quality-metrics-empty-", dir=tmp_root))
    git(repo, "init", "--quiet", "--initial-branch=main", "--template=")
    return repo


@cache
def _committed_repo_seed(tmp_root, files):
    repo = Path(tempfile.mkdtemp(prefix="quality-metrics-repo-", dir=tmp_root))
    shutil.copytree(_empty_repo_seed(tmp_root), repo, dirs_exist_ok=True)
    for name, text in files:
        (repo / name).parent.mkdir(parents=True, exist_ok=True)
        (repo / name).write_text(text)
    commit_all(repo, "base")
    return repo


def make_repo(tmp_path, files):
    repo = tmp_path / "repo"
    seed = _committed_repo_seed(tmp_path.parent, tuple(files.items()))
    shutil.copytree(seed, repo)
    return repo


@cache
def _changed_repo_seed(tmp_root, files, changes, message, links):
    repo = Path(tempfile.mkdtemp(prefix="quality-metrics-changed-", dir=tmp_root))
    shutil.copytree(_committed_repo_seed(tmp_root, files), repo, dirs_exist_ok=True)
    base = head_of(repo)
    for name, text in changes:
        (repo / name).parent.mkdir(parents=True, exist_ok=True)
        (repo / name).write_text(text)
    for name, target in links:
        (repo / name).symlink_to(target)
    commit_all(repo, message)
    return repo, base


def make_changed_repo(tmp_path, files, changes, message, *, links=()):
    repo = tmp_path / "repo"
    seed, base = _changed_repo_seed(
        tmp_path.parent, tuple(files.items()), tuple(changes.items()), message, tuple(links),
    )
    shutil.copytree(seed, repo, symlinks=True)
    return repo, base


def commit_all(repo, message):
    git(repo, "add", "--all")
    git(repo, "commit", "--quiet", "-m", message)


def loose_main_commit(repo):
    git_dir = Path(repo) / ".git"
    head = git_dir / "HEAD"
    main_ref = git_dir / "refs" / "heads" / "main"
    try:
        has_git_override = any(
            name in GIT_ENV for name in ("GIT_DIR", "GIT_COMMON_DIR", "GIT_NAMESPACE", "GIT_WORK_TREE")
        )
        has_special_layout = any(
            path.is_symlink() or path.exists()
            for path in (git_dir / "commondir", git_dir / "packed-refs")
        )
        has_symlink = any(
            path.is_symlink()
            for path in (git_dir, head, git_dir / "refs", main_ref.parent, main_ref)
        )
        if has_git_override or has_special_layout or has_symlink:
            return None
        if not head.is_file() or not main_ref.is_file() or head.read_bytes() != b"ref: refs/heads/main\n":
            return None
        commit = main_ref.read_bytes()
        if re.fullmatch(rb"(?:[0-9a-f]{40}|[0-9a-f]{64})\n", commit):
            return commit[:-1].decode("ascii")
    except OSError:
        return None
    return None


def head_of(repo):
    commit = loose_main_commit(repo)
    if commit:
        return commit
    return subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=repo, env=GIT_ENV, check=True, capture_output=True, text=True
    ).stdout.strip()


# Zero floors make the measure script's real headroom gate read
# GO whatever this machine's load, so a busy machine can never
# stall or redden a test. They override any floor inherited from
# the shell; the gate's own logic is tested in-process.
ZERO_HEADROOM_FLOORS = {
    "HEADROOM_MIN_FREE_CPU_PCT": "0",
    "HEADROOM_MIN_FREE_MEM_MB": "0",
    "HEADROOM_MIN_FREE_DISK_MB": "0",
}


def measure_environment(env):
    child_env = {**(env or GIT_ENV), **ZERO_HEADROOM_FLOORS}
    if child_env.get("MUTANT_UNDER_TEST") == "stats":
        child_env.pop("MUTANT_UNDER_TEST")
    return child_env


def run_measure(repo, declaration_path, *arguments, env=None):
    return subprocess.run(
        [sys.executable, str(MEASURE_SCRIPT), *arguments, "--declaration", str(declaration_path)],
        cwd=repo, env=measure_environment(env), capture_output=True, text=True,
    )


def run_measure_in_process(repo, declaration_path, *arguments, env=None):
    return run_with_fresh_package(
        "quality_metrics", MEASURE_SCRIPT, *arguments, "--declaration", str(declaration_path),
        cwd=repo, env=measure_environment(env),
    )


COVERAGE_DECLARATION_TEXT = """\
excluded_paths: []
ignored_extensions: [.md]
per_unit: []
languages:
  js:
    extensions: [.js]
    metrics: [coverage]
  ts:
    extensions: [.ts]
    metrics: [coverage]
  python:
    extensions: [.py]
    metrics: [coverage]
"""


def coverage_records_of(tmp_path, target, coverage_run):
    """The coverage records `crap_coverage.measure` gives one
    target.

    Imports sit inside the function because a suite puts
    SCRIPTS_DIR on sys.path only after importing this module.
    """
    from quality_metrics import crap_coverage
    from quality_metrics.declaration import load_declaration

    declaration_path = tmp_path / "coverage-declaration.yaml"
    declaration_path.write_text(COVERAGE_DECLARATION_TEXT)
    return crap_coverage.measure(
        target, ["coverage"], load_declaration(declaration_path), coverage_run
    )


def coverage_run_for(repo, tmp_path, **options):
    """A CoverageRun whose tool map reads the repo's committed
    HEAD.

    Imports sit inside the function for the same reason as
    `coverage_records_of`.
    """
    from quality_metrics.collection import CoverageRun
    from quality_metrics.sourcing import lazy_tool_map_for
    from quality_metrics.tool_map import DETECTOR_RULES_PATH, load_detector_rules

    rules = load_detector_rules(DETECTOR_RULES_PATH)
    tool_map = lazy_tool_map_for(repo, rules, "session-5e8a17", tmp_path, base_ref="HEAD")
    options.setdefault("policy", generous_policy())
    return CoverageRun(repo, tool_map, **options)


# Every repo coverage run in a test needs a stubbed headroom
# check: the real gate starts through `uv`, which a test's stub
# uv replaces, and its verdict follows live machine load.


def headroom_policy():
    """A 0.5 s timeout, so a repo tool that never exits times
    out at once.

    Imports sit inside the function for the same reason as
    `coverage_records_of`.
    """
    from quality_metrics.failures import TimeoutPolicy

    return TimeoutPolicy(timeout_seconds=0.5, headroom_is_go=lambda: True)


def generous_policy():
    """A timeout a stub that exits at once never reaches: it
    only keeps a slow bash start under load from reading as a
    timeout.

    Imports sit inside the function for the same reason as
    `coverage_records_of`.
    """
    from quality_metrics.failures import TimeoutPolicy

    return TimeoutPolicy(timeout_seconds=60, headroom_is_go=lambda: True)


def install_global_collector(monkeypatch, calls, hits_by_file=None, error=None):
    """Stand in for the global coverage collector of every
    language.

    Records each call in `calls`; raises `error` when given,
    else reports `hits_by_file`.
    """
    from quality_metrics import collection

    def collector(repo_dir):
        calls.append(repo_dir)
        if error is not None:
            raise error
        return collection.CoverageResult(
            hits_by_file or {}, has_failed_tests=False
        )

    for language in ("js", "ts", "python"):
        monkeypatch.setitem(collection.COLLECTORS, language, collector)


PACKAGE_WITH_TEST_SCRIPT = '{"scripts": {"test": "jest"}}\n'

CART_SOURCE = (
    "function applyDiscount(total, rate) {\n"
    "  if (rate > 0) {\n"
    "    return total - total * rate;\n"
    "  }\n"
    "  return total;\n"
    "}\n"
)


def measure_cart_where_global_c8_writes_no_data(
    tmp_path, monkeypatch, extra_files, declaration_text
):
    """The script's result for src/cart.js with a c8 that
    writes no report.

    With a session id the script can ask, so the failed global
    collector raises an ask. `extra_files` may add the repo's
    jest.
    """
    repo = make_repo(tmp_path, {
        "package.json": PACKAGE_WITH_TEST_SCRIPT, "src/cart.js": CART_SOURCE, **extra_files,
    })
    install_stub_tool(tmp_path, monkeypatch, "c8", C8_NO_REPORT_STUB)
    declaration_path = tmp_path / "declaration.yaml"
    declaration_path.write_text(declaration_text)
    return run_measure(
        repo, declaration_path, "--files", "src/cart.js",
        "--session-id", "session-b2c41d", "--map-dir", str(tmp_path),
        env=stubbed_env(),
    )


def verdict_section(verdict, title_prefix):
    """The text of the `## <title_prefix>...` section, up to
    the next `## `.
    """
    match = re.search(
        rf"^## {re.escape(title_prefix)}.*?$(.*?)(?=^## |\Z)", verdict, re.M | re.S
    )
    assert match, f"no section starting with {title_prefix!r} in:\n{verdict}"
    return match.group(0)


def verdict_entry_headings(text):
    return re.findall(r"^### \d+\. .*$", text, re.M)


def verdict_record_bullets(text):
    """The unindented `- ` lines of `text`: one per raw record,
    its continuation lines indented under it.
    """
    return re.findall(r"^- .*$", text, re.M)


def measure_report(repo, declaration_path, *arguments, env=None):
    """The measure script's parsed JSON report; fails loudly on
    no output.
    """
    stdout, stderr = io.StringIO(), io.StringIO()
    with (
        pytest.MonkeyPatch.context() as scope,
        patch.dict(os.environ, measure_environment(env), clear=True),
        redirect_stdout(stdout),
        redirect_stderr(stderr),
    ):
        scope.chdir(repo)
        scope.syspath_prepend(str(SCRIPTS_DIR))
        from quality_metrics.executable_code import has_no_executable_code

        has_no_executable_code.cache_clear()
        try:
            load_measure_script().main([*arguments, "--declaration", str(declaration_path)])
        finally:
            has_no_executable_code.cache_clear()
    assert stdout.getvalue(), f"no output; stderr: {stderr.getvalue()}"
    return json.loads(stdout.getvalue())

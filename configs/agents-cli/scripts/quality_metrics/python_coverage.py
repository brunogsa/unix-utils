"""Python coverage: uv runs pytest under coverage, then combines
the per-process data files into the lcov report."""

import os
import re
import tempfile
from contextlib import contextmanager
from pathlib import Path

from quality_metrics.coverage_result import (
    NO_COVERAGE_DATA,
    CoverageResult,
    no_fresh_coverage,
    read_produced_lcov,
    report_start_ns,
)
from quality_metrics.python_test_deps import declared_test_dependency_args, pytest_command_for_tree
from quality_metrics.sourcing import PYTEST_NO_TESTS_EXIT
from quality_metrics.tools import PYTHON_MODULE_COMMAND, run_command

# pytest joins the ephemeral environment: `coverage run -m
# pytest` fails without it when the repo manages no environment.
#
# pyyaml joins it too: a repo's tests that import yaml fail
# collection without it. A fixed package is simpler than reading
# each repo's requirements and pyproject.
#
# pytest-xdist joins it so a repo whose pytest config passes
# `-n <N>` does not exit 4 with "unrecognized arguments: -n".
PYTHON_COVERAGE_WITH = [
    "uv", "run", "--with", "coverage", "--with", "pytest", "--with", "pyyaml",
    "--with", "pytest-xdist", "--",
    *PYTHON_MODULE_COMMAND, "coverage",
]
PYTHON_TEST_COMMAND = [*PYTHON_COVERAGE_WITH, "run", "-m", "pytest"]
PYTHON_COMBINE_COMMAND = [*PYTHON_COVERAGE_WITH, "combine"]

# `-i` skips a source file the data names that no longer exists,
# such as a script a test ran from a temp dir it then deleted;
# without it one such file fails the whole report
# (coverage.readthedocs.io/en/latest/cmd.html#cmd-lcov).
PYTHON_LCOV_COMMAND = [*PYTHON_COVERAGE_WITH, "lcov", "-i", "-o"]

# `patch = subprocess` measures Python subprocesses a test
# starts; `parallel` gives each process its own data file for
# `combine`
# (coverage.readthedocs.io/en/latest/subprocess.html).
#
# coverage.py reads one config file and `COVERAGE_RCFILE`
# replaces the repo's own, with no flag or env var for `patch`
# (coverage.readthedocs.io/en/latest/config.html).
#
# So this config applies only to a repo with no coverage config.
# A repo with its own keeps it and loses subprocess measurement.
PROCESS_COVERAGE_PATCHES = "subprocess" if os.name == "nt" else "subprocess, execv"
SUBPROCESS_COVERAGE_CONFIG = f"[run]\nparallel = True\npatch = {PROCESS_COVERAGE_PATCHES}\n"

# Files that only ever configure coverage, and the section
# marker that shows a shared file configures it too.
DEDICATED_COVERAGE_CONFIGS = [".coveragerc", ".coveragerc.toml"]
SHARED_COVERAGE_CONFIG_MARKERS = {
    "setup.cfg": "[coverage:",
    "tox.ini": "[coverage:",
    "pyproject.toml": "[tool.coverage",
}

UV_LOCKFILE = "uv.lock"

# Room for pytest's final count line plus at least two failing
# test ids, which run ~150 chars each under nested test folders.
FAILURE_REASON_MAX_CHARS = 600
USAGE_ERROR_MARKER = ": error: "

# pytest prints this section by default, since `-r` defaults to
# `fE` (docs.pytest.org/en/stable/how-to/output.html).
SHORT_SUMMARY_HEADING = re.compile(r"^=+ short test summary info =+$")
SECTION_RULE_CHAR = "="
FAILING_TEST_ENTRY = re.compile(r"^(?:FAILED|ERROR) (\S.*?)(?: - .*)?$")
FAILING_IDS_SEPARATOR = " | failing: "
NO_DATA_TO_COMBINE = "No data to combine"


def repo_has_coverage_config(repo_dir):
    """True when the repo declares its own coverage settings.

    A file that cannot be read counts as declaring them, so the
    repo's config wins on doubt and the run reports no more
    coverage than the repo's own settings allow.
    """
    repo_dir = Path(repo_dir)
    if any((repo_dir / name).exists() for name in DEDICATED_COVERAGE_CONFIGS):
        return True
    for name, marker in SHARED_COVERAGE_CONFIG_MARKERS.items():
        path = repo_dir / name
        if not path.exists():
            continue
        try:
            if marker in path.read_text():
                return True
        except (OSError, UnicodeDecodeError):
            return True
    return False


def _short_summary(stdout):
    """The final count line and the failing test ids of the
    last short test summary section in `stdout`, or None when
    it has no such section followed by a count line.

    The last section wins: a test that runs pytest itself can
    print a nested run's section in its captured output."""
    lines = [line.strip() for line in stdout.splitlines()]
    headings = [index for index, line in enumerate(lines) if SHORT_SUMMARY_HEADING.match(line)]
    if not headings:
        return None
    section = lines[headings[-1] + 1:]
    rules = [index for index, line in enumerate(section) if line.startswith(SECTION_RULE_CHAR)]
    if not rules:
        return None
    entries = [FAILING_TEST_ENTRY.match(line) for line in section[: rules[0]]]
    failing_ids = [entry.group(1) for entry in entries if entry]
    count_line = section[rules[0]].strip(f"{SECTION_RULE_CHAR} ")
    return count_line, list(dict.fromkeys(failing_ids))


def _listing_failing_ids(head, failing_ids, listed_count):
    left_out = len(failing_ids) - listed_count
    more = f" (+{left_out} more)" if left_out else ""
    return f"{head}{FAILING_IDS_SEPARATOR}{', '.join(failing_ids[:listed_count])}{more}"


def _with_failing_ids(head, failing_ids):
    """`head` plus as many whole failing test ids as fit in
    FAILURE_REASON_MAX_CHARS, with a count of the ones left
    out; a lone id too long to fit is cut, never dropped."""
    if not failing_ids:
        return head
    listings = [
        _listing_failing_ids(head, failing_ids, count) for count in range(len(failing_ids), 0, -1)
    ]
    fitting = [listing for listing in listings if len(listing) <= FAILURE_REASON_MAX_CHARS]
    return (fitting or listings[-1:])[0]


def _pytest_exit_reason(test_run):
    """The exit code plus what made the run red: the usage
    error, else the short summary's count line and failing
    test ids, else the last output line, as for a crash.

    A pytest usage error carries an `error:` line, followed by
    context lines and coverage warnings."""
    head = f"pytest exited {test_run.returncode}: "
    lines = (test_run.stderr.strip() or test_run.stdout.strip()).splitlines()
    usage_errors = [line for line in lines if USAGE_ERROR_MARKER in line]
    summary = _short_summary(test_run.stdout)
    if usage_errors or summary is None:
        return head + (usage_errors[:1] or lines[-1:] or [""])[0].strip()
    count_line, failing_ids = summary
    return _with_failing_ids(head + count_line, failing_ids)


def _red_build_naming_pytest_exit(test_run):
    """A red build that says why the run went red, so a
    pessimistic 0 explains itself."""
    return CoverageResult(
        hits_by_file={}, has_failed_tests=True,
        failure_reason=_pytest_exit_reason(test_run)[:FAILURE_REASON_MAX_CHARS],
    )


def _failed_report_step(step, step_run):
    """A result naming the coverage step that exited non-zero
    and its last stderr line, so a failed report step reads as
    a failure with a reason, never as silent no-data."""
    stderr_lines = step_run.stderr.strip().splitlines()
    reason = f"coverage {step} exited {step_run.returncode}: {stderr_lines[-1].strip() if stderr_lines else ''}"
    return CoverageResult(
        hits_by_file={}, has_failed_tests=False,
        failure_reason=reason[:FAILURE_REASON_MAX_CHARS],
    )


def _with_declared_test_deps(command, repo_dir):
    """The command plus the repo's declared test dependencies,
    added ahead of uv's `--`; unchanged when it has none."""
    separator = command.index("--")
    extra = declared_test_dependency_args(repo_dir)
    return [*command[:separator], *extra, *command[separator:]]


def _lcov_report_of_measured_run(*, repo_dir, env, report_file):
    """Combine the run's data files and read the lcov report,
    or name the coverage step that exited non-zero."""
    combine_run = run_command(PYTHON_COMBINE_COMMAND, cwd=repo_dir, env=env)
    if combine_run.returncode != 0:
        if NO_DATA_TO_COMBINE in combine_run.stdout + combine_run.stderr:
            # Nothing was measured, e.g. all omitted.
            raise no_fresh_coverage(repo_dir)
        return _failed_report_step("combine", combine_run)
    started_ns = report_start_ns(report_file)
    report_run = run_command(
        [*PYTHON_LCOV_COMMAND, str(report_file)], cwd=repo_dir, env=env
    )
    if report_run.returncode != 0:
        return _failed_report_step("lcov", report_run)
    return read_produced_lcov(lcov_file=report_file, repo_dir=repo_dir, started_ns=started_ns)


@contextmanager
def _uv_lockfile_left_as_found(repo_dir):
    """Restore the repo's `uv.lock` after the run, or remove it
    when the repo had none.

    In a uv project `uv run` writes or relocks `uv.lock`. On a
    checkout that would leave an untracked or edited file
    behind.
    """
    lockfile = Path(repo_dir) / UV_LOCKFILE
    original = lockfile.read_bytes() if lockfile.exists() else None
    try:
        yield
    finally:
        if original is None:
            lockfile.unlink(missing_ok=True)
        else:
            lockfile.write_bytes(original)


def collect_python(repo_dir):
    with _uv_lockfile_left_as_found(repo_dir), tempfile.TemporaryDirectory() as data_dir:
        data_file_outside_repo = Path(data_dir) / ".coverage"

        # No bytecode: a checkout that does not ignore
        # __pycache__ would gain untracked files.
        env = {
            **os.environ,
            "COVERAGE_FILE": str(data_file_outside_repo),
            "PYTHONDONTWRITEBYTECODE": "1",
        }
        if repo_has_coverage_config(repo_dir):
            # An inherited rc file would override it.
            env.pop("COVERAGE_RCFILE", None)
        else:
            config_file = Path(data_dir) / "coveragerc"
            config_file.write_text(SUBPROCESS_COVERAGE_CONFIG)
            env["COVERAGE_RCFILE"] = str(config_file)
        command = _with_declared_test_deps(PYTHON_TEST_COMMAND, repo_dir)
        test_run = run_command(
            pytest_command_for_tree(repo_dir, command),
            cwd=repo_dir, env=env,
        )
        if test_run.returncode == PYTEST_NO_TESTS_EXIT:
            return NO_COVERAGE_DATA
        if test_run.returncode != 0:
            return _red_build_naming_pytest_exit(test_run)
        return _lcov_report_of_measured_run(
            repo_dir=repo_dir, env=env, report_file=Path(data_dir) / "lcov.info"
        )

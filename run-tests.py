#!/usr/bin/env python3
# run-tests.py - Run every test suite in this repo.
#
# Usage:
#   ./run-tests.py
#   ./run-tests.py <path>...
#   ./run-tests.py [<path>...] -- <pytest-flag>...
#
# With paths, only the named suites run: a test-*.sh file as
# a bash suite, a *.test.js file as `node --test <path>`, and
# .py files together as one pytest entry. The headroom gate,
# report and log replay are the same as a full run.
#
# Arguments after `--` go to the pytest entry, before its
# paths. With paths but no .py file among them, they are
# refused, so a flag is never silently dropped.
#
# Exit codes:
#   0 - every suite passed
#   1 - a suite failed, or a named path or flag is unusable
#   2 - gate NO-GO for 5 min, unmeasurable or missing; no run
#
# Three legs run here: the bash suites, the node:test
# suites, and the repo-root pytest.ini's python suites.
#
# They share one process because a separate pytest command
# is one nothing enforces, so this script's own exit code
# would silently lie about whether the repo is green.
#
# Why this exists:
#   Four separate bash test trees have no other
#   enumerator, so a suite would run only when someone
#   remembered it by name.
#
#   The hooks tree was the sharpest case: ten gate
#   suites, zero callers, so a regression in any Stop
#   hook would have shipped silently.
#
# Discovery is by glob, never by an enumerated list:
#   a runner that needs each new suite registered
#   reproduces the exact failure it exists to fix.
#
# Every suite runs even after one fails, because a
# runner that stops at the first failure hides the
# other 36.

import fnmatch
import glob
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from collections import deque
from dataclasses import dataclass, field

IGNORED_PATH_FILTER = os.path.join(
    os.path.dirname(os.path.abspath(__file__)),
    "configs/ai-docs/agents-cli/scripts/filter-git-ignored.py",
)

BASH_SUITE_GLOBS = (
    "configs/ai-docs/agents-cli/tests/test-*.sh",
    "configs/ai-docs/agents-cli/scripts/tests/test-*.sh",
    "configs/ai-docs/agents-cli/hooks/tests/test-*.sh",
    "configs/ai-docs/agents-cli/skills/*/scripts/tests/test-*.sh",
    "configs/ai-docs/agents-cli/tools/*/tests/test-*.sh",
    "configs/ai-docs/agents-cli/scripts/*/tests/test-*.sh",
)

# node:test suites run as one more leg, globbed over the
# same four trees as the bash suites, so a new node suite
# anywhere a bash suite can live needs no registration
# step either.
NODE_SUITE_GLOBS = (
    "configs/ai-docs/agents-cli/tests/*.test.js",
    "configs/ai-docs/agents-cli/scripts/tests/*.test.js",
    "configs/ai-docs/agents-cli/hooks/tests/*.test.js",
    "configs/ai-docs/agents-cli/skills/*/scripts/tests/*.test.js",
    "configs/ai-docs/agents-cli/tools/*/tests/*.test.js",
    "configs/ai-docs/agents-cli/scripts/*/tests/*.test.js",
)

# What a path argument may name, one kind per runner.
BASH_SUITE_FILENAME_PATTERN = "test-*.sh"
NODE_SUITE_SUFFIX = ".test.js"
PYTHON_SUITE_SUFFIX = ".py"

# Run serially, the suites averaged 0.55 of this machine's
# 12 cores (182 s CPU over 333 s wall-clock), so four at a
# time cuts the wall time and still leaves the human most
# of the machine.
MAX_CONCURRENT_SUITES = 4
POLL_INTERVAL_SECONDS = 0.05

# Ctrl-C reaches the suites along with the runner, so they
# get this long to exit on their own before a SIGTERM, and a
# SIGTERM gets as long again before SIGKILL.
STOP_GRACE_SECONDS = 2

EXIT_STATUS_BY_STOP_SIGNAL = {signal.SIGINT: 130, signal.SIGTERM: 143}

# Without this flag, one uncollectable file aborts the whole
# pytest run and no other python test runs. The collection
# error still fails the entry, so it never reads as a pass.
PYTEST_COMMAND = ["pytest", "--continue-on-collection-errors"]
PYTEST_FLAGS_SEPARATOR = "--"

# pytest's closing line, e.g. `=== 1 failed, 2 passed, 1
# skipped in 0.03s ===`, or the same without the `=` frame
# under `-q`. Only the last match in a log is the run's own.
PYTEST_SUMMARY_LINE = re.compile(
    r"^=*\s*((?:\d+ \w+(?:, )?)+|no tests ran) in \d+(?:\.\d+)?s\b",
    re.MULTILINE,
)
PYTEST_OUTCOME_COUNT = re.compile(r"(\d+) (passed|failed|skipped|errors?)\b")
PYTEST_REPORTED_OUTCOMES = ("passed", "failed", "skipped", "errors")
PYTEST_NO_SUMMARY_LINE = "pytest: no test summary found in its log"

# pytest's short test summary names each failed test and
# each test or file that errored, one per line. Ids are read
# only after its header, because captured output earlier in
# the log can hold another run's FAILED lines.
PYTEST_SHORT_SUMMARY_HEADER = " short test summary info "
PYTEST_FAILED_ID_LINE = re.compile(r"^(FAILED|ERROR) (.+?)(?: - .*)?$", re.MULTILINE)
PYTEST_ID_LABELS = {"FAILED": "failed", "ERROR": "error"}

LAUNCH_PRIORITY = {"pytest": 0, "node": 1}
LAUNCH_PRIORITY_DEFAULT = 2

HEADROOM_GATE_RELATIVE_PATH = "configs/ai-docs/agents-cli/scripts/check-machine-headroom.py"
HEADROOM_WAIT_SECONDS = 300

# The gate itself failed to run, not a verdict it reported.
GATE_UNAVAILABLE_STATUS = 2
GATE_NOT_EXECUTABLE_STATUS = 126


def write_stdout_bytes(data):
    # Flushing first keeps the bytes in order with the
    # text lines printed before them.
    sys.stdout.flush()
    sys.stdout.buffer.write(data)
    sys.stdout.buffer.flush()


@dataclass
class StopRequest:
    """The first INT or TERM the runner received; every wait
    loop checks it.

    The handler only records and never raises. A raising
    handler can fire inside Popen after the fork and lose the
    child, and a second signal could abort the stop sequence
    itself.
    """

    signum: signal.Signals | None = None

    def record(self, signum, _frame):
        if self.signum is None:
            self.signum = signal.Signals(signum)

    def install(self):
        for signum in EXIT_STATUS_BY_STOP_SIGNAL:
            # An inherited ignore stays: a shell without job
            # control starts a background job with INT
            # ignored, so a Ctrl-C meant for the foreground
            # job spares it.
            if signal.getsignal(signum) != signal.SIG_IGN:
                signal.signal(signum, self.record)

    def get_exit_status(self):
        return None if self.signum is None else EXIT_STATUS_BY_STOP_SIGNAL[self.signum]


def wait_for_exit(processes, seconds):
    """Poll until every process has exited or seconds pass;
    return those still running."""
    deadline = time.monotonic() + seconds
    running = [process for process in processes if process.poll() is None]
    while running and time.monotonic() < deadline:
        time.sleep(POLL_INTERVAL_SECONDS)
        running = [process for process in running if process.poll() is None]
    return running


def stop_processes(processes, stop_signal):
    """Stop the runner's own child processes, escalating to
    SIGKILL; reap every one."""

    # Ctrl-C already reached them through the terminal's
    # process group; a TERM sent to the runner alone did not.
    if stop_signal == signal.SIGINT:
        processes = wait_for_exit(processes, STOP_GRACE_SECONDS)
    for process in processes:
        process.terminate()
    kill_and_reap(wait_for_exit(processes, STOP_GRACE_SECONDS))


def run_headroom_gate(headroom_gate, stop_request):
    """Return (exit status, stdout bytes) of the gate; stderr
    passes through.

    stdin comes from /dev/null for the same reason every
    suite's does: the caller's stdin may never close, so a
    gate that reads it would hang the run before any suite
    starts.
    """
    if not os.access(headroom_gate, os.X_OK):
        return GATE_UNAVAILABLE_STATUS, b""
    try:
        gate = subprocess.Popen(
            [headroom_gate, "--wait", str(HEADROOM_WAIT_SECONDS)],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
        )
    except OSError as error:
        print(f"run-tests.py: {headroom_gate}: {error.strerror}", file=sys.stderr, flush=True)
        return GATE_NOT_EXECUTABLE_STATUS, b""

    # A short timeout, so a stop is noticed while the gate
    # still runs; a retried communicate() loses no output.
    while stop_request.signum is None:
        try:
            stdout, _ = gate.communicate(timeout=POLL_INTERVAL_SECONDS)
            return gate.returncode, stdout
        except subprocess.TimeoutExpired:
            pass

    # Its pipe is never read to EOF here: a child the gate
    # started could hold it open and hang the stop.
    stop_processes([gate], stop_request.signum)
    return gate.returncode, b""


def refuse_to_run(headroom_gate, gate_stdout):
    # Trailing newlines are stripped as shell command
    # substitution does, so the line reprints with one.
    gate_line = gate_stdout.rstrip(b"\n")
    if gate_line:
        write_stdout_bytes(gate_line + b"\n")
    print(
        f"run-tests.py: machine headroom check failed ({headroom_gate}) "
        "- the suites did NOT run",
        file=sys.stderr,
        flush=True,
    )
    return GATE_UNAVAILABLE_STATUS


@dataclass
class Tally:
    """Shared by every leg, so all report through the same
    counters, PASS/FAIL line, and failure-replay list rather
    than near-identical bookkeeping blocks drifting apart."""

    pass_count: int = 0
    failures: list = field(default_factory=list)
    pytest_log_files: list = field(default_factory=list)

    def record(self, entry, passed):
        if passed:
            self.pass_count += 1
        else:
            self.failures.append((entry.suite, entry.log_file))
        if entry.command[0] == PYTEST_COMMAND[0]:
            self.pytest_log_files.append(entry.log_file)
        print(f"{'PASS' if passed else 'FAIL'}  {entry.suite}", flush=True)


@dataclass(frozen=True)
class Entry:
    suite: str
    command: list
    log_file: str


def launch_into_log(command, log_file):
    """Start command with stdin from /dev/null, output to
    log_file.

    Return the started process, or None when the launch
    itself failed, with the reason written to the log.

    The caller's stdin may never close (a Claude Bash tool
    socket), so any stray stdin read inside a suite would
    hang this run indefinitely.
    A missing executable fails loudly in the log instead of
    reading as a pass: skipping it would reopen the gap this
    fold-in closes.
    The child holds its own copy of the log, so the parent's
    copy closes on return and open descriptors never pile up
    across entries.
    """
    with open(log_file, "wb") as log:
        if shutil.which(command[0]) is None:
            log.write(f"{command[0]}: command not found\n".encode())
            return None
        try:
            return subprocess.Popen(
                command,
                stdin=subprocess.DEVNULL,
                stdout=log,
                stderr=subprocess.STDOUT,
            )
        except OSError as error:
            log.write(f"{command[0]}: {error.strerror}\n".encode())
            return None


def get_launch_order(entries):
    # pytest and node were the two longest entries in the
    # profile (61 s and 25 s), so starting them first keeps
    # them from becoming the tail of the run. sorted() is
    # stable, so bash suites keep their discovery order.
    return sorted(
        range(len(entries)),
        key=lambda index: LAUNCH_PRIORITY.get(entries[index].command[0], LAUNCH_PRIORITY_DEFAULT),
    )


def collect_finished(running, passed_by_index):
    for index, process in list(running.items()):
        returncode = process.poll()
        if returncode is not None:
            passed_by_index[index] = returncode == 0
            del running[index]


def kill_and_reap(processes):
    for process in processes:
        process.kill()
    for process in processes:
        process.wait()


def launch_pending(entries, pending, running, passed_by_index, stop_request):
    while pending and len(running) < MAX_CONCURRENT_SUITES and stop_request.signum is None:
        index = pending.popleft()
        process = launch_into_log(entries[index].command, entries[index].log_file)
        if process is None:
            passed_by_index[index] = False
        else:
            running[index] = process


def run_entries(entries, tally, stop_request):
    """Run entries MAX_CONCURRENT_SUITES at a time; report
    them in list order.

    The main thread is the only launcher, and it waits by
    polling rather than blocking in worker threads: Python
    runs signal handlers only in the main thread, so a worker
    freed by a suite that Ctrl-C killed could launch the next
    suite before the handler ran. Polling here leaves no such
    window.
    """
    pending = deque(get_launch_order(entries))
    running = {}
    passed_by_index = {}
    next_to_report = 0
    try:
        while (pending or running) and stop_request.signum is None:
            launch_pending(entries, pending, running, passed_by_index, stop_request)

            collect_finished(running, passed_by_index)

            # A line prints once its entry and every earlier one
            # have finished, so output matches a serial run.
            while next_to_report in passed_by_index:
                tally.record(entries[next_to_report], passed_by_index[next_to_report])
                next_to_report += 1

            if running:
                time.sleep(POLL_INTERVAL_SECONDS)

        if stop_request.signum is not None:
            stop_processes(list(running.values()), stop_request.signum)
            running.clear()
    finally:
        # Any exception still leaves no suite outliving the
        # run that started it.
        kill_and_reap(list(running.values()))


def discover_suites(patterns):
    # sorted() because glob returns directory order where
    # a shell sorts. The isfile guard drops an unmatched
    # glob's literal text, so zero matches is an empty
    # leg, not a failure.
    for pattern in patterns:
        matches = [match for match in sorted(glob.glob(pattern)) if os.path.isfile(match)]
        yield from drop_ignored_paths(matches)


def drop_ignored_paths(paths):
    # No repo tool may collect a suite inside an ignored
    # folder, so the shared filter script drops those.
    #
    # A crashed filter keeps every path, so a broken filter
    # never hides a suite.
    if not paths:
        return paths
    result = subprocess.run(
        [sys.executable, IGNORED_PATH_FILTER],
        input="\n".join(paths),
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        print(
            f"ignored-path filter failed, keeping every suite: {result.stderr.strip()}",
            file=sys.stderr,
        )
        return paths
    return result.stdout.splitlines()


def get_unusable_path_reason(path):
    if not os.path.isfile(path):
        return "no such file"
    filename = os.path.basename(path)
    if not (
        is_bash_suite_path(path) or filename.endswith((NODE_SUITE_SUFFIX, PYTHON_SUITE_SUFFIX))
    ):
        return (
            f"not a suite: expected {BASH_SUITE_FILENAME_PATTERN}, "
            f"*{NODE_SUITE_SUFFIX} or *{PYTHON_SUITE_SUFFIX}"
        )
    return None


def report_unusable_paths(given_paths, relative_paths, repo_root):
    """Print each unusable path to stderr; return whether any
    was."""
    found_unusable = False
    for given, relative in zip(given_paths, relative_paths):
        reason = get_unusable_path_reason(os.path.join(repo_root, relative))
        if reason:
            print(f"run-tests.py: {given}: {reason}", file=sys.stderr, flush=True)
            found_unusable = True
    return found_unusable


def is_bash_suite_path(path):
    return fnmatch.fnmatch(os.path.basename(path), BASH_SUITE_FILENAME_PATTERN)


def split_pytest_flags(args):
    """Return (paths, pytest flags): the arguments before and
    after the first `--`."""
    if PYTEST_FLAGS_SEPARATOR not in args:
        return args, []
    separator = args.index(PYTEST_FLAGS_SEPARATOR)
    return args[:separator], args[separator + 1:]


def get_named_entries(paths, pytest_flags):
    """Return one (suite, command) pair per named bash or node
    file, then one pytest pair over every named python
    file."""
    entries = []
    python_paths = []
    for path in paths:
        if is_bash_suite_path(path):
            entries.append((path, ["bash", path]))
        elif path.endswith(NODE_SUITE_SUFFIX):
            entries.append((path, ["node", "--test", path]))
        else:
            python_paths.append(path)
    if python_paths:
        entries.append(("pytest", [*PYTEST_COMMAND, *pytest_flags, *python_paths]))
    return entries


def run_all_suites(log_dir, stop_request, named_paths, pytest_flags):
    tally = Tally()
    if named_paths:
        return run_suite_entries(
            get_named_entries(named_paths, pytest_flags), log_dir, tally, stop_request
        )
    entries = [(suite, ["bash", suite]) for suite in discover_suites(BASH_SUITE_GLOBS)]

    # One entry per node file, unlike the single pytest
    # entry below: pytest.ini is itself the discovery
    # mechanism, while here the glob is.
    #
    # So each FAIL line names a path a human re-runs
    # verbatim as `node --test <path>`.
    entries += [
        (suite, ["node", "--test", suite]) for suite in discover_suites(NODE_SUITE_GLOBS)
    ]

    # pytest.ini at the repo root collects every python
    # suite from one bare `pytest` invocation, so it runs
    # as one more suite and its failures replay like a
    # bash suite's.
    entries.append(("pytest", [*PYTEST_COMMAND, *pytest_flags]))
    return run_suite_entries(entries, log_dir, tally, stop_request)


def run_suite_entries(entries, log_dir, tally, stop_request):
    # Named by index, not by the suite path: two trees can
    # hold a suite of the same name, and flattening the path
    # would collide their logs.
    run_entries(
        [
            Entry(suite, command, os.path.join(log_dir, f"{index}.log"))
            for index, (suite, command) in enumerate(entries, start=1)
        ],
        tally,
        stop_request,
    )
    return tally


def replay_failures(tally):
    # A bare FAIL line names the suite but not the
    # assertion, forcing a second run by hand to learn
    # what broke. Replaying each failing log closes that.
    for suite, log_file in tally.failures:
        print(f"\n===== {suite} =====", flush=True)
        with open(log_file, "rb") as log:
            write_stdout_bytes(log.read())

    print_pytest_test_counts(tally)
    print(f"\n{tally.pass_count} passed, {len(tally.failures)} failed", flush=True)


def print_pytest_test_counts(tally):
    if tally.pytest_log_files:
        print(flush=True)
    for log_file in tally.pytest_log_files:
        print("\n".join(get_pytest_report_lines(log_file)), flush=True)


def get_pytest_report_lines(log_file):
    with open(log_file, "rb") as log:
        text = log.read().decode(errors="replace")
    summaries = PYTEST_SUMMARY_LINE.findall(text)
    if not summaries:
        return [PYTEST_NO_SUMMARY_LINE]
    return [get_pytest_count_line(summaries[-1]), *get_pytest_failed_id_lines(text)]


def get_pytest_count_line(summary):
    counts = dict.fromkeys(PYTEST_REPORTED_OUTCOMES, 0)
    for count, outcome in PYTEST_OUTCOME_COUNT.findall(summary):
        counts["errors" if outcome.startswith("error") else outcome] = int(count)
    count_text = ", ".join(f"{counts[outcome]} {outcome}" for outcome in PYTEST_REPORTED_OUTCOMES)
    return f"pytest: {count_text}"


def get_pytest_failed_id_lines(text):
    _, has_short_summary, short_summary = text.rpartition(PYTEST_SHORT_SUMMARY_HEADER)
    if not has_short_summary:
        return []
    return [
        f"pytest {PYTEST_ID_LABELS[kind]}: {test_id}"
        for kind, test_id in PYTEST_FAILED_ID_LINE.findall(short_summary)
    ]


def main():
    stop_request = StopRequest()
    stop_request.install()

    # Anchored on this script's own directory, not the
    # caller's, so the globs resolve the same from any
    # subdirectory. Not resolved through symlinks.
    repo_root = os.path.dirname(os.path.abspath(__file__))

    # Path arguments are the caller's, so they resolve against
    # the caller's directory before the chdir below, then name
    # each suite relative to the repo root.
    given_paths, pytest_flags = split_pytest_flags(sys.argv[1:])
    named_paths = [os.path.relpath(os.path.abspath(path), repo_root) for path in given_paths]
    if report_unusable_paths(given_paths, named_paths, repo_root):
        return 1
    if pytest_flags and named_paths and not any(
        path.endswith(PYTHON_SUITE_SUFFIX) for path in named_paths
    ):
        print("run-tests.py: pytest flags given, but no .py suite is named", file=sys.stderr, flush=True)
        return 1
    os.chdir(repo_root)

    # Pre-flight headroom gate, not a lock.
    #
    # Five sessions sharing this checkout once launched five
    # concurrent runs, the oldest 7m54s in, and starved each
    # other for CPU.
    #
    # A profile of one full serial run later showed it averaged
    # only 0.55 of a core (182s CPU over 333s wall-clock on a
    # 12-core machine) - light runs weren't the cause, the
    # sessions' own separate load was.
    #
    # Four suites at a time raise a run to about two cores,
    # still light on its own.
    #
    # A gate that refuses to start on an already-busy machine
    # addresses that without serializing every run behind a
    # lock two callers might not need at all.
    #
    # Known gap: check-machine-headroom.py samples CPU busy
    # percent over 1 second, plus RAM free percent. Two runs
    # launched in the same instant can both read GO before
    # either has loaded the machine.
    #
    # Only concurrency *correctness* - never letting two runs
    # execute their suites at the same time - would need a
    # lock back. This gate only protects a machine that is
    # already under load when a run starts.
    headroom_gate = os.path.join(repo_root, HEADROOM_GATE_RELATIVE_PATH)
    gate_status, gate_stdout = run_headroom_gate(headroom_gate, stop_request)
    stop_status = stop_request.get_exit_status()
    if stop_status is not None:
        return stop_status
    if gate_status != 0:
        return refuse_to_run(headroom_gate, gate_stdout)

    # The temp dir is removed on every exit path: INT and
    # TERM only record a stop, so a stopped run still
    # unwinds through the context manager.
    with tempfile.TemporaryDirectory() as log_dir:
        tally = run_all_suites(log_dir, stop_request, named_paths, pytest_flags)
        if stop_request.signum is None:
            replay_failures(tally)

    stop_status = stop_request.get_exit_status()
    if stop_status is not None:
        return stop_status
    return 1 if tally.failures else 0


if __name__ == "__main__":
    sys.exit(main())

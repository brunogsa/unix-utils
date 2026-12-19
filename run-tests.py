#!/usr/bin/env python3

import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass

POLL_INTERVAL_SECONDS = 0.05
STOP_GRACE_SECONDS = 2
EXIT_STATUS_BY_STOP_SIGNAL = {signal.SIGINT: 130, signal.SIGTERM: 143}
PYTEST_COMMAND = ["pytest", "--continue-on-collection-errors"]
PYTEST_FLAGS_SEPARATOR = "--"
PYTEST_SELECTION_FLAGS = ("-k", "-m")
PYTEST_EXCLUSION_FLAGS = ("--ignore", "--ignore-glob", "--deselect", "--lf", "--last-failed")
FULL_SUITE_LIMIT_SECONDS = 120

PYTEST_SUMMARY_LINE = re.compile(
    r"^=*\s*((?:\d+ \w+(?:, )?)+|no tests ran) in \d+(?:\.\d+)?s\b",
    re.MULTILINE,
)
PYTEST_OUTCOME_COUNT = re.compile(r"(\d+) (passed|failed|skipped|errors?)\b")
PYTEST_REPORTED_OUTCOMES = ("passed", "failed", "skipped", "errors")
PYTEST_NO_SUMMARY_LINE = "pytest: no test summary found in its log"
PYTEST_SHORT_SUMMARY_HEADER = " short test summary info "
PYTEST_FAILED_ID_LINE = re.compile(r"^(FAILED|ERROR) (.+?)(?: - .*)?$", re.MULTILINE)
PYTEST_ID_LABELS = {"FAILED": "failed", "ERROR": "error"}

HEADROOM_GATE_RELATIVE_PATH = "configs/ai-docs/agents-cli/scripts/check-machine-headroom.py"
HEADROOM_WAIT_SECONDS = 300
GATE_UNAVAILABLE_STATUS = 2


def write_stdout_bytes(data):
    sys.stdout.flush()
    sys.stdout.buffer.write(data)
    sys.stdout.buffer.flush()


@dataclass
class StopRequest:
    signum: signal.Signals | None = None

    def record(self, signum, _frame):
        if self.signum is None:
            self.signum = signal.Signals(signum)

    def install(self):
        for signum in EXIT_STATUS_BY_STOP_SIGNAL:
            if signal.getsignal(signum) != signal.SIG_IGN:
                signal.signal(signum, self.record)

    def get_exit_status(self):
        return None if self.signum is None else EXIT_STATUS_BY_STOP_SIGNAL[self.signum]


def child_exited(process, seconds):
    try:
        process.wait(timeout=seconds)
    except subprocess.TimeoutExpired:
        return False
    return True


def stop_child(process, stop_signal):
    if stop_signal == signal.SIGINT and child_exited(process, STOP_GRACE_SECONDS):
        return
    process.terminate()
    if not child_exited(process, STOP_GRACE_SECONDS):
        process.kill()
        process.wait()


def run_headroom_gate(headroom_gate, stop_request):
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
        return GATE_UNAVAILABLE_STATUS, b""

    while stop_request.signum is None:
        try:
            stdout, _ = gate.communicate(timeout=POLL_INTERVAL_SECONDS)
            return gate.returncode, stdout
        except subprocess.TimeoutExpired:
            pass

    stop_child(gate, stop_request.signum)
    return gate.returncode, b""


def refuse_to_run(headroom_gate, gate_stdout):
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


def launch_pytest(command, log):
    executable = command[0]
    if shutil.which(executable) is None:
        log.write(f"{executable}: command not found\n".encode())
        return None
    try:
        return subprocess.Popen(
            command,
            stdin=subprocess.DEVNULL,
            stdout=log,
            stderr=subprocess.STDOUT,
        )
    except OSError as error:
        log.write(f"{executable}: {error.strerror}\n".encode())
        return None


def wait_for_pytest(process, stop_request):
    try:
        while stop_request.signum is None:
            if child_exited(process, POLL_INTERVAL_SECONDS):
                return process.returncode == 0
        stop_child(process, stop_request.signum)
        return False
    finally:
        if process.poll() is None:
            process.kill()
            process.wait()


def run_pytest(command, stop_request):
    if stop_request.signum is not None:
        return False, b""
    with tempfile.TemporaryFile() as log:
        process = launch_pytest(command, log)
        passed = process is not None and wait_for_pytest(process, stop_request)
        if stop_request.signum is not None:
            return False, b""
        log.seek(0)
        return passed, log.read()


def get_unusable_path_reason(path):
    if not os.path.isfile(path):
        return "no such file"
    if not path.endswith(".py"):
        return "expected a Python suite file ending in .py"
    return None


def report_unusable_paths(given_paths):
    found_unusable = False
    for path in given_paths:
        reason = get_unusable_path_reason(path)
        if reason:
            print(f"run-tests.py: {path}: {reason}", file=sys.stderr, flush=True)
            found_unusable = True
    return found_unusable


def split_pytest_flags(args):
    if PYTEST_FLAGS_SEPARATOR not in args:
        return args, []
    separator = args.index(PYTEST_FLAGS_SEPARATOR)
    return args[:separator], args[separator + 1:]


def is_full_suite(named_paths, pytest_flags):
    if named_paths:
        return False
    expressions = {}
    arguments = iter(pytest_flags)
    for flag in arguments:
        if flag == PYTEST_FLAGS_SEPARATOR:
            break
        if flag.partition("=")[0] in PYTEST_EXCLUSION_FLAGS:
            return False
        if flag.startswith(PYTEST_SELECTION_FLAGS):
            option, value = flag[:2], flag[2:]
            expressions[option] = value.removeprefix("=") if value else next(arguments, "")
    return not any(value.strip() for value in expressions.values())


def report_pytest(passed, log):
    print("PASS  pytest" if passed else "FAIL  pytest", flush=True)
    if not passed:
        print("\n===== pytest =====", flush=True)
        write_stdout_bytes(log)
    print(flush=True)
    print("\n".join(get_pytest_report_lines(log.decode(errors="replace"))), flush=True)
    print("\n1 passed, 0 failed" if passed else "\n0 passed, 1 failed", flush=True)


def get_pytest_report_lines(text):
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

    repo_root = os.path.dirname(os.path.abspath(__file__))
    given_paths, pytest_flags = split_pytest_flags(sys.argv[1:])
    if report_unusable_paths(given_paths):
        return 1
    named_paths = [os.path.relpath(path, repo_root) for path in given_paths]
    os.chdir(repo_root)

    headroom_gate = os.path.join(repo_root, HEADROOM_GATE_RELATIVE_PATH)
    gate_status, gate_stdout = run_headroom_gate(headroom_gate, stop_request)
    stop_status = stop_request.get_exit_status()
    if stop_status is not None:
        return stop_status
    if gate_status != 0:
        return refuse_to_run(headroom_gate, gate_stdout)

    started_at = time.monotonic()
    passed, log = run_pytest([*PYTEST_COMMAND, *pytest_flags, *named_paths], stop_request)
    elapsed = time.monotonic() - started_at
    stop_status = stop_request.get_exit_status()
    if stop_status is not None:
        return stop_status
    if is_full_suite(named_paths, pytest_flags) and elapsed >= FULL_SUITE_LIMIT_SECONDS:
        print(f"Full suite took {elapsed:.3f}s; must finish in under {FULL_SUITE_LIMIT_SECONDS}s")
        passed = False
    report_pytest(passed, log)
    stop_status = stop_request.get_exit_status()
    if stop_status is not None:
        return stop_status
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())

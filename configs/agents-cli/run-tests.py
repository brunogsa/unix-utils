#!/usr/bin/env python3

import json
import os
import re
import shlex
import shutil
import signal
import subprocess
import sys
import tempfile
from contextlib import ExitStack
from dataclasses import dataclass
from pathlib import Path

POLL_INTERVAL_SECONDS = 0.05
STOP_GRACE_SECONDS = 2
EXIT_STATUS_BY_STOP_SIGNAL: dict[int, int] = {signal.SIGINT: 130, signal.SIGTERM: 143}
PYTEST_COMMAND = ["pytest", "--continue-on-collection-errors", "--durations=5", "--durations-min=4"]
PYTEST_FLAGS_SEPARATOR = "--"
NODE_SEPARATOR = "::"
SELECTION_ERROR = 4
PYTEST_XDIST_COUNTS = re.compile(r"^(\d+) workers? \[(\d+) items?\]\s*$", re.MULTILINE)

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
PYTEST_SLOW_PHASES = re.compile(
    r"^=+ slowest (?:\d+ )?durations =+\n"
    r"((?:\d+\.\d+s +(?:setup|call|teardown) +.+\n)*)",
    re.MULTILINE,
)

HEADROOM_GATE_RELATIVE_PATH = "scripts/check-machine-headroom.py"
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
    command = [headroom_gate, "--wait", str(HEADROOM_WAIT_SECONDS)]
    return run_gate(command, stop_request=stop_request)


def run_gate(command, *, stop_request):
    try:
        gate = subprocess.Popen(
            command,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
        )
    except OSError as error:
        print(f"run-tests.py: {command[0]}: {error.strerror}", file=sys.stderr, flush=True)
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


def ini_override(option, *, arguments):
    if option in ("-o", "--override-ini"):
        return next(arguments, "")
    if option.startswith("--override-ini="):
        return option.partition("=")[2]
    if option.startswith("-o"):
        return option[2:].removeprefix("=")
    return ""


def pytest_admission_options(command):
    options = [*shlex.split(os.environ.get("PYTEST_ADDOPTS", "")), *command[1:]]
    arguments = iter(options)
    addopts = ""
    for option in arguments:
        if option == "--":
            break
        yield option
        override = ini_override(option, arguments=arguments)
        if override.startswith("addopts="):
            addopts = override.partition("=")[2]
    yield from shlex.split(addopts)


def guarded_pytest_entrypoint(executable):
    with open(executable, "rb") as launcher:
        shebang = os.fsdecode(launcher.readline(1024)).strip()
    interpreter = shlex.split(shebang[2:]) if shebang.startswith("#!") else []
    if interpreter[:1] == ["/usr/bin/env"]:
        interpreter = interpreter[1:]
    if not interpreter or not re.fullmatch(r"python[\d.]*", os.path.basename(interpreter[0])):
        raise ValueError(f"Worker admission requires a Python pytest launcher at {executable}")
    entrypoint = Path(__file__).resolve().parent / "lib/machine/admitted_pytest.py"
    return [*interpreter, str(entrypoint)]


def launch_pytest(command, log, *, report=None):
    for option in pytest_admission_options(command):
        if option.partition("=")[0] in ("--noconftest", "--confcutdir"):
            raise ValueError(f"{option} can disable pytest worker admission")
    executable = command[0]
    launcher = shutil.which(executable)
    if launcher is None:
        log.write(f"{executable}: command not found\n".encode())
        return None
    try:
        with ExitStack() as leases:
            descriptors = worker_descriptors()
            if report is not None:
                option, descriptor = report
                descriptors = (*descriptors, descriptor)
                command = [executable, option, str(descriptor), *command[1:]]
            if report is not None or os.path.isfile("conftest.py"):
                command = [*guarded_pytest_entrypoint(launcher), *command[1:]]
            elif not descriptors and needs_serial_slot(command):
                descriptors = reserve_serial(leases)
            return subprocess.Popen(
                command,
                pass_fds=descriptors,
                stdin=subprocess.DEVNULL,
                stdout=log,
                stderr=subprocess.STDOUT,
            )
    except OSError as error:
        log.write(f"{executable}: {error.strerror}\n".encode())
        return None


def capacity_module():
    from importlib import import_module

    root = os.path.dirname(os.path.realpath(__file__))
    sys.path.insert(0, os.path.join(root, "lib"))
    return import_module("machine.machine_capacity")


def worker_descriptors():
    claims = os.environ.get("UNIX_UTILS_WORKER_SLOTS")
    if claims is not None:
        capacity = capacity_module()
        capacity.task_slots(capacity.slot_directory(), capacity.worker_budget())
    return ()


def needs_serial_slot(command):
    return not any(arg in ("--collect-only", "--co") for arg in command)


def reserve_serial(leases):
    capacity = capacity_module()
    request = capacity.CpuRequest(count=1, offer=capacity.worker_budget())
    _, descriptors = capacity.admit(leases=leases, request=request, waits=capacity.WaitTimes())
    return descriptors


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


def run_pytest(command, stop_request, *, report=None):
    if stop_request.signum is not None:
        return False, b""
    with tempfile.TemporaryFile() as log:
        try:
            process = launch_pytest(command, log, report=report)
        except (ValueError, OSError) as error:
            print(f"Capacity held. {error}", file=sys.stderr)
            return False, b""
        passed = process is not None and wait_for_pytest(process, stop_request)
        if stop_request.signum is not None:
            return False, b""
        log.seek(0)
        return passed, log.read()


def get_requested_nodes(*, named_paths, selectors):
    if not any(selectors):
        return []
    nodes = [path + selector for path, selector in zip(named_paths, selectors)]
    for node, selector in zip(nodes, selectors):
        if not selector.removeprefix(NODE_SEPARATOR).strip() or selector.endswith(NODE_SEPARATOR):
            raise ValueError(f"Expected an exact pytest node ID for {node}")
    if len(set(nodes)) != len(nodes):
        raise ValueError("Each pytest node ID must be requested once")
    return nodes


def run_named_tests(*, command, stop_request, requested):
    if not requested and not os.path.isfile("conftest.py"):
        passed, log = run_pytest(command, stop_request)
        return int(not passed), log, None
    option = "--case-report-fd" if requested else "--phase-report-fd"
    with tempfile.TemporaryFile() as cases:
        passed, log = run_pytest(command, stop_request, report=(option, cases.fileno()))
        cases.seek(0)
        result = json.loads(cases.read() or b"{}")
    phases = "".join(
        f"{duration:.2f}s {when:<8} {node}\n" for duration, when, node in result.get("slow_phases", [])
    )
    if requested and not exact_cases_ran(requested=requested, reports=result.get("cases", [])):
        return SELECTION_ERROR, log, phases
    return int(not passed), log, phases


def exact_cases_ran(*, requested, reports):
    executed = [node for node, ran in reports if ran]
    for node in executed:
        print(f"pytest case: {node}", flush=True)
    if sorted(executed) != sorted(requested) or len(reports) != len(executed):
        print("Expected each requested pytest case to run exactly once.", file=sys.stderr)
        return False
    return True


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


def slow_phases_from_log(text):
    tables = PYTEST_SLOW_PHASES.findall(text)
    if not tables:
        return ""
    rows = tables[-1].splitlines(keepends=True)
    return "".join(row for row in rows[:5] if float(row.partition("s")[0]) >= 4)


def report_pytest(passed, log, *, phases=None):
    if passed:
        for line in log.splitlines():
            if line.startswith(b"CAPACITY "):
                print(line.decode(errors="replace"), file=sys.stderr)
    print("PASS  pytest" if passed else "FAIL  pytest", flush=True)
    if not passed:
        print("\n===== pytest =====", flush=True)
        write_stdout_bytes(log)
    print(flush=True)
    text = log.decode(errors="replace")
    print("\n".join(get_pytest_report_lines(text)), flush=True)
    if phases is None:
        phases = slow_phases_from_log(text)
    if phases:
        if passed:
            print(phases, end="")
        print("Slow test warning: optimize setup or simplify slow tests while preserving coverage.", flush=True)
    print("\n1 passed, 0 failed" if passed else "\n0 passed, 1 failed", flush=True)


def get_pytest_report_lines(text):
    lines = []
    workers = PYTEST_XDIST_COUNTS.findall(text)
    if workers:
        count, items = workers[-1]
        lines.append(f"xdist: {count} workers, {items} items")
    summaries = PYTEST_SUMMARY_LINE.findall(text)
    if not summaries:
        return [*lines, PYTEST_NO_SUMMARY_LINE]
    return [*lines, get_pytest_count_line(summaries[-1]), *get_pytest_failed_id_lines(text)]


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
    targets, pytest_flags = split_pytest_flags(sys.argv[1:])
    given_paths = [target.partition(NODE_SEPARATOR)[0] for target in targets]
    selectors = [target[len(path):] for target, path in zip(targets, given_paths)]
    if report_unusable_paths(given_paths):
        return SELECTION_ERROR if any(selectors) else 1
    named_paths = [os.path.relpath(path, repo_root) for path in given_paths]
    try:
        requested = get_requested_nodes(named_paths=named_paths, selectors=selectors)
    except ValueError as error:
        print(f"run-tests.py: {error}", file=sys.stderr)
        return SELECTION_ERROR
    os.chdir(repo_root)

    headroom_gate = os.path.join(repo_root, HEADROOM_GATE_RELATIVE_PATH)
    gate_status, gate_stdout = run_headroom_gate(headroom_gate, stop_request)
    stop_status = stop_request.get_exit_status()
    if stop_status is not None:
        return stop_status
    if -gate_status in EXIT_STATUS_BY_STOP_SIGNAL:
        return EXIT_STATUS_BY_STOP_SIGNAL[-gate_status]
    if gate_status != 0:
        return refuse_to_run(headroom_gate, gate_stdout)

    readiness = Path(repo_root) / "scripts/check-test-readiness.py"
    command = [sys.executable, "-B", readiness, "--", *named_paths]
    status, output = run_gate(command, stop_request=stop_request)
    if stop_request.signum is not None:
        return stop_request.get_exit_status()
    if status:
        write_stdout_bytes(output)
        return EXIT_STATUS_BY_STOP_SIGNAL.get(-status, 1)

    command = [*PYTEST_COMMAND, *pytest_flags, *(requested or named_paths)]
    status, log, phases = run_named_tests(command=command, stop_request=stop_request, requested=requested)
    stop_status = stop_request.get_exit_status()
    if stop_status is not None:
        return stop_status
    report_pytest(status == 0, log, phases=phases)
    stop_status = stop_request.get_exit_status()
    if stop_status is not None:
        return stop_status
    return status


if __name__ == "__main__":
    sys.exit(main())

import errno
import importlib.util
import io
import signal
import subprocess
import sys
import time
from pathlib import Path
from typing import NamedTuple

import pytest


@pytest.fixture
def runner(monkeypatch):
    script = Path(__file__).resolve().parents[1] / "run-tests.py"
    spec = importlib.util.spec_from_file_location("run-tests", script)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, spec.name, module)
    spec.loader.exec_module(module)
    return module


def make_executable(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.touch()
    path.chmod(0o755)


class FinishedChild:
    def __init__(self, returncode, stdout=b""):
        self.returncode = returncode
        self.stdout = stdout

    def communicate(self, *, timeout):
        return self.stdout, None

    def wait(self, *, timeout=None):
        return self.returncode

    def poll(self):
        return self.returncode


class StoppingChild:
    def __init__(self, responds_to_interrupt=False, responds_to_terminate=False):
        self.can_exit = responds_to_interrupt
        self.responds_to_terminate = responds_to_terminate
        self.returncode = None
        self.actions = []

    def wait(self, *, timeout=None):
        self.actions.append(("wait", timeout))
        if not self.can_exit:
            assert timeout is not None, "an unbounded wait would leave the runner stuck"
            raise subprocess.TimeoutExpired("pytest", timeout)
        self.returncode = -signal.SIGTERM
        return self.returncode

    def poll(self):
        return self.returncode

    def terminate(self):
        self.actions.append(("terminate",))
        self.can_exit = self.responds_to_terminate

    def kill(self):
        self.actions.append(("kill",))
        self.can_exit = True


class InterruptingGate(StoppingChild):
    def __init__(self, request):
        super().__init__(responds_to_interrupt=True)
        self.request = request

    def communicate(self, *, timeout):
        self.request.record(signal.SIGINT, None)
        raise subprocess.TimeoutExpired("headroom", timeout)


class InterruptingPytest(StoppingChild):
    def __init__(self, request):
        super().__init__(responds_to_terminate=True)
        self.request = request

    def wait(self, *, timeout=None):
        if not self.can_exit:
            self.request.record(signal.SIGTERM, None)
        return super().wait(timeout=timeout)


class RunnerOutcome(NamedTuple):
    gate_status: int
    pytest_status: int
    exit_status: int
    result_line: str
    parent_signal: int | None = None


@pytest.mark.parametrize(
    "outcome",
    [
        RunnerOutcome(gate_status=0, pytest_status=0, exit_status=0, result_line="PASS  pytest"),
        RunnerOutcome(gate_status=0, pytest_status=1, exit_status=1, result_line="FAIL  pytest"),
        RunnerOutcome(gate_status=1, pytest_status=0, exit_status=2, result_line="HEADROOM=NO-GO"),
        RunnerOutcome(gate_status=-signal.SIGINT, pytest_status=0, exit_status=130, result_line=""),
        RunnerOutcome(gate_status=-signal.SIGTERM, pytest_status=0, exit_status=143, result_line=""),
        RunnerOutcome(
            gate_status=-signal.SIGTERM, pytest_status=0, exit_status=130, result_line="",
            parent_signal=signal.SIGINT,
        ),
    ],
    ids=[
        "suite-passes", "suite-fails", "gate-refuses",
        "gate-interrupted", "gate-terminated", "parent-interrupt-takes-precedence",
    ],
)
def test_main_reports_the_gate_and_suite_outcomes(
    runner, monkeypatch, capsys, tmp_path, outcome: RunnerOutcome,
):
    gate = tmp_path / "scripts/check-machine-headroom.py"
    fake_pytest = tmp_path / "bin" / "pytest"
    make_executable(gate)
    make_executable(fake_pytest)
    (gate.parent / "check-test-readiness.py").touch()
    calls = []

    monkeypatch.setattr(runner, "worker_descriptors", lambda: (7, 8))

    def launch(command, *, stdin, stdout, stderr=None, pass_fds=None):
        if gate.parent / "check-test-readiness.py" in command:
            return FinishedChild(0)
        calls.append(command)
        assert stdin == subprocess.DEVNULL
        if command[0] == str(gate):
            assert pass_fds is None
            assert stdout == subprocess.PIPE
            if outcome.parent_signal is not None:
                signal.raise_signal(outcome.parent_signal)
            return FinishedChild(outcome.gate_status, b"HEADROOM=NO-GO\n")
        assert pass_fds == (7, 8)
        assert stderr == subprocess.STDOUT
        stdout.write(b"sandbox pytest log\n")
        return FinishedChild(outcome.pytest_status)

    monkeypatch.setattr(runner.subprocess, "Popen", launch)
    suite = tmp_path / "suites" / "test_invoice.py"
    suite.parent.mkdir()
    suite.touch()
    entrypoint = str(tmp_path / "run-tests.py")
    monkeypatch.setattr(runner, "__file__", entrypoint)
    monkeypatch.setattr(sys, "argv", [entrypoint, suite.name, "--", "-x"])
    monkeypatch.setenv("PATH", str(fake_pytest.parent))
    monkeypatch.chdir(suite.parent)
    handlers = {signum: signal.getsignal(signum) for signum in (signal.SIGINT, signal.SIGTERM)}

    try:
        actual_status = runner.main()
    finally:
        for signum, handler in handlers.items():
            signal.signal(signum, handler)

    output = capsys.readouterr()
    assert actual_status == outcome.exit_status
    assert calls[0] == [str(gate), "--wait", "300"]
    if outcome.gate_status < 0:
        assert output.out == ""
        assert output.err == ""
        assert len(calls) == 1
    elif outcome.gate_status:
        assert outcome.result_line in output.out.splitlines()
        assert "the suites did NOT run" in output.err
        assert len(calls) == 1
    else:
        assert outcome.result_line in output.out.splitlines()
        assert calls[1:] == [[
            "pytest", "--continue-on-collection-errors", "--durations=5", "--durations-min=4",
            "-x", "suites/test_invoice.py",
        ]]
    if outcome.pytest_status:
        assert output.out == (
            "FAIL  pytest\n\n===== pytest =====\nsandbox pytest log\n\n"
            "pytest: no test summary found in its log\n\n0 passed, 1 failed\n"
        )
    elif not outcome.gate_status:
        assert output.out == "PASS  pytest\n\npytest: no test summary found in its log\n\n1 passed, 0 failed\n"


@pytest.fixture
def timed_main(runner, monkeypatch, tmp_path, capsys):
    gate = tmp_path / "scripts/check-machine-headroom.py"
    make_executable(gate)
    (gate.parent / "check-test-readiness.py").touch()
    fake_pytest = tmp_path / "bin" / "pytest"
    make_executable(fake_pytest)
    suite = tmp_path / "test_invoice.py"
    suite.touch()
    entrypoint = str(tmp_path / "run-tests.py")
    monkeypatch.setattr(runner, "__file__", entrypoint)
    monkeypatch.setenv("PATH", str(fake_pytest.parent))
    monkeypatch.chdir(tmp_path)

    def run(*, args, elapsed, gate_wait=0, pytest_status=0, stop_signal=None):
        now = 1000.0

        def advance(seconds):
            nonlocal now
            now += seconds

        class TimedChild(FinishedChild):
            def communicate(self, *, timeout):
                advance(gate_wait)
                return super().communicate(timeout=timeout)

            def wait(self, *, timeout=None):
                advance(elapsed)
                if stop_signal is not None:
                    signal.raise_signal(stop_signal)
                return super().wait(timeout=timeout)

        monkeypatch.setattr(runner, "worker_descriptors", lambda: (9,))

        def launch(command, *, stdin, stdout, stderr=None, pass_fds=None):
            if gate.parent / "check-test-readiness.py" in command:
                return FinishedChild(0)
            if command[0] == str(gate):
                assert pass_fds is None
                return TimedChild(0)
            assert pass_fds == (9,)
            if pytest_status == pytest.ExitCode.USAGE_ERROR:
                stdout.write(b"ERROR: usage error: argument -k: expected one argument\n")
            elif pytest_status:
                stdout.write(b"==== short test summary info ====\n"
                             b"FAILED test_invoice.py::test_total - AssertionError\n"
                             b"==== 1 failed in 0.25s ====\n")
            else:
                stdout.write(b"==== 1 passed in 0.25s ====\n")
            return TimedChild(pytest_status)

        monkeypatch.setattr(runner.subprocess, "Popen", launch)
        monkeypatch.setattr(sys, "argv", [entrypoint, *args])
        handlers = {signum: signal.getsignal(signum) for signum in (signal.SIGINT, signal.SIGTERM)}
        try:
            with monkeypatch.context() as patch:
                patch.setattr(time, "monotonic", lambda: now)
                patch.setattr(time, "perf_counter", lambda: now)
                status = runner.main()
        finally:
            for signum, handler in handlers.items():
                signal.signal(signum, handler)
        return status, capsys.readouterr()

    return run


@pytest.mark.parametrize(
    "args, elapsed",
    [
        ([], 120),
        (["--", "-q"], 121.5),
        (["--", "-k", ""], 121),
        (["--", "-m", ""], 121),
        (["--", "-k", "deadline", "-k", ""], 121),
        (["--", "-kdeadline", "-k", ""], 121),
        (["--", "-k="], 121),
        (["--", "--", "-k"], 121),
    ],
    ids=[
        "exact-limit", "reporting-flags-over-limit", "empty-keyword", "empty-marker", "cleared-keyword",
        "cleared-attached-keyword", "empty-keyword-assignment", "flag-looking-filename",
    ],
)
def test_successful_full_suite_passes_even_at_or_above_two_minutes(timed_main, args, elapsed):
    status, output = timed_main(args=args, elapsed=elapsed)

    assert status == 0
    assert "PASS  pytest" in output.out
    assert output.err == ""


def test_full_suite_under_two_minutes_passes_even_after_headroom_wait(timed_main):
    status, output = timed_main(args=[], elapsed=119.5, gate_wait=200)

    assert status == 0
    assert "PASS  pytest" in output.out


def test_named_suite_passes_after_two_minutes(timed_main):
    status, output = timed_main(args=["test_invoice.py", "--", "-q"], elapsed=121.5)

    assert status == 0
    assert "PASS  pytest" in output.out


@pytest.mark.parametrize(
    "selector",
    [
        ["-k", "deadline"],
        ["-kdeadline"],
        ["-kx"],
        ["-m", "marker"],
        ["-mmarker"],
        ["--ignore=tests"],
        ["--ignore", "tests"],
        ["--ignore-glob=*_slow.py"],
        ["--deselect=tests/test_invoice.py::test_total"],
        ["--lf"],
    ],
    ids=[
        "keyword", "attached-keyword", "single-character-keyword", "marker", "attached-marker",
        "ignore-equals", "ignore-separated", "ignore-glob", "deselect", "last-failed",
    ],
)
def test_filtered_run_passes_after_two_minutes(timed_main, selector):
    status, output = timed_main(args=["--", *selector], elapsed=121)

    assert status == 0
    assert "PASS  pytest" in output.out


def test_sigterm_during_long_pytest_run_exits_without_reporting(timed_main):
    status, output = timed_main(args=[], elapsed=121, stop_signal=signal.SIGTERM)

    assert status == 143
    assert output.out == ""
    assert output.err == ""


@pytest.mark.parametrize("elapsed", [119.5, 121.5], ids=["under-limit", "over-limit"])
def test_full_suite_preserves_pytest_failures_regardless_of_duration(timed_main, elapsed):
    status, output = timed_main(args=[], elapsed=elapsed, pytest_status=1)

    assert status == 1
    assert "FAIL  pytest" in output.out
    assert "pytest failed: test_invoice.py::test_total" in output.out


def test_missing_keyword_argument_preserves_pytest_usage_error(timed_main):
    status, output = timed_main(args=["--", "-k"], elapsed=1, pytest_status=pytest.ExitCode.USAGE_ERROR)

    assert status == 1
    assert "FAIL  pytest" in output.out
    assert "ERROR: usage error: argument -k: expected one argument" in output.out


def test_path_rejection_reports_missing_and_non_python_suites(runner, tmp_path, capsys):
    existing = tmp_path / "test_invoice.py"
    wrong_type = tmp_path / "test_invoice.sh"
    missing = tmp_path / "test_payments.py"
    existing.touch()
    wrong_type.touch()

    assert runner.report_unusable_paths([str(existing), str(missing), str(wrong_type)])
    assert capsys.readouterr().err.splitlines() == [
        f"run-tests.py: {missing}: no such file",
        f"run-tests.py: {wrong_type}: expected a Python suite file ending in .py",
    ]


def test_report_keeps_raw_failures_and_parses_counts_from_a_log_with_invalid_utf8(runner, capsysbinary):
    log = (
        b"Assertion details: \xff\n"
        b"==== short test summary info ====\n"
        b"FAILED tests/test_invoice.py::test_total - AssertionError\n"
        b"==== 1 failed in 0.25s ====\n"
    )

    runner.report_pytest(False, log)

    assert capsysbinary.readouterr().out == (
        b"FAIL  pytest\n\n===== pytest =====\n"
        + log
        + b"\npytest: 0 passed, 1 failed, 0 skipped, 0 errors\n"
        b"pytest failed: tests/test_invoice.py::test_total\n\n0 passed, 1 failed\n"
    )


def test_failed_report_publishes_final_counts_and_ids_to_redirected_stdout(runner, monkeypatch):
    log = (
        b"FAILED nested_test.py::test_previous_run\n"
        b"9 failed in 1.00s\n"
        b"==== short test summary info ====\n"
        b"FAILED tests/test_invoice.py::test_total - AssertionError\n"
        b"ERROR tests/test_missing.py - ImportError\n"
        b"==== 1 failed, 2 passed, 1 skipped, 1 error in 0.25s ====\n"
    )

    with io.BytesIO() as destination, io.TextIOWrapper(destination, encoding="utf-8") as stdout:
        with monkeypatch.context() as patch:
            patch.setattr(sys, "stdout", stdout)
            runner.report_pytest(False, log)
        published = destination.getvalue()

    assert published == (
        b"FAIL  pytest\n\n===== pytest =====\n"
        + log
        + b"\npytest: 2 passed, 1 failed, 1 skipped, 1 errors\n"
        b"pytest failed: tests/test_invoice.py::test_total\n"
        b"pytest error: tests/test_missing.py\n"
        b"\n0 passed, 1 failed\n"
    )


class TestNestedDurations:
    def test_passing_run_reports_only_its_own_slow_phase_after_nested_output(self, runner, capsys):
        log = (
            "==================================== PASSES ====================================\n"
            "______________________________ test_outer ______________________________\n"
            "----------------------------- Captured stdout call -----------------------------\n"
            "============================= slowest 5 durations ==============================\n"
            "9.00s call     test_inner.py::test_nested\n"
            "============================== 1 passed in 9.01s ===============================\n"
            "============================= slowest 5 durations ==============================\n"
            "6.00s call     test_outer.py::test_outer\n"
            "\n(2 durations < 4s hidden.)\n"
            "============================== 1 passed in 6.01s ===============================\n"
        )

        runner.report_pytest(True, log.encode())

        output = capsys.readouterr().out
        assert "9.00s" not in output
        assert "test_inner.py::test_nested" not in output
        assert "6.00s call     test_outer.py::test_outer" in output
        assert "Slow test warning:" in output
        assert "preserving coverage" in output
        assert "pytest: 1 passed, 0 failed, 0 skipped, 0 errors" in output
        assert output.endswith("1 passed, 0 failed\n")

    def test_fast_failing_run_replays_nested_output_without_slow_test_advice(self, runner, capsysbinary):
        log = (
            b"=================================== FAILURES ===================================\n"
            b"______________________________ test_outer ______________________________\n"
            b"E       assert 2 == 3\n"
            b"----------------------------- Captured stdout call -----------------------------\n"
            b"============================= slowest 5 durations ==============================\n"
            b"9.00s call     test_inner.py::test_nested\n"
            b"============================== 1 passed in 9.01s ===============================\n"
            b"============================= slowest 5 durations ==============================\n"
            b"\n(3 durations < 4s hidden.)\n"
            b"=========================== short test summary info ============================\n"
            b"FAILED test_outer.py::test_outer - assert 2 == 3\n"
            b"============================== 1 failed in 0.04s ===============================\n"
        )

        runner.report_pytest(False, log)

        assert capsysbinary.readouterr().out == (
            b"FAIL  pytest\n\n===== pytest =====\n"
            + log
            + b"\npytest: 0 passed, 1 failed, 0 skipped, 0 errors\n"
            b"pytest failed: test_outer.py::test_outer\n\n0 passed, 1 failed\n"
        )


def test_passed_report_shows_skips_without_printing_the_raw_log(runner, capsys):
    runner.report_pytest(True, b"collected 5 items\n==== 4 passed, 1 skipped in 0.21s ====\n")

    assert capsys.readouterr().out.splitlines() == [
        "PASS  pytest",
        "",
        "pytest: 4 passed, 0 failed, 1 skipped, 0 errors",
        "",
        "1 passed, 0 failed",
    ]


@pytest.mark.parametrize("workers", [1, 9])
def test_report_prints_actual_worker_and_collected_item_counts(runner, capsys, workers):
    label = "worker" if workers == 1 else "workers"
    log = f"{workers} {label} [17 items]\n==== 17 passed in 0.21s ====\n"

    runner.report_pytest(True, log.encode())

    assert f"xdist: {workers} workers, 17 items" in capsys.readouterr().out.splitlines()


def test_stop_request_keeps_the_status_of_the_first_signal(runner):
    request = runner.StopRequest()
    assert request.get_exit_status() is None

    request.record(signal.SIGTERM, None)
    request.record(signal.SIGINT, None)

    assert request.get_exit_status() == 143


@pytest.mark.parametrize(
    ("stop_signal", "responds_to_interrupt", "responds_to_terminate", "expected_actions"),
    [
        (signal.SIGINT, True, False, [("wait", 2)]),
        (signal.SIGINT, False, True, [("wait", 2), ("terminate",), ("wait", 2)]),
        (signal.SIGTERM, False, False, [("terminate",), ("wait", 2), ("kill",), ("wait", None)]),
    ],
    ids=["interrupt-grace", "interrupt-escalates", "terminate-escalates"],
)
def test_interrupted_pytest_is_reaped_with_bounded_grace(
    runner, stop_signal, responds_to_interrupt, responds_to_terminate, expected_actions
):
    child = StoppingChild(responds_to_interrupt, responds_to_terminate)
    request = runner.StopRequest()
    request.record(stop_signal, None)

    assert runner.wait_for_pytest(child, request) is False
    assert child.actions == expected_actions
    assert child.poll() is not None


def test_stop_request_leaves_inherited_ignored_signals_alone(runner):
    request = runner.StopRequest()
    previous_interrupt = signal.signal(signal.SIGINT, signal.SIG_IGN)
    previous_terminate = signal.signal(signal.SIGTERM, signal.SIG_DFL)
    try:
        request.install()
        assert signal.getsignal(signal.SIGINT) == signal.SIG_IGN
        assert signal.getsignal(signal.SIGTERM) == request.record
    finally:
        signal.signal(signal.SIGINT, previous_interrupt)
        signal.signal(signal.SIGTERM, previous_terminate)


def test_interrupt_during_gate_wait_reaps_the_gate_after_grace(runner, tmp_path, monkeypatch):
    gate = tmp_path / "headroom"
    make_executable(gate)
    request = runner.StopRequest()
    child = InterruptingGate(request)
    monkeypatch.setattr(runner.subprocess, "Popen", lambda *args, **kwargs: child)

    assert runner.run_headroom_gate(str(gate), request) == (-signal.SIGTERM, b"")
    assert request.get_exit_status() == 130
    assert child.actions == [("wait", 2)]
    assert child.poll() is not None


def test_gate_launch_failure_reports_the_reason_without_a_headroom_result(runner, tmp_path, monkeypatch, capsys):
    gate = tmp_path / "headroom"
    make_executable(gate)

    def deny_launch(command, *, stdin, stdout):
        assert command[0] == str(gate)
        raise PermissionError(errno.EACCES, "Permission denied")

    monkeypatch.setattr(runner.subprocess, "Popen", deny_launch)

    assert runner.run_headroom_gate(str(gate), runner.StopRequest()) == (2, b"")
    output = capsys.readouterr()
    assert output.out == ""
    assert output.err == f"run-tests.py: {gate}: Permission denied\n"


@pytest.mark.parametrize("diagnostic", [b"\nHEADROOM=NO-GO  ", b"HEADROOM=NO-GO reason X"])
def test_gate_refusal_preserves_the_diagnostic_bytes(runner, capsysbinary, diagnostic):
    status = runner.refuse_to_run("headroom", diagnostic + b"\n\n")

    assert status == 2
    output = capsysbinary.readouterr()
    assert output.out == diagnostic + b"\n"
    assert b"the suites did NOT run" in output.err


@pytest.mark.parametrize("executable_exists", [False, True], ids=["missing", "launch-error"])
def test_failed_pytest_launch_records_its_reason(runner, monkeypatch, executable_exists):
    if not executable_exists:
        monkeypatch.setattr(runner.shutil, "which", lambda command: None)

    def deny_launch(*args, **kwargs):
        raise PermissionError(errno.EACCES, "Permission denied")

    monkeypatch.setattr(runner.subprocess, "Popen", deny_launch)
    log = io.BytesIO()

    assert runner.launch_pytest(["pytest"], log) is None
    reason = b"Permission denied" if executable_exists else b"command not found"
    assert log.getvalue() == b"pytest: " + reason + b"\n"


def test_pytest_does_not_launch_after_a_stop_request(runner, monkeypatch):
    request = runner.StopRequest()
    request.record(signal.SIGINT, None)
    monkeypatch.setattr(runner.shutil, "which", lambda command: pytest.fail("pytest must not launch after a stop"))

    assert runner.run_pytest(["pytest"], request) == (False, b"")


def test_stop_during_pytest_wait_reaps_child_and_discards_partial_log(runner, monkeypatch):
    request = runner.StopRequest()
    child = InterruptingPytest(request)
    monkeypatch.setattr(runner, "worker_descriptors", lambda: (10,))

    def launch(command, *, stdin, stdout, stderr, pass_fds):
        assert pass_fds == (10,)
        stdout.write(b"partial pytest output")
        return child

    monkeypatch.setattr(runner.subprocess, "Popen", launch)

    assert runner.run_pytest(["pytest"], request) == (False, b"")
    assert request.get_exit_status() == 143
    assert child.actions == [("wait", 0.05), ("terminate",), ("wait", 2)]
    assert child.poll() is not None

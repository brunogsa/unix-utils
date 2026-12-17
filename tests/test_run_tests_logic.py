import importlib.util
import io
import signal
import subprocess
import sys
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


class RunnerOutcome(NamedTuple):
    gate_status: int
    pytest_status: int
    exit_status: int
    result_line: str


@pytest.mark.parametrize(
    "outcome",
    [
        RunnerOutcome(gate_status=0, pytest_status=0, exit_status=0, result_line="PASS  pytest"),
        RunnerOutcome(gate_status=0, pytest_status=1, exit_status=1, result_line="FAIL  pytest"),
        RunnerOutcome(gate_status=1, pytest_status=0, exit_status=2, result_line="HEADROOM=NO-GO"),
    ],
    ids=["suite-passes", "suite-fails", "gate-refuses"],
)
def test_main_reports_the_gate_and_suite_outcomes(
    runner, monkeypatch, capsys, tmp_path, outcome: RunnerOutcome,
):
    gate = tmp_path / "configs/ai-docs/agents-cli/scripts/check-machine-headroom.py"
    fake_pytest = tmp_path / "bin" / "pytest"
    make_executable(gate)
    make_executable(fake_pytest)
    calls = []

    def launch(command, *, stdin, stdout, stderr=None):
        calls.append(command)
        assert stdin == subprocess.DEVNULL
        if command[0] == str(gate):
            assert stdout == subprocess.PIPE
            return FinishedChild(outcome.gate_status, b"HEADROOM=NO-GO\n")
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
    assert outcome.result_line in output.out.splitlines()
    assert calls[0] == [str(gate), "--wait", "300"]
    if outcome.gate_status:
        assert "the suites did NOT run" in output.err
        assert len(calls) == 1
    else:
        assert calls[1:] == [["pytest", "--continue-on-collection-errors", "-x", "suites/test_invoice.py"]]
    if outcome.pytest_status:
        assert output.out == (
            "FAIL  pytest\n\n===== pytest =====\nsandbox pytest log\n\n"
            "pytest: no test summary found in its log\n\n0 passed, 1 failed\n"
        )
    elif not outcome.gate_status:
        assert output.out == "PASS  pytest\n\npytest: no test summary found in its log\n\n1 passed, 0 failed\n"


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


def test_passed_report_shows_skips_without_printing_the_raw_log(runner, capsys):
    runner.report_pytest(True, b"collected 5 items\n==== 4 passed, 1 skipped in 0.21s ====\n")

    assert capsys.readouterr().out.splitlines() == [
        "PASS  pytest",
        "",
        "pytest: 4 passed, 0 failed, 1 skipped, 0 errors",
        "",
        "1 passed, 0 failed",
    ]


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

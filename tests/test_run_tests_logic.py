import importlib.util
import signal
import subprocess
import sys
from pathlib import Path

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


@pytest.mark.parametrize(
    ("gate_status", "pytest_status", "exit_status", "result_line"),
    [
        (0, 0, 0, "PASS  pytest"),
        (0, 1, 1, "FAIL  pytest"),
        (1, 0, 2, "HEADROOM=NO-GO"),
    ],
    ids=["suite-passes", "suite-fails", "gate-refuses"],
)
def test_main_reports_the_gate_and_suite_outcomes(
    runner, monkeypatch, capsys, tmp_path,
    gate_status, pytest_status, exit_status, result_line,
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
            return FinishedChild(gate_status, b"HEADROOM=NO-GO\n")
        assert stderr == subprocess.STDOUT
        stdout.write(b"sandbox pytest log\n")
        return FinishedChild(pytest_status)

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
    assert actual_status == exit_status
    assert result_line in output.out.splitlines()
    assert calls[0] == [str(gate), "--wait", "300"]
    if gate_status:
        assert "the suites did NOT run" in output.err
        assert len(calls) == 1
    else:
        assert calls[1:] == [["pytest", "--continue-on-collection-errors", "-x", "suites/test_invoice.py"]]
    if pytest_status:
        assert "sandbox pytest log" in output.out


def test_report_uses_final_counts_and_ids_from_the_short_summary(runner):
    output = (
        "FAILED nested_test.py::test_previous_run\n"
        "9 failed in 1.00s\n"
        "==== short test summary info ====\n"
        "FAILED tests/test_invoice.py::test_total - AssertionError\n"
        "ERROR tests/test_missing.py - ImportError\n"
        "==== 1 failed, 2 passed, 1 skipped, 1 error in 0.25s ====\n"
    )

    assert runner.get_pytest_report_lines(output) == [
        "pytest: 2 passed, 1 failed, 1 skipped, 1 errors",
        "pytest failed: tests/test_invoice.py::test_total",
        "pytest error: tests/test_missing.py",
    ]


def test_stop_request_keeps_the_status_of_the_first_signal(runner):
    request = runner.StopRequest()
    assert request.get_exit_status() is None

    request.record(signal.SIGTERM, None)
    request.record(signal.SIGINT, None)

    assert request.get_exit_status() == 143

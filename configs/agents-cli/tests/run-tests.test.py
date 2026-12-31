import os
import re
import shlex
import shutil
import signal
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
RUNNER_NAME = "run-tests.py"
RUNNER_ARGV_PREFIX = [sys.executable]

GATE_RELATIVE_PATH = "scripts/check-machine-headroom.py"
LEGACY_TEST_DIR = "configs/agents-cli/tests"
LEGACY_BASH_SUITE = f"{LEGACY_TEST_DIR}/test-invoices.sh"
LEGACY_NODE_SUITE = f"{LEGACY_TEST_DIR}/invoices.test.js"

GO_LINE = (
    "HEADROOM=GO cpu_busy_pct=40.0 cpu_free_pct=60.0 min_cpu_free_pct=16 "
    "mem_total_mb=16384 mem_avail_mb=4000 mem_free_pct=24.4 min_mem_avail_mb=2048"
    "swap_total_mb=9216 swap_used_mb=1000 swap_used_pct=10.9 "
    "disk_free_mb=100000 min_disk_mb=5120"
)
NO_GO_LINE = (
    "HEADROOM=NO-GO cpu_busy_pct=95.6 cpu_free_pct=4.4 min_cpu_free_pct=16 "
    "mem_total_mb=16384 mem_avail_mb=4000 mem_free_pct=24.4 min_mem_avail_mb=2048"
    "swap_total_mb=9216 swap_used_mb=1000 swap_used_pct=10.9 "
    "disk_free_mb=100000 min_disk_mb=5120 "
    'reason="CPU 4.4% free, need >= 16%"'
)
UNKNOWN_LINE = (
    'HEADROOM=UNKNOWN reason="neither /proc/stat nor sysctl found; '
    'cannot measure CPU or memory"'
)
GATE_ARGS = "--wait 300"

FAKE_TOOL_SCRIPT = """#!/bin/sh
exit_code=0
output=
expected_args=
drain_stdin=
block_on_fifo=
ignore_signal=
term_marker=
[ -f "$0.fixture" ] && . "$0.fixture"
[ -n "$ignore_signal" ] && trap '' "$ignore_signal"
[ -n "$term_marker" ] && trap ': > "$term_marker"; exit 143' TERM
printf '%s\\n' "$*" >> "$0.calls"
if [ -n "$drain_stdin" ]; then
  while IFS= read -r line || [ -n "$line" ]; do :; done
fi
if [ -n "$block_on_fifo" ]; then
  read -r line <> "$block_on_fifo"
fi
case "$*" in
  $expected_args) ;;
  *) printf 'unexpected arguments: %s\\n' "$*"; exit 64 ;;
esac
[ -n "$output" ] && printf '%s\\n' "$output"
exit "$exit_code"
"""


@dataclass(frozen=True)
class FakeTool:
    exit_code: int = 0
    output: str = ""
    expected_args: str = ""
    drain_stdin: bool = False
    block_on_fifo: str = ""
    ignore_signal: str = ""
    term_marker: str = ""


@dataclass(frozen=True)
class RunResult:
    status: int
    output: str
    sandbox: Path


GO_GATE = FakeTool(output=GO_LINE, expected_args=GATE_ARGS)
PYTEST_FLAGS = ("--continue-on-collection-errors", "--durations=5", "--durations-min=4")
PYTEST_DEFAULTS = " ".join(PYTEST_FLAGS)
PASSING_PYTEST = FakeTool(expected_args=f"{PYTEST_DEFAULTS}*")
FAILING_PYTEST = FakeTool(
    exit_code=1,
    output="AssertionError: sandbox regression fixture",
    expected_args=f"{PYTEST_DEFAULTS}*",
)


def link_fake_tool(shared_stub, link_path, behavior):
    link_path.parent.mkdir(parents=True, exist_ok=True)
    link_path.symlink_to(shared_stub)
    fixture_lines = [
        f"exit_code={behavior.exit_code}",
        f"output={shlex.quote(behavior.output)}",
        f"expected_args={shlex.quote(behavior.expected_args)}",
        f"drain_stdin={'1' if behavior.drain_stdin else ''}",
        f"block_on_fifo={shlex.quote(behavior.block_on_fifo)}",
        f"ignore_signal={shlex.quote(behavior.ignore_signal)}",
        f"term_marker={shlex.quote(behavior.term_marker)}",
    ]
    Path(f"{link_path}.fixture").write_text("\n".join(fixture_lines) + "\n")


def build_sandbox(
    root, shared_stub, *, gate: FakeTool | None = GO_GATE,
    pytest_tool: FakeTool | None = PASSING_PYTEST,
):
    (root / RUNNER_NAME).symlink_to(REPO_ROOT / RUNNER_NAME)
    checker = root / "scripts/check-test-readiness.py"
    checker.parent.mkdir(exist_ok=True)
    checker.write_text("raise SystemExit(0)\n")
    bin_dir = root / "bin"
    bin_dir.mkdir()
    if gate is not None:
        link_fake_tool(shared_stub, root / GATE_RELATIVE_PATH, gate)
    if pytest_tool is not None:
        link_fake_tool(shared_stub, bin_dir / "pytest", pytest_tool)
    return root


def run_runner(sandbox, *, stdin=subprocess.DEVNULL, timeout=None, args=(), cwd=None):
    completed = subprocess.run(
        [*RUNNER_ARGV_PREFIX, str(sandbox / RUNNER_NAME), *args],
        cwd=cwd or sandbox,
        env={**os.environ, "PATH": str(sandbox / "bin")},
        stdin=stdin,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        timeout=timeout,
    )
    return RunResult(completed.returncode, completed.stdout, sandbox)


def run_in_sandbox(tmp_path_factory, shared_stub, **sandbox_options):
    root = tmp_path_factory.mktemp("sandbox")
    return run_runner(build_sandbox(root, shared_stub, **sandbox_options))


def result_lines(result):
    return [
        line
        for line in result.output.splitlines()
        if line.startswith(("PASS  ", "FAIL  "))
    ]


def gate_call_count(result):
    calls_log = Path(f"{result.sandbox / GATE_RELATIVE_PATH}.calls")
    return len(calls_log.read_text().splitlines()) if calls_log.exists() else 0


def pytest_calls(result):
    calls_log = result.sandbox / "bin" / "pytest.calls"
    return calls_log.read_text().splitlines() if calls_log.exists() else []


@pytest.fixture(scope="session")
def shared_stub(tmp_path_factory):
    stub = tmp_path_factory.mktemp("shared-stubs") / "fake-tool"
    stub.write_text(FAKE_TOOL_SCRIPT)
    stub.chmod(0o755)
    subprocess.run([str(stub)], check=True)
    return stub


@pytest.fixture(scope="session")
def unexecable_tool(tmp_path_factory):
    # Executable as far as `shutil.which` and `os.access` can
    # tell, yet the kernel cannot exec it: its `#!`
    # line names an interpreter that does not exist.
    #
    # Written once per session because macOS scans each new
    # executable on its first exec.
    tool = tmp_path_factory.mktemp("unexecable-tools") / "unexecable-tool"
    tool.write_text("#!/nonexistent/interpreter\n")
    tool.chmod(0o755)
    return tool


@pytest.fixture
def legacy_suites(tmp_path_factory, shared_stub):
    sandbox = build_sandbox(tmp_path_factory.mktemp("sandbox"), shared_stub)
    bash = shutil.which("bash")
    assert bash, "bash is needed as a probe for legacy execution"
    (sandbox / "bin" / "bash").symlink_to(bash)
    link_fake_tool(shared_stub, sandbox / "bin" / "node", FakeTool(expected_args="--test *"))
    (sandbox / LEGACY_TEST_DIR).mkdir(parents=True)
    (sandbox / LEGACY_BASH_SUITE).write_text("exit 0\n")
    (sandbox / LEGACY_NODE_SUITE).touch()
    return sandbox


class TestPythonOnly:
    def test_default_run_leaves_bash_and_node_suites_unrun(self, legacy_suites):
        result = run_runner(legacy_suites)
        assert result_lines(result) == ["PASS  pytest"]
        assert pytest_calls(result) == [PYTEST_DEFAULTS]

    @pytest.mark.parametrize("relative_path", [LEGACY_BASH_SUITE, LEGACY_NODE_SUITE])
    def test_named_non_python_file_is_refused(self, legacy_suites, relative_path):
        result = run_runner(legacy_suites, args=[relative_path])
        assert result.status == 1
        assert relative_path in result.output
        assert gate_call_count(result) == 0


@pytest.fixture
def independent_machine(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.delenv("UNIX_UTILS_WORKER_SLOTS", raising=False)
    monkeypatch.delenv("UNIX_UTILS_WORKER_SLOT_DIR", raising=False)


@pytest.fixture
def worker_sandbox(tmp_path, shared_stub, independent_machine, monkeypatch):
    sandbox = build_sandbox(tmp_path, shared_stub, pytest_tool=None)
    real_pytest = shutil.which("pytest")
    assert real_pytest, "real pytest is needed to check worker admission"
    (sandbox / "bin" / "pytest").symlink_to(real_pytest)
    shutil.copy(REPO_ROOT / "conftest.py", sandbox)
    (sandbox / "lib").symlink_to(REPO_ROOT / "lib", target_is_directory=True)
    monkeypatch.setenv("PYTEST_DEBUG_TEMPROOT", str(sandbox / "workers"))
    monkeypatch.setenv("PYTEST_ADDOPTS", "")
    (sandbox / "workers").mkdir()
    (sandbox / "test_invoice.py").write_text(
        "import os\n"
        "from pathlib import Path\n"
        "def test_invoice():\n"
        "    Path('executed').write_text(os.environ.get('PYTEST_XDIST_WORKER', 'serial'))\n"
    )
    return sandbox


@pytest.fixture
def timed_invoices(worker_sandbox):
    (worker_sandbox / "scripts/git_ignored.py").symlink_to(REPO_ROOT / "scripts/git_ignored.py")
    (worker_sandbox / "bin/git").symlink_to(shutil.which("git"))
    (worker_sandbox / "pytest.ini").write_text("[pytest]\nnorecursedirs = lib\n")
    with (worker_sandbox / "conftest.py").open("a") as hooks:
        hooks.write("""

@pytest.hookimpl(wrapper=True)
def pytest_runtest_makereport(item, call):
    report = yield
    durations = {
        "test_total": {"setup": 4, "call": 3.999},
        "test_subtotal": {"call": 3.999},
        "test_tax": {"setup": 6, "call": 5, "teardown": 9},
        "test_discount": {"call": 7, "teardown": 8},
    }
    report.duration = durations[item.name].get(report.when, 0)
    return report
""")
    (worker_sandbox / "test_invoice.py").write_text("""
def test_total():
    assert 15 + 5 == 20

def test_tax():
    assert 20 * 0.1 == 2

def test_discount():
    assert 20 - 5 == 15
""")
    return worker_sandbox


def reported_phases(result):
    return re.findall(r"(\d+\.\d+)s\s+(setup|call|teardown)\s+(\S+)", result.output)


def assert_slow_phase_advice(result):
    advice = result.output.lower()
    assert "optimiz" in advice and "setup" in advice
    assert "simplif" in advice
    assert "preserv" in advice and "coverage" in advice


class TestSlowPhases:
    def test_requesting_all_durations_still_reports_only_the_five_slowest_eligible_phases(self, timed_invoices):
        result = run_runner(timed_invoices, args=("--", "--durations=0", "--durations-min=0"))
        assert result.status == 0, result.output
        assert reported_phases(result) == [
            ("9.00", "teardown", "test_invoice.py::test_tax"),
            ("8.00", "teardown", "test_invoice.py::test_discount"),
            ("7.00", "call", "test_invoice.py::test_discount"),
            ("6.00", "setup", "test_invoice.py::test_tax"),
            ("5.00", "call", "test_invoice.py::test_tax"),
        ]
        assert_slow_phase_advice(result)

    @staticmethod
    @pytest.mark.parametrize("assertion, expected_status", [
        pytest.param("assert 15 + 5 == 20", 0, id="passing"),
        pytest.param("assert 15 + 5 == 21", 1, id="failing"),
    ])
    def test_requesting_all_durations_keeps_fast_failure_details_without_warning_for_rounded_times(
        timed_invoices, assertion, expected_status,
    ):
        (timed_invoices / "test_invoice.py").write_text(f"def test_subtotal():\n    {assertion}\n")
        result = run_runner(timed_invoices, args=("test_invoice.py", "--", "--durations=0", "--durations-min=0"))

        assert result.status == expected_status, result.output
        if expected_status:
            assert assertion in result.output
            assert ("4.00", "call", "test_invoice.py::test_subtotal") in reported_phases(result)
        else:
            assert reported_phases(result) == []
        assert "Slow test warning" not in result.output

    def test_successful_full_run_reports_only_the_five_slowest_phases_and_suggests_preserving_coverage(
        self, timed_invoices,
    ):
        result = run_runner(timed_invoices)
        assert result.status == 0, result.output
        assert "pytest: 3 passed, 0 failed, 0 skipped, 0 errors" in result.output
        assert reported_phases(result) == [
            ("9.00", "teardown", "test_invoice.py::test_tax"),
            ("8.00", "teardown", "test_invoice.py::test_discount"),
            ("7.00", "call", "test_invoice.py::test_discount"),
            ("6.00", "setup", "test_invoice.py::test_tax"),
            ("5.00", "call", "test_invoice.py::test_tax"),
        ]
        assert_slow_phase_advice(result)

    def test_successful_focused_run_reports_four_seconds_and_omits_faster_phases(self, timed_invoices):
        result = run_runner(timed_invoices, args=("test_invoice.py", "--", "-k", "test_total"))
        assert result.status == 0, result.output
        assert "pytest: 1 passed, 0 failed, 0 skipped, 0 errors" in result.output
        assert reported_phases(result) == [("4.00", "setup", "test_invoice.py::test_total")]
        assert_slow_phase_advice(result)

    def test_failed_run_keeps_failure_details_and_advises_on_slow_phases(self, timed_invoices):
        (timed_invoices / "test_invoice.py").write_text("def test_tax():\n    assert 2 == 3\n")
        result = run_runner(timed_invoices, args=("test_invoice.py",))
        assert result.status == 1, result.output
        assert "pytest failed: test_invoice.py::test_tax" in result.output
        assert "pytest: 0 passed, 1 failed, 0 skipped, 0 errors" in result.output
        assert "assert 2 == 3" in result.output
        assert ("5.00", "call", "test_invoice.py::test_tax") in reported_phases(result)
        assert_slow_phase_advice(result)


def test_capacity_round_three_reports_the_worker_grant_for_an_ordinary_run(worker_sandbox):
    result = run_runner(worker_sandbox, args=("test_invoice.py", "--", "-n1"))
    assert result.status == 0, result.output
    assert (worker_sandbox / "executed").read_text() == "gw0"
    assert any((worker_sandbox / "workers").iterdir())
    diagnostic = r"CAPACITY machine_offer=([1-9]\d*) task_allowance=\1 granted_workers=1"
    assert re.search(diagnostic, result.output), result.output


@pytest.mark.parametrize("source", ["command", "environment"])
@pytest.mark.parametrize("flags", [
    pytest.param(("-qo", "addopts=--noconftest", "-n3"), id="quiet"),
    pytest.param(("-voaddopts=--noconftest", "-n3"), id="verbose"),
    pytest.param(("-qo", "addopts=--noconftest -n3 --"), id="end-of-options"),
    pytest.param(("-p", "no:__main__", "-qo", "addopts=--noconftest", "-n3"), id="plugin-exclusion"),
])
def test_capacity_round_three_rejects_combined_overrides_before_workers_start(
    worker_sandbox, monkeypatch, source, flags,
):
    if flags[-1].endswith(" --"):
        for path in (*PYTEST_FLAGS, *flags):
            (worker_sandbox / path).mkdir()
    if source == "environment":
        monkeypatch.setenv("PYTEST_ADDOPTS", shlex.join(flags))
        flags = ()
    result = run_runner(worker_sandbox, args=("test_invoice.py", "--", *flags))
    assert not any((worker_sandbox / "workers").iterdir()), result.output
    assert not (worker_sandbox / "executed").exists(), result.output
    assert result.status != 0, result.output
    assert "admission" in result.output
    assert "Traceback" not in result.output


@pytest.mark.parametrize("source", ["command", "environment"])
@pytest.mark.parametrize("override", [
    ("-o", "addopts=--noconftest"),
    ("-oaddopts=--noconftest",),
    ("--override-ini", "addopts=--noconftest"),
    ("--override-ini=addopts=--noconftest",),
])
def test_capacity_round_two_rejects_conftest_override_before_launch(
    tmp_path, shared_stub, monkeypatch, independent_machine, source, override,
):
    sandbox = build_sandbox(tmp_path, shared_stub)
    (sandbox / "conftest.py").touch()
    monkeypatch.setenv("PYTEST_ADDOPTS", shlex.join(override) if source == "environment" else "")
    flags = override if source == "command" else ()
    result = run_runner(sandbox, args=("--", *flags, "-n3"))
    assert pytest_calls(result) == []
    assert result.status != 0
    assert "--noconftest" in result.output
    assert "Traceback" not in result.output


@pytest.mark.parametrize("source", ["command", "environment"])
def test_capacity_review_rejects_disabling_worker_admission_before_launch(
    tmp_path, shared_stub, monkeypatch, independent_machine, source,
):
    sandbox = build_sandbox(tmp_path, shared_stub)
    (sandbox / "conftest.py").touch()
    monkeypatch.setenv("PYTEST_ADDOPTS", "--noconftest" if source == "environment" else "")
    flags = ("--noconftest", "-n3") if source == "command" else ("-n3",)
    result = run_runner(sandbox, args=("--", *flags))
    assert pytest_calls(result) == []
    assert result.status != 0
    assert "--noconftest" in result.output
    assert "Traceback" not in result.output


@pytest.mark.parametrize("claims", ["broken", "0:123456"])
def test_capacity_admission_rejects_invalid_inherited_slots_before_serial_pytest(
    tmp_path, shared_stub, monkeypatch, independent_machine, claims,
):
    monkeypatch.setenv("UNIX_UTILS_WORKER_SLOTS", claims)
    result = run_runner(build_sandbox(tmp_path, shared_stub), args=("--", "-n0"))
    assert result.status != 0
    assert pytest_calls(result) == []
    assert "Traceback" not in result.output


def test_capacity_admission_reports_serial_workers_to_the_calling_process(tmp_path, shared_stub, independent_machine):
    sandbox = build_sandbox(tmp_path, shared_stub)
    result = run_runner(sandbox, args=("--", "-n0"))
    assert result.status == 0, result.output
    assert re.search(
        r"CAPACITY machine_offer=\d+ task_allowance=1 granted_workers=1 lock_wait_ms=\d+ capacity_wait_ms=\d+",
        result.output,
    ), result.output


class TestHeadroomGate:
    class TestGoVerdict:
        @pytest.fixture(scope="class")
        @classmethod
        def result(cls, tmp_path_factory, shared_stub):
            return run_in_sandbox(
                tmp_path_factory,
                shared_stub,
                gate=GO_GATE,
            )

        def test_should_exit_zero_when_the_suites_all_pass(self, result):
            assert result.status == 0

        def test_should_consult_the_gate_exactly_once_before_running_any_suite(
            self, result
        ):
            assert gate_call_count(result) == 1

        def test_should_run_pytest(self, result):
            assert pytest_calls(result) == [PYTEST_DEFAULTS]

        def test_should_report_the_passing_suite(self, result):
            assert "PASS  pytest" in result.output

    class TestNoGoVerdict:
        @pytest.fixture(scope="class")
        @classmethod
        def result(cls, tmp_path_factory, shared_stub):
            return run_in_sandbox(
                tmp_path_factory,
                shared_stub,
                gate=FakeTool(exit_code=1, output=NO_GO_LINE, expected_args=GATE_ARGS),
            )

        def test_should_exit_2_so_callers_can_tell_not_run_apart_from_red(
            self, result
        ):
            assert result.status == 2

        def test_should_say_outright_that_the_suites_did_not_run(self, result):
            assert "did NOT run" in result.output

        def test_should_print_the_gates_own_stdout_line(self, result):
            assert "HEADROOM=NO-GO" in result.output

        def test_should_not_execute_a_single_suite(self, result):
            assert pytest_calls(result) == []

    class TestUnknownVerdict:
        @pytest.fixture(scope="class")
        @classmethod
        def result(cls, tmp_path_factory, shared_stub):
            return run_in_sandbox(
                tmp_path_factory,
                shared_stub,
                gate=FakeTool(exit_code=2, output=UNKNOWN_LINE, expected_args=GATE_ARGS),
            )

        def test_should_exit_2_rather_than_guess_whether_the_machine_has_headroom(
            self, result
        ):
            assert result.status == 2

        def test_should_say_outright_that_the_suites_did_not_run(self, result):
            assert "did NOT run" in result.output

        def test_should_not_execute_a_single_suite(self, result):
            assert pytest_calls(result) == []

    class TestMissingGateScript:
        @pytest.fixture(scope="class")
        @classmethod
        def result(cls, tmp_path_factory, shared_stub):
            return run_in_sandbox(
                tmp_path_factory,
                shared_stub,
                gate=None,
            )

        def test_should_exit_2_rather_than_run_unguarded(self, result):
            assert result.status == 2

        def test_should_say_outright_that_the_suites_did_not_run(self, result):
            assert "did NOT run" in result.output

        def test_should_not_execute_a_single_suite(self, result):
            assert pytest_calls(result) == []

    class TestGateCannotBeExecuted:
        @pytest.fixture(scope="class")
        @classmethod
        def result(cls, tmp_path_factory, shared_stub, unexecable_tool):
            root = tmp_path_factory.mktemp("sandbox")
            build_sandbox(
                root,
                shared_stub,
                gate=None,
            )
            gate_path = root / GATE_RELATIVE_PATH
            gate_path.parent.mkdir(parents=True, exist_ok=True)
            gate_path.symlink_to(unexecable_tool)
            return run_runner(root)

        def test_should_exit_2_rather_than_crash_or_run_unguarded(self, result):
            assert result.status == 2

        def test_should_say_outright_that_the_suites_did_not_run(self, result):
            assert "did NOT run" in result.output

        def test_should_report_only_the_launch_failure_and_refusal(self, result):
            gate_path = result.sandbox / GATE_RELATIVE_PATH
            assert result.output.splitlines() == [
                f"run-tests.py: {gate_path}: No such file or directory",
                f"run-tests.py: machine headroom check failed ({gate_path}) - the suites did NOT run",
            ]

        def test_should_not_execute_a_single_suite(self, result):
            assert pytest_calls(result) == []

    class TestCallerStdinNeverCloses:
        # A hang guard, not a timing assertion: a healthy run
        # takes well under a second.
        HANG_GUARD_SECONDS = 15

        @pytest.fixture(scope="class")
        @classmethod
        def result(cls, tmp_path_factory, shared_stub):
            sandbox = build_sandbox(
                tmp_path_factory.mktemp("sandbox"),
                shared_stub,
                gate=FakeTool(output=GO_LINE, drain_stdin=True, expected_args=GATE_ARGS),
            )

            # A pipe the test holds open, like a Claude Bash
            # tool socket. subprocess's own stdin=PIPE would
            # close it inside communicate(), and the gate
            # would see EOF.
            read_end, write_end = os.pipe()
            try:
                return run_runner(
                    sandbox, stdin=read_end, timeout=cls.HANG_GUARD_SECONDS
                )
            except subprocess.TimeoutExpired:
                pytest.fail(
                    "the runner hung on a gate reading the caller's open stdin"
                )
            finally:
                # A timed-out run kills only the runner; closing
                # the write end lets the orphaned gate read EOF.
                os.close(write_end)
                os.close(read_end)

        def test_should_finish_the_run_even_when_the_gate_reads_stdin(self, result):
            assert (result.status, "PASS  pytest" in result.output) == (
                0,
                True,
            )


def run_real_pytest(tmp_path_factory, shared_stub, python_files):
    """Run the runner on python_files (path -> source) with the
    real pytest, so its own summary and FAILED lines are what
    the runner reads."""
    real_pytest = shutil.which("pytest")
    assert real_pytest, "real pytest is needed to collect files"
    root = tmp_path_factory.mktemp("sandbox")
    sandbox = build_sandbox(root, shared_stub, pytest_tool=None)
    (sandbox / "bin" / "pytest").symlink_to(real_pytest)
    for relative_path, source in python_files.items():
        (sandbox / relative_path).parent.mkdir(parents=True, exist_ok=True)
        (sandbox / relative_path).write_text(source)
    return run_runner(sandbox, args=list(python_files))


INVOICE_TESTS_ALL_PASSING = """import pytest


def test_should_sum_two_invoice_lines():
    assert 1058.33 + 41.67 == 1100.0


def test_should_keep_an_empty_invoice_at_zero():
    assert sum([]) == 0


@pytest.mark.skip(reason="currency conversion is not supported yet")
def test_should_convert_the_total_to_euros():
    assert False
"""

INVOICE_TESTS_ONE_FAILING = """import pytest


def test_should_sum_two_invoice_lines():
    assert 1058.33 + 41.67 == 1100.0


def test_should_reject_a_wrong_invoice_total():
    assert 1058.33 + 41.67 == 1200.0


@pytest.mark.skip(reason="currency conversion is not supported yet")
def test_should_convert_the_total_to_euros():
    assert False
"""


class TestPytestStep:
    class TestRealPytestAllPassing:
        @pytest.fixture(scope="class")
        @classmethod
        def result(cls, tmp_path_factory, shared_stub):
            return run_real_pytest(
                tmp_path_factory,
                shared_stub,
                {"tests/test_invoice.py": INVOICE_TESTS_ALL_PASSING},
            )

        def test_should_report_how_many_python_tests_passed_failed_and_were_skipped(
            self, result
        ):
            assert "pytest: 2 passed, 0 failed, 1 skipped, 0 errors" in result.output

        def test_should_keep_the_suite_tally_as_the_last_output_line(self, result):
            assert result.output.splitlines()[-1] == "1 passed, 0 failed"

    class TestRealPytestOneFailing:
        @pytest.fixture(scope="class")
        @classmethod
        def result(cls, tmp_path_factory, shared_stub):
            return run_real_pytest(
                tmp_path_factory,
                shared_stub,
                {"tests/test_invoice.py": INVOICE_TESTS_ONE_FAILING},
            )

        def test_should_report_the_failed_python_test_in_the_counts(self, result):
            assert "pytest: 1 passed, 1 failed, 1 skipped, 0 errors" in result.output

        def test_should_name_the_failing_python_test_id(self, result):
            assert (
                "pytest failed: tests/test_invoice.py::test_should_reject_a_wrong_invoice_total"
                in result.output
            )

        def test_should_keep_exit_code_one_for_a_failed_python_test(self, result):
            assert result.status == 1

    class TestFailingSuite:
        @pytest.fixture(scope="class")
        @classmethod
        def result(cls, tmp_path_factory, shared_stub):
            return run_in_sandbox(
                tmp_path_factory, shared_stub, pytest_tool=FAILING_PYTEST
            )

        def test_should_exit_non_zero_when_pytest_fails(self, result):
            assert result.status == 1

        def test_should_list_the_pytest_step_as_fail_in_the_pass_fail_summary(
            self, result
        ):
            assert "FAIL  pytest" in result.output

        def test_should_replay_the_failing_python_assertion_not_just_a_bare_fail_line(
            self, result
        ):
            assert "sandbox regression fixture" in result.output

    class TestPytestNotInstalled:
        @pytest.fixture(scope="class")
        @classmethod
        def result(cls, tmp_path_factory, shared_stub):
            return run_in_sandbox(tmp_path_factory, shared_stub, pytest_tool=None)

        def test_should_exit_non_zero_rather_than_silently_reading_as_a_pass(
            self, result
        ):
            assert result.status == 1

        def test_should_name_pytest_as_not_installed_rather_than_reporting_a_bare_fail(
            self, result
        ):
            assert "pytest: command not found" in result.output

        def test_should_say_no_pytest_counts_were_found_rather_than_reporting_zero_failures(
            self, result
        ):
            assert "pytest: no test summary found in its log" in result.output

    class TestOneUncollectableFile:
        @pytest.fixture(scope="class")
        @classmethod
        def result(cls, tmp_path_factory, shared_stub):
            return run_real_pytest(
                tmp_path_factory,
                shared_stub,
                {
                    "tests/test_broken.py": "import module_that_does_not_exist\n",
                    "tests/test_good.py": (
                        "def test_should_add_two_numbers():\n    assert 1 + 2 == 3\n"
                    ),
                },
            )

        def test_should_still_run_the_passing_file_when_another_file_cannot_be_collected(
            self, result
        ):
            assert "1 passed" in result.output

        def test_should_count_the_uncollectable_file_as_a_pytest_error(self, result):
            assert "pytest: 1 passed, 0 failed, 0 skipped, 1 errors" in result.output

        def test_should_name_the_uncollectable_file_as_a_pytest_error(self, result):
            assert "pytest error: tests/test_broken.py" in result.output

        def test_should_report_the_pytest_step_as_fail_so_the_collection_error_never_reads_as_a_pass(
            self, result
        ):
            assert result.status == 1
            assert "FAIL  pytest" in result.output

FIRST_PYTHON_FILE = "tests/first.test.py"
SECOND_PYTHON_FILE = "tests/second.test.py"


class TestPathArguments:
    class TestNamedPythonFiles:
        @pytest.fixture(scope="class")
        @classmethod
        def result(cls, tmp_path_factory, shared_stub):
            both_files = f"{PYTEST_DEFAULTS} {FIRST_PYTHON_FILE} {SECOND_PYTHON_FILE}"
            root = tmp_path_factory.mktemp("sandbox")
            sandbox = build_sandbox(
                root, shared_stub, pytest_tool=FakeTool(expected_args=both_files)
            )
            for relative_path in (FIRST_PYTHON_FILE, SECOND_PYTHON_FILE):
                (sandbox / relative_path).parent.mkdir(exist_ok=True)
                (sandbox / relative_path).write_text("# fake pytest never reads this\n")
            return run_runner(
                sandbox,
                args=[Path(FIRST_PYTHON_FILE).name, sandbox / SECOND_PYTHON_FILE],
                cwd=sandbox / "tests",
            )

        def test_should_run_both_python_files_in_one_pytest_entry(self, result):
            assert result.status == 0
            assert result_lines(result) == ["PASS  pytest"]

    class TestPytestFlagsAfterDoubleDash:
        @pytest.fixture(scope="class")
        @classmethod
        def result(cls, tmp_path_factory, shared_stub):
            root = tmp_path_factory.mktemp("sandbox")
            sandbox = build_sandbox(root, shared_stub)
            (sandbox / FIRST_PYTHON_FILE).parent.mkdir(exist_ok=True)
            (sandbox / FIRST_PYTHON_FILE).write_text("# fake pytest never reads this\n")
            return run_runner(sandbox, args=[FIRST_PYTHON_FILE, "--", "-x", "-k", "slow"])

        def test_should_pass_the_flags_after_the_double_dash_to_the_pytest_entry(self, result):
            assert result.status == 0
            assert pytest_calls(result) == [f"{PYTEST_DEFAULTS} -x -k slow {FIRST_PYTHON_FILE}"]

    class TestPytestFlagsOnAFullRun:
        @pytest.fixture(scope="class")
        @classmethod
        def result(cls, tmp_path_factory, shared_stub):
            root = tmp_path_factory.mktemp("sandbox")
            return run_runner(build_sandbox(root, shared_stub), args=["--", "-x"])

        def test_should_pass_the_flags_to_pytest_without_named_files(self, result):
            assert result.status == 0
            assert pytest_calls(result) == [f"{PYTEST_DEFAULTS} -x"]

    class TestHeadroomGateRefuses:
        def test_should_exit_two_without_running_the_named_suite(self, tmp_path_factory, shared_stub):
            gate = FakeTool(exit_code=1, output=NO_GO_LINE, expected_args=GATE_ARGS)
            sandbox = build_sandbox(tmp_path_factory.mktemp("sandbox"), shared_stub, gate=gate)
            suite = sandbox / FIRST_PYTHON_FILE
            suite.parent.mkdir()
            suite.touch()

            result = run_runner(sandbox, args=[FIRST_PYTHON_FILE])

            assert result.status == 2
            assert pytest_calls(result) == []

    @pytest.mark.parametrize("unusable_path", ["tests/missing.test.py", "tests"])
    def test_should_reject_all_inputs_when_any_path_is_not_a_file(
        self, tmp_path_factory, shared_stub, unusable_path
    ):
        sandbox = build_sandbox(tmp_path_factory.mktemp("sandbox"), shared_stub)
        suite = sandbox / FIRST_PYTHON_FILE
        suite.parent.mkdir()
        suite.touch()

        result = run_runner(sandbox, args=[FIRST_PYTHON_FILE, unusable_path])

        assert result.status == 1
        assert unusable_path in result.output
        assert pytest_calls(result) == []
        assert gate_call_count(result) == 0


class TestToolFoundButCannotBeExecuted:
    @pytest.fixture(scope="class")
    @classmethod
    def result(cls, tmp_path_factory, shared_stub, unexecable_tool):
        root = tmp_path_factory.mktemp("sandbox")
        build_sandbox(
            root,
            shared_stub,
            pytest_tool=None,
        )
        (root / "bin" / "pytest").symlink_to(unexecable_tool)
        return run_runner(root)

    def test_should_fail_the_pytest_entry_and_exit_non_zero_instead_of_crashing(
        self, result
    ):
        assert (result.status, "FAIL  pytest" in result.output) == (1, True)

    def test_should_explain_the_launch_error_in_the_replayed_log(self, result):
        assert "pytest: No such file or directory" in result.output


SIGNAL_HANG_GUARD_SECONDS = 20
START_MARKER_BOUND_SECONDS = 10
START_MARKER_POLL_SECONDS = 0.02

STOPPED_WITHIN_SECONDS = 8

INTERRUPTED_STATUS = 130
TERMINATED_STATUS = 143


@dataclass(frozen=True)
class SignalledRun:
    status: int
    stderr: str
    seconds_from_signal_to_exit: float
    is_process_group_gone: bool
    temp_dir_entries: list
    sandbox: Path


def wait_for_paths(paths):
    deadline = time.monotonic() + START_MARKER_BOUND_SECONDS
    while not all(path.exists() for path in paths):
        if time.monotonic() > deadline:
            missing = [str(path) for path in paths if not path.exists()]
            pytest.fail(f"never started: {missing}")
        time.sleep(START_MARKER_POLL_SECONDS)


def is_process_group_gone(group_id):
    try:
        os.killpg(group_id, 0)
    except ProcessLookupError:
        return True
    return False


def run_runner_until_signalled(sandbox, *, started_markers, send_signal, preexec_fn=None):
    """Start the runner in its own process group, signal it once
    every marker exists.

    TMPDIR is a directory this test owns, so the runner's log
    dir must be gone from it afterwards.
    Output goes to files, not pipes, so a process the runner
    left behind can never hold the test's read open.
    """
    temp_dir = sandbox / "runner-temp"
    temp_dir.mkdir()
    stderr_path = sandbox / "runner-stderr.txt"
    with open(sandbox / "runner-stdout.txt", "wb") as stdout, open(stderr_path, "wb") as stderr:
        runner = subprocess.Popen(
            [*RUNNER_ARGV_PREFIX, str(sandbox / RUNNER_NAME)],
            cwd=sandbox,
            env={**os.environ, "PATH": str(sandbox / "bin"), "TMPDIR": str(temp_dir)},
            stdin=subprocess.DEVNULL,
            stdout=stdout,
            stderr=stderr,
            start_new_session=True,
            preexec_fn=preexec_fn,
        )
    try:
        wait_for_paths(started_markers)
        signalled_at = time.monotonic()
        send_signal(runner.pid)
        try:
            status = runner.wait(timeout=SIGNAL_HANG_GUARD_SECONDS)
        except subprocess.TimeoutExpired:
            pytest.fail("the runner did not exit after the signal")
        return SignalledRun(
            status=status,
            stderr=stderr_path.read_text(),
            seconds_from_signal_to_exit=time.monotonic() - signalled_at,
            is_process_group_gone=is_process_group_gone(runner.pid),
            temp_dir_entries=sorted(entry.name for entry in temp_dir.iterdir()),
            sandbox=sandbox,
        )
    finally:
        # A runner that left suites behind must not leave them
        # to block for a minute after the test ends.
        if not is_process_group_gone(runner.pid):
            os.killpg(runner.pid, signal.SIGKILL)
        if runner.poll() is None:
            runner.kill()
            runner.wait()


def send_ctrl_c_to_the_whole_group(runner_pid):
    os.killpg(runner_pid, signal.SIGINT)


def send_term_to_the_runner_alone(runner_pid):
    os.kill(runner_pid, signal.SIGTERM)


class TestStopOnSignal:
    class TestCtrlC:
        @pytest.fixture(scope="class")
        @classmethod
        def result(cls, tmp_path_factory, shared_stub):
            root = tmp_path_factory.mktemp("sandbox")
            block_fifo = root / "pytest.fifo"
            os.mkfifo(block_fifo)
            pytest_tool = FakeTool(
                expected_args=PYTEST_DEFAULTS,
                block_on_fifo=str(block_fifo),
                ignore_signal="INT",
                term_marker=str(root / "pytest-received-term"),
            )
            sandbox = build_sandbox(root, shared_stub, pytest_tool=pytest_tool)
            return run_runner_until_signalled(
                sandbox,
                started_markers=[root / "bin" / "pytest.calls"],
                send_signal=send_ctrl_c_to_the_whole_group,
            )

        def test_should_exit_130(self, result):
            assert result.status == INTERRUPTED_STATUS

        def test_should_send_sigterm_when_pytest_ignores_ctrl_c(self, result):
            assert (result.sandbox / "pytest-received-term").exists()

        def test_should_leave_no_process_of_its_group_running(self, result):
            assert result.is_process_group_gone

        def test_should_remove_its_temporary_log(self, result):
            assert result.temp_dir_entries == []

    class TestTermination:
        @pytest.fixture(scope="class", params=[False, True], ids=["handles-term", "ignores-term"])
        @classmethod
        def ignores_term(cls, request):
            return request.param

        @pytest.fixture(scope="class")
        @classmethod
        def result(cls, tmp_path_factory, shared_stub, ignores_term):
            root = tmp_path_factory.mktemp("sandbox")
            block_fifo = root / "pytest.fifo"
            os.mkfifo(block_fifo)
            pytest_tool = FakeTool(
                expected_args=PYTEST_DEFAULTS,
                block_on_fifo=str(block_fifo),
                ignore_signal="TERM" if ignores_term else "",
                term_marker="" if ignores_term else str(root / "pytest-received-term"),
            )
            sandbox = build_sandbox(root, shared_stub, pytest_tool=pytest_tool)
            return run_runner_until_signalled(
                sandbox,
                started_markers=[root / "bin" / "pytest.calls"],
                send_signal=send_term_to_the_runner_alone,
            )

        def test_should_exit_143(self, result):
            assert result.status == TERMINATED_STATUS

        def test_should_forward_term_to_pytest(self, result, ignores_term):
            assert (result.sandbox / "pytest-received-term").exists() is not ignores_term

        def test_should_leave_no_pytest_process_even_if_it_ignores_term(self, result):
            assert result.is_process_group_gone

        def test_should_finish_while_pytest_is_still_blocked(self, result):
            assert result.seconds_from_signal_to_exit < STOPPED_WITHIN_SECONDS

        def test_should_remove_its_temporary_log(self, result):
            assert result.temp_dir_entries == []

    class TestSignalWhileTheGateRuns:
        @pytest.fixture(
            scope="class",
            params=[
                (send_ctrl_c_to_the_whole_group, INTERRUPTED_STATUS),
                (send_term_to_the_runner_alone, TERMINATED_STATUS),
            ],
            ids=["ctrl-c-to-the-group", "term-to-the-runner"],
        )
        @classmethod
        def signal_case(cls, request):
            return request.param

        @pytest.fixture(scope="class")
        @classmethod
        def expected_status(cls, signal_case):
            return signal_case[1]

        @pytest.fixture(scope="class")
        @classmethod
        def result(cls, tmp_path_factory, shared_stub, signal_case):
            send_signal = signal_case[0]
            root = tmp_path_factory.mktemp("sandbox")
            block_fifo = root / "gate.fifo"
            os.mkfifo(block_fifo)
            sandbox = build_sandbox(
                root,
                shared_stub,
                gate=FakeTool(output=GO_LINE, block_on_fifo=str(block_fifo), expected_args=GATE_ARGS),
            )
            return run_runner_until_signalled(
                sandbox,
                started_markers=[Path(f"{root / GATE_RELATIVE_PATH}.calls")],
                send_signal=send_signal,
            )

        def test_should_exit_with_the_signals_status(self, result, expected_status):
            assert result.status == expected_status

        def test_should_print_no_traceback(self, result):
            assert "Traceback" not in result.stderr

        def test_should_not_report_a_headroom_refusal(self, result):
            assert "did NOT run" not in result.stderr

        def test_should_not_run_a_single_suite(self, result):
            assert pytest_calls(result) == []

        def test_should_leave_the_gate_stopped(self, result):
            assert result.is_process_group_gone

    class TestSignalIgnoredBeforeTheRunnerStarted:
        # A shell without job control starts a background job
        # with Ctrl-C ignored; the runner must keep that ignore.
        @pytest.fixture(
            scope="class",
            params=[
                (signal.SIGINT, send_ctrl_c_to_the_whole_group),
                (signal.SIGTERM, send_term_to_the_runner_alone),
            ],
            ids=["ctrl-c-ignored", "term-ignored"],
        )
        @classmethod
        def result(cls, tmp_path_factory, shared_stub, request):
            ignored_signal, send_signal = request.param
            root = tmp_path_factory.mktemp("sandbox")
            block_fifo = root / "release.fifo"
            os.mkfifo(block_fifo)
            pytest_tool = FakeTool(expected_args=PYTEST_DEFAULTS, block_on_fifo=str(block_fifo))
            sandbox = build_sandbox(root, shared_stub, pytest_tool=pytest_tool)

            # Held open by the test, so the release line lands
            # even when the suite already died to the signal.
            release_fd = os.open(block_fifo, os.O_RDWR)

            def signal_then_release(runner_pid):
                send_signal(runner_pid)
                os.write(release_fd, b"release\n")

            try:
                return run_runner_until_signalled(
                    sandbox,
                    started_markers=[root / "bin" / "pytest.calls"],
                    send_signal=signal_then_release,
                    preexec_fn=lambda: signal.signal(ignored_signal, signal.SIG_IGN),
                )
            finally:
                os.close(release_fd)

        def test_should_finish_the_run_as_if_no_signal_arrived(self, result):
            assert result.status == 0


def reported_cases(result):
    return sorted(re.findall(r"^pytest case: (.+)$", result.output, re.MULTILINE))


def test_exact_node_runs_only_the_passing_case_beside_a_failure(worker_sandbox):
    (worker_sandbox / "test_orders.py").write_text(
        "def test_pass(): pass\n"
        "def test_fail(): assert False\n"
    )
    selected = "test_orders.py::test_pass"
    result = run_runner(worker_sandbox, args=(selected, "--", "-n0"))
    assert result.status == 0, result.output
    assert reported_cases(result) == [selected]
    assert "pytest: 1 passed" in result.output


def test_exact_node_reports_the_selected_assertion_failure(worker_sandbox):
    (worker_sandbox / "test_orders.py").write_text("def test_total(): assert 2 == 3\n")
    selected = "test_orders.py::test_total"
    result = run_runner(worker_sandbox, args=(selected, "--", "-n0"))
    assert result.status == 1, result.output
    assert reported_cases(result) == [selected]
    assert "assert 2 == 3" in result.output


def test_exact_node_worker_reports_class_method_and_preserves_parameter_id(worker_sandbox):
    (worker_sandbox / "test_orders.py").write_text(
        "import pytest\n"
        "class TestOrders:\n"
        "    def test_total(self): pass\n"
        "@pytest.mark.parametrize('amount', [1, 2], ids=['a/../b::usd', 'eur'])\n"
        "def test_amount(amount): assert amount == 1\n"
    )
    method = "test_orders.py::TestOrders::test_total"
    parameter = "test_orders.py::test_amount[a/../b::usd]"
    result = run_runner(worker_sandbox, args=(f"./{method}", parameter, "--", "-n1"))
    assert result.status == 0, result.output
    assert reported_cases(result) == [method, parameter]
    assert "pytest: 2 passed" in result.output


def test_exact_node_rejects_empty_selector_before_running_the_file(worker_sandbox):
    result = run_runner(worker_sandbox, args=("test_invoice.py::", "--", "-n0"))
    assert result.status == 4, result.output
    assert not (worker_sandbox / "executed").exists()


@pytest.mark.parametrize(
    "selectors, flags",
    [
        pytest.param(("test_missing",), (), id="nonexistent"),
        pytest.param(("test_skipped",), (), id="skipped"),
        pytest.param(("test_invoice",), ("-k", "other"), id="deselected"),
        pytest.param(("test_invoice", "test_invoice"), (), id="duplicate"),
    ],
)
def test_exact_node_rejects_incomplete_or_duplicate_selection(worker_sandbox, selectors, flags):
    (worker_sandbox / "test_invoice.py").write_text(
        "import pytest\n"
        "def test_invoice(): pass\n"
        "@pytest.mark.skip(reason='pending')\n"
        "def test_skipped(): pass\n"
    )
    nodes = [f"test_invoice.py::{selector}" for selector in selectors]
    result = run_runner(worker_sandbox, args=(*nodes, "--", "-n0", *flags))
    assert result.status == 4, result.output


@pytest.mark.parametrize(
    "change, expected",
    [
        pytest.param("items[0] = sibling", ["test_other"], id="wrong-same-count"),
        pytest.param("items.append(sibling)", ["test_other", "test_selected"], id="extra"),
    ],
)
def test_exact_node_rejects_an_unrequested_passing_case(worker_sandbox, change, expected):
    with (worker_sandbox / "conftest.py").open("a") as conftest:
        conftest.write(
            "\ndef pytest_collection_modifyitems(items):\n"
            "    sibling = pytest.Function.from_parent(items[0].parent, name='test_other')\n"
            f"    {change}\n"
        )
    (worker_sandbox / "test_orders.py").write_text(
        "def test_selected(): pass\n"
        "def test_other(): pass\n"
    )
    result = run_runner(worker_sandbox, args=("test_orders.py::test_selected", "--", "-n0"))
    assert result.status == 4, result.output
    assert reported_cases(result) == [f"test_orders.py::{name}" for name in expected]


@pytest.fixture
def invoice_subtests(worker_sandbox):
    (worker_sandbox / "test_totals.py").write_text(
        "import unittest\n"
        "class TestTotals(unittest.TestCase):\n"
        "    def test_positive(self):\n"
        "        for total in (1, 2, 3):\n"
        "            with self.subTest(total=total):\n"
        "                self.assertGreater(total, 0)\n"
        "    def test_even(self):\n"
        "        for total in (2, 3, 4):\n"
        "            with self.subTest(total=total):\n"
        "                self.assertEqual(total % 2, 0, 'expected an even total')\n"
        "    def test_pending(self):\n"
        "        with self.subTest(total=1):\n"
        "            self.assertGreater(1, 0)\n"
        "        self.skipTest('pending')\n"
    )
    return worker_sandbox


def test_exact_node_subtests_pass(invoice_subtests):
    selected = "test_totals.py::TestTotals::test_positive"
    result = run_runner(invoice_subtests, args=(selected, "--", "-n0"))
    assert result.status == 0, result.output
    assert reported_cases(result) == [selected]


def test_exact_node_subtests_fail(invoice_subtests):
    selected = "test_totals.py::TestTotals::test_even"
    result = run_runner(invoice_subtests, args=(selected, "--", "-n1"))
    assert result.status == 1, result.output
    assert reported_cases(result) == [selected]
    assert "expected an even total" in result.output


def test_exact_node_subtests_skipped_parent(invoice_subtests):
    selected = "test_totals.py::TestTotals::test_pending"
    result = run_runner(invoice_subtests, args=(selected, "--", "-n0"))
    assert result.status == 4, result.output
    assert reported_cases(result) == [], result.output

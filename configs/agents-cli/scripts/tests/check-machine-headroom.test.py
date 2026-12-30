"""Blackbox tests for check-machine-headroom.py.

The measuring seam is injected: a fake machine, clock and sleep
drive the verdict, block and --wait logic, and a fake `psutil`
planted in sys.modules drives the real reader. The module is
loaded from its path inside a fixture because pytest cannot
import psutil. Two tests run the real script through its uv
shebang, so they need `uv` on PATH and fail without it.

Usage:
  ./run-tests.py <this file>
"""

import collections
import fcntl
import importlib.util
import os
import re
import select
import signal
import subprocess
import sys
import time
import types
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from linux_capacity import nested_cgroup

SCRIPT = Path(__file__).parent.parent / "check-machine-headroom.py"
CLI_SCRIPT = SCRIPT.parent.parent / SCRIPT.name if SCRIPT.parent.name == "mutants" else SCRIPT

MEBIBYTE = 1024 * 1024

PS_FIXTURE = (
    "  101  12.0  204800 /usr/bin/idle-ish\n"
    "  202 109.0 1048576 /usr/local/bin/node\n"
    "  303  86.4   51200 /System/Library/X Y.app/Contents/MacOS/Xprotect Service\n"
    "  404  48.5 4194304 mds_stores\n"
)

TOP_FIXTURE = (
    "Processes: 612 total, 3 running, 609 sleeping, 3121 threads\n"
    "\n"
    "PID    COMMAND          MEM   CMPRS\n"
    "35404  com.apple.Virtua 4105M 6476M\n"
    "35313  Google Chrome He 409M+ 1715M\n"
    "36753  jumpcloud-agent  96M   2G\n"
    "202    node             743M  85M-\n"
)

USAGE_LINE = 'HEADROOM=UNKNOWN reason="usage: check-machine-headroom.py [--wait [MAX_SECONDS]]"'


@pytest.fixture
def headroom(monkeypatch, tmp_path):
    read_text = Path.read_text

    def read_fixture(path, *args, **kwargs):
        if path.is_relative_to("/proc/self"):
            path = tmp_path / path.relative_to("/")
        return read_text(path, *args, **kwargs)

    monkeypatch.setattr(Path, "read_text", read_fixture)
    monkeypatch.setattr(os, "cpu_count", lambda: 8)
    monkeypatch.setattr(os, "process_cpu_count", lambda: 8, raising=False)
    monkeypatch.setattr(os, "sched_getaffinity", lambda pid: set(range(8)), raising=False)
    monkeypatch.delenv("UNIX_UTILS_AWAY", raising=False)
    spec = importlib.util.spec_from_file_location("check-machine-headroom", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, spec.name, module)
    spec.loader.exec_module(module)
    return module


def format_clock(epoch):
    return "%02d:%02d:%02d" % (epoch % 86400 // 3600, epoch % 3600 // 60, epoch % 60)


class FakeClock:
    def __init__(self):
        self.now = 45000
        self.sleeps = []

    def sleep(self, seconds):
        self.sleeps.append(seconds)
        self.now += seconds

    def read_now(self):
        return int(self.now)


class FakeMachine:
    """Each read sleeps the sample window, then yields a step"""

    def __init__(self, clock, steps, offenders=None):
        self.clock = clock
        self.steps = steps
        self.offenders_value = offenders
        self.read_count = 0

    def read(self, *, sample_seconds):
        self.clock.sleep(sample_seconds)
        step = self.steps[min(self.read_count, len(self.steps) - 1)]
        self.read_count += 1
        if isinstance(step, Exception):
            raise step
        return step

    def offenders(self):
        if self.offenders_value is None:
            raise AssertionError("offenders were read for a verdict that needs none")
        if isinstance(self.offenders_value, Exception):
            raise self.offenders_value
        return self.offenders_value


class Session:
    def __init__(self, headroom, jitter=0.5):
        self.headroom = headroom
        self.jitter = jitter
        self.clock = FakeClock()
        self.out = []
        self.err = []

    def runtime(self, machine):
        return self.headroom.Runtime(
            machine=machine,
            sleep=self.clock.sleep,
            now=self.clock.read_now,
            clock_text=format_clock,
            draw_jitter=lambda: self.jitter,
            out=self.out.append,
            err=self.err.append,
        )

    def run(self, argv, machine, env=None):
        return self.headroom.run(argv, env or {}, self.runtime(machine))

    def fake_machine(self, steps, offenders=None):
        return FakeMachine(self.clock, steps, offenders)

    @property
    def err_text(self):
        return "\n".join(self.err)


def reading(headroom, **overrides):
    values = dict(
        cpu_free_pct=49.0,
        mem_total_mb=16000,
        mem_avail_mb=6000,
        swap_total_mb=0,
        swap_used_mb=0,
        disk_free_mb=20480,
    )
    values.update(overrides)
    return headroom.Reading(**values)


def quiet_offenders(headroom):
    return headroom.Offenders(cpu="", mem="", swap="", mem_label="top", swap_label="top")


class FakeProcess:
    def __init__(self, pid, name, cpu):
        self.pid = pid
        self._name = name
        self._cpu = cpu
        self._reads = 0

    def cpu_percent(self, interval):
        self._reads += 1
        return 0.0 if self._reads == 1 else self._cpu

    def name(self):
        return self._name


MacCpuTimes = collections.namedtuple("MacCpuTimes", "user nice system idle")
LinuxCpuTimes = collections.namedtuple("LinuxCpuTimes", "user nice system idle iowait guest guest_nice")


def steady_cpu_times(busy):
    """Each read adds 100 s of CPU time, busy% of it busy."""
    reads = []

    def read():
        reads.append(None)
        elapsed = 100.0 * len(reads)
        return MacCpuTimes(user=elapsed * busy / 100, nice=0.0, system=0.0, idle=elapsed * (100 - busy) / 100)

    return read


def cpu_times_in_order(*readings):
    """Returns each reading in turn, then repeats the last."""
    reads = []

    def read():
        reads.append(None)
        return readings[min(len(reads), len(readings)) - 1]

    return read


def fake_psutil(*, memory_mb, cpu_times, psutil_percent=None, swap_mb=(0, 0), processes=()):
    """psutil_percent: what psutil's own cpu_percent reports;
    left out, the fake has no cpu_percent at all. Each
    cpu_times() call is logged in the fake's events list."""
    total_mb, available_mb = memory_mb
    swap_total_mb, swap_used_mb = swap_mb

    class PsutilError(Exception):
        pass

    events = []

    def logged_cpu_times():
        events.append("cpu-times")
        return cpu_times()

    optional = {} if psutil_percent is None else {"cpu_percent": lambda interval: psutil_percent}
    return types.SimpleNamespace(
        **optional,
        events=events,
        Error=PsutilError,
        cpu_times=logged_cpu_times,
        process_iter=lambda: list(processes),
        virtual_memory=lambda: types.SimpleNamespace(
            total=int(total_mb * MEBIBYTE), available=int(available_mb * MEBIBYTE)
        ),
        swap_memory=lambda: types.SimpleNamespace(total=swap_total_mb * MEBIBYTE, used=swap_used_mb * MEBIBYTE),
    )


def commands(**outputs):
    """A run_command fake; a tool left out is not installed."""

    def run_command(argv):
        if argv[0] not in outputs:
            raise FileNotFoundError(argv[0])
        return outputs[argv[0]]

    return run_command


def system_machine(headroom, session, **tool_overrides):
    values = dict(
        platform="linux",
        sleep=session.clock.sleep,
        run_command=commands(),
        proc_root="/nonexistent-proc",
        disk_free_bytes=lambda: 20480 * MEBIBYTE,
    )
    values.update(tool_overrides)
    return headroom.SystemMachine(headroom.SystemTools(**values))


def linux_memory_status(headroom, monkeypatch, root):
    session = Session(headroom)
    psutil = fake_psutil(cpu_times=steady_cpu_times(51.0), memory_mb=(16000, 6000))
    monkeypatch.setitem(sys.modules, "psutil", psutil)
    machine = system_machine(headroom, session, proc_root=str(root / "proc"))
    status = session.run([], machine)
    return status, session.out


def memory_files(group, maximum, current):
    (group / "memory.max").write_text(maximum)
    (group / "memory.current").write_text(str(current * MEBIBYTE))


class TestCapacityRepairs:
    @pytest.mark.parametrize("membership", [
        "0::/limited", "2:memory:/limited", "2:memory:/limited\n0::/jobs/checks",
    ], ids=["unmounted v2", "legacy memory", "hybrid memory"])
    def test_report_unknown_when_linux_memory_constraints_cannot_be_resolved(
        self, headroom, monkeypatch, tmp_path, membership,
    ):
        nested_cgroup(tmp_path)
        proc = tmp_path / "proc/self"
        (proc / "cgroup").write_text("1:name=systemd:/user.slice\n")
        status, lines = linux_memory_status(headroom, monkeypatch, tmp_path)
        assert status == 0, lines
        assert " mem_avail_mb=6000 " in lines[0]
        if membership == "0::/limited":
            (proc / "mountinfo").write_text("31 22 0:27 / /proc rw - proc proc rw\n")
        (proc / "cgroup").write_text(membership + "\n")
        status, lines = linux_memory_status(headroom, monkeypatch, tmp_path)
        assert status == 2, lines
        assert lines[0].startswith("HEADROOM=UNKNOWN")


class TestSharedCapacity:
    @pytest.mark.parametrize(("cores", "mode", "expected"), [
        (1, "0", 0), (2, "0", 0), (3, "0", 1), (4, "0", 2), (5, "0", 3), (8, "0", 6), (12, "0", 9),
        (1, "1", 0), (2, "1", 0), (3, "1", 1), (4, "1", 2), (5, "1", 3), (8, "1", 6), (12, "1", 10),
    ])
    @pytest.mark.parametrize("args", [[], ["--wait"]], ids=["once", "wait"])
    def test_machine_offer_is_independent_of_active_slots(
        self, headroom, monkeypatch, tmp_path, cores, mode, expected, args,
    ):
        monkeypatch.setenv("HOME", str(tmp_path))
        monkeypatch.setenv("UNIX_UTILS_AWAY", mode)
        monkeypatch.setattr(os, "cpu_count", lambda: cores)
        monkeypatch.setattr(os, "process_cpu_count", lambda: cores)
        monkeypatch.setattr(os, "sched_getaffinity", lambda pid: set(range(cores)))
        directory = tmp_path / ".unix-utils-pytest-slots"
        directory.mkdir()
        with (directory / "0").open("a") as busy:
            fcntl.flock(busy, fcntl.LOCK_EX)
            before = {path: path.stat().st_mtime_ns for path in [directory, directory / "0"]}
            session = Session(headroom)
            machine = session.fake_machine([reading(headroom, cpu_free_pct=99.0)], quiet_offenders(headroom))
            status = session.run(args, machine, env=dict(os.environ))
            verdict = (1, "HEADROOM=NO-GO") if expected == 0 else (0, "HEADROOM=GO")
            assert (status, session.out[0].split()[0]) == verdict, session.out
            assert machine.read_count == 1
            assert session.clock.sleeps == [1]
            assert f"machine_offer={expected}" in session.out[0].split()
            assert {path: path.stat().st_mtime_ns for path in [directory, *directory.iterdir()]} == before

    @pytest.mark.parametrize("limits", [
        (4096, 8000, 1024, 1),
        (12000, 4096, 3072, 0),
    ], ids=["tighter ancestor", "tighter child"])
    def test_respect_the_tighter_memory_limit_of_a_linux_cgroup_and_its_ancestors(
        self, headroom, monkeypatch, tmp_path, limits,
    ):
        parent, leaf, available, status = limits
        child = nested_cgroup(tmp_path)
        memory_files(child.parent.parent, "max", 0)
        memory_files(child.parent, str(parent * MEBIBYTE), 3072)
        memory_files(child, str(leaf * MEBIBYTE), 1024)
        result, lines = linux_memory_status(headroom, monkeypatch, tmp_path)
        assert result == status, lines
        assert f" mem_avail_mb={available} " in lines[0]

    @pytest.mark.parametrize("invalid_reading", [
        ("memory.max", "broken"),
        ("memory.current", "-1"),
    ], ids=["memory.max-broken", "memory.current--1"])
    def test_withhold_permission_when_a_constrained_memory_reading_is_invalid(
        self, headroom, monkeypatch, tmp_path, invalid_reading,
    ):
        field, value = invalid_reading
        child = nested_cgroup(tmp_path)
        memory_files(child.parent.parent, "max", 0)
        memory_files(child.parent, str(4096 * MEBIBYTE), 100)
        memory_files(child, "max", 0)
        (child.parent / field).write_text(value)
        status, lines = linux_memory_status(headroom, monkeypatch, tmp_path)
        assert status == 2, lines
        assert lines[0].startswith("HEADROOM=UNKNOWN")


@pytest.mark.parametrize("limit", ["max", str(12000 * MEBIBYTE), None])
def test_keep_the_hosts_available_ram_when_it_is_the_tightest_constraint(headroom, monkeypatch, tmp_path, limit):
    if limit is not None:
        child = nested_cgroup(tmp_path)
        for group in (child, child.parent, child.parent.parent):
            memory_files(group, limit, 1024)
    status, lines = linux_memory_status(headroom, monkeypatch, tmp_path)
    assert status == 0, lines
    assert " mem_avail_mb=6000 " in lines[0]


def write_swap_status_files(proc_root):
    entries = {
        "505": "Name:\tjava\nVmSwap:\t 2097152 kB\n",
        "202": "Name:\tnode\nVmSwap:\t  524288 kB\n",
        "404": "Name:\tmds_stores\nVmSwap:\t       0 kB\n",
        "2": "Name:\tkthreadd\n",
    }
    for pid, text in entries.items():
        (proc_root / pid).mkdir(parents=True)
        (proc_root / pid / "status").write_text(text)


# --------------------------------------------------------
# One-shot check: gates, verdict line, exit codes
# --------------------------------------------------------


def test_go_when_sampled_cpu_available_ram_and_free_disk_are_all_above_their_floors(headroom):
    session = Session(headroom)
    status = session.run([], session.fake_machine([reading(headroom)]))
    assert (session.out, session.err, status) == (
        [
            "HEADROOM=GO cpu_busy_pct=51.0 cpu_free_pct=49.0 min_cpu_free_pct=16 mem_total_mb=16000 mem_avail_mb=6000 mem_free_pct=37.5 min_mem_avail_mb=2048 swap_total_mb=0 swap_used_mb=0 swap_used_pct=0.0 disk_free_mb=20480 min_disk_mb=5120 machine_offer=6"
        ],
        [],
        0,
    )


def test_no_go_citing_cpu_when_only_the_sampled_cpu_free_share_is_below_16_percent(headroom):
    session = Session(headroom)
    machine = session.fake_machine([reading(headroom, cpu_free_pct=4.397)], quiet_offenders(headroom))
    status = session.run([], machine)
    assert (session.out, status) == (
        [
            'HEADROOM=NO-GO cpu_busy_pct=95.6 cpu_free_pct=4.4 min_cpu_free_pct=16 mem_total_mb=16000 mem_avail_mb=6000 mem_free_pct=37.5 min_mem_avail_mb=2048 swap_total_mb=0 swap_used_mb=0 swap_used_pct=0.0 disk_free_mb=20480 min_disk_mb=5120 reason="CPU 4.4% free, need >= 16%"'
        ],
        1,
    )


def test_no_go_citing_ram_when_only_available_memory_is_below_2048_mb(headroom):
    session = Session(headroom)
    machine = session.fake_machine([reading(headroom, mem_avail_mb=1920)], quiet_offenders(headroom))
    status = session.run([], machine)
    assert (session.out, status) == (
        [
            'HEADROOM=NO-GO cpu_busy_pct=51.0 cpu_free_pct=49.0 min_cpu_free_pct=16 mem_total_mb=16000 mem_avail_mb=1920 mem_free_pct=12.0 min_mem_avail_mb=2048 swap_total_mb=0 swap_used_mb=0 swap_used_pct=0.0 disk_free_mb=20480 min_disk_mb=5120 reason="RAM 1920 MB available, need >= 2048 MB"'
        ],
        1,
    )


def test_no_go_citing_ram_on_a_small_machine_that_has_23_percent_available_but_under_2048_mb(headroom):
    session = Session(headroom)
    small = reading(headroom, mem_total_mb=8192, mem_avail_mb=1900)
    status = session.run([], session.fake_machine([small], quiet_offenders(headroom)))
    assert (session.out, status) == (
        [
            'HEADROOM=NO-GO cpu_busy_pct=51.0 cpu_free_pct=49.0 min_cpu_free_pct=16 mem_total_mb=8192 mem_avail_mb=1900 mem_free_pct=23.2 min_mem_avail_mb=2048 swap_total_mb=0 swap_used_mb=0 swap_used_pct=0.0 disk_free_mb=20480 min_disk_mb=5120 reason="RAM 1900 MB available, need >= 2048 MB"'
        ],
        1,
    )


def test_goes_on_a_large_machine_with_3000_mb_available_though_that_is_under_10_percent_of_total(headroom):
    session = Session(headroom)
    large = reading(headroom, mem_total_mb=32768, mem_avail_mb=3000)
    status = session.run([], session.fake_machine([large]))
    assert (session.out, status) == (
        [
            "HEADROOM=GO cpu_busy_pct=51.0 cpu_free_pct=49.0 min_cpu_free_pct=16 mem_total_mb=32768 mem_avail_mb=3000 mem_free_pct=9.2 min_mem_avail_mb=2048 swap_total_mb=0 swap_used_mb=0 swap_used_pct=0.0 disk_free_mb=20480 min_disk_mb=5120 machine_offer=6"
        ],
        0,
    )


def test_no_go_citing_disk_when_only_free_disk_is_below_5120_mb(headroom):
    session = Session(headroom)
    machine = session.fake_machine([reading(headroom, disk_free_mb=1024)], quiet_offenders(headroom))
    status = session.run([], machine)
    assert (session.out, status) == (
        [
            'HEADROOM=NO-GO cpu_busy_pct=51.0 cpu_free_pct=49.0 min_cpu_free_pct=16 mem_total_mb=16000 mem_avail_mb=6000 mem_free_pct=37.5 min_mem_avail_mb=2048 swap_total_mb=0 swap_used_mb=0 swap_used_pct=0.0 disk_free_mb=1024 min_disk_mb=5120 reason="disk 1024 MB free, need >= 5120 MB"'
        ],
        1,
    )


def test_joins_every_failing_gate_reason_with_semicolons_when_cpu_ram_and_disk_all_fail(headroom):
    session = Session(headroom)
    failing = reading(headroom, cpu_free_pct=4.397, mem_avail_mb=1920, disk_free_mb=1024)
    status = session.run([], session.fake_machine([failing], quiet_offenders(headroom)))
    assert (session.out, status) == (
        [
            'HEADROOM=NO-GO cpu_busy_pct=95.6 cpu_free_pct=4.4 min_cpu_free_pct=16 mem_total_mb=16000 mem_avail_mb=1920 mem_free_pct=12.0 min_mem_avail_mb=2048 swap_total_mb=0 swap_used_mb=0 swap_used_pct=0.0 disk_free_mb=1024 min_disk_mb=5120 reason="CPU 4.4% free, need >= 16%; RAM 1920 MB available, need >= 2048 MB; disk 1024 MB free, need >= 5120 MB"'
        ],
        1,
    )


FLIPPED_CPU_FLOOR = (
    {"HEADROOM_MIN_FREE_CPU_PCT": "4"},
    {"cpu_free_pct": 4.397},
    "HEADROOM=GO cpu_busy_pct=95.6 cpu_free_pct=4.4 min_cpu_free_pct=4 mem_total_mb=16000 mem_avail_mb=6000 mem_free_pct=37.5 min_mem_avail_mb=2048 swap_total_mb=0 swap_used_mb=0 swap_used_pct=0.0 disk_free_mb=20480 min_disk_mb=5120 machine_offer=6",
)

FLIPPED_RAM_FLOOR = (
    {"HEADROOM_MIN_FREE_MEM_MB": "1024"},
    {"mem_avail_mb": 1920},
    "HEADROOM=GO cpu_busy_pct=51.0 cpu_free_pct=49.0 min_cpu_free_pct=16 mem_total_mb=16000 mem_avail_mb=1920 mem_free_pct=12.0 min_mem_avail_mb=1024 swap_total_mb=0 swap_used_mb=0 swap_used_pct=0.0 disk_free_mb=20480 min_disk_mb=5120 machine_offer=6",
)

FLIPPED_DISK_FLOOR = (
    {"HEADROOM_MIN_FREE_DISK_MB": "512"},
    {"disk_free_mb": 1024},
    "HEADROOM=GO cpu_busy_pct=51.0 cpu_free_pct=49.0 min_cpu_free_pct=16 mem_total_mb=16000 mem_avail_mb=6000 mem_free_pct=37.5 min_mem_avail_mb=2048 swap_total_mb=0 swap_used_mb=0 swap_used_pct=0.0 disk_free_mb=1024 min_disk_mb=512 machine_offer=6",
)


@pytest.mark.parametrize(
    ("env", "overrides", "expected_line"),
    [FLIPPED_CPU_FLOOR, FLIPPED_RAM_FLOOR, FLIPPED_DISK_FLOOR],
    ids=["cpu floor", "ram floor", "disk floor"],
)
def test_flips_a_default_failing_gate_to_go_when_its_floor_is_lowered_by_environment(
    headroom, env, overrides, expected_line
):
    session = Session(headroom)
    status = session.run([], session.fake_machine([reading(headroom, **overrides)]), env)
    assert (session.out, status) == ([expected_line], 0)


def test_goes_when_cpu_free_rounds_to_exactly_16_percent_ram_is_exactly_2048_mb_and_disk_is_exactly_5120_mb(headroom):
    # 15.96 CPU free is printed as 16.0; the gate compares the
    # printed value, so it passes.
    session = Session(headroom)
    at_floor = reading(headroom, cpu_free_pct=15.96, mem_avail_mb=2048, disk_free_mb=5120)
    status = session.run([], session.fake_machine([at_floor]))
    assert (session.out, status) == (
        [
            "HEADROOM=GO cpu_busy_pct=84.0 cpu_free_pct=16.0 min_cpu_free_pct=16 mem_total_mb=16000 mem_avail_mb=2048 mem_free_pct=12.8 min_mem_avail_mb=2048 swap_total_mb=0 swap_used_mb=0 swap_used_pct=0.0 disk_free_mb=5120 min_disk_mb=5120 machine_offer=6"
        ],
        0,
    )


def test_reports_swap_use_and_still_goes_when_swap_is_nearly_full(headroom):
    session = Session(headroom)
    swapping = reading(headroom, swap_total_mb=11264, swap_used_mb=10356)
    status = session.run([], session.fake_machine([swapping]))
    assert (session.out, status) == (
        [
            "HEADROOM=GO cpu_busy_pct=51.0 cpu_free_pct=49.0 min_cpu_free_pct=16 mem_total_mb=16000 mem_avail_mb=6000 mem_free_pct=37.5 min_mem_avail_mb=2048 swap_total_mb=11264 swap_used_mb=10356 swap_used_pct=91.9 disk_free_mb=20480 min_disk_mb=5120 machine_offer=6"
        ],
        0,
    )


def test_prints_exactly_one_stdout_line_starting_with_the_verdict_on_go(headroom):
    session = Session(headroom)
    session.run([], session.fake_machine([reading(headroom)]))
    assert len(session.out) == 1
    assert session.out[0].startswith("HEADROOM=GO ")


def test_prints_nothing_to_stderr_on_go(headroom):
    session = Session(headroom)
    session.run([], session.fake_machine([reading(headroom)]))
    assert session.err == []


def test_prints_the_verdict_on_stdout_and_the_readable_block_on_stderr_when_no_go(headroom):
    session = Session(headroom)
    offenders = headroom.Offenders(cpu="node (pid 202) 109.0%", mem="", swap="", mem_label="top", swap_label="top")
    machine = session.fake_machine([reading(headroom, cpu_free_pct=4.397)], offenders)
    status = session.run([], machine)
    assert (status, len(session.out), session.out[0][:15], session.err_text) == (
        1,
        1,
        "HEADROOM=NO-GO ",
        "CPU   95.6% busy, 4.4% free (need >= 16% free) - NO-GO\n"
        "      top: node (pid 202) 109.0%\n"
        "RAM   10000 of 16000 MB used, 37.5% free (need >= 2048 MB available) - GO\n"
        "      top: none\n"
        "Swap  0 of 0 MB used (0.0%) - report only\n"
        "      top: none\n"
        "Disk  20480 MB free (need >= 5120 MB) - GO",
    )


def test_is_unknown_with_exit_2_when_a_gate_cannot_be_measured(headroom):
    session = Session(headroom)
    unreadable = headroom.MeasurementError("psutil could not read CPU, memory, swap or disk: boom")
    status = session.run([], session.fake_machine([unreadable]))
    assert (session.out, session.err, status) == (
        ['HEADROOM=UNKNOWN reason="psutil could not read CPU, memory, swap or disk: boom"'],
        [],
        2,
    )


def test_is_unknown_naming_the_setting_when_a_floor_in_the_environment_is_not_a_number(headroom):
    session = Session(headroom)
    status = session.run([], session.fake_machine([reading(headroom)]), {"HEADROOM_MIN_FREE_CPU_PCT": "abc"})
    assert (session.out, status) == (['HEADROOM=UNKNOWN reason="HEADROOM_MIN_FREE_CPU_PCT must be a number, got abc"'], 2)


@pytest.mark.parametrize("sample_seconds", ["0", "0.0", "0.5", "0.999"])
def test_is_unknown_naming_the_setting_and_its_1_second_minimum_when_the_cpu_sample_window_is_shorter(
    headroom, sample_seconds
):
    # macOS CPU counters tick about once a second, so a
    # shorter window can catch none of a busy machine's time.
    session = Session(headroom)
    machine = session.fake_machine([reading(headroom)])
    status = session.run([], machine, {"HEADROOM_CPU_SAMPLE_SECONDS": sample_seconds})
    assert (session.out, status, machine.read_count) == (
        [f'HEADROOM=UNKNOWN reason="HEADROOM_CPU_SAMPLE_SECONDS must be at least 1, got {sample_seconds}"'],
        2,
        0,
    )


def test_prints_only_the_unknown_verdict_when_listing_offenders_fails_after_a_one_shot_no_go(headroom):
    session = Session(headroom)
    busy = reading(headroom, cpu_free_pct=4.397)
    machine = session.fake_machine([busy], offenders=ValueError("ps crashed"))
    status = session.run([], machine)
    assert (session.out, status) == (['HEADROOM=UNKNOWN reason="unexpected ValueError: ps crashed"'], 2)


def test_prints_usage_and_exits_0_for_help(headroom):
    session = Session(headroom)
    status = session.run(["--help"], session.fake_machine([reading(headroom)]))
    assert (status, session.out[0].splitlines()[0]) == (0, "usage: check-machine-headroom.py [--wait [MAX_SECONDS]]")


def test_leaves_the_working_directory_untouched_after_repeated_checks(headroom, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    session = Session(headroom)
    machine = session.fake_machine([reading(headroom)])
    for _ in range(3):
        session.run([], machine)
    assert list(tmp_path.iterdir()) == []


# --------------------------------------------------------
# The real reader, driven through a fake psutil
# --------------------------------------------------------


@pytest.mark.parametrize("platform", ["linux", "darwin"])
def test_reads_cpu_time_counters_then_sleeps_the_sample_window_once_then_reads_them_again(
    headroom, monkeypatch, platform
):
    session = Session(headroom)
    psutil = fake_psutil(cpu_times=steady_cpu_times(51.0), memory_mb=(16000, 6000))
    monkeypatch.setitem(sys.modules, "psutil", psutil)
    def sleep(seconds):
        psutil.events.append(f"sleep:{seconds}")

    system_machine(headroom, session, platform=platform, sleep=sleep).read(sample_seconds=3.0)
    assert psutil.events == ["cpu-times", "sleep:3.0", "cpu-times"]


@pytest.mark.parametrize(
    ("platform", "readings", "free_pct"),
    [
        (
            "darwin",
            (
                MacCpuTimes(user=1000.0, nice=0.0, system=500.0, idle=8500.0),
                MacCpuTimes(user=1061.3, nice=0.0, system=520.0, idle=8518.7),
            ),
            18.7,
        ),
        (
            "linux",
            (
                LinuxCpuTimes(1000.0, 40.0, 500.0, 8000.0, 200.0, 0.0, 0.0),
                LinuxCpuTimes(1047.0, 40.0, 513.0, 8025.0, 215.0, 0.0, 0.0),
            ),
            40.0,
        ),
        (
            "linux",
            (
                LinuxCpuTimes(1000.0, 40.0, 500.0, 8000.0, 200.0, 100.0, 10.0),
                LinuxCpuTimes(1060.0, 45.0, 515.0, 8020.0, 200.0, 120.0, 15.0),
            ),
            20.0,
        ),
    ],
    ids=["macos idle", "linux iowait counted as idle", "linux guest time counted once"],
)
def test_takes_free_cpu_as_the_idle_share_of_the_cpu_time_that_passed_between_its_two_counter_readings(
    headroom, monkeypatch, platform, readings, free_pct
):
    session = Session(headroom)
    psutil = fake_psutil(memory_mb=(16000, 6000), cpu_times=cpu_times_in_order(*readings))
    monkeypatch.setitem(sys.modules, "psutil", psutil)
    got = system_machine(headroom, session, platform=platform).read(sample_seconds=1.0)
    assert got.cpu_free_pct == pytest.approx(free_pct)


def test_is_no_go_on_a_91_percent_busy_machine_even_when_psutil_own_cpu_percent_window_saw_no_cpu_time(
    headroom, monkeypatch
):
    # Measured on macOS: counters tick in bursts, so psutil's
    # own window can miss them while the script's sees them.
    session = Session(headroom)
    before = MacCpuTimes(user=1000.0, nice=0.0, system=500.0, idle=8500.0)
    after = MacCpuTimes(user=1080.0, nice=0.0, system=511.0, idle=8509.0)
    psutil = fake_psutil(memory_mb=(16000, 6000), cpu_times=cpu_times_in_order(before, after), psutil_percent=0.0)
    monkeypatch.setitem(sys.modules, "psutil", psutil)
    status = session.run([], system_machine(headroom, session, platform="darwin"))
    assert (status, session.out[0].split()[:3]) == (
        1,
        ["HEADROOM=NO-GO", "cpu_busy_pct=91.0", "cpu_free_pct=9.0"],
    )


def test_sleeps_the_cpu_sample_window_set_in_the_environment(headroom, monkeypatch):
    session = Session(headroom)
    monkeypatch.setitem(sys.modules, "psutil", fake_psutil(cpu_times=steady_cpu_times(51.0), memory_mb=(16000, 6000)))
    status = session.run([], system_machine(headroom, session), {"HEADROOM_CPU_SAMPLE_SECONDS": "2.5"})
    assert (status, session.clock.sleeps) == (0, [2.5])


def test_converts_psutil_bytes_to_whole_mebibytes_for_cpu_memory_swap_and_disk(headroom, monkeypatch):
    session = Session(headroom)
    monkeypatch.setitem(
        sys.modules,
        "psutil",
        fake_psutil(cpu_times=steady_cpu_times(51.0), memory_mb=(16000, 6000), swap_mb=(11264, 10356)),
    )
    got = system_machine(headroom, session).read(sample_seconds=1.0)
    assert got == headroom.Reading(
        cpu_free_pct=49.0,
        mem_total_mb=16000,
        mem_avail_mb=6000,
        swap_total_mb=11264,
        swap_used_mb=10356,
        disk_free_mb=20480,
    )


def test_goes_on_macos_when_sampled_idle_available_memory_and_disk_are_above_their_floors(headroom, monkeypatch):
    session = Session(headroom)
    monkeypatch.setitem(
        sys.modules,
        "psutil",
        fake_psutil(cpu_times=steady_cpu_times(37.63), memory_mb=(16384, 6000)),
    )
    machine = system_machine(headroom, session, platform="darwin", disk_free_bytes=lambda: 102400 * MEBIBYTE)
    status = session.run([], machine)
    assert (session.out, status) == (
        [
            "HEADROOM=GO cpu_busy_pct=37.6 cpu_free_pct=62.4 min_cpu_free_pct=16 mem_total_mb=16384 mem_avail_mb=6000 mem_free_pct=36.6 min_mem_avail_mb=2048 swap_total_mb=0 swap_used_mb=0 swap_used_pct=0.0 disk_free_mb=102400 min_disk_mb=5120 machine_offer=6"
        ],
        0,
    )


def test_is_unknown_when_psutil_fails_to_read_memory(headroom, monkeypatch):
    session = Session(headroom)
    psutil = fake_psutil(cpu_times=steady_cpu_times(51.0), memory_mb=(16000, 6000))

    def broken_memory():
        raise psutil.Error("boom")

    psutil.virtual_memory = broken_memory
    monkeypatch.setitem(sys.modules, "psutil", psutil)
    status = session.run([], system_machine(headroom, session))
    assert (session.out, status) == (['HEADROOM=UNKNOWN reason="psutil could not read CPU, memory, swap or disk: boom"'], 2)


def test_is_unknown_instead_of_free_when_the_cpu_time_counters_did_not_advance_across_the_sample(headroom, monkeypatch):
    session = Session(headroom)
    stalled_times = MacCpuTimes(user=1000.0, nice=0.0, system=500.0, idle=8500.0)
    stalled = fake_psutil(memory_mb=(16000, 6000), cpu_times=cpu_times_in_order(stalled_times))
    monkeypatch.setitem(sys.modules, "psutil", stalled)
    status = session.run([], system_machine(headroom, session))
    assert (session.out, status) == (['HEADROOM=UNKNOWN reason="cpu time counters did not advance during the sample"'], 2)


@pytest.mark.parametrize(("total_mb", "total_bytes"), [(0, 0), (0.5, 524288)], ids=["none", "half a MiB"])
def test_is_unknown_naming_the_total_when_psutil_reports_under_1_mib_of_total_memory(
    headroom, monkeypatch, total_mb, total_bytes
):
    session = Session(headroom)
    monkeypatch.setitem(sys.modules, "psutil", fake_psutil(cpu_times=steady_cpu_times(51.0), memory_mb=(total_mb, 0)))
    status = session.run([], system_machine(headroom, session))
    assert (session.out, session.err, status) == (
        [f'HEADROOM=UNKNOWN reason="psutil reported {total_bytes} bytes of total memory, under 1 MiB"'],
        [],
        2,
    )


def test_is_unknown_when_psutil_cannot_be_imported(headroom, monkeypatch):
    session = Session(headroom)
    monkeypatch.setitem(sys.modules, "psutil", None)
    status = session.run([], system_machine(headroom, session))
    assert status == 2
    assert session.out[0].startswith('HEADROOM=UNKNOWN reason="psutil is not importable')


def test_should_name_running_the_script_by_its_path_when_psutil_is_not_importable(headroom, monkeypatch):
    # `python3 <path>` bypasses the uv shebang that installs
    # psutil; an agent read the bare import error as "cannot
    # run here" and skipped the headroom check.
    session = Session(headroom)
    monkeypatch.setitem(sys.modules, "psutil", None)
    status = session.run([], system_machine(headroom, session))
    assert (status, len(session.out)) == (2, 1)
    shape = re.fullmatch(r'HEADROOM=UNKNOWN reason="(psutil is not importable[^"]*)"', session.out[0])
    assert shape is not None, session.out[0]
    reason = shape.group(1)
    assert reason.endswith("; run this script by its path so its"
                           " `uv run --script` shebang installs psutil, not through `python3 <path>`"), reason


def test_is_unknown_naming_the_platform_when_it_is_neither_linux_nor_macos(headroom):
    session = Session(headroom)
    status = session.run([], system_machine(headroom, session, platform="freebsd14"))
    assert (session.out, status) == (
        ['HEADROOM=UNKNOWN reason="unsupported platform freebsd14; cannot measure CPU or memory"'],
        2,
    )


# --------------------------------------------------------
# NO-GO block: top offenders per resource
# --------------------------------------------------------


def test_prints_each_gate_reading_and_its_top_3_processes_to_stderr_on_linux(headroom, monkeypatch, tmp_path):
    write_swap_status_files(tmp_path)
    session = Session(headroom)
    processes = [
        FakeProcess(101, "idle-ish", 12.0),
        FakeProcess(202, "node", 109.0),
        FakeProcess(303, "Xprotect Service", 86.4),
        FakeProcess(404, "mds_stores", 48.5),
    ]
    monkeypatch.setitem(
        sys.modules,
        "psutil",
        fake_psutil(
            cpu_times=steady_cpu_times(95.6),
            memory_mb=(16000, 6000),
            swap_mb=(11264, 10356),
            processes=processes,
        ),
    )
    machine = system_machine(headroom, session, run_command=commands(ps=PS_FIXTURE), proc_root=str(tmp_path))
    session.run([], machine)
    assert session.err_text == (
        "CPU   95.6% busy, 4.4% free (need >= 16% free) - NO-GO\n"
        "      top: node (pid 202) 109.0%, Xprotect Service (pid 303) 86.4%, mds_stores (pid 404) 48.5%\n"
        "RAM   10000 of 16000 MB used, 37.5% free (need >= 2048 MB available) - GO\n"
        "      top: mds_stores (pid 404) 4096 MB, node (pid 202) 1024 MB, idle-ish (pid 101) 200 MB\n"
        "Swap  10356 of 11264 MB used (91.9%) - report only\n"
        "      top: java (pid 505) 2048 MB, node (pid 202) 512 MB\n"
        "Disk  20480 MB free (need >= 5120 MB) - GO"
    )


def test_ranks_the_remaining_linux_cpu_offenders_when_processes_vanish_mid_sample(headroom, monkeypatch, tmp_path):
    write_swap_status_files(tmp_path)
    session = Session(headroom)
    processes = []
    psutil = fake_psutil(
        cpu_times=steady_cpu_times(95.6), memory_mb=(16000, 6000), processes=processes
    )

    class VanishingProcess(FakeProcess):
        def __init__(self, pid, name, vanishes_on_read):
            super().__init__(pid, name, 70.0)
            self._vanishes_on_read = vanishes_on_read

        def cpu_percent(self, interval):
            if self._reads + 1 == self._vanishes_on_read:
                raise psutil.Error("process vanished")
            return super().cpu_percent(interval)

    processes.extend(
        [
            VanishingProcess(11, "gone-before-sample", vanishes_on_read=1),
            FakeProcess(202, "node", 109.0),
            VanishingProcess(22, "gone-after-sample", vanishes_on_read=2),
            FakeProcess(303, "Xprotect Service", 86.4),
        ]
    )
    monkeypatch.setitem(sys.modules, "psutil", psutil)
    machine = system_machine(headroom, session, run_command=commands(ps=PS_FIXTURE), proc_root=str(tmp_path))
    session.run([], machine)
    assert "      top: node (pid 202) 109.0%, Xprotect Service (pid 303) 86.4%\n" in session.err_text


def test_ranks_macos_ram_by_footprint_and_swap_by_compressed_memory_labelled_so(headroom, monkeypatch):
    session = Session(headroom)
    monkeypatch.setitem(
        sys.modules,
        "psutil",
        fake_psutil(cpu_times=steady_cpu_times(95.6), memory_mb=(16384, 6000), swap_mb=(11264, 10356)),
    )
    machine = system_machine(
        headroom,
        session,
        platform="darwin",
        run_command=commands(ps=PS_FIXTURE, top=TOP_FIXTURE),
        disk_free_bytes=lambda: 1024 * MEBIBYTE,
    )
    session.run([], machine)
    assert session.err_text == (
        "CPU   95.6% busy, 4.4% free (need >= 16% free) - NO-GO\n"
        "      top: node (pid 202) 109.0%, Xprotect Service (pid 303) 86.4%, mds_stores (pid 404) 48.5%\n"
        "RAM   10384 of 16384 MB used, 36.6% free (need >= 2048 MB available) - GO\n"
        "      top by footprint: com.apple.Virtua (pid 35404) 4105 MB, node (pid 202) 743 MB, Google Chrome He (pid 35313) 409 MB\n"
        "Swap  10356 of 11264 MB used (91.9%) - report only\n"
        "      top compressed memory (macOS has no per-process swap): com.apple.Virtua (pid 35404) 6476 MB, jumpcloud-agent (pid 36753) 2048 MB, Google Chrome He (pid 35313) 1715 MB\n"
        "Disk  1024 MB free (need >= 5120 MB) - NO-GO"
    )


def test_skips_a_linux_process_whose_vmswap_line_has_no_value_and_still_ranks_the_rest(headroom, tmp_path):
    write_swap_status_files(tmp_path)
    (tmp_path / "707").mkdir()
    (tmp_path / "707" / "status").write_text("Name:\tcron\nVmSwap:\n")
    machine = system_machine(headroom, Session(headroom), proc_root=str(tmp_path))
    assert machine.offenders().swap == "java (pid 505) 2048 MB, node (pid 202) 512 MB"


def test_says_unavailable_for_ram_and_none_for_cpu_and_swap_when_ps_is_missing_on_linux(headroom, monkeypatch, tmp_path):
    session = Session(headroom)
    monkeypatch.setitem(sys.modules, "psutil", fake_psutil(cpu_times=steady_cpu_times(95.6), memory_mb=(16000, 6000)))
    machine = system_machine(headroom, session, proc_root=str(tmp_path))
    status = session.run([], machine)
    top_lines = [line.strip() for line in session.err_text.splitlines() if "top:" in line]
    assert (status, top_lines) == (
        1,
        [
            "top: none",
            "top: unavailable",
            "top: none",
        ],
    )


def test_says_unavailable_for_every_offender_list_when_ps_and_top_are_missing_on_macos(headroom, monkeypatch):
    session = Session(headroom)
    monkeypatch.setitem(sys.modules, "psutil", fake_psutil(cpu_times=steady_cpu_times(95.6), memory_mb=(16384, 6000)))
    machine = system_machine(headroom, session, platform="darwin")
    status = session.run([], machine)
    block_lines = [line.strip() for line in session.err_text.splitlines() if "top" in line]
    assert (status, block_lines) == (
        1,
        [
            "top: unavailable",
            "top by footprint: unavailable",
            "top compressed memory (macOS has no per-process swap): unavailable",
        ],
    )


# --------------------------------------------------------
# --wait: backoff, jitter, budget, retry lines, signals
# --------------------------------------------------------


@pytest.mark.parametrize(
    ("attempt", "jitter", "expected_seconds"),
    [
        (1, 0.9, 8),
        (2, 0.0, 8),
        (2, 0.5, 12),
        (2, 1.0, 16),
        (3, 0.0, 16),
        (4, 1.0, 64),
        (5, 0.0, 60),
        (5, 1.0, 120),
        (8, 0.5, 90),
        (2, 0.0625, 9),
    ],
    ids=[
        "first wait ignores jitter",
        "second wait lower bound",
        "second wait midpoint",
        "second wait upper bound",
        "third wait lower bound",
        "fourth wait upper bound",
        "backoff capped at 120 lower bound",
        "backoff capped at 120 upper bound",
        "far attempt stays at the cap",
        "half a second rounds up, not to even",
    ],
)
def test_waits_8s_first_then_half_the_doubled_backoff_plus_its_jittered_half(
    headroom, attempt, jitter, expected_seconds
):
    assert headroom.wait_seconds(attempt=attempt, jitter=jitter) == expected_seconds


def test_waits_8s_then_backs_off_with_jitter_and_says_go_when_it_comes(headroom):
    session = Session(headroom)
    busy = reading(headroom, cpu_free_pct=4.397)
    machine = session.fake_machine([busy, busy, reading(headroom)], quiet_offenders(headroom))
    status = session.run(["--wait"], machine, {"HEADROOM_JITTER_FRACTION": "0.5"})
    retry_lines = [line for line in session.err_text.splitlines() if line.startswith("headroom:")]
    assert (retry_lines, session.clock.sleeps, status) == (
        [
            "headroom: attempt 1 NO-GO (CPU 4.4% free, need >= 16%) - waiting 8s, from 12:30:01 until 12:30:09 - waited 1s of 540s so far",
            "headroom: attempt 2 NO-GO (CPU 4.4% free, need >= 16%) - waiting 12s, from 12:30:10 until 12:30:22 - waited 10s of 540s so far",
            "headroom: GO on attempt 3 after 23s",
        ],
        [1, 8, 1, 12, 1],
        0,
    )


def test_prints_the_readable_block_once_per_no_go_attempt_and_only_the_final_verdict_on_stdout(headroom):
    session = Session(headroom)
    busy = reading(headroom, cpu_free_pct=4.397)
    machine = session.fake_machine([busy, busy, reading(headroom)], quiet_offenders(headroom))
    session.run(["--wait"], machine, {"HEADROOM_JITTER_FRACTION": "0.5"})
    cpu_lines = [line for line in session.err_text.splitlines() if line.startswith("CPU ")]
    assert (len(cpu_lines), len(session.out), session.out[0][:23]) == (2, 1, "HEADROOM=GO cpu_busy_pc")


def test_draws_the_jitter_from_the_random_source_when_the_environment_does_not_pin_it(headroom):
    session = Session(headroom, jitter=1.0)
    busy = reading(headroom, cpu_free_pct=4.397)
    machine = session.fake_machine([busy, busy, reading(headroom)], quiet_offenders(headroom))
    session.run(["--wait"], machine)
    assert session.clock.sleeps == [1, 8, 1, 16, 1]


def test_clips_the_last_wait_to_the_budget_left_and_gives_up_once_it_is_spent(headroom):
    session = Session(headroom)
    busy = reading(headroom, cpu_free_pct=4.397)
    machine = session.fake_machine([busy], quiet_offenders(headroom))
    status = session.run(["--wait", "20"], machine, {"HEADROOM_JITTER_FRACTION": "0"})
    retry_lines = [line for line in session.err_text.splitlines() if line.startswith("headroom:")]
    assert (retry_lines, session.clock.sleeps, status, session.out[0][:14]) == (
        [
            "headroom: attempt 1 NO-GO (CPU 4.4% free, need >= 16%) - waiting 8s, from 12:30:01 until 12:30:09 - waited 1s of 20s so far",
            "headroom: attempt 2 NO-GO (CPU 4.4% free, need >= 16%) - waiting 8s, from 12:30:10 until 12:30:18 - waited 10s of 20s so far",
            "headroom: attempt 3 NO-GO (CPU 4.4% free, need >= 16%) - waiting 1s, from 12:30:19 until 12:30:20 - waited 19s of 20s so far",
            "headroom: still NO-GO after 21s and 4 attempts - giving up",
        ],
        [1, 8, 1, 8, 1, 1, 1],
        1,
        "HEADROOM=NO-GO",
    )


def test_checks_once_without_sleeping_between_checks_when_the_budget_is_zero(headroom):
    session = Session(headroom)
    machine = session.fake_machine([reading(headroom, cpu_free_pct=4.397)], quiet_offenders(headroom))
    status = session.run(["--wait", "0"], machine)
    assert (session.clock.sleeps, status, session.err[-1]) == (
        [1],
        1,
        "headroom: still NO-GO after 1s and 1 attempts - giving up",
    )


def test_exits_0_with_empty_stderr_at_once_when_the_first_check_is_go(headroom):
    session = Session(headroom)
    status = session.run(["--wait"], session.fake_machine([reading(headroom)]))
    assert (status, session.err, session.clock.sleeps) == (0, [], [1])


def test_exits_2_at_once_on_unknown_since_waiting_cannot_fix_an_unmeasurable_gate(headroom):
    session = Session(headroom)
    unreadable = headroom.MeasurementError("psutil could not read CPU, memory, swap or disk: boom")
    status = session.run(["--wait"], session.fake_machine([unreadable]))
    assert (status, session.err, session.clock.sleeps) == (2, [], [1])


BAD_ARGUMENTS = [
    (["--wait", "abc"], {}, USAGE_LINE),
    (["--bogus"], {}, USAGE_LINE),
    (["--wait", "5", "extra"], {}, USAGE_LINE),
    (["--wait", "9" * 5000], {}, USAGE_LINE),
    (
        ["--wait"],
        {"HEADROOM_JITTER_FRACTION": "1.5"},
        'HEADROOM=UNKNOWN reason="HEADROOM_JITTER_FRACTION must be a number from 0 to 1, got 1.5"',
    ),
    (
        [],
        {"HEADROOM_CPU_SAMPLE_SECONDS": "100000000000000000000"},
        'HEADROOM=UNKNOWN reason="HEADROOM_CPU_SAMPLE_SECONDS must be at most 3600, got 100000000000000000000"',
    ),
]


@pytest.mark.parametrize(
    ("argv", "env", "expected_line"),
    BAD_ARGUMENTS,
    ids=[
        "non-numeric budget",
        "unknown flag",
        "extra argument",
        "budget of 5000 digits",
        "jitter above 1",
        "cpu sample window beyond an hour",
    ],
)
def test_exits_2_with_the_usage_for_a_bad_argument_and_names_a_setting_outside_its_range(
    headroom, argv, env, expected_line
):
    session = Session(headroom)
    status = session.run(argv, session.fake_machine([reading(headroom)]), env)
    assert (status, session.out, session.clock.sleeps) == (2, [expected_line], [])


@pytest.mark.parametrize("argv", [[], ["--wait"]], ids=["one-shot", "wait"])
@pytest.mark.parametrize(
    ("failure", "reason"),
    [
        (ValueError("boom"), "unexpected ValueError: boom"),
        (KeyError("missing"), "unexpected KeyError: 'missing'"),
    ],
    ids=["ValueError", "KeyError"],
)
def test_is_unknown_with_exit_2_and_the_error_on_stderr_when_the_machine_raises_an_unexpected_error(
    headroom, argv, failure, reason
):
    session = Session(headroom)
    status = session.run(argv, session.fake_machine([failure]))
    assert (session.out, status, failure.__class__.__name__ in session.err_text) == (
        [f'HEADROOM=UNKNOWN reason="{reason}"'],
        2,
        True,
    )


def test_is_unknown_with_exit_2_and_no_go_block_first_when_the_machine_raises_in_the_middle_of_a_wait(headroom):
    session = Session(headroom)
    busy = reading(headroom, cpu_free_pct=4.397)
    machine = session.fake_machine([busy, ValueError("boom")], quiet_offenders(headroom))
    status = session.run(["--wait"], machine)
    cpu_lines = [line for line in session.err_text.splitlines() if line.startswith("CPU ")]
    assert (session.out, status, len(cpu_lines)) == (
        ['HEADROOM=UNKNOWN reason="unexpected ValueError: boom"'],
        2,
        1,
    )


# --------------------------------------------------------
# The real script through its uv shebang
# --------------------------------------------------------


def real_script_env(**extra):
    env = {key: value for key, value in os.environ.items() if not key.startswith("HEADROOM_")}
    env.update(extra)
    return env


def read_stderr_until(process, text, timeout_seconds):
    deadline = time.monotonic() + timeout_seconds
    seen = b""
    while text.encode() not in seen:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            process.kill()
            pytest.fail(f"never saw {text!r} on stderr; got {seen!r}")
        ready, _, _ = select.select([process.stderr], [], [], remaining)
        chunk = os.read(process.stderr.fileno(), 4096) if ready else b""
        if ready and not chunk:
            pytest.fail(f"the script exited before printing {text!r}; got {seen!r}")
        seen += chunk
    return seen


def test_runs_through_its_uv_shebang_and_prints_one_verdict_line():
    done = subprocess.run([str(CLI_SCRIPT)], capture_output=True, text=True, timeout=120, env=real_script_env())
    shape = re.fullmatch(
        r"HEADROOM=(GO|NO-GO) cpu_busy_pct=\d+\.\d cpu_free_pct=\d+\.\d min_cpu_free_pct=16"
        r" mem_total_mb=\d+ mem_avail_mb=\d+ mem_free_pct=\d+\.\d min_mem_avail_mb=2048"
        r" swap_total_mb=\d+ swap_used_mb=\d+ swap_used_pct=\d+\.\d"
        r" disk_free_mb=\d+ min_disk_mb=5120( machine_offer=\d+)?( reason=\".*\")?",
        done.stdout.strip(),
    )
    assert shape, f"stdout={done.stdout!r} stderr={done.stderr!r}"
    assert done.returncode in (0, 1)
    assert (shape.group(1) == "GO") == (done.returncode == 0)


@pytest.mark.parametrize(
    ("signal_number", "exit_code"),
    [(signal.SIGTERM, 143), (signal.SIGINT, 130)],
    ids=["TERM", "INT"],
)
def test_exits_with_the_shell_signal_code_when_a_signal_arrives_during_a_wait(signal_number, exit_code):
    # A disk floor no machine meets keeps every check NO-GO.
    env = real_script_env(HEADROOM_MIN_FREE_DISK_MB="999999999999")
    process = subprocess.Popen(
        [str(CLI_SCRIPT), "--wait"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
        env=env,
        bufsize=0,
    )
    try:
        read_stderr_until(process, "headroom: attempt 1", 120)
        process.send_signal(signal_number)
        assert process.wait(timeout=30) == exit_code
    finally:
        process.kill()
        process.wait()

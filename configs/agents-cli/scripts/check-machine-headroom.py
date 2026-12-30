#!/usr/bin/env -S uv run --quiet --script
# /// script
# requires-python = ">=3.9"
# dependencies = ["psutil==7.2.2"]
# ///

# check-machine-headroom.py - GO/NO-GO/UNKNOWN verdict on
# whether CPU, RAM and disk have room for a heavy command.
#
# Usage: check-machine-headroom.py [--wait [MAX_SECONDS]]
# --wait re-checks with backoff while NO-GO, until GO,
# UNKNOWN or MAX_SECONDS (default 540) of wall clock.
#
# stdout: one line, HEADROOM=GO|NO-GO|UNKNOWN then fields.
# stderr: on NO-GO, each gate with its top offenders, and
# under --wait one retry line per attempt.
#
# exit: 0 GO, 1 NO-GO or --wait budget spent, 2 UNKNOWN
# (unmeasurable or bad usage).
#
# Edge cases:
#
# - macOS available RAM = inactive + free pages, so it errs
#   toward NO-GO.
#
# - Linux with no MemAvailable: psutil's own estimate.
#
# - No uv (exit 127) or offline first run: no HEADROOM= line,
#   so the caller must not read it as GO.
#
# - HEADROOM_CPU_SAMPLE_SECONDS under 1: UNKNOWN.

from __future__ import annotations

import os
import random
import re
import shutil
import signal
import subprocess
import sys
import time
import traceback
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, List, Mapping, Optional, Sequence, Tuple

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
from machine.machine_capacity import available_memory, worker_budget

DEFAULT_WAIT_SECONDS = 540
FIRST_WAIT_SECONDS = 8
MAX_BACKOFF_SECONDS = 120
OFFENDER_COUNT = 3
MEBIBYTE = 1024 * 1024
UNAVAILABLE = "unavailable"
USAGE = "usage: check-machine-headroom.py [--wait [MAX_SECONDS]]"
HELP = USAGE + """

Settings (environment):
  HEADROOM_MIN_FREE_CPU_PCT     free CPU floor, percent (16)
  HEADROOM_MIN_FREE_MEM_MB      available RAM floor, MiB (2048)
  HEADROOM_MIN_FREE_DISK_MB     free disk floor, MiB (5120)
  HEADROOM_CPU_SAMPLE_SECONDS   CPU sample window, 1 to 3600 s (1)
  HEADROOM_JITTER_FRACTION      0 to 1, pins the --wait jitter"""

# macOS CPU counters tick about once a second, so a shorter
# window can see none of a busy machine's CPU time.
MIN_SAMPLE_SECONDS = 1
MAX_SAMPLE_SECONDS = 3600
MAX_WAIT_DIGITS = 9
SAMPLE_SECONDS_NAME = "HEADROOM_CPU_SAMPLE_SECONDS"
SETTING_DEFAULTS = (
    ("HEADROOM_MIN_FREE_CPU_PCT", "16"),
    ("HEADROOM_MIN_FREE_MEM_MB", "2048"),
    ("HEADROOM_MIN_FREE_DISK_MB", "5120"),
    (SAMPLE_SECONDS_NAME, "1"),
)
NUMBER = re.compile(r"[0-9]+(\.[0-9]+)?")
PS_COMMAND = ["ps", "-A", "-o", "pid=,pcpu=,rss=,comm="]
TOP_COMMAND = ["top", "-l", "1", "-stats", "pid,command,mem,cmprs"]
PS_ROW = re.compile(r"\s*(\S+)\s+(\S+)\s+(\S+)\s+(.+?)\s*")
TOP_ROW = re.compile(r"\s*(\S+)\s+(.*?)\s+(\S+)\s+(\S+)\s*")
LEADING_NUMBER = re.compile(r"[0-9]*\.?[0-9]+")
TOP_UNIT_MEBIBYTES = {"G": 1024.0, "M": 1.0, "K": 1 / 1024}

Rows = List[Tuple[float, str]]


class MeasurementError(Exception):
    """A gate could not be measured; the verdict is UNKNOWN."""


class UsageError(Exception):
    """The command line is not one of the accepted forms."""


@dataclass(frozen=True)
class Settings:
    min_cpu: str
    min_mem: str
    min_disk: str
    sample_seconds: str


@dataclass(frozen=True)
class Reading:
    cpu_free_pct: float
    mem_total_mb: int
    mem_avail_mb: int
    swap_total_mb: int
    swap_used_mb: int
    disk_free_mb: int


@dataclass(frozen=True)
class Offenders:
    cpu: str
    mem: str
    swap: str
    mem_label: str
    swap_label: str


@dataclass(frozen=True)
class Check:
    status: int
    verdict_line: str
    fail_reason: str
    reading: Optional[Reading]
    settings: Optional[Settings]
    figures: Mapping[str, str]
    gates: Mapping[str, str]
    can_retry: bool = False


@dataclass
class Runtime:
    machine: Any
    sleep: Callable[[float], None]
    now: Callable[[], int]
    clock_text: Callable[[int], str]
    draw_jitter: Callable[[], float]
    out: Callable[[str], None]
    err: Callable[[str], None]


@dataclass(frozen=True)
class SystemTools:
    platform: str
    sleep: Callable[[float], None]
    run_command: Callable[[Sequence[str]], str]
    proc_root: str
    disk_free_bytes: Callable[[], int]


def load_settings(env: Mapping[str, str]) -> Settings:
    values = []
    for name, default in SETTING_DEFAULTS:
        text = env.get(name) or default
        if not NUMBER.fullmatch(text):
            raise MeasurementError(f"{name} must be a number, got {text}")
        values.append(text)
    settings = Settings(*values)
    sample_seconds = float(settings.sample_seconds)
    if sample_seconds < MIN_SAMPLE_SECONDS:
        raise MeasurementError(
            f"{SAMPLE_SECONDS_NAME} must be at least {MIN_SAMPLE_SECONDS}, got {settings.sample_seconds}"
        )
    if sample_seconds > MAX_SAMPLE_SECONDS:
        raise MeasurementError(
            f"{SAMPLE_SECONDS_NAME} must be at most {MAX_SAMPLE_SECONDS}, got {settings.sample_seconds}"
        )
    return settings


def percent_text(*, part: float, whole: float) -> str:
    return f"{100 * part / whole:.1f}"


def to_number(text: str) -> float:
    try:
        return float(text)
    except ValueError:
        return 0.0


def rank_rows(rows: Rows) -> str:
    positive = [row for row in rows if row[0] > 0]
    ranked = sorted(positive, key=lambda row: -row[0])
    return ", ".join(label for _, label in ranked[:OFFENDER_COUNT])


def parse_ps_rows(text: str, *, by: str) -> Rows:
    rows: Rows = []
    for line in text.splitlines():
        match = PS_ROW.fullmatch(line)
        if not match:
            continue
        pid, pcpu, rss, command = match.groups()
        name = command.rsplit("/", 1)[-1]
        if by == "cpu":
            rows.append((to_number(pcpu), f"{name} (pid {pid}) {pcpu}%"))
        else:
            megabytes = int(to_number(rss) / 1024)
            rows.append((to_number(rss), f"{name} (pid {pid}) {megabytes} MB"))
    return rows


def top_mebibytes(token: str) -> float:
    token = token.rstrip("+-")
    number = LEADING_NUMBER.match(token)
    if not number:
        return 0.0
    unit = TOP_UNIT_MEBIBYTES.get(token[-1:], 1 / MEBIBYTE)
    return float(number.group()) * unit


def parse_top_rows(text: str, *, column: str) -> Rows:
    rows: Rows = []
    seen_header = False
    for line in text.splitlines():
        fields = line.split()
        if seen_header and len(fields) >= 4:
            match = TOP_ROW.fullmatch(line)
            if match is None:
                continue
            pid, name, mem, compressed = match.groups()
            megabytes = int(top_mebibytes(mem if column == "mem" else compressed))
            rows.append((megabytes, f"{name} (pid {pid}) {megabytes} MB"))
        if fields[:1] == ["PID"]:
            seen_header = True
    return rows


def parse_linux_swap_rows(proc_root: str) -> Rows:
    rows: Rows = []
    for status_path in Path(proc_root).glob("[0-9]*/status"):
        try:
            lines = status_path.read_text(errors="replace").splitlines()
        except OSError:
            continue
        fields = dict(line.split(":", 1) for line in lines if ":" in line)
        if "VmSwap" not in fields or "Name" not in fields:
            continue
        swap_tokens = fields["VmSwap"].split()
        kilobytes = int(to_number(swap_tokens[0])) if swap_tokens else 0
        name = fields["Name"].strip()
        label = f"{name} (pid {status_path.parent.name}) {kilobytes // 1024} MB"
        rows.append((kilobytes, label))
    return rows


def compute_figures(reading: Reading) -> Mapping[str, str]:
    cpu_free = f"{reading.cpu_free_pct:.1f}"
    swap_used = "0.0"
    if reading.swap_total_mb > 0:
        swap_used = percent_text(part=reading.swap_used_mb, whole=reading.swap_total_mb)
    return {
        "cpu_free": cpu_free,
        "cpu_busy": f"{100 - float(cpu_free):.1f}",
        "mem_free": percent_text(part=reading.mem_avail_mb, whole=reading.mem_total_mb),
        "swap_used": swap_used,
    }


def judge_gates(reading: Reading, figures: Mapping[str, str], settings: Settings):
    gates = {"cpu": "GO", "mem": "GO", "disk": "GO"}
    reasons = []
    if float(figures["cpu_free"]) < float(settings.min_cpu):
        gates["cpu"] = "NO-GO"
        reasons.append(f"CPU {figures['cpu_free']}% free, need >= {settings.min_cpu}%")
    if reading.mem_avail_mb < float(settings.min_mem):
        gates["mem"] = "NO-GO"
        reasons.append(f"RAM {reading.mem_avail_mb} MB available, need >= {settings.min_mem} MB")
    if reading.disk_free_mb < float(settings.min_disk):
        gates["disk"] = "NO-GO"
        reasons.append(f"disk {reading.disk_free_mb} MB free, need >= {settings.min_disk} MB")
    return gates, "; ".join(reasons)


def verdict_fields(reading: Reading, figures: Mapping[str, str], settings: Settings) -> str:
    return (
        f"cpu_busy_pct={figures['cpu_busy']} cpu_free_pct={figures['cpu_free']}"
        f" min_cpu_free_pct={settings.min_cpu}"
        f" mem_total_mb={reading.mem_total_mb} mem_avail_mb={reading.mem_avail_mb}"
        f" mem_free_pct={figures['mem_free']} min_mem_avail_mb={settings.min_mem}"
        f" swap_total_mb={reading.swap_total_mb} swap_used_mb={reading.swap_used_mb}"
        f" swap_used_pct={figures['swap_used']}"
        f" disk_free_mb={reading.disk_free_mb} min_disk_mb={settings.min_disk}"
    )


def evaluate(reading: Reading, settings: Settings) -> Check:
    figures = compute_figures(reading)
    gates, fail_reason = judge_gates(reading, figures, settings)
    fields = verdict_fields(reading, figures, settings)
    offer = worker_budget()
    if offer == 0:
        fields += f" machine_offer={offer}"
        gates["cpu"] = "NO-GO"
        fail_reason = "Two logical CPUs must stay free"
    if not fail_reason:
        line, status = f"HEADROOM=GO {fields} machine_offer={offer}", 0
    else:
        line, status = f'HEADROOM=NO-GO {fields} reason="{fail_reason}"', 1
    return Check(status, line, fail_reason, reading, settings, figures, gates, can_retry=status == 1 and offer > 0)


def unknown_check(reason: str) -> Check:
    line = f'HEADROOM=UNKNOWN reason="{reason}"'
    return Check(2, line, reason, None, None, {}, {})


def check_once(*, machine, settings: Settings) -> Check:
    try:
        reading = machine.read(sample_seconds=float(settings.sample_seconds))
    except MeasurementError as error:
        return unknown_check(str(error))
    return evaluate(reading, settings)


def render_block(check: Check, offenders: Offenders) -> str:
    # Only a measured check is rendered, so both are set.
    assert check.reading is not None and check.settings is not None
    reading, settings = check.reading, check.settings
    figures, gates = check.figures, check.gates
    used_mb = reading.mem_total_mb - reading.mem_avail_mb
    return "\n".join(
        [
            f"CPU   {figures['cpu_busy']}% busy, {figures['cpu_free']}% free"
            f" (need >= {settings.min_cpu}% free) - {gates['cpu']}",
            f"      top: {offenders.cpu or 'none'}",
            f"RAM   {used_mb} of {reading.mem_total_mb} MB used, {figures['mem_free']}% free"
            f" (need >= {settings.min_mem} MB available) - {gates['mem']}",
            f"      {offenders.mem_label}: {offenders.mem or 'none'}",
            f"Swap  {reading.swap_used_mb} of {reading.swap_total_mb} MB used"
            f" ({figures['swap_used']}%) - report only",
            f"      {offenders.swap_label}: {offenders.swap or 'none'}",
            f"Disk  {reading.disk_free_mb} MB free"
            f" (need >= {settings.min_disk} MB) - {gates['disk']}",
        ]
    )


def cpu_free_percent(*, before, after) -> float:
    # Both readings come from one window, so no CPU time is
    # counted outside it. Sums follow psutil's cpu_percent:
    # Linux iowait counts as idle, and guest time already
    # sits inside user and nice.
    deltas = {field: max(0.0, getattr(after, field) - getattr(before, field)) for field in after._fields}
    guest = deltas.get("guest", 0.0) + deltas.get("guest_nice", 0.0)
    total = sum(deltas.values()) - guest

    # No CPU time passed means no reading, not 100% free.
    if total <= 0:
        raise MeasurementError("cpu time counters did not advance during the sample")
    idle = deltas["idle"] + deltas.get("iowait", 0.0)
    return min(100.0, max(0.0, 100.0 * idle / total))


def load_psutil():
    try:
        import psutil
    except ImportError as error:
        raise MeasurementError(
            f"psutil is not importable: {error}; run this script by its path so its"
            " `uv run --script` shebang installs psutil, not through `python3 <path>`"
        ) from error
    return psutil


class SystemMachine:
    """Real readings: psutil numbers, ps/top/proc names."""

    def __init__(self, tools: SystemTools):
        self._tools = tools
        self._linux_cpu_rows: Rows = []

    def read(self, *, sample_seconds: float) -> Reading:
        platform = self._tools.platform
        if not (platform.startswith("linux") or platform == "darwin"):
            raise MeasurementError(f"unsupported platform {platform}; cannot measure CPU or memory")
        psutil = load_psutil()
        try:
            return self._read_psutil(psutil, sample_seconds)
        except (psutil.Error, OSError) as error:
            raise MeasurementError(f"psutil could not read CPU, memory, swap or disk: {error}") from error

    def _read_psutil(self, psutil, sample_seconds: float) -> Reading:
        # Machine and per-process counters are primed
        # together so one sleep covers both.
        cpu_times_before = psutil.cpu_times()
        processes = self._prime_processes(psutil)
        self._tools.sleep(sample_seconds)
        cpu_times_after = psutil.cpu_times()
        cpu_free_pct = cpu_free_percent(before=cpu_times_before, after=cpu_times_after)
        self._linux_cpu_rows = self._read_processes(psutil, processes)
        memory = psutil.virtual_memory()
        available = memory.available
        if self._tools.platform.startswith("linux"):
            try:
                available = available_memory(available, Path(self._tools.proc_root))
            except (OSError, ValueError) as error:
                raise MeasurementError(f"Cannot measure Linux cgroup memory: {error}") from error
        mem_total_mb = memory.total // MEBIBYTE
        if mem_total_mb <= 0:
            raise MeasurementError(f"psutil reported {memory.total} bytes of total memory, under 1 MiB")
        swap = psutil.swap_memory()
        return Reading(
            cpu_free_pct=cpu_free_pct,
            mem_total_mb=mem_total_mb,
            mem_avail_mb=available // MEBIBYTE,
            swap_total_mb=swap.total // MEBIBYTE,
            swap_used_mb=swap.used // MEBIBYTE,
            disk_free_mb=self._tools.disk_free_bytes() // MEBIBYTE,
        )

    def _prime_processes(self, psutil) -> list:
        # macOS hides root-owned processes from psutil (265
        # of 645 denied on one machine), so its CPU offenders
        # come from ps instead.
        if not self._tools.platform.startswith("linux"):
            return []
        primed = []
        for process in psutil.process_iter():
            try:
                process.cpu_percent(None)
                primed.append(process)
            except psutil.Error:
                continue
        return primed

    def _read_processes(self, psutil, processes: list) -> Rows:
        rows: Rows = []
        for process in processes:
            try:
                percent = process.cpu_percent(None)
                rows.append((percent, f"{process.name()} (pid {process.pid}) {percent:.1f}%"))
            except psutil.Error:
                continue
        return rows

    def offenders(self) -> Offenders:
        if self._tools.platform.startswith("linux"):
            return Offenders(
                cpu=rank_rows(self._linux_cpu_rows),
                mem=self._ps_offenders(by="rss"),
                swap=rank_rows(parse_linux_swap_rows(self._tools.proc_root)),
                mem_label="top",
                swap_label="top",
            )
        top_text = self._run(TOP_COMMAND)
        return Offenders(
            cpu=self._ps_offenders(by="cpu"),
            mem=self._top_offenders(top_text, column="mem"),
            swap=self._top_offenders(top_text, column="cmprs"),
            mem_label="top by footprint",
            swap_label="top compressed memory (macOS has no per-process swap)",
        )

    def _run(self, argv: Sequence[str]) -> str:
        try:
            return self._tools.run_command(argv)
        except (OSError, subprocess.SubprocessError):
            return ""

    def _ps_offenders(self, *, by: str) -> str:
        text = self._run(PS_COMMAND)
        if not text.strip():
            return UNAVAILABLE
        return rank_rows(parse_ps_rows(text, by=by))

    def _top_offenders(self, text: str, *, column: str) -> str:
        if not text.strip():
            return UNAVAILABLE
        return rank_rows(parse_top_rows(text, column=column))


def run_command_capturing_stdout(argv: Sequence[str]) -> str:
    done = subprocess.run(argv, capture_output=True, text=True, errors="replace", timeout=30)
    return done.stdout


def default_runtime() -> Runtime:
    tools = SystemTools(
        platform=sys.platform,
        sleep=time.sleep,
        run_command=run_command_capturing_stdout,
        proc_root="/proc",
        disk_free_bytes=lambda: shutil.disk_usage(".").free,
    )
    return Runtime(
        machine=SystemMachine(tools),
        sleep=time.sleep,
        now=lambda: int(time.time()),
        clock_text=lambda epoch: time.strftime("%H:%M:%S", time.localtime(epoch)),
        draw_jitter=random.random,
        out=lambda text: print(text, flush=True),
        err=lambda text: print(text, file=sys.stderr, flush=True),
    )


def parse_invocation(argv: Sequence[str]) -> Optional[int]:
    if not argv:
        return None
    if list(argv) == ["--wait"]:
        return DEFAULT_WAIT_SECONDS
    if len(argv) == 2 and argv[0] == "--wait" and re.fullmatch(f"[0-9]{{1,{MAX_WAIT_DIGITS}}}", argv[1]):
        return int(argv[1])
    raise UsageError(USAGE)


def wait_seconds(*, attempt: int, jitter: float) -> int:
    if attempt == 1:
        return FIRST_WAIT_SECONDS
    backoff = min(MAX_BACKOFF_SECONDS, FIRST_WAIT_SECONDS * 2 ** (attempt - 1))
    return int(backoff / 2 + jitter * backoff / 2 + 0.5)


def jitter_problem(env: Mapping[str, str]) -> Optional[str]:
    text = env.get("HEADROOM_JITTER_FRACTION")
    if not text:
        return None
    if NUMBER.fullmatch(text) and float(text) <= 1:
        return None
    return f"HEADROOM_JITTER_FRACTION must be a number from 0 to 1, got {text}"


def run_wait(*, max_seconds: int, settings: Settings, env: Mapping[str, str], runtime: Runtime) -> int:
    problem = jitter_problem(env)
    if problem:
        runtime.out(unknown_check(problem).verdict_line)
        return 2
    pinned = env.get("HEADROOM_JITTER_FRACTION")
    start = runtime.now()
    attempt = 1
    while True:
        check = check_once(machine=runtime.machine, settings=settings)
        now = runtime.now()
        elapsed = now - start
        if not check.can_retry:
            runtime.out(check.verdict_line)
            if check.status == 0 and attempt > 1:
                runtime.err(f"headroom: GO on attempt {attempt} after {elapsed}s")
            return check.status
        runtime.err(render_block(check, runtime.machine.offenders()))
        remaining = max_seconds - elapsed
        if remaining <= 0:
            runtime.out(check.verdict_line)
            runtime.err(f"headroom: still NO-GO after {elapsed}s and {attempt} attempts - giving up")
            return 1
        jitter = float(pinned) if pinned else runtime.draw_jitter()
        pause = min(wait_seconds(attempt=attempt, jitter=jitter), remaining)
        runtime.err(
            f"headroom: attempt {attempt} NO-GO ({check.fail_reason}) - waiting {pause}s,"
            f" from {runtime.clock_text(now)} until {runtime.clock_text(now + pause)}"
            f" - waited {elapsed}s of {max_seconds}s so far"
        )
        runtime.sleep(pause)
        attempt += 1


def run_once(*, settings: Settings, runtime: Runtime) -> int:
    check = check_once(machine=runtime.machine, settings=settings)

    # Offenders are listed before the verdict prints, so a
    # failure there leaves only the UNKNOWN line on stdout.
    block = render_block(check, runtime.machine.offenders()) if check.status == 1 else ""
    runtime.out(check.verdict_line)
    if block:
        runtime.err(block)
    return check.status


def run(argv: Sequence[str], env: Mapping[str, str], runtime: Runtime) -> int:
    # A crash exits 1, which callers read as "busy", so any
    # unexpected error becomes the UNKNOWN verdict instead.
    try:
        return run_checked(argv, env, runtime)
    except Exception as error:
        reason = f"unexpected {type(error).__name__}: {error}".replace('"', "'")
        runtime.out(unknown_check(reason).verdict_line)
        runtime.err(f"headroom: {traceback.format_exc()}")
        return 2


def run_checked(argv: Sequence[str], env: Mapping[str, str], runtime: Runtime) -> int:
    if list(argv) in (["-h"], ["--help"]):
        runtime.out(HELP)
        return 0
    try:
        max_seconds = parse_invocation(argv)
        settings = load_settings(env)
    except (UsageError, MeasurementError) as error:
        runtime.out(unknown_check(str(error)).verdict_line)
        return 2
    if max_seconds is None:
        return run_once(settings=settings, runtime=runtime)
    return run_wait(max_seconds=max_seconds, settings=settings, env=env, runtime=runtime)


def exit_with(code: int):
    def handler(signal_number, frame):
        raise SystemExit(code)

    return handler


def install_exit_handlers() -> None:
    signal.signal(signal.SIGTERM, exit_with(143))
    signal.signal(signal.SIGINT, exit_with(130))


def main() -> int:
    install_exit_handlers()
    return run(sys.argv[1:], os.environ, default_runtime())


if __name__ == "__main__":
    sys.exit(main())

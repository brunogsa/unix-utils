import fcntl
import json
import os
import re
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from linux_capacity import LINUX_FILE_READS


WRAPPER = Path(__file__).resolve().parents[1] / "run-with-capacity.py"
HEADROOM = "HEADROOM=GO mem_avail_mb=2560 min_mem_avail_mb=2048 machine_offer=3"


@pytest.fixture
def capacity_command(tmp_path):
    home = tmp_path / "home"
    home.mkdir()
    (home / ".unix-utils-pytest-slots").mkdir()
    (tmp_path / "sitecustomize.py").write_text(
        LINUX_FILE_READS + "\nos.cpu_count = os.process_cpu_count = lambda: 5\n"
        "os.sched_getaffinity = lambda pid: set(range(5))\n"
    )
    probe = tmp_path / "uv"
    probe.write_text(
        '#!/bin/sh\ncase "$*" in\n'
        '  *check-machine-headroom.py*) echo checked >> "$HOME/checks"; cat "$HOME/reading" ;;\n'
        '  *) exit 127 ;;\nesac\n'
    )
    probe.chmod(0o755)
    (home / "reading").write_text(HEADROOM + "\n")
    env = dict(os.environ, HOME=str(home), FIXTURE_LINUX=str(tmp_path), PYTHONPATH=str(tmp_path),
               PATH=f"{tmp_path}:{os.environ['PATH']}")
    env.pop("UNIX_UTILS_WORKER_SLOTS", None)
    env.pop("UNIX_UTILS_WORKER_SLOT_DIR", None)

    def run(*, cpu=1, memory=512, slot=None, command=None, wait_seconds=0):
        options = ["--cpu", str(cpu), "--memory-mib", str(memory), "--wait-seconds", str(wait_seconds)]
        if slot:
            options += ["--slot", slot]
        if command is None:
            command = [sys.executable, "-c", "from pathlib import Path; Path('started').touch()"]
        return subprocess.run(
            [sys.executable, WRAPPER, *options, "--", *command],
            cwd=tmp_path, env=env, text=True, capture_output=True, timeout=6,
        )

    return run


class TestCapacityAdmission:
    @pytest.mark.parametrize(("cpu", "expected"), [(1, 0), (2, 2)])
    def test_capacity_round_two_changing_home_keeps_the_parent_grant(self, capacity_command, tmp_path, cpu, expected):
        other_home = tmp_path / "other"
        other_home.mkdir()
        (other_home / "reading").write_text(HEADROOM + "\n")
        child = [
            "/usr/bin/env", f"HOME={other_home}", sys.executable, str(WRAPPER),
            "--cpu", str(cpu), "--memory-mib", "512", "--wait-seconds", "0",
            "--", sys.executable, "-c", "from pathlib import Path; Path('nested').touch()",
        ]
        result = capacity_command(cpu=1, command=child)
        assert (result.returncode, (tmp_path / "nested").exists()) == (expected, expected == 0), result.stderr
        assert not list((other_home / ".unix-utils-pytest-slots").glob("[0-9]*"))
        if cpu == 1:
            assert (tmp_path / "home/.unix-utils-pytest-slots/0.1").is_file()

    def test_zero_cpu_offer_holds_the_command_after_one_probe_even_with_time_to_retry(self, capacity_command, tmp_path):
        home = tmp_path / "home"
        (home / "reading").write_text("HEADROOM=NO-GO machine_offer=0\n")
        result = capacity_command(wait_seconds=1)
        assert result.returncode == 2, result.stderr
        assert not (tmp_path / "started").exists()
        assert (home / "checks").read_text().splitlines() == ["checked"]

    @pytest.mark.parametrize(("cpu", "expected"), [(1, 0), (2, 2)])
    def test_nested_checks_stay_within_the_parent_allowance(self, capacity_command, tmp_path, cpu, expected):
        marker = tmp_path / "nested"
        child = [
            sys.executable, str(WRAPPER), "--cpu", str(cpu), "--memory-mib", "512", "--wait-seconds", "0",
            "--", sys.executable, "-c", "from pathlib import Path; Path('nested').touch()",
        ]
        parent = [
            sys.executable, "-c",
            "import json, subprocess, sys; raise SystemExit(subprocess.call(json.loads(sys.argv[1])))",
            json.dumps(child),
        ]
        result = capacity_command(command=parent)
        assert (result.returncode, marker.exists()) == (expected, expected == 0), result.stderr

    def test_only_one_sibling_can_use_a_single_parent_cpu(self, capacity_command, tmp_path):
        child = [
            sys.executable, str(WRAPPER), "--cpu", "1", "--memory-mib", "512", "--wait-seconds", "0",
            "--", sys.executable, "-c",
        ]
        program = """
import json, subprocess, sys
from pathlib import Path

child = json.loads(sys.argv[1])
ready = "from pathlib import Path; Path('first').touch(); print('ready', flush=True); input()"
with subprocess.Popen(child + [ready], stdin=subprocess.PIPE,
                      stdout=subprocess.PIPE, text=True) as first:
    try:
        if first.stdout.readline().strip() != "ready":
            sys.exit(5)
        second = subprocess.run(child + ["from pathlib import Path; Path('second').touch()"], timeout=3)
    finally:
        first.communicate(input="release\\n", timeout=3)
if first.returncode or second.returncode != 2:
    sys.exit(6)
"""
        result = capacity_command(command=[sys.executable, "-c", program, json.dumps(child)])
        assert (tmp_path / "first").exists(), result.stderr
        assert result.returncode == 0, result.stderr
        assert not (tmp_path / "second").exists()

    def test_independent_default_checks_can_overlap_with_spare_cpu_and_memory(self, capacity_command, tmp_path):
        (tmp_path / "home/reading").write_text("HEADROOM=GO mem_avail_mb=4096 min_mem_avail_mb=2048 machine_offer=3\n")
        child = """
import fcntl
from pathlib import Path

with Path("release").open("a") as release:
    Path("first").touch()
    fcntl.flock(release, fcntl.LOCK_EX)
    Path("finished").touch()
"""
        with ThreadPoolExecutor(1) as pool, (tmp_path / "release").open("a") as release:
            fcntl.flock(release, fcntl.LOCK_EX)
            first = pool.submit(capacity_command, command=[sys.executable, "-c", child])
            deadline = time.monotonic() + 3
            while not (tmp_path / "first").exists() and not first.done() and time.monotonic() < deadline:
                time.sleep(0.01)
            assert (tmp_path / "first").exists()
            signal_second = "from pathlib import Path; Path('second').touch()"
            second = capacity_command(command=[sys.executable, "-c", signal_second])
            assert second.returncode == 0, second.stderr
            assert (tmp_path / "second").exists()
            assert not (tmp_path / "finished").exists()
        result = first.result()
        assert result.returncode == 0, result.stderr
        assert (tmp_path / "finished").exists()

    def test_child_can_take_the_decision_lock_while_it_owns_its_cpu(self, capacity_command, tmp_path):
        program = """
import fcntl
from pathlib import Path

directory = Path.home() / ".unix-utils-pytest-slots"
with (directory / "allocation").open("a") as decision:
    fcntl.flock(decision, fcntl.LOCK_EX | fcntl.LOCK_NB)
    occupied = 0
    for index in range(3):
        with (directory / str(index)).open("a") as seat:
            try:
                fcntl.flock(seat, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                occupied += 1
    Path("occupied").write_text(str(occupied))
"""
        result = capacity_command(command=[sys.executable, "-c", program])
        marker = tmp_path / "occupied"
        assert marker.exists() and marker.read_text() == "1", result.stderr
        assert result.returncode == 0, result.stderr

    def test_report_the_grant_and_preserve_the_exit_code_of_the_final_check(self, capacity_command, tmp_path):
        result = capacity_command(command=[sys.executable, "-c", "raise SystemExit(17)"])
        assert result.returncode == 17, result.stderr
        checks = tmp_path / "home/checks"
        assert checks.is_file() and checks.read_text().splitlines() == ["checked"]
        assert re.search(
            r"CAPACITY machine_offer=3 task_allowance=1 granted_workers=1 lock_wait_ms=\d+ capacity_wait_ms=\d+",
            result.stderr,
        )

    @pytest.mark.parametrize("reading", [
        "HEADROOM=NO-GO", "HEADROOM=UNKNOWN",
        "HEADROOM=GO mem_avail_mb=2559 min_mem_avail_mb=2048 machine_offer=3",
    ])
    def test_hold_the_baseline_when_the_latest_reading_cannot_cover_it(self, capacity_command, tmp_path, reading):
        (tmp_path / "home/reading").write_text(reading + "\n")
        result = capacity_command()
        assert (result.returncode, (tmp_path / "started").exists()) == (2, False)
        assert (tmp_path / "home/checks").exists()

    def test_share_cpu_capacity_with_pytest_and_release_a_partial_request(self, capacity_command, tmp_path):
        seats = tmp_path / "home/.unix-utils-pytest-slots"
        with (seats / "1").open("a") as busy:
            fcntl.flock(busy, fcntl.LOCK_EX)
            result = capacity_command(cpu=3, slot="postgres")
            assert (result.returncode, (tmp_path / "started").exists()) == (2, False)
            assert capacity_command(cpu=2, slot="postgres").returncode == 0
            assert (tmp_path / "started").exists()
            (tmp_path / "started").unlink()
        assert capacity_command(cpu=3).returncode == 0
        assert (tmp_path / "started").exists()

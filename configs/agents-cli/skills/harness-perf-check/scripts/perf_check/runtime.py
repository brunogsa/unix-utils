import json
import os
import platform
import re
import subprocess
import sys
import time
from decimal import Decimal
from functools import lru_cache
from pathlib import Path

RUNTIME_LIMIT_RATIO = Decimal("1.25")
MAX_WORKERS = 11
WORKER_COUNTS = re.compile(r"^xdist: (\d+) workers, (\d+) items$", re.MULTILINE)
PASS_COUNTS = re.compile(r"^pytest: (\d+) passed, 0 failed, 0 skipped, 0 errors$", re.MULTILINE)


@lru_cache(maxsize=1)
def cpu_model() -> str:
    if platform.system() == "Darwin":
        command = ["sysctl", "-n", "machdep.cpu.brand_string"]
        with subprocess.Popen(command, stdout=subprocess.PIPE, text=True) as process:
            output, _ = process.communicate()
            if process.returncode:
                raise subprocess.CalledProcessError(process.returncode, command)
        return output.strip()
    if platform.system() == "Linux":
        info = Path("/proc/cpuinfo").read_text()
        model = re.search(r"^(?:model name|Hardware)\s*:\s*(.+)$", info, re.MULTILINE)
        if model:
            return model[1]
    return platform.processor()


def machine_identity() -> dict:
    return {
        "os": platform.system(),
        "arch": platform.machine(),
        "cpu": cpu_model(),
        "logical_cores": os.cpu_count(),
    }


def get_complete_workers(output: str) -> int:
    workers, = WORKER_COUNTS.findall(output)
    passed, = PASS_COUNTS.findall(output)
    worker_count, items = map(int, workers)
    if not 1 <= worker_count <= MAX_WORKERS:
        raise ValueError(f"suite used {worker_count} workers, expected 1 through {MAX_WORKERS}")
    if items <= 0 or items != int(passed):
        raise ValueError("suite must pass every collected item with positive worker and item counts")
    return worker_count


def get_baseline(baselines: Path, workers: int) -> Decimal:
    data = json.loads(baselines.read_text(), parse_float=Decimal)
    identity = machine_identity()
    if not all(identity.values()) or data["machine"] != identity:
        raise ValueError("suite baseline must match the current machine")
    samples = data["samples"]
    if not isinstance(samples, dict) or str(workers) not in samples:
        raise ValueError(f"No suite baseline for {workers} workers")
    sample = samples[str(workers)]
    seconds = sample["seconds"]
    if type(seconds) not in (int, Decimal) or not Decimal(seconds).is_finite() or seconds <= 0:
        raise ValueError(f"baseline for {workers} workers must have positive finite seconds")
    if not re.fullmatch(r"[0-9a-f]{40}", sample["commit"]):
        raise ValueError(f"baseline for {workers} workers must name a revision SHA")
    return Decimal(seconds)


def check_runtime(repo: Path, baselines: Path) -> int:
    environment = os.environ.copy()
    environment.pop("PYTEST_ADDOPTS", None)
    try:
        started = time.monotonic_ns()
        result = subprocess.run([str(repo / "run-tests.py")], cwd=repo, env=environment,
                                stdout=subprocess.PIPE, text=True)
        elapsed = Decimal(time.monotonic_ns() - started) / 1_000_000_000
        print(result.stdout, end="")
        if result.returncode or elapsed <= 0:
            raise ValueError(f"suite must succeed with positive finite duration (exit {result.returncode}, {elapsed}s)")
        workers = get_complete_workers(result.stdout)
        baseline = get_baseline(baselines, workers)
    except (OSError, ValueError, KeyError, TypeError, subprocess.CalledProcessError) as error:
        print(f"Suite runtime OVER: {error}", file=sys.stderr)
        return 1
    limit = baseline * RUNTIME_LIMIT_RATIO
    change = (elapsed / baseline - 1) * 100
    status = "OK" if elapsed < limit else "OVER"
    print(f"Suite runtime: {workers} workers, baseline {baseline}s, measured {elapsed:.3f}s, "
          f"limit {limit:.3f}s, change {change:+.2f}% {status}")
    return int(elapsed >= limit)

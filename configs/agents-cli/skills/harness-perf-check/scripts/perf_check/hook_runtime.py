import json
import os
import subprocess
import sys
import time
from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import TypeGuard

from perf_check.file_listing import shared_script

REQUIRED_CHECKS = ("python", "ruff", "size", "density", "bullet-structure", "bash")
LIMIT_MS = 4000
NS_PER_MS = 1_000_000


def stage_fixture(*, repo: Path, environment: dict) -> None:
    subprocess.run(["git", "init", "--quiet", "--template="], cwd=repo, env=environment, check=True)
    source = repo / "inventory.py"
    line_limit = shared_script("quality_metrics.size").FILE_LINES_LIMIT
    padding = "# Exercise the Lizard size check.\n" * line_limit
    source.write_text(padding + "def total_units(stock: dict[str, int]) -> int:\n    return sum(stock.values())\n")
    script = repo / "inventory.sh"
    script.write_text("#!/usr/bin/env bash\npython3 -c 'from inventory import total_units; print(total_units({}))'\n")
    guide = repo / "inventory.md"
    guide.write_text("# Inventory\n\n- Count the stock in each location.\n  - Include reserved units.\n")
    subprocess.run(["git", "add", source.name, script.name, guide.name], cwd=repo, env=environment, check=True)


def has_valid_timing(value: object) -> TypeGuard[Decimal]:
    return isinstance(value, Decimal) and value.is_finite() and value >= 0


def validate_measurement(data: dict) -> None:
    if not isinstance(data, dict) or not isinstance(data.get("checks"), dict):
        raise ValueError("expected a hook report with named checks")
    deferred = data.get("deferred")
    if not isinstance(deferred, list) or not all(isinstance(name, str) for name in deferred):
        raise ValueError("expected a list of deferred checks")
    if not has_valid_timing(data.get("elapsed_ms")):
        raise ValueError("hook elapsed_ms must be finite and nonnegative")
    for key in ("tree", "base", "checkout", "policy"):
        if not isinstance(data.get(key), str) or not data[key].strip():
            raise ValueError(f"missing hook identity field {key}")
    validate_tools(data.get("tools"))


def validate_tools(tools) -> None:
    if not isinstance(tools, dict) or not tools:
        raise ValueError("missing tool identities")
    for name, identity in tools.items():
        if not isinstance(identity, str) or not identity.strip():
            raise ValueError(f"missing tool identity for {name}")


def check_overage(result) -> str:
    if not isinstance(result, dict):
        return "missing check result"
    duration = result.get("elapsed_ms")
    if not has_valid_timing(duration):
        return "elapsed_ms must be finite and nonnegative"
    if result.get("status") != "passed":
        return f"{duration}ms, expected passed, got {result.get('status')}"
    if duration >= LIMIT_MS:
        return f"{duration}ms must be below {LIMIT_MS}ms"
    return ""


def report_checks(*, mode: str, data: dict) -> bool:
    checks = data["checks"]
    has_failure = False
    for name in dict.fromkeys([*REQUIRED_CHECKS, *checks, *data["deferred"]]):
        result = checks.get(name)
        failure = "deferred" if name in data["deferred"] else check_overage(result)
        if failure:
            print(f"{mode} {name} OVER: {failure}")
            has_failure = True
        else:
            print(f"{mode} {name} OK: {result['elapsed_ms']}ms")
    return has_failure


def measure_hook(*, command: list, mode: str, repo: Path, environment: dict) -> bool:
    try:
        started = time.monotonic_ns()
        result = subprocess.run(command, cwd=repo, env=environment, capture_output=True, text=True)
        elapsed = Decimal(time.monotonic_ns() - started) / NS_PER_MS
        data = json.loads(result.stdout, parse_float=Decimal, parse_int=Decimal)
        validate_measurement(data)
        has_failure = report_checks(mode=mode, data=data)
    except (OSError, ValueError, TypeError) as error:
        print(f"{mode} hook OVER: {error}", file=sys.stderr)
        return True
    if result.returncode:
        print(f"{mode} hook OVER: runner exited {result.returncode}", file=sys.stderr)
        return True
    if mode == "parallel":
        is_over = not 0 < elapsed <= LIMIT_MS
        verdict = "OVER" if is_over else "OK"
        print(f"parallel hook wall time {verdict}: {elapsed}ms, limit {LIMIT_MS}ms")
        return is_over or has_failure
    return has_failure


def check_hooks(agents_cli: Path) -> int:
    environment = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
    environment.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull)
    command = [sys.executable, "-I", str(agents_cli / "scripts" / "run-fast-checks.py"), "--staged"]
    try:
        with TemporaryDirectory() as directory:
            repo = Path(directory)
            stage_fixture(repo=repo, environment=environment)
            single_failed = measure_hook(
                command=[*command, "--single-core"], mode="single-core", repo=repo, environment=environment,
            )
            parallel_failed = measure_hook(command=command, mode="parallel", repo=repo, environment=environment)
            return int(single_failed or parallel_failed)
    except (OSError, subprocess.CalledProcessError) as error:
        print(f"Staged hook fixture OVER: {error}", file=sys.stderr)
        return 1

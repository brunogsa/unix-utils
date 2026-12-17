import json
import math
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path

from quality_metrics.mutation_budget import BaselineDeadlineExceeded, MutationEstimate
from quality_metrics.tools import ToolError

MUTMUT_VERSION = "3.8.1"
MUTMUT_COMMAND = [
    "uv", "run", "--with", f"mutmut=={MUTMUT_VERSION}", "--with", "pytest",
    "--with", "pyyaml", "--with", "pytest-xdist", "--", "mutmut",
]
MUTMUT_VARIANT_SEPARATOR = "__mutmut_"
MUTMUT_FORECAST = Path(__file__).resolve().with_name("mutmut_forecast.py")
# Python 3.10 has no -P. Avoid shadowing dependencies with sibling scripts
# while preserving the analyzed project's explicit PYTHONPATH.
FORECAST_LAUNCHER = (
    "import sys\n"
    "if sys.path[:1] == ['']:\n"
    "    del sys.path[0]\n"
    "import runpy\n"
    "sys.argv.pop(0)\n"
    "runpy.run_path(sys.argv[0], run_name='__main__')\n"
)
NATIVE_MUTANT_SOURCE = "generated Mutmut variants for functions overlapping changed lines"
NATIVE_TEST_TIME_SOURCE = "mean measured test seconds assigned by Mutmut per generated variant"


def native_estimator(folder, patterns, errors, deadline, tools):
    work, forecast_error = {}, None
    if patterns:
        try:
            work = _read_native_work(folder, patterns, deadline, tools)
        except ToolError as error:
            forecast_error = error

    def estimate(_tree, path, _ranges, _deadline):
        if path in errors:
            raise errors[path]
        if forecast_error is not None:
            raise forecast_error
        return _native_file_estimate(path, work.get(path))

    return estimate, {path: set(durations) for path, durations in work.items()}


def _read_native_work(folder, patterns, deadline, tools):
    if tools.clock() >= deadline:
        raise BaselineDeadlineExceeded("mutation deadline reached before the Mutmut forecast")
    selectors = [selector for file_patterns in patterns.values() for selector in file_patterns]
    command = [
        *MUTMUT_COMMAND[:-1], "python", "-c", FORECAST_LAUNCHER, str(MUTMUT_FORECAST), json.dumps(selectors),
    ]
    result = tools.run(command, deadline, folder, None)
    if result.killed:
        raise BaselineDeadlineExceeded("mutation deadline reached while collecting the Mutmut forecast")
    if result.returncode != 0:
        output = (result.stderr or result.stdout).strip()
        raise ToolError(output or "Mutmut forecast failed without output")
    try:
        return _parse_native_work(result.stdout, patterns)
    except (TypeError, ValueError, OverflowError) as error:
        raise ToolError(f"invalid Mutmut forecast: {error}") from error


def _parse_native_work(stdout, patterns):
    rows = json.loads(stdout)
    if not isinstance(rows, list):
        raise ValueError("expected an array of variants")
    path_by_function = {
        selector.removesuffix(MUTMUT_VARIANT_SEPARATOR + "*"): path
        for path, selectors in patterns.items()
        for selector in selectors
    }
    work, seen = defaultdict(dict), set()
    for row in rows:
        mutant, seconds = _native_work_row(row)
        function, _, variant = mutant.rpartition(MUTMUT_VARIANT_SEPARATOR)
        if function not in path_by_function or not variant.isascii() or not variant.isdecimal():
            raise ValueError(f"unexpected Mutmut variant {mutant}")
        if mutant in seen:
            raise ValueError(f"duplicate Mutmut variant {mutant}")
        seen.add(mutant)
        work[path_by_function[function]][mutant] = seconds
    return work


def _native_work_row(row):
    if not isinstance(row, dict) or not isinstance(row.get("mutant"), str) or "test_seconds" not in row:
        raise ValueError("each variant requires a mutant ID and assigned test time")
    mutant, seconds = row["mutant"], row["test_seconds"]
    if seconds is None:
        return mutant, None
    if type(seconds) not in (float, int) or not math.isfinite(seconds) or seconds < 0:
        raise ValueError(f"invalid assigned test time for {mutant}")
    return mutant, seconds


def _native_file_estimate(path, durations):
    if not durations:
        raise ToolError(f"Mutmut forecast returned no matching variants for {path}")
    try:
        total_seconds = math.fsum(seconds for seconds in durations.values() if seconds is not None)
    except OverflowError as error:
        raise ToolError(f"assigned Mutmut test time overflow for {path}") from error
    count = len(durations)
    return MutationEstimate(total_seconds / count, count, NATIVE_MUTANT_SOURCE, NATIVE_TEST_TIME_SOURCE)


@dataclass
class MutmutReadback:
    killed: bool
    mutants: list = field(default_factory=list)
    completed: set = field(default_factory=set)
    incomplete_functions: set = field(default_factory=set)


def collect_readback(result, path, run_killed, expected_ids, decided_statuses):
    if not result.killed and result.returncode != 0 and not run_killed:
        raise ToolError(f"mutmut readback failed: {result.stderr.strip()}")
    result_killed = result.killed or result.returncode != 0
    try:
        return _parse_readback(result.stdout, result_killed, expected_ids, decided_statuses)
    except (ValueError, TypeError) as error:
        raise ToolError(f"invalid mutmut readback for {path}: {error}") from error


def _parse_readback(stdout, killed, expected_ids, decided_statuses):
    readback = MutmutReadback(killed)
    pending, seen = set(expected_ids or ()), set()
    for line in stdout.splitlines(keepends=True):
        if killed and not line.endswith("\n"):
            break
        row = json.loads(line)
        function, status, diff, *_ids = row
        if status is None:
            readback.completed.add(function)
        elif expected_ids is None:
            readback.mutants.append((function, status, diff))
        else:
            _reconcile_native_row(readback, row, pending, seen, decided_statuses)
    readback.incomplete_functions.update(_variant_function(mutant) for mutant in pending)
    return readback


def _variant_function(mutant):
    return mutant.rpartition(MUTMUT_VARIANT_SEPARATOR)[0].rsplit(".", 1)[-1]


def _reconcile_native_row(readback, row, pending, seen, decided_statuses):
    function, status, diff, *ids = row
    mutant = ids[0] if len(ids) == 1 and isinstance(ids[0], str) else None
    if mutant not in pending or mutant in seen or function != _variant_function(mutant):
        readback.incomplete_functions.add(function)
        return
    seen.add(mutant)
    if status in decided_statuses:
        pending.remove(mutant)
        readback.mutants.append((function, status, diff))

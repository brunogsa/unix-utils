import json
import math
from collections import defaultdict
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

    return estimate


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
    work, seen = defaultdict(list), set()
    for row in rows:
        mutant, seconds = _native_work_row(row)
        function, _, variant = mutant.rpartition(MUTMUT_VARIANT_SEPARATOR)
        if function not in path_by_function or not variant.isascii() or not variant.isdecimal():
            raise ValueError(f"unexpected Mutmut variant {mutant}")
        if mutant in seen:
            raise ValueError(f"duplicate Mutmut variant {mutant}")
        seen.add(mutant)
        work[path_by_function[function]].append(seconds)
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
        total_seconds = math.fsum(seconds for seconds in durations if seconds is not None)
    except OverflowError as error:
        raise ToolError(f"assigned Mutmut test time overflow for {path}") from error
    count = len(durations)
    return MutationEstimate(total_seconds / count, count, NATIVE_MUTANT_SOURCE, NATIVE_TEST_TIME_SOURCE)

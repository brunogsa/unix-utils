import json
import math
from dataclasses import dataclass, field
from pathlib import Path

from quality_metrics.deadline import DeadlineResult
from quality_metrics.mutation_budget import BaselineDeadlineExceeded, MutationEstimate
from quality_metrics.mutation_diff import changed_variant
from quality_metrics.tools import ToolError

MUTMUT_VERSION = "3.8.1"
MUTMUT_COMMAND = [
    "uv", "run", "--with", f"mutmut=={MUTMUT_VERSION}", "--with", "pytest",
    "--with", "pyyaml", "--with", "pytest-xdist", "--", "mutmut",
]
MUTMUT_VARIANT_SEPARATOR = "__mutmut_"
MUTMUT_READBACK = Path(__file__).resolve().with_name("mutmut_readback.py")
SURVIVED_STATUSES = {"survived": "survived", "no tests": "no coverage"}
KILLED_STATUSES = ("killed", "timeout", "segfault", "caught by type check")
DECIDED_STATUSES = (*KILLED_STATUSES, *SURVIVED_STATUSES)
MUTMUT_FORECAST = Path(__file__).resolve().with_name("mutmut_forecast.py")

# Python 3.10 has no -P. Avoid shadowing dependencies with
# sibling scripts while preserving the analyzed project's
# explicit PYTHONPATH.
FORECAST_LAUNCHER = (
    "import sys\n"
    "if sys.path[:1] == ['']:\n"
    "    del sys.path[0]\n"
    "import runpy\n"
    "sys.argv.pop(0)\n"
    "runpy.run_path(sys.argv[0], run_name='__main__', init_globals={'cache_scope': 'disposable_archive'})\n"
)
NATIVE_MUTANT_SOURCE = "generated Mutmut variants on changed lines"
NATIVE_TEST_TIME_SOURCE = "mean measured test seconds assigned by Mutmut per generated variant"


@dataclass(frozen=True)
class NativeFile:
    path: str
    ranges: list
    functions: dict
    patterns: list


@dataclass(frozen=True)
class _NativeVariant:
    seconds: float | None
    location: tuple | None


def native_estimator(folder, files, errors, deadline, tools):
    work, forecast_error = {}, None
    if files:
        try:
            work = _read_native_work(folder, files, deadline, tools)
        except ToolError as error:
            forecast_error = error

    def estimate(_tree, path, _ranges, _deadline):
        if path in errors:
            raise errors[path]
        if forecast_error is not None:
            raise forecast_error
        return _native_file_estimate(path, work.get(path))

    return estimate, {
        path: {mutant: variant.location for mutant, variant in variants.items()}
        for path, variants in work.items()
    }


def _read_native_work(folder, files, deadline, tools):
    if tools.clock() >= deadline:
        raise BaselineDeadlineExceeded("mutation deadline reached before the Mutmut forecast")
    selectors = [selector for target in files.values() for selector in target.patterns]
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
        return _parse_native_work(result.stdout, files)
    except (TypeError, ValueError, OverflowError) as error:
        raise ToolError(f"invalid Mutmut forecast: {error}") from error


def _parse_native_work(stdout, files):
    rows = json.loads(stdout)
    if not isinstance(rows, list):
        raise ValueError("expected an array of variants")
    path_by_function = {
        selector.removesuffix(MUTMUT_VARIANT_SEPARATOR + "*"): path
        for path, target in files.items()
        for selector in target.patterns
    }
    work, seen = {}, set()
    for row in rows:
        mutant, seconds = _native_work_row(row)
        function, _, variant = mutant.rpartition(MUTMUT_VARIANT_SEPARATOR)
        if function not in path_by_function or not variant.isascii() or not variant.isdecimal():
            raise ValueError(f"unexpected Mutmut variant {mutant}")
        if mutant in seen:
            raise ValueError(f"duplicate Mutmut variant {mutant}")
        seen.add(mutant)
        path = path_by_function[function]
        target = files[path]
        location = _variant_location(row, target, _variant_function(mutant))
        work.setdefault(path, {})[mutant] = _NativeVariant(seconds, location)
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


def _variant_location(row, target, function):
    diff = row.get("diff")
    if row.get("path") != target.path or not isinstance(diff, str):
        raise ValueError(f"variant requires a source path and diff for {target.path}")
    first_line, _ = target.functions[function]
    return changed_variant(diff, target.path, first_line, target.ranges)


def _native_file_estimate(path, variants):
    if variants is None:
        raise ToolError(f"Mutmut forecast returned no matching variants for {path}")
    durations = [variant.seconds for variant in variants.values() if variant.location is not None]
    try:
        total_seconds = math.fsum(seconds for seconds in durations if seconds is not None)
    except OverflowError as error:
        raise ToolError(f"assigned Mutmut test time overflow for {path}") from error
    count = len(durations)
    mean_seconds = total_seconds / count if count else 0.0
    return MutationEstimate(mean_seconds, count, NATIVE_MUTANT_SOURCE, NATIVE_TEST_TIME_SOURCE)


@dataclass
class MutmutReadback:
    killed: bool
    mutants: list = field(default_factory=list)
    completed: set = field(default_factory=set)
    incomplete_functions: set = field(default_factory=set)
    native_statuses: dict = field(default_factory=dict)


def readback_command(target, patterns=None):
    command = [*MUTMUT_COMMAND[:-1], "python", str(MUTMUT_READBACK)]
    if patterns is not None:
        command.extend(["--run", json.dumps(patterns)])
    diff_statuses = DECIDED_STATUSES if target.locations is None else ()
    command.extend([target.path, json.dumps(list(target.functions)), json.dumps(diff_statuses)])
    if target.locations is not None:
        excluded_ids = sorted(mutant for mutant, location in target.locations.items() if location is None)
        command.extend(["ids", json.dumps(excluded_ids)])
    return command


def combined_readback(tree, target, deadline, read, outcome):
    readback = _target_readback(target, outcome, outcome.killed)
    if not outcome.killed:
        return readback
    recovered = read_saved_mutants(tree, target, deadline, read, True)
    return max((readback, recovered), key=_decided_readback_rows)


def _decided_readback_rows(readback):
    legacy_count = sum(status in DECIDED_STATUSES for _, status, _ in readback.mutants)
    return len(readback.native_statuses) + legacy_count, len(readback.completed)


def read_saved_mutants(tree, target, deadline, read, run_killed):
    try:
        result = read(readback_command(target), deadline, tree, None)
    except ToolError:
        if not run_killed:
            raise
        result = DeadlineResult(killed=True)
    return _target_readback(target, result, run_killed)


def _target_readback(target, result, run_killed):
    expected_ids = target.selectors() if target.locations is not None else None
    try:
        return collect_readback(result, target.path, run_killed, expected_ids, DECIDED_STATUSES)
    except ToolError:
        if not run_killed:
            raise
        return _parse_readback("", True, expected_ids, DECIDED_STATUSES)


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
    function, status, _diff, *ids = row
    mutant = ids[0] if len(ids) == 1 and isinstance(ids[0], str) else None
    if mutant not in pending or mutant in seen or function != _variant_function(mutant):
        readback.incomplete_functions.add(function)
        return
    seen.add(mutant)
    if status in decided_statuses:
        pending.remove(mutant)
        readback.native_statuses[mutant] = status

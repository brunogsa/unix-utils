"""The soft mutation metric for JS/TS changed lines.

Stryker runs one file at a time under one deadline. What the
deadline never reaches is listed as not run, never counted as
killed.
"""

import json
import math
import os
import re
import subprocess
import tempfile
import time
from dataclasses import dataclass
from functools import partial
from pathlib import Path
from typing import Callable, NamedTuple

from quality_metrics.cannot_run import MUTATION_LIMIT, cannot_run_ask, cannot_run_record
from quality_metrics.deadline import DeadlineResult, run_until
from quality_metrics.gate_inputs import config_names
from quality_metrics.jest_specs import specs_by_stem
from quality_metrics.mutation_budget import (
    NOT_RUN_LABEL as NOT_RUN_LABEL, TEST_TIME_SOURCE, BaselineDeadlineExceeded, MutationEstimate,
    line_estimate, split_by_budget,
)
from quality_metrics.node_tools_install import NODE_TOOLS_BIN
from quality_metrics.sourcing import (
    declared_ignore_patterns, jest_env, related_specs, specs_exercising, without_ignored_specs,
)
from quality_metrics.tools import ToolError
from quality_metrics.vitest_workspace import (
    is_vitest_workspace, runner_workspace_of, vite_config_file, vitest_related_specs,
)

STRYKER = NODE_TOOLS_BIN / "stryker"
STRYKER_DRY_RUN = "stryker dry run"

# Two workers leave the machine headroom for the human's work.
STRYKER_CONCURRENCY = 2

NO_RELATED_TEST = "no related test"
CANNOT_RUN_STATUS = "stryker could not run"

# Stryker statuses by what they mean for the metric; a mutant
# the code does not compile or run is not a real change.
SURVIVED_STATUSES = {"Survived": "survived", "NoCoverage": "no coverage"}
KILLED_STATUSES = ("Killed", "Timeout")

SECONDS_PER_MINUTE = 60

STRYKER_INSTRUMENTED_LINE = re.compile(r"Instrumented \d+ source file\(s\) with (\d+) mutant")
JS_COMMENT_PREFIXES = ("//", "/*", "*")


@dataclass(frozen=True)
class BatchResult:
    """One file's mutants: how many were killed, and the
    surviving-mutant records."""

    killed: int
    survivors: list
    classified: bool = False


def related_tests(tree, path, *, deadline=math.inf):
    """The test files exercising `path`, as real paths.

    - In a vitest workspace, the specs the repo's vitest relates
      to the file, run from that workspace.

    - Else picked as the coverage run picks them, by the repo's
      jest run from the file's workspace, minus the specs its
      `test` script ignores.
    """
    run_dir = Path(tree) / runner_workspace_of(tree, path)
    env = jest_env(tree, run_dir)
    source = str(Path(tree) / path)
    if is_vitest_workspace(run_dir):
        list_vitest_specs = partial(vitest_related_specs, repo=tree, cwd=run_dir, env=env)
        list_vitest_specs = partial(_discover_before_deadline, list_vitest_specs, deadline)
        vitest_specs = specs_exercising(source, specs_by_stem(run_dir, []), list_vitest_specs)
        return [os.path.realpath(spec) for spec in vitest_specs]
    list_related_specs = partial(related_specs, flags=[], cwd=run_dir, env=env)
    list_related_specs = partial(_discover_before_deadline, list_related_specs, deadline)
    specs = specs_exercising(source, specs_by_stem(run_dir, []), list_related_specs)
    run_specs = without_ignored_specs(specs, declared_ignore_patterns(run_dir), run_dir)
    return [os.path.realpath(spec) for spec in run_specs]


def _discover_before_deadline(discover, deadline, sources):
    if deadline == math.inf:
        return discover(sources, timeout=None)
    timeout = deadline - time.monotonic()
    if timeout <= 0:
        raise subprocess.TimeoutExpired("related test discovery", timeout)
    return discover(sources, timeout=timeout)


class StrykerTools(NamedTuple):
    """The outside calls a batch or an estimate makes, which
    tests replace."""

    list_tests: Callable = related_tests
    run: Callable = run_until
    clock: Callable = time.monotonic


def _related_tests_before_deadline(tree, path, deadline, list_tests):
    message = f"Related test discovery on {path} exceeded the mutation deadline"
    if time.monotonic() >= deadline:
        raise BaselineDeadlineExceeded(message)
    try:
        if list_tests is related_tests:
            tests = list_tests(tree, path, deadline=deadline)
        else:
            tests = list_tests(tree, path)
    except subprocess.TimeoutExpired as error:
        raise BaselineDeadlineExceeded(message) from error
    if time.monotonic() >= deadline:
        raise BaselineDeadlineExceeded(message)
    return tests


def jest_runner_options(tests, config_file):
    """The Stryker jest-runner options for one file's batch.

    - The `testRegex` guard makes it impossible for jest to run
      any test the related-test list does not name, however
      Stryker's own dry run picks its files.

    - `testMatch` is cleared, since jest refuses it beside a
      `testRegex` the workspace config may set.

    - `workerIdleMemoryLimit` is cleared, since jest runs tests
      in a worker whenever it is set, and Stryker reads per-test
      coverage only from tests run in its own process.

    - A None `config_file` leaves the runner to its default.
    """
    test_regexes = [f"^{re.escape(test)}$" for test in tests]
    options = {
        "projectType": "custom",
        "enableFindRelatedTests": True,
        "config": {"testMatch": None, "testRegex": test_regexes, "workerIdleMemoryLimit": None},
    }
    if config_file is not None:
        options["configFile"] = config_file
    return options


def stryker_config(path, ranges, jest_options, report_path, minutes_left):
    """The temp Stryker config for one file, `path` relative to
    the workspace Stryker runs from.

    `inPlace` keeps the workspace config able to require files
    above it; the tree is a throwaway copy.

    `allowEmpty` lets a batch whose tests run nothing exit 0
    with no report, which the batch reads as no related test,
    rather than Stryker aborting with an error.
    """
    config = {
        "testRunner": "jest",
        "jest": jest_options,
        "inPlace": True,
        "allowEmpty": True,
        "mutate": [f"{path}:{start}-{end}" for start, end in ranges],
        "coverageAnalysis": "perTest",
        "reporters": ["json"],
        "jsonReporter": {"fileName": str(report_path)},
        "concurrency": STRYKER_CONCURRENCY,
    }
    if minutes_left != math.inf:
        config["dryRunTimeoutMinutes"] = max(1, math.ceil(minutes_left))
    return config


def _survivor_record(path, mutant, status):
    return {
        "file": path, "line": mutant["location"]["start"]["line"],
        "metric": "mutation", "value": 1, "limit": MUTATION_LIMIT, "scope": "file",
        "mutator": mutant["mutatorName"], "replacement": mutant.get("replacement"),
        "status": status,
    }


def _is_on_changed_line(mutant, ranges):
    line = mutant["location"]["start"]["line"]
    return any(start <= line <= end for start, end in ranges)


def survivors_from_report(report, path, ranges):
    """`(killed count, surviving-mutant records)` of one file's
    mutants on the changed lines."""
    on_changed_lines = _mutants_on_changed_lines(report, path, ranges)
    killed = sum(1 for m in on_changed_lines if m["status"] in KILLED_STATUSES)
    survivors = [
        _survivor_record(path, m, SURVIVED_STATUSES[m["status"]])
        for m in on_changed_lines if m["status"] in SURVIVED_STATUSES
    ]
    return killed, survivors


def _mutants_on_changed_lines(report, path, ranges):
    mutants = report.get("files", {}).get(path, {}).get("mutants", [])
    return [mutant for mutant in mutants if _is_on_changed_line(mutant, ranges)]


def _no_related_test_result(path, ranges):
    record = {
        "file": path, "line": ranges[0][0], "metric": "mutation", "value": 1,
        "limit": MUTATION_LIMIT, "scope": "file", "mutator": None, "replacement": None,
        "status": NO_RELATED_TEST,
    }
    return BatchResult(killed=0, survivors=[record])


def _jest_config_file(run_dir):
    """The jest config file `run_dir` holds; None leaves the
    Stryker jest runner to its own default lookup there."""
    return next((name for name in config_names("jest") if (run_dir / name).is_file()), None)


def _report_keyed_by_repo_path(report, workspace):
    """The Stryker report with each file keyed by its repo
    path; Stryker keys it relative to where it ran."""
    files_by_run_path = report.get("files", {})
    return {**report, "files": {str(Path(workspace) / name): data for name, data in files_by_run_path.items()}}


def _on_vitest_runner(config, config_file):
    # A None configFile leaves the vitest runner to its default
    # lookup.
    # https://stryker-mutator.io/docs/stryker-js/vitest-runner/
    vitest_options = {} if config_file is None else {"configFile": config_file}
    without_jest = {name: value for name, value in config.items() if name != "jest"}
    return {**without_jest, "testRunner": "vitest", "vitest": vitest_options}


def _stryker_config_for_changed_ranges(tree, path, ranges, deadline, tests):
    workspace = runner_workspace_of(tree, path)
    run_dir = Path(tree) / workspace
    config = stryker_config(
        path=str(Path(path).relative_to(workspace)), ranges=ranges,
        jest_options=jest_runner_options(tests=tests, config_file=_jest_config_file(run_dir)),
        report_path=Path("report.json"), minutes_left=(deadline - time.monotonic()) / SECONDS_PER_MINUTE,
    )
    if is_vitest_workspace(run_dir):
        return _on_vitest_runner(config, vite_config_file(run_dir))
    return config


def _write_config_and_run_stryker(tree, path, config, deadline, run):
    run_dir = Path(tree) / runner_workspace_of(tree, path)
    config_path = Path(config["jsonReporter"]["fileName"]).parent / "stryker.config.json"
    config_path.write_text(json.dumps(config))
    if time.monotonic() >= deadline:
        return DeadlineResult(killed=True)
    return run([str(STRYKER), "run", str(config_path)], deadline, run_dir, jest_env(tree, run_dir))


def _reporting_to(config, report_path):
    return {**config, "jsonReporter": {"fileName": str(report_path)}}


def run_stryker_batch(tree, path, ranges, deadline, tools=StrykerTools()):
    """Mutate one file's changed ranges from its jest or vitest
    workspace; None when the deadline killed Stryker, a
    ToolError when it crashed."""
    try:
        tests = _related_tests_before_deadline(tree, path, deadline, tools.list_tests)
    except BaselineDeadlineExceeded:
        return None
    if not tests:
        return _no_related_test_result(path, ranges)
    workspace = runner_workspace_of(tree, path)
    with tempfile.TemporaryDirectory() as work_dir:
        report_path = Path(work_dir) / "report.json"
        config = _reporting_to(_stryker_config_for_changed_ranges(tree, path, ranges, deadline, tests), report_path)
        result = _write_config_and_run_stryker(tree, path, config, deadline, tools.run)
        if result.killed:
            return None
        if result.returncode == 0 and not report_path.is_file():
            return _no_related_test_result(path, ranges)
        if result.returncode != 0:
            output = (result.stdout + result.stderr).strip()
            raise ToolError(f"Stryker failed on {path}: {output}")
        report = _report_keyed_by_repo_path(json.loads(report_path.read_text()), workspace)
        killed, survivors = survivors_from_report(report, path, ranges)
        changed = _mutants_on_changed_lines(report, path, ranges)
    return BatchResult(killed=killed, survivors=survivors, classified=0 < len(changed) == killed + len(survivors))


def _not_run_records(path, ranges):
    return [
        {"file": path, "lines": f"{start}-{end}", "label": NOT_RUN_LABEL}
        for start, end in ranges
    ]


def estimate_javascript_file(tree, path, ranges, deadline, tools=StrykerTools()):
    """One file's estimate inputs: the wall time of a Stryker
    dry run of its related tests, and the mutants Stryker says
    it instrumented on the changed lines.

    Raises a ToolError when the dry run failed. A file with no
    related test runs no mutant, so its estimate is zero.
    """
    tests = _related_tests_before_deadline(tree, path, deadline, tools.list_tests)
    if not tests:
        return MutationEstimate(test_seconds=0.0, mutants=0, mutant_source=NO_RELATED_TEST, test_time_source=TEST_TIME_SOURCE)
    with tempfile.TemporaryDirectory() as work_dir:
        config = _reporting_to(
            _stryker_config_for_changed_ranges(tree, path, ranges, deadline, tests), Path(work_dir) / "report.json",
        )
        started = tools.clock()
        result = _write_config_and_run_stryker(tree, path, {**config, "dryRunOnly": True}, deadline, tools.run)
        test_seconds = tools.clock() - started
    if result.killed:
        raise BaselineDeadlineExceeded(f"Stryker dry run on {path} exceeded the mutation deadline")
    if result.returncode != 0:
        output = (result.stdout + result.stderr).strip()
        raise ToolError(f"Stryker dry run failed on {path}: {output}")
    counted = STRYKER_INSTRUMENTED_LINE.search(result.stdout + result.stderr)
    if counted:
        mutants, mutant_source = int(counted.group(1)), STRYKER_DRY_RUN
    else:
        text = (Path(tree) / path).read_text()
        mutants, mutant_source = line_estimate(text, ranges, JS_COMMENT_PREFIXES, "Stryker printed no mutant count")
    return MutationEstimate(test_seconds, mutants, mutant_source, TEST_TIME_SOURCE)


def measure_javascript_mutation(tree, changed, deadline, run_batch=run_stryker_batch, budget=None):
    """Surviving mutants, not-run ranges, a summary and the
    budget estimates for the changed JS/TS files; `changed` maps
    a path to its changed line ranges.

    - With a `budget`, only the files whose summed estimates fit
      its seconds run; each other file gets skipped ranges
      quoting its estimate.
    - A finished batch keeps its results. The first killed batch
      means the deadline passed, so it and every batch after it
      list their ranges as not run.
    - A file whose tools failed gets one flagged pessimistic
      record, and the run gets one ask.
    """
    split = split_by_budget(tree, changed, deadline, budget, CANNOT_RUN_STATUS)
    return measure_admitted_javascript(tree, changed, deadline, run_batch, split)


def measure_admitted_javascript(tree, changed, deadline, run_batch, split):
    survivors, not_run, killed = list(split.records), list(split.skipped), 0
    killed_by_path = {}
    failed_paths, last_error = list(split.failed_paths), split.last_error
    paths = sorted(split.fitting)
    for position, path in enumerate(paths):
        try:
            batch = run_batch(tree, path, changed[path], deadline) if time.monotonic() < deadline else None
        except ToolError as error:
            survivors.append(cannot_run_record(path, changed[path], CANNOT_RUN_STATUS))
            failed_paths.append(path)
            last_error = error
            continue
        if batch is None:
            for unreached in paths[position:]:
                not_run.extend(_not_run_records(unreached, changed[unreached]))
            break
        killed += batch.killed
        if batch.classified:
            killed_by_path[path] = batch.killed
        survivors.extend(batch.survivors)
    asks = [cannot_run_ask("stryker", failed_paths, last_error)] if failed_paths else []
    return {
        "surviving_mutants": survivors,
        "mutants_not_run": not_run,
        "mutation_summary": {"killed": killed, "survived": len(survivors), "not_run_ranges": len(not_run)},
        "asks": asks,
        "mutation_estimates": split.estimates,
        "killed_by_path": killed_by_path,
    }

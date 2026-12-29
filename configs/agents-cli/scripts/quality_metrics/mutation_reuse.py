import os
import re
import shutil
from collections import defaultdict
from pathlib import Path

from quality_metrics.mutation import STRYKER, STRYKER_DRY_RUN
from quality_metrics.mutation_python import _declares_mutmut
from quality_metrics.mutation_python_groups import test_imports
from quality_metrics.mutation_workload import MUTMUT_VERSION
from quality_metrics.python_test_selection import SKIPPED_FOLDER_NAMES, imported_file
from quality_metrics.sourcing import jest_env
from quality_metrics.touched import file_text_at, GitError
from quality_metrics.vitest_workspace import REPO_VITEST, is_vitest_workspace, runner_workspace_of


def _python_sources(tree):
    for folder, folders, files in os.walk(tree):
        folders[:] = [name for name in folders if not name.startswith(".") and name not in SKIPPED_FOLDER_NAMES]
        for name in files:
            if name.endswith(".py"):
                path = Path(folder) / name
                yield path.relative_to(tree).as_posix(), path.read_text(errors="replace")


def _transitive_dependents(changes, imports, texts):
    references = defaultdict(dict)
    for path, text in texts.items():
        for name in set(re.findall(r"[\w-]+", text)):
            references[name][path] = text
    affected = set(changes)
    pending = list(affected)
    while pending:
        path = pending.pop()
        owners = {source for source, selected in imports.items() if path in selected.tests}
        dependents = imported_file(path, references[Path(path).stem])
        if dependents:
            owners.update(dependents.tests)
        pending.extend(owners - affected)
        affected.update(owners)
    return affected


def _affected_python(tree, candidates, changes, old_head):
    if not changes:
        return set()
    if _declares_mutmut(tree):
        return set(candidates)
    try:
        imports = test_imports(tree, candidates)
        tests = {test for selection in imports.values() for test in selection.tests}
        if changes - tests - candidates.keys():
            return set(candidates)
        texts = dict(_python_sources(tree))
        old_tests = {test: file_text_at(old_head, test) for test in changes & tests}
    except (OSError, GitError):
        return set(candidates)
    uncertain = ("__import__", "import_module", "exec(", "run_path(", "spec_from_file_location", "from .")
    dynamic = {path for path, text in texts.items() if any(marker in text for marker in uncertain)}
    old_targets = {path for path in candidates if old_tests and imported_file(path, old_tests)}
    return _transitive_dependents(changes | dynamic | old_targets, imports, texts)


def _stryker_node(*, tree, workspace):
    directories = os.get_exec_path(jest_env(tree, workspace))
    search_path = os.pathsep.join(str(workspace / directory) for directory in directories)
    node = shutil.which("node", path=search_path)
    return Path(node).resolve() if node else None


def _mutation_tools(metrics, tree, group, is_python):
    if is_python:
        runner = metrics.engine("mutation_python", "mutation_workload", "mutmut_forecast", "mutmut_readback",
                                "python_test_selection", "mutation_python_groups", "mutation_diff", "mutation_budget")
        return [metrics.tool("uv"), MUTMUT_VERSION, runner]
    workspace = tree / runner_workspace_of(tree, next(iter(group)))
    runner_path = REPO_VITEST if is_vitest_workspace(workspace) else REPO_VITEST.with_name("jest")
    runner = metrics.tool((tree / runner_path).resolve())
    engine = metrics.engine("mutation", "mutation_reuse", "sourcing", "vitest_workspace", "mutation_budget", "jest_specs")
    node = _stryker_node(tree=tree, workspace=workspace)
    return [metrics.tool(node) if node else None, metrics.tool(STRYKER), runner, engine]


def _mutation_keys(metrics, group, tools):
    inputs = metrics.inputs
    order = [row["file"] for row in inputs["ranking"]]
    common = [inputs["decision"], order, inputs["budget_seconds"], tools]
    return {path: [ranges, *common] for path, ranges in group.items()}


def _completed(path, result):
    estimates = [row for row in result.get("mutation_estimates", []) if row["file"] == path]
    if len(estimates) != 1 or not estimates[0]["ran"] or not estimates[0].get("mutants"):
        return None
    if any(row["file"] == path for row in result["mutants_not_run"]):
        return None
    survivors = [row for row in result.get("surviving_mutants", []) if row["file"] == path]
    killed = result.get("killed_by_path", {}).get(path)
    if killed is None or any(row.get("pessimistic") for row in survivors):
        return None
    estimate = estimates[0]
    if estimate.get("mutant_source") == STRYKER_DRY_RUN and killed + len(survivors) != estimate["mutants"]:
        return None
    return {"killed": killed, "survivors": survivors, "estimate": estimate}


def _merge_completed(group, saved, result):
    summary = result["mutation_summary"]
    summary.setdefault("killed", 0)
    summary.setdefault("survived", 0)
    estimates = {row["file"]: row for row in result.get("mutation_estimates", [])}
    survivors = result.setdefault("surviving_mutants", [])
    for path, evidence in saved.items():
        estimates[path] = evidence["estimate"]
        summary["killed"] += evidence["killed"]
        survivors.extend(evidence["survivors"])
        summary["survived"] += len(evidence["survivors"])
    result["mutation_estimates"] = [estimates[path] for path in group if path in estimates]
    rank = {path: position for position, path in enumerate(group)}
    survivors.sort(key=lambda row: rank[row["file"]])
    return result


def _completed_evidence(metrics, tree, keys, is_python):
    saved = {path: metrics.lookup("mutation", path, key) for path, key in keys.items()}
    if not any(saved.values()):
        return {}
    if not is_python:
        return {} if metrics.changes else saved
    affected = _affected_python(tree, keys, metrics.changes, metrics.previous["report_inputs"]["head"])
    try:
        imports = test_imports(tree, keys)
    except OSError:
        return {}
    pending = {path for path in keys if not saved[path] or path in affected}
    if pending and _declares_mutmut(tree):
        return {}
    refresh = {selection.import_root for path, selection in imports.items() if path in pending}
    return {path: saved[path] for path, selection in imports.items() if selection.import_root not in refresh}


def measure_pending(metrics, tree, group, is_python, measure):
    if not metrics or not metrics.inputs:
        return measure(group)
    tools = _mutation_tools(metrics, tree, group, is_python)
    keys = _mutation_keys(metrics, group, tools)
    if not all(tools):
        for path, key in keys.items():
            metrics.record(("mutation", path, key), None, "mutation tool identity unavailable")
        return measure(group)
    saved = _completed_evidence(metrics, tree, keys, is_python)
    pending = {path: ranges for path, ranges in group.items() if path not in saved}
    result = measure(pending) if pending else {
        "mutation_summary": {"killed": 0, "survived": 0, "not_run_ranges": 0},
        "surviving_mutants": [], "mutants_not_run": [], "mutation_estimates": [],
    }
    for path, key in keys.items():
        if path in saved:
            metrics.record(("mutation", path, key), saved[path])
        else:
            reason = "source, dependencies, tests or configuration changed" if metrics.changes else metrics.reason
            metrics.record(("mutation", path, key), _completed(path, result), reason)
    return _merge_completed(group, saved, result) if saved else result

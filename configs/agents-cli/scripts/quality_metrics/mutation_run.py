"""The mutation phase of `--diff --mutation`.

Both languages run in the run's checked tree, so mutmut's
`mutants/` folder never reaches the repo, and share one
deadline, so the whole phase stays inside one budget.
"""

import math
import time
from collections import Counter
from contextlib import nullcontext
from functools import partial
from typing import NamedTuple

from quality_metrics import declaration, mutation, mutation_python
from quality_metrics.checked_trees import gitignored_files_linked
from quality_metrics.executable_code import has_no_executable_code
from quality_metrics.failures import add_ask_once
from quality_metrics.mutation_budget import MutationBudget, RankedMutationBudget, expired_budget_split, is_budget_skip, NOT_RUN_LABEL
from quality_metrics.static_run import CONFIG_NAMES
from quality_metrics.mutation_reuse import measure_pending

BUDGET_SECONDS = 300
MUTATION_TIMEOUT_ENABLED = True
DEFAULT_BUDGET_SECONDS = BUDGET_SECONDS if MUTATION_TIMEOUT_ENABLED else None
MUTATION_METRIC = "mutation"
PYTHON_LANGUAGES = ("python",)
JAVASCRIPT_LANGUAGES = ("js", "ts")


class _Schedule(NamedTuple):
    order: tuple | None = None
    deadline: float | None = None


def run_mutation(setup, touched_by_file, changed_files, budget_seconds=DEFAULT_BUDGET_SECONDS, **schedule):
    """`{surviving_mutants, mutants_not_run, mutation_summary,
    mutation_estimates, mutation_opted_out}` for the changed
    files whose language declares `mutation`.

    - Every file runs only when its estimate fits what is left
      of `budget_seconds`, which both languages share.

    - Each tool's asks join the run's asks, once per tool.
    - A repo test run that timed out or never started opts every
      language out.
    """
    order, deadline = _Schedule(**schedule)
    started = time.monotonic()
    if deadline is None:
        deadline = math.inf if budget_seconds is None else started + budget_seconds
    if order is not None:
        return _run_ranked(setup, touched_by_file, changed_files, order, (started, deadline))
    return _run_language_batches(setup, touched_by_file, changed_files, deadline)


def _run_language_batches(setup, touched_by_file, changed_files, deadline):
    tree = setup.static_run.tree()
    survivors, not_run, estimates, summary = [], [], [], Counter()
    opt_out_reason = getattr(setup.coverage_run, "mutation_opt_out_reason", None)
    is_opted_out = opt_out_reason is not None
    for measure, estimate, languages, tree_for in (
        (mutation.measure_javascript_mutation, mutation.estimate_javascript_file, JAVASCRIPT_LANGUAGES, _with_gitignored_files),
        (mutation_python.measure_python_mutation, None, PYTHON_LANGUAGES, _as_built),
    ):
        changed = _changed_ranges(setup, tree, touched_by_file, changed_files, languages)
        if not changed:
            continue
        if is_opted_out:
            result = _opted_out(changed, opt_out_reason)
        else:
            with tree_for(setup, tree) as run_tree:
                seconds_left = None if math.isinf(deadline) else max(0.0, deadline - time.monotonic())
                result = measure(run_tree, changed, deadline, budget=MutationBudget(seconds_left, estimate))
        survivors += result["surviving_mutants"]
        not_run += result["mutants_not_run"]
        estimates += result.get("mutation_estimates", [])
        summary.update(result["mutation_summary"])
        for ask in result.get("asks", []):
            add_ask_once(setup.coverage_run, ask)
    return {
        "surviving_mutants": survivors,
        "mutants_not_run": not_run,
        "mutation_summary": dict(summary),
        "mutation_estimates": estimates,
        "mutation_opted_out": is_opted_out,
    }


def _ranked_groups(changed, changed_files, order):
    ranked = dict.fromkeys([*order, *changed])
    group = {}
    for path in ranked:
        if path not in changed:
            continue
        if changed_files[path] in PYTHON_LANGUAGES:
            group[path] = changed[path]
            continue
        if group:
            yield True, group
            group = {}
        yield False, {path: changed[path]}
    if group:
        yield True, group


def _run_ranked(setup, touched_by_file, changed_files, order, timing):
    started, deadline = timing
    tree = setup.static_run.tree()
    changed = _changed_ranges(setup, tree, touched_by_file, changed_files, PYTHON_LANGUAGES + JAVASCRIPT_LANGUAGES)
    opt_out_reason = getattr(setup.coverage_run, "mutation_opt_out_reason", None)
    output = {"surviving_mutants": [], "mutants_not_run": [], "mutation_estimates": [], "mutation_order": []}
    summary = Counter(killed=0, survived=0, not_run_ranges=0)
    failed = False
    for is_python, group in _ranked_groups(changed, changed_files, order):
        if opt_out_reason is not None:
            result = _opted_out(group, opt_out_reason)
        else:
            result = _run_ranked_group(setup, tree, group, is_python, deadline)
        for field in ("surviving_mutants", "mutants_not_run", "mutation_estimates"):
            output[field].extend(result.get(field, []))
        output["mutation_order"].extend(_attempted_paths(group, result))
        summary.update(result["mutation_summary"])
        for ask in result.get("asks", []):
            add_ask_once(setup.coverage_run, ask)
            failed = True
    return {**output, "mutation_summary": dict(summary), "mutation_opted_out": opt_out_reason is not None,
            "mutation_elapsed_seconds": time.monotonic() - started, "mutation_incomplete": failed or bool(output["mutants_not_run"])}


def _run_ranked_group(setup, tree, group, is_python, deadline):
    metrics = getattr(setup.coverage_run, "incremental", None)
    if not is_python and time.monotonic() >= deadline:
        return _measure_ranked_group(tree, group, is_python, deadline)
    tree_for = _as_built if is_python else _with_gitignored_files
    with tree_for(setup, tree) as run_tree:
        measure = partial(_measure_ranked_group, run_tree, is_python=is_python, deadline=deadline)
        return measure_pending(metrics, run_tree, group, is_python, measure)


def _measure_ranked_group(tree, group, is_python, deadline):
    seconds_left = deadline - time.monotonic()
    if seconds_left <= 0:
        skipped = expired_budget_split(group).skipped
        return {"mutants_not_run": skipped, "mutation_summary": {"not_run_ranges": len(skipped)}}
    if is_python:
        return mutation_python.measure_python_mutation(tree, group, deadline, budget=RankedMutationBudget(seconds_left, None))
    return mutation.measure_javascript_mutation(
        tree, group, deadline, budget=MutationBudget(seconds_left, mutation.estimate_javascript_file),
    )


def _attempted_paths(group, result):
    estimates = {entry["file"]: entry["ran"] and entry.get("mutants", 1) > 0 for entry in result.get("mutation_estimates", [])}
    skipped = {entry["file"] for entry in result.get("mutants_not_run", [])
               if is_budget_skip(entry["label"]) and entry["label"] != NOT_RUN_LABEL}
    opted_out = {entry["file"] for entry in result.get("mutants_not_run", []) if entry["label"].startswith("not run (opted out:")}
    failed = {path for ask in result.get("asks", []) for path in ask.get("failed_paths", [])}
    if "mutation_estimates" in result:
        return [path for path in group if path not in failed and estimates.get(path, False)]
    return [path for path in group if path not in failed | skipped | opted_out]


def _with_gitignored_files(setup, tree):
    """The tree with the working tree's gitignored files linked
    in, until Stryker ends.

    Stryker runs the repo's own tests, which may read a build
    output git ignores. The static tools and mutmut never see
    the links.
    """
    return gitignored_files_linked(setup.static_run.repo_dir, tree, CONFIG_NAMES)


def _as_built(setup, tree):
    return nullcontext(tree)


def _opted_out(changed, reason):
    """Lists every changed range as not run, running no mutant.

    Mutation reruns the repo tests once per mutant, so a repo
    test run that could not finish once would never finish.
    """
    label = f"not run (opted out: {reason})"
    not_run = [
        {"file": path, "lines": f"{start}-{end}", "label": label}
        for path, ranges in changed.items()
        for start, end in ranges
    ]
    return {
        "surviving_mutants": [],
        "mutants_not_run": not_run,
        "mutation_summary": {"killed": 0, "survived": 0, "not_run_ranges": len(not_run)},
    }


def _changed_ranges(setup, tree, touched_by_file, changed_files, languages):
    """Path to (start, end) ranges, for the files of
    `languages` that `mutation` binds and that hold code a
    mutant can change.

    A test file, fixtures included, is bound by no source-only
    metric, and a JS/TS file with no executable code has no
    mutant, so neither gets a record.
    """
    changed = {}
    for path, language in changed_files.items():
        source = tree / path
        is_mutated = MUTATION_METRIC in declaration.metrics_for_file(setup.declaration, path)
        if language in languages and is_mutated and not source.is_symlink() and not has_no_executable_code(source):
            changed[path] = _ranges_of(touched_by_file[path], source)
    return changed


def _ranges_of(touched_lines, copy):
    """Runs of consecutive touched lines; a whole-file change
    reads as every line of the copy."""
    if touched_lines is None:
        line_count = len(copy.read_text().splitlines())
        return [(1, max(line_count, 1))]
    ranges = []
    for line in sorted(touched_lines):
        if ranges and line == ranges[-1][1] + 1:
            ranges[-1] = (ranges[-1][0], line)
        else:
            ranges.append((line, line))
    return ranges

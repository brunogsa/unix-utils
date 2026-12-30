#!/usr/bin/env python3
# measure-quality-metrics.py - Measure touched code vs limits.
#
# Usage:
#   measure-quality-metrics.py --per-unit [--base REF]
#   measure-quality-metrics.py --batch-end [--base REF]
#
# Or measure a range or explicit files:
#   measure-quality-metrics.py --diff BASE...HEAD
#   measure-quality-metrics.py [--per-unit] --files FILE...
#     (with --per-unit: only FILE's lines touched vs --base)
#
# Add --session-id ID [--map-dir DIR] to
# measure coverage with the repo's own tool when its tool map
# lists one.
#
# Use --source-only when proof review owns test, lint, and
# build execution: every declared metric but mutation runs, and
# coverage and CRAP read only imported LCOV. A tool that fails
# fails its metric. The JSON reports excluded measurements.
#
# stdin: none (run inside the repo, or pass --files).
#
# stdout: JSON holding measurements, violations (the
# measurements over their limit), resolved (over-limit
# functions a --diff range removes), unclaimed_files,
# sources (the coverage tool per language) and asks.
#
# exit: 0 no violation, 1 violation or ask, 2 not measured.

import argparse
import json
import os
import re
import sys
import tempfile
from contextlib import contextmanager, nullcontext
from pathlib import Path, PurePosixPath

from quality_metrics import declaration as declaring
from quality_metrics import dependencies, gate_inputs
from quality_metrics.churn import with_churn
from quality_metrics.collection import CoverageRun
from quality_metrics.coverage_result import imported_lcov_hits
from quality_metrics.crap_coverage import MISSING_LCOV_FILE
from quality_metrics.debt import debt_score, measured_nloc
from quality_metrics.debt_delta import branch_debt_delta
from quality_metrics.dependency_trees import clean_checkout_of
from quality_metrics.failures import holds_commit
from quality_metrics.functions import is_over_limit, reuse_pinned_functions
from quality_metrics.incremental import IncrementalMetrics
from quality_metrics.leaked_processes import reclaim_leaked_processes
from quality_metrics.measuring import (
    COVERAGE_MODULE,
    METRIC_MODULES,
    MUTATION_MODULE,
    MeasureSetup,
    measure_files,
    range_ends,
    require_clean_working_tree,
    resolved_for_changes,
    resolved_since,
)
from quality_metrics.mutation_run import run_mutation
from quality_metrics.mutation_policy import candidate_ranges, gate_policy, pinned_refs
from quality_metrics.mutation_budget import is_budget_skip
from quality_metrics.repo_paths import repo_relative
from quality_metrics.report_reuse import file_digest, matching_report, measurement_inputs
from quality_metrics.sourcing import lazy_tool_map_for
from quality_metrics.static_run import StaticRun
from quality_metrics.tool_map import (
    DETECTOR_RULES_PATH,
    load_detector_rules,
    TOOL_MAP_DIR,
)
from quality_metrics.tools import ToolError
from checkout.reserved_checkout import WorktreeQueued
from quality_metrics.touched import (
    changes_in_range,
    GitError,
    merge_base,
    repo_root,
    repo_root_and_pinned_refs,
    reuse_pinned_file_texts,
    touched_files_between,
    touched_files_since,
    WHOLE_FILE,
)

# Running this file puts its own directory on sys.path, which
# is what makes the quality_metrics package importable above.
SCRIPTS_DIR = Path(__file__).resolve().parent
DEFAULT_DECLARATION = SCRIPTS_DIR / "quality-metrics.yaml"

EXIT_CLEAN, EXIT_VIOLATION, EXIT_UNMEASURED = 0, 1, 2


def main(arguments):
    options = _parse_arguments(arguments)
    try:
        options.requested_head_ref = None
        head_ref = None
        if options.diff:
            requested_refs = range_ends(options.diff)
            options.requested_head_ref = requested_refs[1]
            anchored_refs = _anchor_at_repo_root(options, requested_refs)
            options.pinned_refs = anchored_refs or pinned_refs(requested_refs)
            head_ref = options.pinned_refs["head"]
            options.diff = f"{options.pinned_refs['base']}...{head_ref}"
        else:
            _anchor_at_repo_root(options, None)
        checkout = (
            nullcontext(Path.cwd()) if options.source_only and not options.diff
            else _inside_clean_checkout_of(head_ref)
        )
        try:
            with checkout as user_checkout:
                return _measure(options, head_ref, user_checkout)
        except WorktreeQueued as error:
            print(f"measure-quality-metrics: {error}", file=sys.stderr)
            if head_ref and not options.source_only:
                declaration = _load_committed_declaration(options, _judged_against_ref(options))
                require_clean_working_tree(
                    declaration, _mode_for(options), _targets_from(options), head_ref,
                    requested_ref=options.requested_head_ref,
                )
            return EXIT_UNMEASURED
    except (declaring.DeclarationError, ToolError, GitError) as error:
        print(f"measure-quality-metrics: {error}", file=sys.stderr)
        return EXIT_UNMEASURED


@contextmanager
def _inside_clean_checkout_of(head_ref):
    """Run the block from a checkout of the head ref with no
    uncommitted file, so every metric reads the head ref's
    files plus the installed tools; yields the checkout the run
    started in.

    The run steps back out before the worktree is removed.
    """
    user_checkout = Path.cwd()
    with clean_checkout_of(user_checkout, head_ref) as checkout:
        os.chdir(checkout)
        try:
            yield user_checkout
        finally:
            os.chdir(user_checkout)


def _measure(options, head_ref, user_checkout):
    """Measure from the current directory and print the report;
    returns the exit code."""
    judged_against = _judged_against_ref(options)
    if not options.diff:
        return _measure_against(options, head_ref, user_checkout, judged_against)
    with reuse_pinned_file_texts((judged_against, head_ref)):
        return _measure_against(options, head_ref, user_checkout, judged_against)


def _measure_against(options, head_ref, user_checkout, judged_against):
    declaration = _load_committed_declaration(options, judged_against)
    mode = _mode_for(options)
    touched_by_file = _targets_from(options)
    changed_files = _changed_files_by_language(declaration, touched_by_file)
    report_inputs, skip_reason, deadline = _mutation_inputs(options, user_checkout, declaration,
                                                           touched_by_file, changed_files)
    if options.mutation_candidates:
        print(json.dumps(report_inputs))
        return EXIT_CLEAN
    reused, previous = matching_report(options.reuse_report, user_checkout, report_inputs)
    if reused is not None:
        print(json.dumps(reused, indent=2))
        return _report_exit_code(reused)
    refs = dependencies.RefRange(judged_against, head_ref)
    if options.source_only:
        setup = _source_only_setup(options, declaration, refs, changed_files)
    else:
        require_clean_working_tree(
            declaration, mode, touched_by_file, head_ref,
            requested_ref=options.requested_head_ref,
        )
        setup = _full_measurement_setup(options, declaration, refs, changed_files, user_checkout)
    metrics = IncrementalMetrics(previous, report_inputs, judged_against)
    setup.coverage_run.incremental = metrics
    with reuse_pinned_functions(metrics):
        return _collect_results(options, setup, touched_by_file, refs, (deadline, skip_reason))


def _collect_results(options, setup, touched_by_file, refs, schedule):
    deadline, skip_reason = schedule
    metrics = setup.coverage_run.incremental
    report_inputs = metrics.inputs
    judged_against, head_ref = refs.base_ref, refs.head_ref
    should_mutate = deadline is not None and skip_reason is None
    try:
        measurements, unclaimed = measure_files(setup, touched_by_file, head_ref)
        mutated = (
            run_mutation(setup, touched_by_file, setup.coverage_run.changed_files, report_inputs["budget_seconds"],
                         order=tuple(row["file"] for row in report_inputs["ranking"]), deadline=deadline)
            if should_mutate and report_inputs is not None else None
        )
    finally:
        if setup.static_run:
            setup.static_run.close()
    measurements = with_churn(measurements)
    if mutated:
        measurements += mutated.pop("surviving_mutants")
    gate_input_violations = _gate_input_violations(options, judged_against, head_ref)
    resolved, changes = _resolved_and_debt_changes(options, setup, refs)
    found = {
        **(mutated or {}),
        "not_applicable": setup.dependency_run.not_applicable_files if setup.dependency_run else [],
        "gate_input_violations": gate_input_violations,
        "resolved": resolved,
        "unclaimed_files": unclaimed,
    }
    if options.source_only:
        found.update(_omitted_metrics_of_source_only(setup, measurements, should_mutate))
    found.update(_report_metadata(report_inputs, skip_reason if options.mutation else None))
    delta = branch_debt_delta(judged_against, head_ref or "HEAD", setup.declaration, changes=changes)
    return _print_report(measurements, found, setup.coverage_run, delta)


def _resolved_and_debt_changes(options, setup, refs):
    policy = setup.coverage_run.policy
    if not options.diff or options.pinned_refs["base"] != refs.base_ref:
        resolved = resolved_since(
            setup.declaration, setup.mode, options.diff, policy, source_only=options.source_only,
        )
        return resolved, None
    changes = changes_in_range(refs.base_ref, refs.head_ref)
    base_setup = MeasureSetup(setup.declaration, setup.mode, None, None, source_only=options.source_only)
    return resolved_for_changes(base_setup, changes, refs, policy), changes


def _report_metadata(report_inputs, skip_reason):
    metadata = {}
    if report_inputs is not None:
        metadata["report_inputs"] = report_inputs
    if skip_reason:
        metadata["mutation_skip_reason"] = skip_reason
    return metadata


def _mutation_inputs(options, user_checkout, declaration, touched_by_file, changed_files):
    if not options.diff:
        return None, None, None
    refs = options.pinned_refs
    candidates = (candidate_ranges(declaration, touched_by_file, changed_files)
                  if options.mutation or options.mutation_candidates else [])
    if options.mutation_candidates:
        return {**refs, "candidates": candidates}, None, None
    inputs, skip_reason, deadline = gate_policy(options, user_checkout, refs, candidates)
    inputs.update(measurement_inputs(options))
    return inputs, skip_reason, deadline


def _omitted_metrics_of_source_only(setup, measurements, is_mutated):
    available = set(METRIC_MODULES.values()) - {MUTATION_MODULE, COVERAGE_MODULE}
    if is_mutated:
        available.add(MUTATION_MODULE)
    status = {}
    if setup.imported_coverage is not None:
        available.add(COVERAGE_MODULE)
        status["unmeasured_coverage_files"] = sorted({
            row["file"] for row in measurements if row.get("status") == MISSING_LCOV_FILE
        })
    status["omitted_measurements"] = sorted(
        metric for metric, module in METRIC_MODULES.items() if module not in available
    )
    return status


def _mode_for(options):
    return declaring.PER_UNIT_MODE if options.per_unit else declaring.BATCH_END_MODE


def _full_measurement_setup(options, declaration, refs, changed_files, checkout):
    coverage_run = _coverage_run_for(options, refs.base_ref, refs.head_ref, changed_files, checkout)
    dependency_run = _dependency_run_for(options, declaration, refs)
    static_run = _static_run_for(options, refs.base_ref, refs.head_ref, changed_files)
    return MeasureSetup(declaration, _mode_for(options), coverage_run, dependency_run, static_run)


def _source_only_setup(options, declaration, refs, changed_files):
    """The full run's dependency and static tools, with no test
    or coverage run: coverage comes only from imported LCOV."""
    imported = imported_lcov_hits(options.coverage_lcov) if options.coverage_lcov else None
    return MeasureSetup(
        declaration, _mode_for(options), CoverageRun(Path.cwd(), changed_files=changed_files),
        _dependency_run_for(options, declaration, refs),
        _static_run_for(options, refs.base_ref, refs.head_ref, changed_files),
        source_only=True, imported_coverage=imported,
    )


def _dependency_run_for(options, declaration, refs):
    layer_map = dependencies.load_layer_map(options.layers) if options.layers else None
    return dependencies.DependencyRun(Path.cwd(), refs, declaration.excluded_paths, layer_map)


def _anchor_at_repo_root(options, requested_refs):
    """Run from the repo root, where the touched-file paths are
    relative to.

    Paths the user typed are relative to the directory the run
    started in, so they are resolved before the move.
    Outside a git repo, explicit --files still measure, so the
    run stays where it started.
    """
    launch_dir = Path.cwd()
    resolved = repo_root_and_pinned_refs(requested_refs) if requested_refs is not None else None
    try:
        root, refs = resolved if resolved is not None else (repo_root(), None)
    except GitError:
        return
    if options.files:
        options.files = [os.path.relpath(launch_dir / name, root) for name in options.files]
    options.declaration = launch_dir / options.declaration
    if options.layers:
        options.layers = launch_dir / options.layers
    options.map_dir = launch_dir / options.map_dir
    os.chdir(root)
    return refs


def _print_report(measurements, found, coverage_run, delta):
    report = _build_report(measurements, found, coverage_run, delta)
    if coverage_run.incremental:
        coverage_run.incremental.attach(report)
    print(json.dumps(report, indent=2))
    return _report_exit_code(report)


def _build_report(measurements, found, coverage_run, delta):
    over_limit = [item for item in measurements if is_over_limit(item)]
    soft = {key: [] for key in declaring.SOFT_METRIC_KEYS.values()}
    violations = []
    for item in over_limit:
        key = declaring.SOFT_METRIC_KEYS.get(item["metric"])
        (soft[key] if key else violations).append(item)
    candidates = [item for items in soft.values() for item in items]
    return {
        "measurements": measurements,
        "violations": violations,
        **soft,
        "holds_commit": holds_commit(measurements),
        "debt": {
            **debt_score(violations + candidates, measured_nloc(measurements)),
            "delta": delta,
        },
        **found,
        "sources": coverage_run.sources,
        "asks": coverage_run.asks,
        "leaked_processes": coverage_run.leaked_processes,
    }


def _report_exit_code(report):

    # An ask comes with pessimistic records; exiting 1 on it
    # too keeps unmeasured coverage from reading clean.
    #
    # A pessimistic candidate stands in for a failed tool, such
    # as jscpd, so it exits 1 even when no ask was raised.
    has_deferred_candidate = any(
        item.get("pessimistic")
        for key in declaring.SOFT_METRIC_KEYS.values()
        for item in report[key]
    )
    has_unexpected_mutation_skip = any(
        not is_budget_skip(item.get("label", "")) for item in report.get("mutants_not_run", [])
    )
    has_violation = (
        report["violations"] or report["gate_input_violations"] or report["asks"]
        or has_deferred_candidate or has_unexpected_mutation_skip
        or report.get("unmeasured_coverage_files")
    )
    return EXIT_VIOLATION if has_violation else EXIT_CLEAN


def _parse_arguments(arguments):
    parser = argparse.ArgumentParser(
        description="Measure the code a change touched against the declared limits."
    )
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--per-unit", action="store_true",
                       help="run only the metrics the declaration's per_unit list names")
    modes.add_argument("--batch-end", action="store_true",
                       help="run every declared metric (the default)")
    parser.add_argument("--base", default="HEAD",
                        help="ref the touched lines are diffed against (default HEAD)")
    parser.add_argument("--files", nargs="+", metavar="FILE",
                        help="measure only these files; --per-unit narrows them to touched lines")
    parser.add_argument("--diff", metavar="BASE...HEAD",
                        help="review mode: measure every declared metric on the code "
                             "the committed range changes, and list the over-limit "
                             "functions it removes as resolved")
    parser.add_argument("--mutation", action="store_true",
                        help="with --diff and a trusted gate decision, mutate changed lines in ranked files whose "
                             "estimate (test time x mutant count) fits the mutation budget, "
                             "and report the survivors; report budget-excluded files as skipped")
    parser.add_argument("--mutation-budget", type=float, metavar="SECONDS",
                        help="lower the gate's mutation budget (Medium 240 seconds, High 480 seconds)")
    parser.add_argument("--gate-decision", metavar="FILE", help="private gate decision for the reviewed commits")
    parser.add_argument("--mutation-ranking", metavar="FILE", help="private JSON file with ordered paths and reasons")
    parser.add_argument("--reuse-report", metavar="FILE", help="private report for the same reviewed inputs")
    parser.add_argument("--mutation-candidates", action="store_true", help="list eligible files and ranges without running tools")
    parser.add_argument("--source-only", action="store_true",
                        help="measure every declared metric but mutation, unless --mutation is given, "
                             "from the head ref, without the repo's test or coverage run; "
                             "a failed tool fails its metric")
    parser.add_argument("--coverage-lcov", action="append", nargs=2, metavar=("REPORT", "SOURCE_ROOT"),
                        help="read LCOV with --source-only; SOURCE_ROOT is its absolute checkout root "
                             "or the repo-relative workspace for relative report paths")
    parser.add_argument("--coverage-commit", metavar="SHA", help="the reviewed SHA the LCOV measures")
    parser.add_argument("--layers", metavar="FILE",
                        help="layer map the layer imports are checked against "
                             "(default: none, so only cycles are checked)")
    _add_tool_map_arguments(parser)
    parser.add_argument("--declaration", default=DEFAULT_DECLARATION,
                        help="declaration file to read (default: the shipped one)")
    options = parser.parse_args(arguments)
    if options.diff and (options.files or options.per_unit):
        parser.error("--diff cannot be combined with --files or --per-unit")
    _validate_mutation_options(parser, options)
    if options.source_only and options.session_id:
        parser.error("--source-only cannot be combined with --session-id")
    if options.diff and "..." not in options.diff:
        parser.error("--diff takes a range written BASE...HEAD")
    _validate_imported_lcov(parser, options)
    return options


def _validate_mutation_options(parser, options):
    if options.mutation and not options.diff:
        parser.error("--mutation requires --diff")
    if any((options.mutation_candidates, options.gate_decision, options.mutation_ranking, options.reuse_report)) and not options.diff:
        parser.error("mutation and gate options require --diff")
    if options.mutation_ranking and not options.gate_decision:
        parser.error("--mutation-ranking requires --gate-decision")
    if options.mutation_budget is not None and not options.mutation:
        parser.error("--mutation-budget requires --mutation")


def _validate_imported_lcov(parser, options):
    if not (options.coverage_lcov or options.coverage_commit):
        return
    if not (options.coverage_lcov and options.source_only and options.diff):
        parser.error("--coverage-lcov requires --source-only, --diff and --coverage-commit")
    _, reviewed_sha = range_ends(options.diff)
    if not re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", reviewed_sha) or options.coverage_commit != reviewed_sha:
        parser.error("--coverage-commit must match the full reviewed SHA in --diff")
    for _, root in options.coverage_lcov:
        if not root or ".." in PurePosixPath(root).parts or "\\" in root:
            parser.error("LCOV SOURCE_ROOT must be an absolute checkout root or a repo-relative workspace")
    options.coverage_lcov = [(Path(report).absolute(), root) for report, root in options.coverage_lcov]


def _add_tool_map_arguments(parser):
    parser.add_argument("--session-id", metavar="ID",
                        help="session whose tool map names the repo's own tools; "
                             "without it every metric uses the global tools")
    parser.add_argument("--map-dir", default=TOOL_MAP_DIR, metavar="DIR",
                        help="directory holding the tool map (default: /tmp)")


def _changed_files_by_language(declaration, touched_by_file):
    """Each changed file's language, leaving out ignored,
    excluded and unclaimed files; measuring raises the ask for
    an unclaimed one."""
    languages_by_file = {}
    for path in touched_by_file:
        try:
            language = declaring.language_for_file(declaration, path)
        except declaring.NoLanguageEntryError:
            continue
        if language is not None:
            languages_by_file[repo_relative(Path.cwd(), path)] = language
    return languages_by_file


def _coverage_run_for(options, judged_against, head_ref, changed_files, user_checkout):
    """The coverage run; with a session id it reads the
    repo's tool map.

    The map is keyed by the user's checkout, not a temp
    worktree, so the session's deferred asks still hold.
    """
    if options.session_id is None:
        return CoverageRun(
            Path.cwd(), head_ref=head_ref, changed_files=changed_files,
            reclaim_leaked_processes=reclaim_leaked_processes,
        )
    tool_map = lazy_tool_map_for(
        user_checkout, load_detector_rules(DETECTOR_RULES_PATH),
        options.session_id, options.map_dir, judged_against,
    )
    return CoverageRun(
        Path.cwd(), tool_map, base_ref=judged_against, head_ref=head_ref,
        changed_files=changed_files, reclaim_leaked_processes=reclaim_leaked_processes,
    )


def _static_run_for(options, judged_against, head_ref, changed_files):
    """The run unused_code, type_errors and type_casts share;
    per unit skips them, so it has none."""
    if options.per_unit:
        return None
    return StaticRun(Path.cwd(), judged_against, head_ref, changed_files)


def _targets_from(options):
    if options.files:
        invalid_paths = [path for path in options.files if not Path(path).is_file()]
        if invalid_paths:
            names = ", ".join(map(repr, invalid_paths))
            raise ToolError(f"--files requires existing regular files. Invalid paths: {names}")
        touched = touched_files_since(options.base) if options.per_unit else {}
        return {path: touched.get(path, WHOLE_FILE) for path in options.files}
    if options.diff:
        base_ref, head_ref = range_ends(options.diff)
        return touched_files_between(base_ref, head_ref)
    return touched_files_since(options.base)


def _gate_input_violations(options, judged_against, head_ref):
    """The gate inputs the change adds,
    read against the base ref.

    Explicit --files name no change, so they have none to judge.
    """
    if options.files:
        return []
    return gate_inputs.find_violations(
        Path.cwd(), judged_against, head_ref,
        declaration_path=options.declaration,
    )


def _load_committed_declaration(options, judged_against):
    """The declaration as the base ref committed it, so a branch
    edit never loosens its own gate. Explicit --files name no
    change, so they read the file as given."""
    if options.files:
        return declaring.load_declaration(options.declaration)
    with tempfile.TemporaryDirectory() as directory:
        committed_path = gate_inputs.write_base_ref_declaration(
            Path.cwd(), judged_against, options.declaration, directory
        )
        if options.diff:
            options.declaration_digest = file_digest(committed_path)
        return declaring.load_declaration(committed_path)


def _judged_against_ref(options):
    """The ref the change's cycles and gate inputs are
    judged against."""
    if options.diff:
        base_ref, head_ref = range_ends(options.diff)
        return merge_base(base_ref, head_ref)
    return options.base


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

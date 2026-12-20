# measuring.py - Measure each touched file against its metrics.
#
# The CLI hands this module the files a change touched; it
# routes every metric to the module that measures it and
# gathers the records.

import importlib
import tempfile
from dataclasses import dataclass, replace
from functools import partial
from pathlib import Path
from typing import Generic, TypeVar

from quality_metrics import crap_coverage
from quality_metrics import declaration as declaring
from quality_metrics import dependencies, type_casts, unused_code
from quality_metrics.coverage import not_applicable_record
from quality_metrics.collection import CoverageRun
from quality_metrics.failures import (
    function_tool_failure_records,
    static_tool_failure_records,
    unclaimed_file_records,
    unrunnable_tool_records,
)
from quality_metrics.functions import FunctionToolError, PinnedTarget
from quality_metrics.resolved import resolved_measurements
from quality_metrics.static_run import StaticRun
from quality_metrics.tools import ToolError, run_command
from quality_metrics.touched import (
    changes_in_range,
    file_text_at,
    merge_base,
    symbolic_links_at,
    Target,
    WHOLE_FILE,
)

# CRAP and coverage share one module, which needs the test run
# the other modules do not.
COVERAGE_MODULE = "crap_coverage"
SYMLINK_COVERAGE_STATUS = "not applicable: symbolic link has no source lines"

# Duplication picks a file's peers by its language's declared
# extensions, so it reads the declaration too.
DUPLICATION_MODULE = "duplication"

# Dependency direction reads the whole repo at the head and at
# the base ref, so every file shares one run.
DEPENDENCIES_MODULE = "dependencies"

# Each reads the run's checked tree or bypasses repo config, so
# none runs per unit or on a base-side copy.
UNUSED_CODE_MODULE = "unused_code"
TYPE_CHECK_MODULE = "type_check"
TYPE_CASTS_MODULE = "type_casts"

# Dead code reads the same checked tree, across files.
DEAD_CODE_MODULE = "dead_code"

# Mutation runs once per --diff --mutation run, after the files
# are measured, so no per-file measuring happens for it.
MUTATION_MODULE = "mutation"

# Which module measures each metric. A declared metric with no
# entry here and not in SKIPPED_ON_PURPOSE fails the run.
METRIC_MODULES = {
    "size": "size",
    "nesting": "functions",
    "parameters": "functions",
    "cognitive_complexity": "functions",
    "crap": COVERAGE_MODULE,
    "coverage": COVERAGE_MODULE,
    "code_duplication": DUPLICATION_MODULE,
    "test_duplication": DUPLICATION_MODULE,
    "dependency_direction": DEPENDENCIES_MODULE,
    "unused_code": UNUSED_CODE_MODULE,
    "type_errors": TYPE_CHECK_MODULE,
    "type_casts": TYPE_CASTS_MODULE,
    "dead_code": DEAD_CODE_MODULE,
    "mutation": MUTATION_MODULE,
}

# No script module on purpose: the reviewer metrics
# lens judges entangled_tests.
SKIPPED_ON_PURPOSE = {"entangled_tests"}

CoverageRunType = TypeVar("CoverageRunType", bound=CoverageRun | None)


@dataclass(frozen=True)
class MeasureSetup(Generic[CoverageRunType]):
    """What every file of one run is measured with."""

    declaration: object
    mode: str
    coverage_run: CoverageRunType
    dependency_run: dependencies.DependencyRun | None
    static_run: StaticRun | None = None
    source_only: bool = False
    imported_coverage: dict | None = None
    symbolic_links: frozenset[str] = frozenset()


def range_ends(diff_range):
    base_ref, _, head_ref = diff_range.partition("...")
    return base_ref, head_ref or "HEAD"


def measure_files(setup, touched_by_file, head_ref=None):
    """Measure each file; with `head_ref`, measure its text
    at that ref."""
    if setup.source_only and setup.imported_coverage is None:
        symbolic_links = frozenset()
    elif head_ref:
        symbolic_links = symbolic_links_at(head_ref)
    else:
        symbolic_links = frozenset(
            path for path, lines in touched_by_file.items()
            if lines is not None and Path(path).is_symlink()
        )
    setup = replace(setup, symbolic_links=symbolic_links)
    measurements = []
    unclaimed = []
    with tempfile.TemporaryDirectory() as directory:
        for path, touched_lines in touched_by_file.items():
            found = _measure_file(
                setup, path, touched_lines, head_ref, directory
            )
            if found is None:
                unclaimed.append(path)
                found = unclaimed_file_records(setup.declaration, path, setup.coverage_run)
            measurements += found
    return measurements, unclaimed


def _measure_file(setup, path, touched_lines, head_ref, directory):
    """One file's measurements; [] when it has no language and
    None when no declared language claims it."""
    try:
        language = declaring.language_for_file(setup.declaration, path)
    except declaring.NoLanguageEntryError:
        return None
    if language is None:
        return []
    source = _source_path(path, head_ref, directory)
    target_type = PinnedTarget if head_ref else Target
    target = target_type(
        source, language, touched_lines, repo_path=path,
        tool_policy=setup.coverage_run.policy,
        nesting_reader=declaring.nesting_reader_for(setup.declaration, language),
    )
    found = measure_target(setup, target)
    if head_ref:
        # The copy is in a temp dir; name the real path.
        found = [{**item, "file": path} for item in found]
    return found


def _source_path(path, head_ref, directory):
    """The file to measure: the working tree's, or a copy
    at `head_ref`."""
    if not head_ref:
        return Path(path)
    return _copy_at(head_ref, path, directory)


def require_clean_working_tree(declaration, mode, touched_by_file, head_ref, *, requested_ref):
    """Fail closed before any tool runs: each file whose
    coverage or duplication reads the working tree must
    match `head_ref`.

    Called before measuring, so one edited file is refused at
    once, not after a test run for an earlier file.
    """
    if not head_ref:
        return
    for path in touched_by_file:
        language = _language_or_none(declaration, path)
        if language is not None and _reads_working_tree(declaration, mode, language, path):
            _require_worktree_at(head_ref, path, requested_ref=requested_ref)


def _reads_working_tree(declaration, mode, language, path):
    metrics = _metrics_binding(declaration, language, mode, path)
    modules = _group_by_module(metrics)
    return COVERAGE_MODULE in modules or DUPLICATION_MODULE in modules


def _require_worktree_at(ref, path, *, requested_ref):
    """Fail closed: lcov and duplication peers come from the
    working tree, not `ref`."""
    same_text = run_command(["git", "diff", "--quiet", ref, "--", path])
    if same_text.returncode != 0:
        raise ToolError(
            f"{path} in the working tree differs from {requested_ref}; "
            f"check out {requested_ref} clean to measure its coverage "
            f"or duplication"
        )


def _copy_at(ref, path, directory):
    copy_path = Path(directory) / path
    copy_path.parent.mkdir(parents=True, exist_ok=True)
    copy_path.write_text(file_text_at(ref, path))
    return copy_path


def measure_target(setup, target):
    """Measure one target; with no coverage run, score CRAP at
    full coverage and skip coverage and duplication, with no
    dependency run, skip dependency direction, and with no
    static run, skip unused code and type errors.

    The base-side copy of a resolved function has no test run of
    its own, so scoring it against the working tree's coverage
    would be wrong; CRAP equals complexity there. Resolved
    findings keep only function-scoped items, so a base-side
    duplication scan would be discarded.
    """
    measurements = []
    metrics = _metrics_binding(
        setup.declaration, target.language, setup.mode, target.repo_path
    )
    for module_name, module_metrics in _group_by_module(metrics).items():
        if module_name == COVERAGE_MODULE and target.repo_path in setup.symbolic_links:
            measurements += _symlink_coverage(setup, target, module_metrics)
            continue
        if module_name == COVERAGE_MODULE and setup.imported_coverage is not None:
            measurements += crap_coverage.measure_imported(
                target, module_metrics, setup.declaration, setup.imported_coverage.get(target.repo_path)
            )
            continue
        if setup.source_only and module_name == COVERAGE_MODULE:
            continue
        try:
            measurements += _measure_module(setup, target, module_name, module_metrics)
        except ToolError as error:
            measurements += _records_for_failed_tool(setup, target, module_metrics, error)
    return measurements


def _symlink_coverage(setup, target, module_metrics):
    if setup.source_only and setup.imported_coverage is None:
        return []
    if "coverage" not in module_metrics:
        return []
    return [not_applicable_record(target, SYMLINK_COVERAGE_STATUS)]


def _records_for_failed_tool(setup, target, module_metrics, error):
    """Pessimistic records for a module whose tool failed.

    Source-only fails the metric in place; a full run defers a
    function tool through its tool map, and with none to defer
    to it raises, so the run reads unmeasured.
    """
    if setup.source_only:
        return unrunnable_tool_records(target, module_metrics, error)
    coverage_run = setup.coverage_run
    has_tool_map = coverage_run is not None and coverage_run.tool_map is not None
    if not (isinstance(error, FunctionToolError) and has_tool_map):
        raise error
    return function_tool_failure_records(target, module_metrics, error, coverage_run)


def _measure_module(setup, target, module_name, module_metrics):
    """One module's records for `target`; none when the run
    it needs is absent."""
    run_needed = {
        COVERAGE_MODULE: setup.coverage_run,
        DUPLICATION_MODULE: setup.coverage_run,
        DEPENDENCIES_MODULE: setup.dependency_run,
        UNUSED_CODE_MODULE: setup.static_run,
        TYPE_CHECK_MODULE: setup.static_run,
        TYPE_CASTS_MODULE: setup.static_run,
        DEAD_CODE_MODULE: setup.static_run,
    }
    if module_name == MUTATION_MODULE:
        return []
    if module_name == COVERAGE_MODULE:
        return _measure_crap_and_coverage(setup, target, module_metrics)
    if module_name in run_needed and run_needed[module_name] is None:
        return []
    if module_name == DEPENDENCIES_MODULE:
        return dependencies.measure(target, module_metrics, setup.dependency_run)
    static_modules = (
        UNUSED_CODE_MODULE, TYPE_CHECK_MODULE, TYPE_CASTS_MODULE, DEAD_CODE_MODULE,
    )
    if module_name in static_modules:
        return _measure_static(setup, target, module_name, module_metrics)
    return _measure_with_module_file(setup, target, module_name, module_metrics)


def _measure_static(setup, target, module_name, module_metrics):
    """The unused_code, type_errors, type_casts or dead_code
    records; a tool failure reads as a flagged worst case plus
    an ask."""
    try:
        if module_name == UNUSED_CODE_MODULE:
            return unused_code.measure_unused_code(target)
        if module_name == TYPE_CASTS_MODULE:
            return type_casts.measure_type_casts(target)
        if module_name == DEAD_CODE_MODULE:
            return setup.static_run.dead_code_records_for(target)
        return setup.static_run.type_error_records_for(target)
    except ToolError as error:
        return static_tool_failure_records(
            target, module_metrics[0], error, setup.coverage_run
        )


def _measure_crap_and_coverage(setup, target, module_metrics):
    """With no coverage run (a removed function's base side),
    CRAP is scored at full coverage."""
    if setup.coverage_run is None:
        return crap_coverage.measure_at_full_coverage(target, module_metrics)
    return crap_coverage.measure(
        target, module_metrics, declaration=setup.declaration,
        coverage_run=setup.coverage_run,
    )


def _measure_with_module_file(setup, target, module_name, module_metrics):
    """Records from a
    `quality_metrics/<module_name>.py` module."""
    module = importlib.import_module(f"quality_metrics.{module_name}")
    if module_name == DUPLICATION_MODULE:
        return module.measure(target, module_metrics, declaration=setup.declaration)
    return module.measure(target, module_metrics)


def resolved_since(declaration, mode, diff_range, policy=None, *, source_only=False):
    if not diff_range:
        return []
    base_ref, head_ref = range_ends(diff_range)
    base_setup = MeasureSetup(declaration, mode, None, None, source_only=source_only)

    # The three-dot range diffs from the merge base, so the
    # base-side text is read there, not at the tip of a base
    # branch that has moved on.
    changes = changes_in_range(base_ref, head_ref)
    refs = dependencies.RefRange(merge_base(base_ref, head_ref), head_ref)
    return resolved_for_changes(base_setup, changes, refs, policy)


def resolved_for_changes(base_setup, changes, refs, policy):
    previous = [change for change in changes if change.old_path is not None]
    return resolved_measurements(
        previous,
        refs.base_ref,
        partial(_measure_at_base, base_setup, policy),
        partial(_function_names_in, base_setup.declaration, refs.head_ref, policy),
    )


def _measure_at_base(setup, policy, copy_path, original_path):
    language = _language_or_none(setup.declaration, original_path)
    if language is None:
        return []
    return measure_target(
        setup,
        PinnedTarget(
            copy_path, language, WHOLE_FILE, repo_path=original_path,
            nesting_reader=declaring.nesting_reader_for(setup.declaration, language),
            tool_policy=policy,
        ),
    )


def _function_names_in(declaration, head_ref, policy, path):
    language = _language_or_none(declaration, path)
    if language is None:
        return set()
    with tempfile.TemporaryDirectory() as directory:
        head_copy = _copy_at(head_ref, path, directory)
        target = PinnedTarget(
            head_copy, language, WHOLE_FILE, repo_path=path,
            nesting_reader=declaring.nesting_reader_for(declaration, language),
            tool_policy=policy,
        )
        return {function.name for function in target.functions}


def _language_or_none(declaration, path):
    try:
        return declaring.language_for_file(declaration, path)
    except declaring.NoLanguageEntryError:
        return None


def _metrics_binding(declaration, language, mode, path):
    in_mode = declaring.metrics_to_run(declaration, language, mode)
    for_file = declaring.metrics_for_file(declaration, path)
    return [metric for metric in in_mode if metric in for_file]


def _group_by_module(metrics):
    grouped = {}
    for metric in metrics:
        if metric in SKIPPED_ON_PURPOSE:
            continue
        if metric not in METRIC_MODULES:
            raise ToolError(f"no module measures the declared metric {metric}")
        grouped.setdefault(METRIC_MODULES[metric], []).append(metric)
    return grouped

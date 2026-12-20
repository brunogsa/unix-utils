"""The soft mutation metric for Python changed lines."""

import ast
import re
import time
import tokenize
import tomllib
from collections import defaultdict
from configparser import ConfigParser
from configparser import Error as ConfigParserError
from contextlib import contextmanager, nullcontext
from dataclasses import dataclass, field, replace
from functools import partial
from io import StringIO
from pathlib import Path
from typing import Callable, NamedTuple

from quality_metrics.deadline import DeadlineResult, run_until
from quality_metrics.cannot_run import MUTATION_LIMIT, cannot_run_ask, cannot_run_record
from quality_metrics.mutation_budget import (
    NOT_RUN_LABEL, TEST_TIME_SOURCE, BaselineDeadlineExceeded, MutationBudget, MutationEstimate, RankedMutationBudget, expired_budget_split,
    line_estimate, split_by_budget,
)
from quality_metrics.mutation_workload import (
    KILLED_STATUSES, MUTMUT_COMMAND, MUTMUT_READBACK as MUTMUT_READBACK, MUTMUT_VARIANT_SEPARATOR,
    SURVIVED_STATUSES, NativeFile, combined_readback, native_estimator, read_saved_mutants, readback_command,
)
from quality_metrics.python_test_selection import copy_into_mutants, imported_file, python_test_texts
from quality_metrics.tools import ToolError

MAX_READBACK_SECONDS = 5

CANNOT_RUN_STATUS = "mutmut could not run"
PYTHON_COMMENT_PREFIXES = ("#",)

# The two files mutmut reads its config from, and the table or
# section it reads in each.
PYPROJECT = "pyproject.toml"
PYPROJECT_TABLE = "mutmut"
SETUP_CFG = "setup.cfg"
SETUP_CFG_SECTION = "mutmut"

# The pytest arguments that run mutmut's tests in one process,
# overriding an xdist worker count in the pytest config.
NO_XDIST_PYTEST_ARGS = ("-n", "0")

# mutmut names no mutator, so every record carries this one.
MUTATOR = "mutmut"

NOT_RUN_STATUSES = ("not checked", "check was interrupted by user")

HUNK_HEADER = re.compile(r"^@@ -(\d+)")

FUNCTION_NODES = (ast.FunctionDef, ast.AsyncFunctionDef)


@dataclass(frozen=True)
class PythonBatchResult:
    """One file's mutants: killed count, surviving-mutant
    records, the changed ranges never run, and whether the
    deadline killed mutmut."""

    killed: int
    survivors: list
    not_run: list = field(default_factory=list)
    is_deadline_hit: bool = False


class MutmutTools(NamedTuple):
    """The outside calls a batch or an estimate makes, which
    tests replace."""

    run: Callable = run_until
    clock: Callable = time.monotonic
    read: Callable = run_until
    combine: Callable | None = None


DEFAULT_MUTMUT_TOOLS = MutmutTools(combine=run_until)


def module_name(path):
    """The dotted module mutmut names mutants after."""
    return path.removesuffix(".py").replace("/", ".")


def _mutation_functions(module):
    for index, node in enumerate(module.body):
        if isinstance(node, FUNCTION_NODES):
            yield f"x_{node.name}", node, index != 0
        elif isinstance(node, ast.ClassDef):
            yield from (
                (f"xǁ{node.name}ǁ{method.name}", method, True)
                for method in node.body if isinstance(method, FUNCTION_NODES)
            )


def _source_line_layout(source):
    indents = []
    dedented = {}
    triple_quoted_tokens = {}
    for token in tokenize.generate_tokens(StringIO(source).readline):
        if token.type == tokenize.INDENT:
            indents.append(token.string)
        elif token.type == tokenize.DEDENT:
            dedented[token.start[0]] = indents.pop()
        elif token.type == tokenize.STRING and token.end[0] > token.start[0]:
            if token.string.lstrip("rRuU").startswith(('"""', "'''")):
                triple_quoted_tokens[token.start[0], token.end[0]] = token
    return dedented, triple_quoted_tokens


def _definition_line(node, lines):
    if not node.decorator_list:
        return node.lineno
    first_expression_line = node.decorator_list[0].lineno
    return next(
        line for line in range(first_expression_line, 0, -1)
        if lines[line - 1][node.col_offset:].startswith("@")
    )


def _mutation_diff_start(lines, definition_line, footer_indent):
    first_line = definition_line
    for line in range(definition_line - 1, 0, -1):
        text = lines[line - 1]
        content = text.lstrip()
        if footer_indent and text.startswith(footer_indent):
            break
        if not content:
            continue
        if not content.startswith("#"):
            break
        first_line = line
    return first_line


def touched_functions(source, ranges):
    lines = source.split("\n")
    dedented, triple_quoted_tokens = _source_line_layout(source)
    touched = {}
    for key, node, has_leading_lines in _mutation_functions(ast.parse(source)):
        definition_line = _definition_line(node, lines)
        first_line = definition_line
        if has_leading_lines:
            first_line = _mutation_diff_start(lines, definition_line, dedented.get(definition_line))
        span = (first_line, node.end_lineno)
        overlap = _clipped_ranges(span, ranges)
        docstring = node.body[0]
        token = triple_quoted_tokens.get((docstring.lineno, docstring.end_lineno))
        if _has_mutable_overlap(node, overlap, token, lines):
            touched[key] = span
    return touched


def _has_mutable_overlap(node, overlap, token, lines):
    if not overlap:
        return False
    if token is None or ast.get_docstring(node, clean=False) is None:
        return True
    opening_line, opening_column = token.start
    closing_line, closing_column = token.end
    if lines[opening_line - 1][:opening_column].strip():
        opening_line += 1
    after_closing_quote = lines[closing_line - 1][closing_column:].lstrip()
    if after_closing_quote and not after_closing_quote.startswith("#"):
        closing_line -= 1
    return any(start < opening_line or end > closing_line for start, end in overlap)


def _clipped_ranges(span, ranges):
    first, last = span
    return [
        (max(start, first), min(end, last))
        for start, end in ranges if start <= last and first <= end
    ]


def parse_show(text):
    """`(line, replacement)` of the one changed line in
    `mutmut show` output, or None when it has no diff."""
    old_line = None
    replacement = ""
    changed_line = None
    for text_line in text.splitlines():
        header = HUNK_HEADER.match(text_line)
        if header:
            old_line = int(header.group(1)) - 1
        elif old_line is None:
            continue
        elif text_line.startswith("+"):
            replacement = text_line[1:].strip()
        elif text_line.startswith("-"):
            old_line += 1
            changed_line = old_line
        else:
            old_line += 1
    if changed_line is None:
        return None
    return changed_line, replacement


def _survivor_record(path, line, replacement, status):
    return {
        "file": path, "line": line, "metric": "mutation", "value": 1,
        "limit": MUTATION_LIMIT, "scope": "file", "mutator": MUTATOR,
        "replacement": replacement, "status": status,
    }


def _is_on_changed_line(line, ranges):
    return any(start <= line <= end for start, end in ranges)


def _mutation_patterns(module, functions):
    return [f"{module}.{key}{MUTMUT_VARIANT_SEPARATOR}*" for key in functions]


def _undecided_functions(functions, readback, run_killed):
    """Functions whose mutants were not all decided.

    After a kill, a function with no listed mutant is undecided.
    """
    undecided = {function for function, status, _diff in readback.mutants if status in NOT_RUN_STATUSES}
    if run_killed:
        undecided |= set(functions) - {function for function, _status, _diff in readback.mutants}
    if readback.killed:
        undecided |= set(functions) - readback.completed
    return undecided


def _legacy_changed_verdicts(ranges, mutants, functions):
    for function, status, diff in mutants:
        shown = parse_show(diff) if diff else None
        if shown is None:
            continue
        relative_line, replacement = shown
        first_line, _ = functions[function]
        line = first_line + relative_line - 1
        if _is_on_changed_line(line, ranges):
            yield line, replacement, status


def _verdicts(path, changed_verdicts):
    killed, survivors = 0, []
    for line, replacement, status in changed_verdicts:
        if status in KILLED_STATUSES:
            killed += 1
        else:
            survivors.append(_survivor_record(path, line, replacement, SURVIVED_STATUSES[status]))
    return killed, survivors


def _mutation_deadline(deadline):
    remaining = max(0, deadline - time.monotonic())
    return deadline - min(MAX_READBACK_SECONDS, remaining / 10)


class _MutmutTarget(NamedTuple):
    path: str
    ranges: list
    functions: dict
    locations: dict | None = None

    def selectors(self):
        if self.locations is not None:
            return sorted(mutant for mutant, location in self.locations.items() if location is not None)
        return _mutation_patterns(module_name(self.path), self.functions)


def _run_mutmut(tree, patterns, deadline, tools, label):
    command = [*MUTMUT_COMMAND, "run", *patterns]
    outcome = tools.run(command, _mutation_deadline(deadline), tree, None)
    _check_mutmut_exit(outcome, label)
    return outcome


def _check_mutmut_exit(outcome, label):
    if not outcome.killed and outcome.returncode != 0:
        output = (outcome.stdout + outcome.stderr).strip()
        raise ToolError(output or f"mutmut crashed with no output on {label}")


def run_mutmut_batch(tree, path, ranges, deadline, tools=DEFAULT_MUTMUT_TOOLS):
    """Mutate the functions touching one file's changed ranges.

    A run the deadline killed still returns what mutmut saved,
    with the undecided functions' changed ranges as not run.
    Raises a ToolError when mutmut failed, quoting its output
    when it printed any.
    """
    return _run_target(tree, _source_target(tree, path, ranges), deadline, tools)


def _run_target(tree, target, deadline, tools):
    patterns = target.selectors()
    if not patterns:
        return PythonBatchResult(killed=0, survivors=[])
    if tools.combine is not None:
        return _run_and_read_target(tree, target, deadline, tools, patterns)
    outcome = _run_mutmut(tree, patterns, deadline, tools, target.path)
    return _read_batch(tree, target, deadline, tools, outcome.killed)


def _run_and_read_target(tree, target, deadline, tools, patterns):
    command = readback_command(target, patterns)
    outcome = tools.combine(command, _mutation_deadline(deadline), tree, None)
    _check_mutmut_exit(outcome, target.path)
    readback = combined_readback(tree, target, deadline, partial(_read_before_deadline, tools.read), outcome)
    return _batch_verdicts(target, readback, outcome.killed)


def _read_batch(tree, target, deadline, tools, run_killed):
    readback = read_saved_mutants(tree, target, deadline, partial(_read_before_deadline, tools.read), run_killed)
    return _batch_verdicts(target, readback, run_killed)


def _read_before_deadline(read, command, deadline, tree, env):
    if time.monotonic() >= deadline:
        return DeadlineResult(killed=True)
    return read(command, deadline, tree, env)


def _batch_verdicts(target, readback, run_killed):
    path, ranges, functions, locations = target
    undecided = readback.incomplete_functions
    if locations is None:
        verdicts = _legacy_changed_verdicts(ranges, readback.mutants, functions)
        undecided = _undecided_functions(functions, readback, run_killed)
    else:
        verdicts = ((*locations[mutant], status) for mutant, status in readback.native_statuses.items())
        if undecided - functions.keys():
            undecided = set(functions)
    killed, survivors = _verdicts(path, verdicts)
    not_run = [r for name in sorted(undecided) for r in _clipped_ranges(functions[name], ranges)]
    return PythonBatchResult(killed, survivors, not_run, run_killed or readback.killed)


def _pyproject_declares_mutmut(tree):
    """Whether pyproject.toml has a `[tool.mutmut]` table. A
    file that does not parse counts as declaring one, so mutmut
    reports its own error on it."""
    pyproject = tree / PYPROJECT
    if not pyproject.is_file():
        return False
    try:
        return PYPROJECT_TABLE in tomllib.loads(pyproject.read_text()).get("tool", {})
    except tomllib.TOMLDecodeError:
        return True


def _setup_cfg_declares_mutmut(tree):
    """Whether setup.cfg has a `[mutmut]` section, counting a
    file that does not parse as having one."""
    setup_cfg = tree / SETUP_CFG
    if not setup_cfg.is_file():
        return False
    parser = ConfigParser()
    try:
        parser.read_string(setup_cfg.read_text())
    except ConfigParserError:
        return True
    return parser.has_section(SETUP_CFG_SECTION)


def _declares_mutmut(tree):
    return _pyproject_declares_mutmut(tree) or _setup_cfg_declares_mutmut(tree)


def _mutation_config_section(paths, test_files):
    """A setup.cfg `[mutmut]` section naming `paths` as the code
    to mutate and `test_files` as the tests to run, and turning
    off a pytest config's xdist workers.

    - Each list holds one value per line, the form mutmut
      splits on.
    - mutmut appends `pytest_add_cli_args` after the config's
      own `addopts`, so `-n 0` wins over an `-n <N>` there.
    - Under xdist workers mutmut records no test per mutant,
      stops early, and leaves every mutant not checked.
    """
    source_paths = [f"    {path}" for path in paths]
    no_xdist_args = [f"    {arg}" for arg in NO_XDIST_PYTEST_ARGS]
    test_selection = [f"    {test_file}" for test_file in test_files]
    lines = [
        f"[{SETUP_CFG_SECTION}]",
        "source_paths =", *source_paths,
        "pytest_add_cli_args =", *no_xdist_args,
        "pytest_add_cli_args_test_selection =", *test_selection,
    ]
    return "\n".join(lines) + "\n"


@dataclass(frozen=True)
class _MutmutRun:
    folder: Path
    changed: dict
    tests_by_path: dict | None
    locations: dict = field(default_factory=dict)


def _local_path(tree, folder, path):
    return (tree / path).relative_to(folder).as_posix()


def _runs_by_import_root(tree, changed, imported_by_path):
    paths_by_root, tests_by_root = defaultdict(dict), defaultdict(dict)
    for path, ranges in changed.items():
        imported = imported_by_path[path]
        root = imported.import_root
        paths_by_root[root][path] = ranges
        tests_by_root[root][path] = [_local_path(tree, tree / root, test) for test in imported.tests]
    return [
        _MutmutRun(tree / root, root_paths, tests_by_root[root])
        for root, root_paths in sorted(paths_by_root.items())
    ]


def _configured_mutation_run(tree, run):
    if run.tests_by_path is None:
        return nullcontext()
    local_paths = [_local_path(tree, run.folder, path) for path in sorted(run.changed)]
    tests = {test for path in run.changed for test in run.tests_by_path[path]}
    return _run_only_mutmut_config(run.folder, local_paths, sorted(tests))


@contextmanager
def _run_only_mutmut_config(folder, paths, test_files):
    """Point mutmut at `paths` and `test_files` inside the
    block, for a tree that declares no mutmut config of its own.

    - mutmut has no flag for where the code lives, and guesses
      only `lib/`, `src/` or a folder named after the tree.
    - The section lives in setup.cfg only inside the block, so
      no file is left behind in any tree mutmut runs in.
    """
    copy_into_mutants(folder, [*paths, *test_files])
    setup_cfg = folder / SETUP_CFG
    original = setup_cfg.read_bytes() if setup_cfg.is_file() else None
    kept_text = f"{original.decode()}\n" if original is not None else ""
    setup_cfg.write_text(kept_text + _mutation_config_section(paths, test_files))
    try:
        yield
    finally:
        if original is None:
            setup_cfg.unlink(missing_ok=True)
        else:
            setup_cfg.write_bytes(original)


def _not_run_records(path, ranges, label):
    return [
        {"file": path, "lines": f"{start}-{end}", "label": label}
        for start, end in ranges
    ]


def estimate_python_file(tree, path, ranges, deadline, tools=MutmutTools()):
    """One file's estimate inputs: the wall time of one pytest
    run of the tests naming it, the whole suite when none does,
    and its mutants assumed from the changed lines.

    Raises a ToolError when that run failed.
    """
    tree = Path(tree)
    source = (tree / path).read_text()
    if not touched_functions(source, ranges):
        return MutationEstimate(0, 0, "no function overlaps the changed lines")
    imported = imported_file(path, python_test_texts(tree))
    folder = tree / imported.import_root if imported else tree
    tests = sorted(_local_path(tree, folder, test) for test in imported.tests) if imported else []
    pytest_options = () if _declares_mutmut(tree) else NO_XDIST_PYTEST_ARGS
    command = [*MUTMUT_COMMAND[:-1], "python", "-m", "pytest", *pytest_options, *tests]
    started = tools.clock()
    outcome = tools.run(command, deadline, folder, None)
    test_seconds = tools.clock() - started
    if outcome.killed:
        raise BaselineDeadlineExceeded(f"the tests of {path} exceeded the mutation deadline")
    if outcome.returncode != 0:
        output = (outcome.stdout + outcome.stderr).strip()
        raise ToolError(f"the tests of {path} failed before mutation: {output}")
    mutants, mutant_source = line_estimate(
        source, ranges, PYTHON_COMMENT_PREFIXES, "mutmut cannot list mutants without running them",
    )
    return MutationEstimate(test_seconds, mutants, mutant_source, TEST_TIME_SOURCE)


def measure_python_mutation(tree, changed, deadline, tools=DEFAULT_MUTMUT_TOOLS, budget=None):
    """Surviving mutants, not-run ranges, a summary, any asks
    and the budget estimates for the changed Python files;
    `changed` maps a path to its changed line ranges.

    - Within each import root, summed estimates reserve time
      from the shared deadline. The next root can use any time
      that the preceding root did not spend. Excluded files get
      skipped ranges.
    - A run stopped at the deadline reports unmeasured ranges.
    - A file mutmut cannot run on gets one flagged pessimistic
      record, and the run gets one ask.
    - Without a declared mutmut config, files named by tests
      run from the folder their tests import them from. Files no
      test names get one uncovered record unless their changed
      lines can be shown to fall outside mutable functions.
    """
    tree_path = Path(tree)
    runs, untested = python_mutation_runs(tree_path, changed)
    if isinstance(budget, RankedMutationBudget):
        runs = _ranked_import_runs(runs, changed)
    survivors, not_run, killed, failed_paths, last_error, estimates = _measure_runs(
        tree_path, runs, deadline, tools, budget,
    )
    survivors.extend(_uncovered_records(tree_path, untested, changed))
    asks = [cannot_run_ask("mutmut", failed_paths, last_error)] if failed_paths else []
    summary = {"killed": killed, "survived": len(survivors), "not_run_ranges": len(not_run)}
    return {
        "surviving_mutants": survivors, "mutants_not_run": not_run,
        "mutation_summary": summary, "asks": asks, "mutation_estimates": estimates,
    }


def python_mutation_runs(tree, changed):
    if _declares_mutmut(tree):
        return [_MutmutRun(tree, changed, None)], []
    imported_by_path = _test_imports(tree, changed)
    candidates = {path: changed[path] for path in imported_by_path}
    untested = sorted(changed.keys() - candidates.keys())
    return _runs_by_import_root(tree, candidates, imported_by_path), untested


def _test_imports(tree, changed):
    test_texts = python_test_texts(tree)
    imports = {}
    for path in changed:
        imported = imported_file(path, test_texts)
        if imported is not None:
            imports[path] = imported
    return imports


def _ranked_import_runs(runs, changed):
    by_path = {path: run for run in runs for path in run.changed}
    current, selected = None, {}
    for path in changed:
        run = by_path.get(path)
        if run is not current and selected:
            yield replace(current, changed=selected)
            selected = {}
        current = run
        if run is not None:
            selected[path] = changed[path]
    if selected:
        yield replace(current, changed=selected)


def _measure_runs(tree, runs, deadline, tools, budget):
    if budget is not None and budget.seconds is not None:
        deadline = min(deadline, time.monotonic() + budget.seconds)
    survivors, not_run, estimates, killed = [], [], [], 0
    failed_paths, last_error = [], None
    for split, measured in _run_parts(tree, runs, deadline, tools, budget):
        survivors.extend(split.records)
        not_run.extend(split.skipped)
        estimates.extend(split.estimates)
        failed_paths.extend(split.failed_paths)
        last_error = split.last_error or last_error
        survivors.extend(measured[0])
        not_run.extend(measured[1])
        killed += measured[2]
        failed_paths.extend(measured[3])
        last_error = measured[4] or last_error
    return survivors, not_run, killed, failed_paths, last_error, estimates


def _run_parts(tree, runs, deadline, tools, budget):
    for run in runs:
        if not isinstance(budget, RankedMutationBudget):
            yield _admit_and_measure_run(tree, run, deadline, tools, budget)
        elif budget is not None and budget.estimate is None and run.tests_by_path is not None:
            yield from _ranked_native_parts(tree, run, deadline, tools)
        else:
            for path, ranges in run.changed.items():
                yield _admit_and_measure_run(tree, replace(run, changed={path: ranges}), deadline, tools, budget)


def _ranked_native_parts(tree, run, deadline, tools):
    files, errors = _native_files(tree, run)
    if tools.clock() >= deadline:
        yield expired_budget_split(run.changed), ([], [], 0, [], None)
        return
    with _configured_native_estimator(tree, run, files, errors, deadline, tools) as (estimate, locations):
        for path, ranges in run.changed.items():
            if path not in files and path not in errors:
                continue
            remaining = max(0, deadline - time.monotonic())
            split = split_by_budget(tree, {path: ranges}, deadline, MutationBudget(remaining, estimate), CANNOT_RUN_STATUS)
            yield split, _measure_native_files(tree, run, split.fitting, locations, deadline, tools)


def _admit_and_measure_run(tree, run, deadline, tools, budget):
    if budget is not None and budget.estimate is None:
        if run.tests_by_path is not None:
            return _measure_native_run(tree, run, deadline, tools, budget.seconds)
        budget = MutationBudget(budget.seconds, partial(estimate_python_file, tools=tools))
    split = split_by_budget(tree, run.changed, deadline, budget, CANNOT_RUN_STATUS)
    admitted = replace(run, changed=split.fitting)
    with _configured_mutation_run(tree, admitted) if split.fitting else nullcontext():
        return split, _measure_files(tree, admitted, deadline, tools)


def _measure_native_run(tree, run, deadline, tools, budget_seconds):
    files, errors = _native_files(tree, run)
    changed = {path: run.changed[path] for path in files.keys() | errors.keys()}
    if tools.clock() >= deadline:
        return expired_budget_split(changed), _measure_files(tree, replace(run, changed={}), deadline, tools)
    with _configured_native_estimator(tree, run, files, errors, deadline, tools) as (estimate, locations):
        budget = MutationBudget(budget_seconds, estimate)
        split = split_by_budget(tree, changed, deadline, budget, CANNOT_RUN_STATUS)
        return split, _measure_native_files(tree, run, split.fitting, locations, deadline, tools)


@contextmanager
def _configured_native_estimator(tree, run, files, errors, deadline, tools):
    configured = replace(run, changed={path: run.changed[path] for path in files})
    with _configured_mutation_run(tree, configured) if files else nullcontext():
        yield native_estimator(run.folder, files, errors, deadline, tools)


def _measure_native_files(tree, run, fitting, locations, deadline, tools):
    selected = {path: ranges for path, ranges in fitting.items() if any(locations[path].values())}
    admitted = replace(run, changed=selected, locations=locations)
    return _measure_files(tree, admitted, deadline, tools)


def _native_files(tree, run):
    files, errors = {}, {}
    for path, ranges in run.changed.items():
        try:
            functions = touched_functions((tree / path).read_text(), ranges)
        except (OSError, SyntaxError, UnicodeError, tokenize.TokenError) as error:
            errors[path] = ToolError(f"could not find Mutmut targets in {path}: {error}")
            continue
        if functions:
            local_path = _local_path(tree, run.folder, path)
            patterns = _mutation_patterns(module_name(local_path), functions)
            files[path] = NativeFile(local_path, ranges, functions, patterns)
    return files, errors


def _measure_files(tree, run, deadline, tools):
    paths = sorted(run.changed)
    batches = _shared_file_batches(tree, run, paths, deadline, tools)
    if batches is None:
        batches = _individual_file_batches(tree, run, paths, deadline, tools)
    survivors, not_run, failed_paths = [], [], []
    killed, last_error = 0, None
    for path, batch in batches:
        if isinstance(batch, ToolError):
            survivors.append(cannot_run_record(path, run.changed[path], CANNOT_RUN_STATUS))
            failed_paths.append(path)
            last_error = batch
            continue
        killed += batch.killed
        survivors.extend({**survivor, "file": path} for survivor in batch.survivors)
        label = NOT_RUN_LABEL if batch.is_deadline_hit else "not run (incomplete mutation results)"
        not_run.extend(_not_run_records(path, batch.not_run, label))
    return survivors, not_run, killed, failed_paths, last_error


def _shared_file_batches(tree, run, paths, deadline, tools):
    can_share_setup = run.tests_by_path is not None and len(paths) >= 2
    if not can_share_setup or time.monotonic() >= deadline:
        return None
    targets, patterns = {}, []
    for path in paths:
        target = _file_target(tree, run, path)
        selectors = target.selectors()
        if selectors:
            targets[path] = target
            patterns.extend(selectors)
    if len(targets) < 2 or time.monotonic() >= deadline:
        return None
    try:
        outcome = _run_mutmut(run.folder, patterns, deadline, tools, run.folder)
    except ToolError:
        return None
    return _read_shared_batches(run.folder, targets, deadline, tools, outcome.killed)


def _read_shared_batches(folder, targets, deadline, tools, run_killed):
    for path, target in targets.items():
        try:
            yield path, _read_batch(folder, target, deadline, tools, run_killed)
        except ToolError as error:
            yield path, error


def _individual_file_batches(tree, run, paths, deadline, tools):
    deadline_hit = False
    for path in paths:
        ranges = run.changed[path]
        if deadline_hit or time.monotonic() >= deadline:
            yield path, PythonBatchResult(killed=0, survivors=[], not_run=ranges, is_deadline_hit=True)
            continue
        try:
            if path in run.locations:
                batch = _run_target(run.folder, _file_target(tree, run, path), deadline, tools)
            else:
                local_path = _local_path(tree, run.folder, path)
                batch = run_mutmut_batch(run.folder, local_path, ranges, deadline, tools)
        except ToolError as error:
            yield path, error
            continue
        deadline_hit = batch.is_deadline_hit
        yield path, batch


def _file_target(tree, run, path):
    local_path = _local_path(tree, run.folder, path)
    return _source_target(run.folder, local_path, run.changed[path], run.locations.get(path))


def _source_target(folder, path, ranges, locations=None):
    functions = touched_functions((Path(folder) / path).read_text(), ranges)
    return _MutmutTarget(path, ranges, functions, locations)


def _uncovered_records(tree, paths, changed):
    return [
        _survivor_record(path, changed[path][0][0], None, SURVIVED_STATUSES["no tests"])
        for path in paths
        if _needs_uncovered_record(tree / path, changed[path])
    ]


def _needs_uncovered_record(source_path, ranges):
    try:
        return bool(touched_functions(source_path.read_text(), ranges))
    except (OSError, SyntaxError, UnicodeError, tokenize.TokenError):
        return True

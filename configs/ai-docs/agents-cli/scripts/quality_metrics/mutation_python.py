"""The soft mutation metric for Python changed lines.

mutmut runs one file at a time under the same deadline as the
JS/TS half. Each mutant's verdict is saved as it finishes, so a
killed run keeps what it recorded and lists the rest as not run.
"""

import ast
import re
import time
import tokenize
import tomllib
from collections import defaultdict
from configparser import ConfigParser
from configparser import Error as ConfigParserError
from contextlib import contextmanager, nullcontext
from dataclasses import dataclass, field
from functools import partial
from io import StringIO
from pathlib import Path
from typing import Callable, NamedTuple

from quality_metrics.deadline import run_until
from quality_metrics.cannot_run import MUTATION_LIMIT, cannot_run_ask, cannot_run_record
from quality_metrics.mutation import NOT_RUN_LABEL
from quality_metrics.mutation_budget import TEST_TIME_SOURCE, MutationEstimate, line_estimate, split_by_budget
from quality_metrics.python_test_selection import copy_into_mutants, imported_file, python_test_texts
from quality_metrics.tools import ToolError, run_command

MUTMUT_VERSION = "3.8.1"
MUTMUT_COMMAND = [
    "uv", "run", "--with", f"mutmut=={MUTMUT_VERSION}", "--with", "pytest",
    "--with", "pyyaml", "--with", "pytest-xdist", "--", "mutmut",
]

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

# mutmut's per-mutant statuses by what they mean for the metric.
SURVIVED_STATUSES = {"survived": "survived", "no tests": "no coverage"}
KILLED_STATUSES = ("killed", "timeout", "segfault", "caught by type check")
NOT_RUN_STATUSES = ("not checked", "check was interrupted by user")

RESULT_LINE = re.compile(r"^\s+(\S+): (.+?)\s*$")
HUNK_HEADER = re.compile(r"^@@ -(\d+)")

# A function's mutant is `x_name__mutmut_3`, a method's is
# `xǁClassǁname__mutmut_3`.
MUTANT_FUNCTION = re.compile(r"^(x(?:_|ǁ[^ǁ]+ǁ).+)__mutmut_\d+$")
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


def _read_results(tree):
    result = run_command([*MUTMUT_COMMAND, "results", "--all", "True"], cwd=tree)
    if result.returncode != 0:
        raise ToolError(f"mutmut results failed: {result.stderr.strip()}")
    return result.stdout


def _show_mutant(tree, name):
    result = run_command([*MUTMUT_COMMAND, "show", name], cwd=tree)
    if result.returncode != 0:
        raise ToolError(f"mutmut show {name} failed: {result.stderr.strip()}")
    return result.stdout


class MutmutTools(NamedTuple):
    """The outside calls a batch or an estimate makes, which
    tests replace."""

    run: Callable = run_until
    results: Callable = _read_results
    show: Callable = _show_mutant
    clock: Callable = time.monotonic


def module_name(path):
    """The dotted module mutmut names mutants after."""
    return path.removesuffix(".py").replace("/", ".")


def _mutmut_functions(module):
    for index, node in enumerate(module.body):
        if isinstance(node, FUNCTION_NODES):
            yield f"x_{node.name}", node, index != 0
        elif isinstance(node, ast.ClassDef):
            yield from (
                (f"xǁ{node.name}ǁ{method.name}", method, True)
                for method in node.body if isinstance(method, FUNCTION_NODES)
            )


def _dedented_indents(source):
    indents = []
    dedented = {}
    for token in tokenize.generate_tokens(StringIO(source).readline):
        if token.type == tokenize.INDENT:
            indents.append(token.string)
        elif token.type == tokenize.DEDENT:
            dedented[token.start[0]] = indents.pop()
    return dedented


def _definition_line(node, lines):
    if not node.decorator_list:
        return node.lineno
    first_expression_line = node.decorator_list[0].lineno
    return next(
        line for line in range(first_expression_line, 0, -1)
        if lines[line - 1][node.col_offset:].startswith("@")
    )


def _mutmut_diff_start(lines, definition_line, footer_indent):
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
    dedented = _dedented_indents(source)
    touched = {}
    for key, node, has_leading_lines in _mutmut_functions(ast.parse(source)):
        definition_line = _definition_line(node, lines)
        first_line = definition_line
        if has_leading_lines:
            first_line = _mutmut_diff_start(lines, definition_line, dedented.get(definition_line))
        span = (first_line, node.end_lineno)
        if _clipped_ranges(span, ranges):
            touched[key] = span
    return touched


def _clipped_ranges(span, ranges):
    first, last = span
    return [
        (max(start, first), min(end, last))
        for start, end in ranges if start <= last and first <= end
    ]


def parse_results(text, module):
    """`[(function name, mutant name, status)]` for `module`'s
    mutants in `mutmut results --all True` output."""
    mutants = []
    for line in text.splitlines():
        match = RESULT_LINE.match(line)
        if not match or not match.group(1).startswith(f"{module}."):
            continue
        key = match.group(1).removeprefix(f"{module}.")
        function = MUTANT_FUNCTION.match(key)
        if function:
            mutants.append((function.group(1), match.group(1), match.group(2)))
    return mutants


def parse_show(text):
    """`(line, replacement)` of the one changed line in
    `mutmut show` output, or None when it has no diff."""
    old_line = None
    replacement = None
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
    if replacement is None or changed_line is None:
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


def _mutmut_patterns(module, functions):
    return [f"{module}.{key}__mutmut_*" for key in functions]


def _undecided_functions(functions, mutants, is_killed):
    """Functions whose mutants were not all decided.

    After a kill, a function with no listed mutant is undecided.
    """
    listed = {function for function, _name, _status in mutants}
    undecided = {function for function, _name, status in mutants if status in NOT_RUN_STATUSES}
    if is_killed:
        undecided |= set(functions) - listed
    return undecided


def _verdicts(path, ranges, mutants, functions, show):
    """`(killed count, survivors)` of the decided mutants on the
    changed lines."""
    killed, survivors = 0, []
    for function, name, status in mutants:
        if status not in KILLED_STATUSES and status not in SURVIVED_STATUSES:
            continue
        shown = parse_show(show(name))
        if shown is None:
            continue
        relative_line, replacement = shown
        first_line, _ = functions[function]
        line = first_line + relative_line - 1
        if not _is_on_changed_line(line, ranges):
            continue
        if status in KILLED_STATUSES:
            killed += 1
        else:
            survivors.append(_survivor_record(path, line, replacement, SURVIVED_STATUSES[status]))
    return killed, survivors


def _results_after_run(tools, tree, is_killed):
    try:
        return tools.results(tree)
    except ToolError:
        if is_killed:
            return ""
        raise


def run_mutmut_batch(tree, path, ranges, deadline, tools=MutmutTools()):
    """Mutate the functions touching one file's changed ranges.

    A run the deadline killed still returns what mutmut saved,
    with the undecided functions' changed ranges as not run.
    Raises a ToolError when mutmut failed, quoting its output
    when it printed any.
    """
    functions = touched_functions((Path(tree) / path).read_text(), ranges)
    if not functions:
        return PythonBatchResult(killed=0, survivors=[])
    module = module_name(path)
    command = [*MUTMUT_COMMAND, "run", *_mutmut_patterns(module, functions)]
    outcome = tools.run(command, deadline, tree, None)
    if not outcome.killed and outcome.returncode != 0:
        output = (outcome.stdout + outcome.stderr).strip()
        if not output:
            raise ToolError(f"mutmut crashed with no output on {path}")
        raise ToolError(output)
    mutants = [
        mutant for mutant in parse_results(_results_after_run(tools, tree, outcome.killed), module)
        if mutant[0] in functions
    ]
    killed, survivors = _verdicts(path, ranges, mutants, functions, partial(tools.show, tree))
    undecided = _undecided_functions(functions, mutants, outcome.killed)
    not_run = [r for name in sorted(undecided) for r in _clipped_ranges(functions[name], ranges)]
    return PythonBatchResult(killed, survivors, not_run, outcome.killed)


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


def _mutmut_section(paths, test_files):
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
    """One mutmut run: the folder it runs in, the changed files
    it mutates as tree paths, and the tests it runs as paths
    from that folder, None under the tree's own config."""

    folder: Path
    paths: list
    tests: list | None


def _local_path(tree, folder, path):
    return (tree / path).relative_to(folder).as_posix()


def _runs_by_import_root(tree, paths, imported_by_path):
    paths_by_root, tests_by_root = defaultdict(list), defaultdict(set)
    for path in paths:
        imported = imported_by_path[path]
        paths_by_root[imported.import_root].append(path)
        tests_by_root[imported.import_root].update(imported.tests)
    return [
        _MutmutRun(tree / root, root_paths, sorted(_local_path(tree, tree / root, test) for test in tests_by_root[root]))
        for root, root_paths in sorted(paths_by_root.items())
    ]


def _mutmut_config(tree, run):
    if run.tests is None:
        return nullcontext()
    local_paths = [_local_path(tree, run.folder, path) for path in run.paths]
    return _run_only_mutmut_config(run.folder, local_paths, run.tests)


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
    setup_cfg.write_text(kept_text + _mutmut_section(paths, test_files))
    try:
        yield
    finally:
        if original is None:
            setup_cfg.unlink(missing_ok=True)
        else:
            setup_cfg.write_bytes(original)


def _not_run_records(path, ranges):
    return [
        {"file": path, "lines": f"{start}-{end}", "label": NOT_RUN_LABEL}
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
    if not outcome.killed and outcome.returncode != 0:
        output = (outcome.stdout + outcome.stderr).strip()
        raise ToolError(f"the tests of {path} failed before mutation: {output}")
    mutants, mutant_source = line_estimate(
        source, ranges, PYTHON_COMMENT_PREFIXES, "mutmut cannot list mutants without running them",
    )
    return MutationEstimate(test_seconds, mutants, mutant_source, TEST_TIME_SOURCE)


def measure_python_mutation(tree, changed, deadline, tools=MutmutTools(), budget=None):
    """Surviving mutants, not-run ranges, a summary, any asks
    and the budget estimates for the changed Python files;
    `changed` maps a path to its changed line ranges.

    - With a `budget`, only the files whose summed estimates fit
      its seconds run; each other file gets one failing record
      quoting its estimate.
    - The first batch the deadline killed, and every file after
      it, lists its ranges as not run.
    - A file mutmut cannot run on gets one flagged pessimistic
      record, and the run gets one ask.
    - Without a declared mutmut config, a file no test names
      gets one uncovered record and no mutmut run, and the rest
      run from the folder their tests import them from.
    """
    tree_path = Path(tree)
    has_config = _declares_mutmut(tree_path)
    imported_by_path = {} if has_config else _test_imports(tree_path, changed)
    candidates = changed if has_config else {path: changed[path] for path in imported_by_path}
    untested = sorted(changed.keys() - candidates.keys())
    split = split_by_budget(tree_path, candidates, deadline, budget, CANNOT_RUN_STATUS)
    paths = sorted(split.fitting)
    if has_config:
        runs = [_MutmutRun(tree_path, paths, None)]
    else:
        runs = _runs_by_import_root(tree_path, paths, imported_by_path)
    survivors, not_run, killed, failed_paths, last_error = _measure_runs(tree_path, runs, changed, deadline, tools)
    survivors = [*split.records, *_uncovered_records(untested, changed), *survivors]
    failed_paths = [*split.failed_paths, *failed_paths]
    last_error = last_error or split.last_error
    asks = [cannot_run_ask("mutmut", failed_paths, last_error)] if failed_paths else []
    summary = {"killed": killed, "survived": len(survivors), "not_run_ranges": len(not_run)}
    return {
        "surviving_mutants": survivors, "mutants_not_run": not_run,
        "mutation_summary": summary, "asks": asks, "mutation_estimates": split.estimates,
    }


def _test_imports(tree, changed):
    test_texts = python_test_texts(tree)
    imports = {}
    for path in changed:
        imported = imported_file(path, test_texts)
        if imported is not None:
            imports[path] = imported
    return imports


def _measure_runs(tree, runs, changed, deadline, tools):
    """`(survivors, not run, killed, failed paths, last error)`
    over every run in order."""
    survivors, not_run, killed = [], [], 0
    failed_paths, last_error = [], None
    for run in runs:
        with _mutmut_config(tree, run):
            measured = _measure_files(tree, run, changed, deadline, tools)
        survivors.extend(measured[0])
        not_run.extend(measured[1])
        killed += measured[2]
        failed_paths.extend(measured[3])
        last_error = measured[4] or last_error
    return survivors, not_run, killed, failed_paths, last_error


def _measure_files(tree, run, changed, deadline, tools):
    """`(survivors, not run, killed, failed paths, last error)`
    over the run's paths in order, stopping at the deadline."""
    paths = run.paths
    survivors, not_run, killed = [], [], 0
    failed_paths, last_error = [], None
    for position, path in enumerate(paths):
        if time.monotonic() >= deadline:
            not_run.extend(_not_run_after(paths[position:], changed))
            break
        local_path = _local_path(tree, run.folder, path)
        try:
            batch = run_mutmut_batch(run.folder, local_path, changed[path], deadline, tools)
        except ToolError as error:
            survivors.append(cannot_run_record(path, changed[path], CANNOT_RUN_STATUS))
            failed_paths.append(path)
            last_error = error
            continue
        killed += batch.killed
        survivors.extend({**survivor, "file": path} for survivor in batch.survivors)
        not_run.extend(_not_run_records(path, batch.not_run))
        if batch.is_deadline_hit:
            not_run.extend(_not_run_after(paths[position + 1:], changed))
            break
    return survivors, not_run, killed, failed_paths, last_error


def _uncovered_records(paths, changed):
    """One record per file no test names, on its first changed
    line, so the file scores as failing, not as unmeasured."""
    return [
        _survivor_record(path, changed[path][0][0], None, SURVIVED_STATUSES["no tests"])
        for path in paths
    ]


def _not_run_after(paths, changed):
    return [record for path in paths for record in _not_run_records(path, changed[path])]

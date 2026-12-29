"""Measures each function's nesting, parameters and complexity.

lizard reads every language here except Bash, whose function
syntax it misreads (complexity 5 against a hand count of 8, and
it misses `function name {}`).
shellmetrics reads Bash instead, with shfmt supplying the end
line shellmetrics lacks.

A Bash script's top-level code is measured as one more unit,
named `<main>`, so a change outside every function is never
left unmeasured.
"""

import csv
import io
import json
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import asdict, dataclass
from hashlib import sha256
from decimal import Decimal, ROUND_DOWN
from functools import cached_property
from pathlib import Path
from typing import Callable, FrozenSet, Optional

from quality_metrics.tools import (
    SHELLMETRICS_CODELESS_ROWS,
    SHELLMETRICS_COMPLEXITY,
    SHELLMETRICS_LLOC,
    SHELLMETRICS_NAME,
    SHELLMETRICS_START,
    SHELLMETRICS_TOP_LEVEL,
    ToolError,
    run_tool,
    shellmetrics_rows,
)
from quality_metrics.touched import Target

NESTING_LIMIT = 3
PARAMETER_LIMIT = 5

# Metrics read as worse the lower they are. A record's own
# `flagged_below_limit` says whether it is under the limit,
# not which way its metric points.
LOWER_IS_WORSE_METRICS = frozenset({"coverage"})

# Sonar's rule S3776 uses 15 as its default limit, and so does
# Biome's noExcessiveCognitiveComplexity.
COGNITIVE_COMPLEXITY_LIMIT = 14

DISPLAY_STEP = Decimal("0.01")

BASH = "bash"

_CACHEABLE_LIZARD_SUFFIXES = frozenset({
    ".py", ".go", ".js", ".jsx", ".mjs", ".cjs", ".ts", ".tsx",
})

# Columns of `lizard --csv -E nd -E ns -E cognitive`; an
# extension's column follows the order the -E flags name them
# in.
LIZARD_NLOC, LIZARD_COMPLEXITY, LIZARD_PARAMETERS = 0, 1, 3
LIZARD_NAME, LIZARD_START, LIZARD_END = 7, 9, 10
LIZARD_NESTING_DEPTH, LIZARD_NESTED_STRUCTURES = 11, 12
LIZARD_COGNITIVE = 13

# The declaration's nesting_reader values: ND is wrong for
# Python and braceless JS, NS for JS else-if chains.
READ_NESTED_STRUCTURES = "ns"
READ_SMALLER_OF_BOTH = "min"

# The node type shfmt `--to-json` gives a function definition.
SHFMT_FUNCTION_NODE = "FuncDecl"


@dataclass(frozen=True)
class FunctionMeasure:
    """One function's measures; a field the tool cannot read is
    None."""

    name: str
    start: int
    end: int
    nloc: int
    complexity: int
    nesting: Optional[int]
    parameters: Optional[int]
    cognitive_complexity: Optional[int] = None

    # The lines a unit owns when they are not one run from start
    # to end: a Bash script's top-level statements sit between
    # its functions.
    lines: Optional[FrozenSet[int]] = None

    def owns(self, line):
        if self.lines is None:
            return self.start <= line <= self.end
        return line in self.lines

    def is_touched_by(self, target):
        if self.lines is None:
            return target.touches(self.start, self.end)
        return any(target.touches(line, line) for line in self.lines)


class FunctionToolError(ToolError):
    """A global function tool is missing, crashed or timed out
    twice."""

    def __init__(self, tool, reason):
        super().__init__(reason)
        self.tool = tool


def run_function_tool(policy, command, input_text=None, cwd=None):
    """The tool's stdout, run under `policy`'s timeout when
    given.

    Any ToolError, a timeout twice included, is re-raised as a
    FunctionToolError naming the tool, so a caller can ask about
    it.
    """
    options = {"cwd": cwd} if cwd else {}
    try:
        if policy is None:
            return run_tool(command, input_text, **options)
        return policy.run(
            lambda timeout: run_tool(command, input_text, timeout=timeout, **options)
        )
    except ToolError as error:
        raise FunctionToolError(command[0], str(error)) from error


def measure_functions(path, language, policy=None, nesting_reader="nd"):
    if language == BASH:
        return _measure_bash_functions(path, policy)
    return _measure_functions_with_lizard(path, policy, nesting_reader)


def _target_functions(target):
    return measure_functions(
        target.path, target.language, target.tool_policy, target.nesting_reader
    )


def _immutable_target_functions(target):
    return tuple(_target_functions(target))


PinnedFunctionKey = tuple[str, Optional[str], str, str, bool, bytes]
_PINNED_FUNCTIONS: ContextVar[Callable[[Target], tuple[FunctionMeasure, ...]]] = ContextVar(
    "pinned_functions", default=_immutable_target_functions,
)


@contextmanager
def reuse_pinned_functions(metrics=None):
    cache: dict[PinnedFunctionKey, tuple[FunctionMeasure, ...]] = {}

    def cached_functions(target):
        key = _pinned_function_key(target)
        if key is None:
            return _immutable_target_functions(target)
        if key not in cache:
            cache[key] = _report_functions(target, key, metrics)
        return cache[key]

    token = _PINNED_FUNCTIONS.set(cached_functions)
    try:
        yield
    finally:
        _PINNED_FUNCTIONS.reset(token)


def _report_functions(target, key, metrics):
    if not metrics or not metrics.inputs:
        return _immutable_target_functions(target)
    path = key[0]
    identity = [*key[1:-1], sha256(key[-1]).hexdigest(), metrics.tool("lizard"), metrics.engine("functions")]
    saved = metrics.lookup("functions", path, identity)
    if saved is not None:
        functions = tuple(FunctionMeasure(**row) for row in saved)
        metrics.record(("functions", path, identity), saved)
        return functions
    functions = _immutable_target_functions(target)
    metrics.record(("functions", path, identity), [asdict(item) for item in functions], metrics.reason)
    return functions


def _pinned_function_key(target):
    suffix = target.path.suffix
    if target.language == BASH or suffix not in _CACHEABLE_LIZARD_SUFFIXES:
        return None
    if not target.repo_path or Path(target.repo_path).suffix != suffix:
        return None
    is_typescript_declaration = target.path.name.lower().endswith(".d.ts")
    try:
        contents = target.path.read_bytes()
    except OSError:
        return None
    return (
        target.repo_path, target.language, suffix, target.nesting_reader,
        is_typescript_declaration, contents,
    )


@dataclass(frozen=True)
class PinnedTarget(Target):
    @cached_property
    def functions(self):
        return _PINNED_FUNCTIONS.get()(self)


def touched_functions(target):
    functions = target.functions if isinstance(target, PinnedTarget) else _target_functions(target)
    return [function for function in functions if function.is_touched_by(target)]


def measure(target, metrics):
    """Measure nesting, parameters and cognitive complexity.

    Each touched function gets one record per requested metric.
    """
    limits = {
        "nesting": NESTING_LIMIT,
        "parameters": PARAMETER_LIMIT,
        "cognitive_complexity": COGNITIVE_COMPLEXITY_LIMIT,
    }
    results = []
    for function in touched_functions(target):
        values = {
            "nesting": function.nesting,
            "parameters": function.parameters,
            "cognitive_complexity": function.cognitive_complexity,
        }
        for metric in metrics:
            value = values[metric]
            if value is None:
                raise ToolError(
                    f"{target.language} cannot measure {metric}; "
                    f"drop it from the {target.language} metrics in the declaration"
                )
            results.append(measurement(
                target, metric, value, limits[metric], function
            ))
    return results


def is_lower_worse(item):
    """True for a metric that gets worse as its value drops, so
    it flags under its limit: coverage."""
    return item["metric"] in LOWER_IS_WORSE_METRICS


def is_over_limit(item):
    """A record flags past its limit, at it when it says so
    (duplication), or under it for a lower-is-worse metric
    (coverage).
    A CRAP record flags only above its limit, so a score equal
    to it passes.

    The comparison reads the unrounded value; display_value is
    for showing it only.
    A record with no value, such as coverage not applicable, is
    neither passed nor flagged.
    """
    if item["value"] is None:
        return False
    if is_lower_worse(item):
        return item["value"] < item["limit"]
    if item.get("flagged_at_limit"):
        return item["value"] >= item["limit"]
    return item["value"] > item["limit"]


def display_value(item):
    """The record's value cut to 2 decimals, never rounded up.

    Rounding would show 7.996 as 8.00 beside a record that
    passed.
    Trailing zeros drop, so 4 shows as 4 and 8.90 as 8.9.
    """
    cut = Decimal(str(item["value"])).quantize(DISPLAY_STEP, ROUND_DOWN)
    return str(cut).rstrip("0").rstrip(".")


def measurement(target, metric, value, limit, function=None):
    """One report record; a record with no function is
    file-scoped."""
    return {
        "file": str(target.path),
        "function": function.name if function else None,
        "scope": "function" if function else "file",
        "metric": metric,
        "value": value,
        "limit": limit,
        "line": function.start if function else None,
    }


def _lizard_nesting(row, nesting_reader):
    depth = int(row[LIZARD_NESTING_DEPTH])
    structures = int(row[LIZARD_NESTED_STRUCTURES])
    if nesting_reader == READ_NESTED_STRUCTURES:
        return structures
    if nesting_reader == READ_SMALLER_OF_BOTH:
        return min(depth, structures)
    return depth


def _measure_functions_with_lizard(path, policy, nesting_reader):
    output = run_function_tool(policy, [
        "lizard", "--csv", "-E", "nd", "-E", "ns", "-E", "cognitive", str(path),
    ])
    rows = list(csv.reader(io.StringIO(output)))
    return [
        FunctionMeasure(
            name=row[LIZARD_NAME],
            start=int(row[LIZARD_START]),
            end=int(row[LIZARD_END]),
            nloc=_nloc_with_nested(row, rows),
            complexity=int(row[LIZARD_COMPLEXITY]),
            nesting=_lizard_nesting(row, nesting_reader),
            parameters=int(row[LIZARD_PARAMETERS]),
            cognitive_complexity=int(row[LIZARD_COGNITIVE]),
        )
        for row in rows
    ]


def _nloc_with_nested(row, rows):
    """A function's NLOC plus that of every function nested
    inside it.

    Lizard leaves a nested def's lines out of the enclosing
    function's NLOC, so moving lines into a closure would
    shrink the enclosing function's measured size.
    """
    start, end = int(row[LIZARD_START]), int(row[LIZARD_END])
    nested_nloc = sum(
        int(other[LIZARD_NLOC])
        for other in rows
        if other is not row
        and start <= int(other[LIZARD_START])
        and int(other[LIZARD_END]) <= end
    )
    return int(row[LIZARD_NLOC]) + nested_nloc


def _measure_bash_functions(path, policy):
    tree = json.loads(run_function_tool(
        policy, ["shfmt", "--to-json", "-ln=bash"], Path(path).read_text()
    ))
    end_lines = _bash_function_end_lines(tree)
    functions = []
    rows = shellmetrics_rows(path, run=lambda command: run_function_tool(policy, command))
    for row in rows:
        name, start = row[SHELLMETRICS_NAME], int(row[SHELLMETRICS_START])
        if name in SHELLMETRICS_CODELESS_ROWS:
            continue
        if name == SHELLMETRICS_TOP_LEVEL:
            functions += _bash_top_level_measures(row, tree, end_lines)
            continue
        if (name, start) not in end_lines:
            raise ToolError(f"shfmt found no function {name} at line {start} of {path}")
        functions.append(FunctionMeasure(
            name=name,
            start=start,
            end=end_lines[(name, start)],
            nloc=int(row[SHELLMETRICS_LLOC]),
            complexity=int(row[SHELLMETRICS_COMPLEXITY]),
            nesting=None,
            parameters=None,
            cognitive_complexity=None,
        ))
    return functions


def _bash_top_level_measures(row, tree, end_lines):
    """The script's top-level code as one unit, or none when
    every statement is a function definition.

    shellmetrics gives the top level no line, so the unit owns
    the lines of shfmt's top-level statements, less any function
    body among them.
    """
    function_lines = {
        line
        for (_, start), end in end_lines.items()
        for line in range(start, end + 1)
    }
    statement_lines = {
        line
        for statement in tree.get("Stmts", [])
        for line in range(statement["Pos"]["Line"], statement["End"]["Line"] + 1)
    }
    lines = frozenset(statement_lines - function_lines)
    if not lines:
        return []
    return [FunctionMeasure(
        name=SHELLMETRICS_TOP_LEVEL,
        start=min(lines),
        end=max(lines),
        nloc=int(row[SHELLMETRICS_LLOC]),
        complexity=int(row[SHELLMETRICS_COMPLEXITY]),
        nesting=None,
        parameters=None,
        lines=lines,
    )]


def _bash_function_end_lines(tree):
    """Map (name, start line) of each Bash function to its end
    line.

    shellmetrics gives no end line, so shfmt's syntax tree
    supplies it: a parser knows where a function ends when a
    heredoc or a quoted brace holds a `}`.
    """
    return {
        (node["Name"]["Value"], node["Pos"]["Line"]): node["End"]["Line"]
        for node in _function_declarations(tree)
    }


def _function_declarations(node):
    if isinstance(node, dict):
        if node.get("Type") == SHFMT_FUNCTION_NODE:
            yield node
        for child in node.values():
            yield from _function_declarations(child)
    elif isinstance(node, list):
        for child in node:
            yield from _function_declarations(child)

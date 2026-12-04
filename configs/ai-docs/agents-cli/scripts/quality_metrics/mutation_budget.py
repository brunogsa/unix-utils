"""Whether a file's mutation run fits the mutation budget.

Each changed file's estimate is its related tests' wall time,
measured by one clean run, times its mutant count on the
changed lines. A file whose estimate does not fit what is left
of the budget runs no mutant and gets one failing record
quoting the estimate, so an over-budget file never reads as
clean.
"""

from dataclasses import dataclass, field
from typing import Callable, NamedTuple

from quality_metrics.cannot_run import MUTATION_LIMIT, cannot_run_record
from quality_metrics.tools import ToolError

SECONDS_PER_MINUTE = 60

# Neither Stryker nor mutmut documents a mutants-per-line count,
# so a file whose tool lists no mutant count assumes this one.
ASSUMED_MUTANTS_PER_LINE = 3

ESTIMATE_FORMULA = "test time x mutant count"
TEST_TIME_SOURCE = "wall time of one clean run of the related tests"


@dataclass(frozen=True)
class MutationEstimate:
    """One file's estimate inputs: the related tests' wall
    seconds, the mutant count on its changed lines, and where
    each input came from."""

    test_seconds: float
    mutants: int
    mutant_source: str
    test_time_source: str = ""


class MutationBudget(NamedTuple):
    """The seconds a mutation run must fit, and the call that
    measures one file's `MutationEstimate`."""

    seconds: float
    estimate: Callable


@dataclass(frozen=True)
class BudgetSplit:
    """The changed files whose estimate fits the budget, the
    failing records of the rest, one estimate entry per file,
    and the files whose estimate could not run."""

    fitting: dict
    records: list = field(default_factory=list)
    estimates: list = field(default_factory=list)
    failed_paths: list = field(default_factory=list)
    last_error: Exception | None = None


def split_by_budget(tree, changed, deadline, budget, cannot_run_status):
    """The changed files whose summed estimates fit the
    `budget`, taken in path order, and a failing record for each
    of the rest.

    A None `budget` lets every file run. An estimate that raises
    a ToolError fails its file as a tool that cannot run.
    """
    if budget is None:
        return BudgetSplit(fitting=dict(changed))
    budget_seconds, estimate = budget
    fitting, records, estimates, failed_paths, last_error = {}, [], [], [], None
    planned_seconds = 0.0
    for path in sorted(changed):
        ranges = changed[path]
        try:
            file_estimate = estimate(tree, path, ranges, deadline)
        except ToolError as error:
            records.append(cannot_run_record(path, ranges, cannot_run_status))
            failed_paths.append(path)
            last_error = error
            continue
        estimate_seconds = file_estimate.test_seconds * file_estimate.mutants
        fits = planned_seconds + estimate_seconds <= budget_seconds
        if fits:
            planned_seconds += estimate_seconds
            fitting[path] = ranges
        else:
            records.append(_over_budget_record(path, ranges, file_estimate, estimate_seconds))
        estimates.append(_estimate_entry(path, file_estimate, estimate_seconds, budget_seconds, fits))
    return BudgetSplit(fitting, records, estimates, failed_paths, last_error)


def _over_budget_record(path, ranges, file_estimate, estimate_seconds):
    status = (
        f"mutation: not run, estimate {estimate_seconds / SECONDS_PER_MINUTE:.1f} min "
        f"(test time {file_estimate.test_seconds:.1f} s x {file_estimate.mutants} mutants)"
    )
    return {
        "file": path, "line": ranges[0][0], "metric": "mutation", "value": 1,
        "limit": MUTATION_LIMIT, "scope": "file", "mutator": None, "replacement": None,
        "status": status, "mutant_source": file_estimate.mutant_source,
    }


def _estimate_entry(path, file_estimate, estimate_seconds, budget_seconds, ran):
    return {
        "file": path, "test_seconds": file_estimate.test_seconds,
        "test_time_source": file_estimate.test_time_source,
        "mutants": file_estimate.mutants, "mutant_source": file_estimate.mutant_source,
        "formula": ESTIMATE_FORMULA, "estimate_seconds": estimate_seconds,
        "budget_seconds": budget_seconds, "ran": ran,
    }


def changed_executable_lines(text, ranges, comment_prefixes):
    """How many lines in `ranges` of `text` hold code: neither
    blank nor starting with one of `comment_prefixes`."""
    lines = text.splitlines()
    changed_numbers = [number for start, end in ranges for number in range(start, min(end, len(lines)) + 1)]
    changed_lines = [lines[number - 1].strip() for number in changed_numbers]
    return sum(1 for line in changed_lines if line and not line.startswith(comment_prefixes))


def line_estimate(text, ranges, comment_prefixes, reason):
    """`(mutants, mutant source)` assumed from the changed
    executable lines, for a tool that lists no mutant count;
    `reason` says why the tool listed none."""
    lines = changed_executable_lines(text, ranges, comment_prefixes)
    source = (
        f"estimated as {lines} changed executable lines x {ASSUMED_MUTANTS_PER_LINE} mutants per line "
        f"(assumed: no documented per-line count): {reason}"
    )
    return lines * ASSUMED_MUTANTS_PER_LINE, source

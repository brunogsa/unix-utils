"""Whether a file's mutation run fits the mutation budget.

Admission multiplies the related test seconds by the estimated
number of variants to dispatch. Timing comes from one clean test
run or the mean measured test seconds assigned per generated
variant. The changed-line mutation score is computed separately
from the outcomes. A file whose estimate exceeds the budget
remaining gets skipped ranges and dispatches no variants.
"""

import time
from dataclasses import dataclass, field
from typing import Callable, NamedTuple

from quality_metrics.cannot_run import cannot_run_record
from quality_metrics.tools import ToolError

SECONDS_PER_MINUTE = 60

# Neither Stryker nor mutmut documents a mutants-per-line count,
# so a file whose tool lists no mutant count assumes this one.
ASSUMED_MUTANTS_PER_LINE = 3

ESTIMATE_FORMULA = "test time x mutant count"
TEST_TIME_SOURCE = "wall time of one clean run of the related tests"
NO_TIME_TO_ESTIMATE = "mutation: not run, no budget left to time the related tests"
NOT_RUN_LABEL = "not run (budget)"
BUDGET_EXPIRED_WHILE_TIMING = "mutation: not run, budget expired while timing the related tests"
OVER_BUDGET_PREFIX = "mutation: not run, estimate "


def is_budget_skip(label):
    return label in (NOT_RUN_LABEL, NO_TIME_TO_ESTIMATE, BUDGET_EXPIRED_WHILE_TIMING) or label.startswith(OVER_BUDGET_PREFIX)


class BaselineDeadlineExceeded(ToolError):
    pass


@dataclass(frozen=True)
class MutationEstimate:
    """Related test seconds, the count of variants to dispatch,
    and both inputs' sources. Seconds are a clean run's wall
    time or the mean assigned test seconds per generated
    variant."""

    test_seconds: float
    mutants: int
    mutant_source: str
    test_time_source: str = ""


class MutationBudget(NamedTuple):
    """The run limit in seconds and its per-file estimator.

    A None estimator asks the Python runner to choose its
    source."""

    seconds: float | None
    estimate: Callable | None


class RankedMutationBudget(MutationBudget):
    pass


@dataclass(frozen=True)
class BudgetSplit:
    """The changed files whose estimate fits the budget, the
    skipped ranges and failing tool records, one estimate entry
    per file, and the files whose estimate could not run."""

    fitting: dict
    records: list = field(default_factory=list)
    estimates: list = field(default_factory=list)
    failed_paths: list = field(default_factory=list)
    last_error: Exception | None = None
    skipped: list = field(default_factory=list)


def expired_budget_split(changed):
    return BudgetSplit(fitting={}, skipped=[
        record for path in sorted(changed) for record in _budget_skip_records(path, changed[path], NO_TIME_TO_ESTIMATE)
    ])


def split_by_budget(tree, changed, deadline, budget, cannot_run_status):
    """The changed files whose estimates fit after baseline test
    time, taken in path order, with skipped ranges for excluded
    files.

    A None `budget` lets every file run. An estimate that raises
    a ToolError fails its file as a tool that cannot run.
    """
    if budget is None:
        return BudgetSplit(fitting=dict(changed))
    budget_seconds, estimate = budget
    budget_deadline = deadline if budget_seconds is None else min(deadline, time.monotonic() + budget_seconds)
    fitting, records, estimates, failed_paths, last_error = {}, [], [], [], None
    skipped = []
    reserved_run_seconds = 0.0
    for path in sorted(changed):
        ranges = changed[path]
        baseline_deadline = budget_deadline - reserved_run_seconds
        if time.monotonic() >= baseline_deadline:
            skipped.extend(_budget_skip_records(path, ranges, NO_TIME_TO_ESTIMATE))
            continue
        try:
            if estimate is None:
                raise ToolError("mutation budget has no estimator")
            file_estimate = estimate(tree, path, ranges, baseline_deadline)
        except BaselineDeadlineExceeded:
            skipped.extend(_budget_skip_records(path, ranges, BUDGET_EXPIRED_WHILE_TIMING))
            continue
        except ToolError as error:
            records.append(cannot_run_record(path, ranges, cannot_run_status))
            failed_paths.append(path)
            last_error = error
            continue
        estimate_seconds, can_fit = estimate_fits(file_estimate, baseline_deadline - time.monotonic())
        if can_fit:
            reserved_run_seconds += estimate_seconds
            fitting[path] = ranges
        else:
            skipped.extend(_over_budget_records(path, ranges, file_estimate, estimate_seconds))
        estimates.append(_estimate_entry(path, file_estimate, estimate_seconds, budget_seconds, can_fit))
    return BudgetSplit(fitting, records, estimates, failed_paths, last_error, skipped)


def estimate_fits(file_estimate, seconds_left):
    estimate_seconds = file_estimate.test_seconds * file_estimate.mutants
    return estimate_seconds, estimate_seconds <= seconds_left


def _over_budget_records(path, ranges, file_estimate, estimate_seconds):
    status = (
        f"{OVER_BUDGET_PREFIX}{estimate_seconds / SECONDS_PER_MINUTE:.1f} min "
        f"(test time {file_estimate.test_seconds:.1f} s x {file_estimate.mutants} mutants)"
    )
    return _budget_skip_records(path, ranges, status)


def _budget_skip_records(path, ranges, status):
    return [{"file": path, "lines": f"{start}-{end}", "label": status} for start, end in ranges]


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

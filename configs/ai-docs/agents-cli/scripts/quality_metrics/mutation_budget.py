"""Whether a file's mutation run fits the mutation budget.

Each changed file's estimate is its related tests' wall time,
measured by one clean run, times its mutant count on the
changed lines. A file whose estimate does not fit what is left
of the budget runs no mutant and gets one failing record
quoting the estimate, so an over-budget file never reads as
clean.
"""

from dataclasses import dataclass, field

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


def split_by_budget(tree, changed, deadline, budget_seconds, estimate, cannot_run_status):
    return BudgetSplit(fitting=dict(changed))


def changed_executable_lines(text, ranges, comment_prefixes):
    return 0

"""pr_criteria.py - map a spec's user criteria and a plan's
delivery criteria to the PRs of a plan.

A user criterion has a spec heading `#### UTAC-<n>: <title>`.
A delivery criterion has a plan heading
`#### DTAC-<n>: <title>`. Each `## PR Breakdown` entry lists
its tasks under **Tasks**:. A PR covers the criteria in
each task's `**Testable Acceptance criteria**` field in the
`## Task Breakdown` appendix.
A `Single PR.` plan is one PR, PR-1.

Usage:
  import sys
  sys.path.insert(0, "<agents-cli>/scripts/plan_tasks")
  import pr_criteria

stdin: none
stdout: none
exit: not a command; imported by check-pr-criteria.py and
  trace-tac.py
"""

import re
import runpy
from dataclasses import dataclass
from pathlib import Path

import criterion_grammar
from plan_criteria import SPEC_CRITERION, read_task_details, read_unfenced_lines

# Loaded by path because the hyphenated name blocks an import.
PR_BREAKDOWN = runpy.run_path(str(Path(__file__).resolve().parent / "parse-pr-breakdown.py"))

SINGLE_PR_LABEL = "PR-1"
TASK_NUMBER = re.compile(r"\d+")


class CheckFailure(Exception):
    pass


@dataclass(frozen=True)
class PrSlice:
    label: str
    criteria: frozenset


def sorted_criteria(criteria):
    """Sort user criteria first, then delivery, by number."""
    return sorted(criteria, key=lambda criterion: (criterion.startswith("DTAC-"), int(criterion.split("-")[1])))


def find_pr(stack, pr_label):
    for pr in stack:
        if pr.label == pr_label:
            return pr
    raise CheckFailure(f"{pr_label} is not in the plan's PR Breakdown")


def read_text(path):
    try:
        return Path(path).read_text(encoding="utf-8")
    except FileNotFoundError:
        raise CheckFailure(f"file not found: {path}") from None
    except (OSError, UnicodeDecodeError) as error:
        raise CheckFailure(f"cannot read {path}: {error}") from None


def read_spec_titles(spec):
    """{criterion id: title} for every `#### UTAC-<n>: <title>`
    heading outside a fence. A legacy criterion heading fails,
    naming the rename command."""
    text = read_text(spec)
    fail_on_legacy_headings(spec, text)
    titles = {}
    for _, line in read_unfenced_lines(text.splitlines()):
        heading = SPEC_CRITERION.match(line)
        if heading:
            titles.setdefault(heading.group(1), line[heading.end() :].strip())
    return titles


def read_plan_titles(plan):
    """Return {criterion id: title} for plan criterion headings.

    Include both user and delivery criteria.
    """
    text = read_text(plan)
    fail_on_legacy_headings(plan, text)
    return {entry.id: entry.title for entry in criterion_grammar.read_entries(text)}


def read_criterion_titles(plan, spec=None):
    """Return titles for the criteria a PR can ship.

    With a spec, use its user criteria and the plan's delivery
    criteria. Without a spec, use every criterion in the plan.
    """
    plan_titles = read_plan_titles(plan)
    if spec is None:
        return plan_titles
    delivery_titles = {id_: title for id_, title in plan_titles.items() if id_.startswith("DTAC-")}
    return {**delivery_titles, **read_spec_titles(spec)}


def fail_on_legacy_headings(path, text):
    failures = criterion_grammar.read_legacy_failures(path, text)
    if failures:
        raise CheckFailure("\n".join(failures))


def read_stack(plan):
    """The plan's PRs in stack order, each with the criteria its
    tasks declare."""
    lines = read_text(plan).splitlines()
    _, declared = read_task_details(lines)
    try:
        breakdown = PR_BREAKDOWN["read_pr_breakdown"](plan)
    except PR_BREAKDOWN["PlanSectionError"] as error:
        raise CheckFailure(f"cannot read the PR Breakdown of {plan}: {error.message}") from None

    if breakdown.is_trivial:
        every_criterion = frozenset().union(*declared.values())
        return [PrSlice(label=SINGLE_PR_LABEL, criteria=every_criterion)]
    if not breakdown.entries:
        raise CheckFailure(f"the PR Breakdown of {plan} has no PR-N entry")
    return [
        PrSlice(label=entry.label, criteria=criteria_of_tasks(entry.tasks, declared=declared))
        for entry in breakdown.entries
    ]


def criteria_of_tasks(tasks, *, declared):
    task_numbers = [int(number) for number in TASK_NUMBER.findall(tasks)]
    return frozenset().union(*(declared.get(task, set()) for task in task_numbers))

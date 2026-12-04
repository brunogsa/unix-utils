"""pr_criteria.py - map a spec's acceptance criteria to the PRs of a plan.

A spec criterion is a `### AC-<n>: <title>` heading. The plan
assigns it to a PR through the tasks a `## PR Breakdown` entry
lists under **Tasks**: and the `**Testable Acceptance criteria**`
field of each task's Task Details entry. A `Single PR.` plan is
one PR, PR-1.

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
    return sorted(criteria, key=lambda criterion: int(criterion.split("-")[1]))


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
    """{criterion id: title} for every `### AC-<n>: <title>`
    heading outside a fence."""
    lines = read_text(spec).splitlines()
    titles = {}
    for _, text in read_unfenced_lines(lines):
        heading = SPEC_CRITERION.match(text)
        if heading:
            titles.setdefault(heading.group(1), text[heading.end() :].strip())
    return titles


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

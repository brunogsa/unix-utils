#!/usr/bin/env python3
"""check-ac-task-consistency.py - assert every test leaf's
criterion is declared by the task its `// T<n>` tag names.

A plan's `## Testable Acceptance Criteria` entries each hold an
`**Automated tests**` tree whose leaves end with the task that
writes them (`it("title"); // T14`). Each task's `### <n>.`
entry under the appendix `## Task Breakdown` lists the criteria
it covers in its `**Testable Acceptance criteria**` field, as
`- Covers <ids> through ...` bullets. Nothing else joins the
two, so a leaf can cite a task whose entry never claims its
criterion. check-ac-coverage.py does not cover this: it runs
completeness against the spec only, and never reads the
task-side field.

Every section scan is fence-aware: a `### <n>.` heading shown as
sample markup inside a ``` or ~~~ fenced block is never
mistaken for a real one.

Usage:
  check-ac-task-consistency.py <plan-path>

stdout: one `OK: ...` line on a consistent plan, naming what
        was checked
stderr: one `line <n>: T<k> lacks UTAC-<m>` (or DTAC-<m>) per
        citation mismatch, where <n> is the criterion entry's
        heading line, or a diagnostic; one `line <n>: PR-<k>
        **Covers** lists ... / omits ...` per PR whose coverage
        list differs from the criteria its tasks' test leaves and
        review checks cover, where <n> is that list's line
exit: 0 consistent; 1 at least one mismatch; 2 usage error, or
      a section that is absent or holds no criterion entry
"""

import importlib
import re
import runpy
import sys
from pathlib import Path
from typing import NoReturn

SCRIPT_DIR = Path(__file__).resolve().parent
PLAN_TASKS_SCRIPTS = SCRIPT_DIR.parents[2] / "scripts" / "plan_tasks"

CRITERIA_SECTION = "Testable Acceptance Criteria"
CRITERIA_HEADING = re.compile(rf"^## {CRITERIA_SECTION}[ \t]*$")
TASKS_HEADING = re.compile(r"^## Task Breakdown[ \t]*$")
PR_BREAKDOWN_HEADING = re.compile(r"^## PR Breakdown[ \t]*$")
PR_ENTRY_HEADING = re.compile(r"^### (PR-\d+)\.")
PR_COVERS_LINE = re.compile(r"^\*\*Covers\*\*:(.*)$")
TASK_LINK = re.compile(r"\[Task (\d+)\]")
REVIEW_CHECK_TAG = re.compile(r"\((T\d+)\)")

# A load failure exits 2, the same as any other diagnostic here.
# The extractor is loaded by path because its hyphenated name
# blocks an import.
try:
    sys.path.insert(0, str(PLAN_TASKS_SCRIPTS))
    criterion_grammar = importlib.import_module("criterion_grammar")
    plan_criteria = importlib.import_module("plan_criteria")
    pr_criteria = importlib.import_module("pr_criteria")
    DESIGN_TESTS = runpy.run_path(str(PLAN_TASKS_SCRIPTS / "extract-design-tests.py"))
except Exception as error:
    print(
        f"check-ac-task-consistency.py: cannot load a plan reader: {error}",
        file=sys.stderr,
    )
    sys.exit(2)


def exit_with_usage_error(message) -> NoReturn:
    print(f"error: {message}", file=sys.stderr)
    sys.exit(2)


def read_annotation_rows(plan):
    """The plan's test leaves with their criterion's heading
    line, read by the one shared extractor so both agree on
    which line is a leaf."""
    try:
        return DESIGN_TESTS["read_design_rows"](str(plan))
    except DESIGN_TESTS["PlanSectionError"] as error:
        exit_with_usage_error(f"cannot read the test leaves of {plan}: {error.message}")


def find_citation_mismatches(rows, headings, declared):
    """Every cited (task, criterion) pair the task's Task
    Breakdown entry does not declare, plus the count of pairs
    actually checked."""
    mismatches = []
    checked = 0

    for row in rows:
        for task_token in row.task_tokens:
            token_mismatches, token_checked = find_token_mismatches(
                row, task_token=task_token, headings=headings, declared=declared
            )
            mismatches += token_mismatches
            checked += token_checked

    return mismatches, checked


def find_token_mismatches(row, *, task_token, headings, declared):
    """One cited task's mismatches on a leaf, and how many of
    the leaf's criteria were checked against its declared
    set."""
    line = row.line_number
    task = int(task_token[1:])
    if task not in headings:
        return [f"line {line}: {task_token} has no task heading"], 0
    if task not in declared:
        return [
            f"line {line}: {task_token} has no "
            f"**Testable Acceptance criteria** field"
        ], 0
    missing = [ac for ac in row.acs if ac not in declared[task]]
    return [f"line {line}: {task_token} lacks {ac}" for ac in missing], len(row.acs)


def read_task_coverage(rows, entries):
    """{task number: criterion ids its test leaves and review
    checks cover}, read from the criterion trees."""
    coverage = {}
    for row in rows:
        for task_token in row.task_tokens:
            coverage.setdefault(int(task_token[1:]), set()).update(row.acs)
    for entry in entries:
        for proof in entry.proofs:
            if not proof.review_check:
                continue
            for tag in REVIEW_CHECK_TAG.findall(proof.text):
                coverage.setdefault(int(tag[1:]), set()).add(entry.id)
    return coverage


def read_pr_coverage_lines(lines):
    """{PR label: (line number, criterion ids)} for each PR entry's
    `**Covers**:` line. An entry with no such line maps to its
    heading line and no ids."""
    coverage = {}
    label = None
    in_breakdown = False
    for number, text in plan_criteria.read_unfenced_lines(lines):
        if plan_criteria.SECTION_END.match(text):
            in_breakdown = bool(PR_BREAKDOWN_HEADING.match(text))
            label = None
            continue
        heading = PR_ENTRY_HEADING.match(text)
        if in_breakdown and heading:
            label = heading.group(1)
            coverage[label] = (number, set())
        covers = PR_COVERS_LINE.match(text)
        if in_breakdown and label and covers:
            coverage[label] = (number, set(criterion_grammar.CRITERION_ID.findall(covers.group(1))))
    return coverage


def find_pr_list_mismatches(plan, lines, *, task_coverage):
    """Every PR whose `**Covers**:` list differs from the criteria
    its listed tasks' tests cover, plus the count of PRs checked.
    A `Single PR.` plan holds no list and checks none."""
    try:
        breakdown = pr_criteria.PR_BREAKDOWN["read_pr_breakdown"](plan)
    except pr_criteria.PR_BREAKDOWN["PlanSectionError"] as error:
        exit_with_usage_error(f"cannot read the PR Breakdown of {plan}: {error.message}")
    if breakdown.is_trivial:
        return [], 0

    listed_by_label = read_pr_coverage_lines(lines)
    mismatches = []
    for pr in breakdown.entries:
        tasks = [int(number) for number in TASK_LINK.findall(pr.tasks)]
        expected = set().union(*(task_coverage.get(task, set()) for task in tasks))
        line, listed = listed_by_label.get(pr.label, (0, set()))
        extra = pr_criteria.sorted_criteria(listed - expected)
        missing = pr_criteria.sorted_criteria(expected - listed)
        parts = []
        if extra:
            parts.append(f"lists {', '.join(extra)} that its tasks' tests do not cover")
        if missing:
            parts.append(f"omits {', '.join(missing)} that they cover")
        if parts:
            mismatches.append(f"line {line}: {pr.label} **Covers** {'; '.join(parts)}")
    return mismatches, len(breakdown.entries)


def main():
    if len(sys.argv) != 2:
        print(
            f"usage: {Path(sys.argv[0]).name} <plan-path>",
            file=sys.stderr,
        )
        sys.exit(2)

    plan = Path(sys.argv[1])
    if not plan.is_file():
        exit_with_usage_error(f"plan file not found: {plan}")

    text = plan.read_text(encoding="utf-8")
    lines = text.splitlines()

    open_line = plan_criteria.parse_fences.find_unclosed_fence(lines)
    if open_line is not None:
        exit_with_usage_error(
            f"unclosed code fence opened at line {open_line} in {plan}"
        )

    if not any(CRITERIA_HEADING.match(line) for line in lines):
        exit_with_usage_error(f"no '## {CRITERIA_SECTION}' section in {plan}")
    if not criterion_grammar.read_entries(text, CRITERIA_SECTION):
        exit_with_usage_error(
            f"no criterion entry in the '{CRITERIA_SECTION}' section of {plan}"
        )
    if not any(TASKS_HEADING.match(line) for line in lines):
        exit_with_usage_error(f"no '## Task Breakdown' section in {plan}")

    rows = read_annotation_rows(plan)
    headings, declared = plan_criteria.read_task_details(lines)
    mismatches, checked = find_citation_mismatches(rows, headings, declared)
    task_coverage = read_task_coverage(rows, criterion_grammar.read_entries(text, CRITERIA_SECTION))
    pr_mismatches, pr_checked = find_pr_list_mismatches(plan, lines, task_coverage=task_coverage)
    mismatches += pr_mismatches

    if mismatches:
        for mismatch in mismatches:
            print(mismatch, file=sys.stderr)
        sys.exit(1)

    print(
        f"OK: {len(rows)} test leaves, {checked} task-criterion citations "
        f"checked; every cited criterion is declared by its task. "
        f"{pr_checked} PR coverage lists checked, each equal to the "
        f"criteria its tasks' tests cover."
    )


if __name__ == "__main__":
    main()

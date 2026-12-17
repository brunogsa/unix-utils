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
        heading line, or a diagnostic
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

# A load failure exits 2, the same as any other diagnostic here.
# The extractor is loaded by path because its hyphenated name
# blocks an import.
try:
    sys.path.insert(0, str(PLAN_TASKS_SCRIPTS))
    criterion_grammar = importlib.import_module("criterion_grammar")
    plan_criteria = importlib.import_module("plan_criteria")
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

    if mismatches:
        for mismatch in mismatches:
            print(mismatch, file=sys.stderr)
        sys.exit(1)

    print(
        f"OK: {len(rows)} test leaves, {checked} task-criterion citations "
        f"checked; every cited criterion is declared by its task."
    )


if __name__ == "__main__":
    main()

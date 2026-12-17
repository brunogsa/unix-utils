#!/usr/bin/env python3
"""check-ac-task-consistency.py - assert every Test Design row's
cited ACs are declared by the tasks that row cites, and that
every task is paired with exactly one Task Details entry.

A plan's `## Test Design` annotates each it() row with the ACs
it proves and the tasks that write it (`// UTAC-17 T14` or `// DTAC-3 T14`). Each
task under `## Task Breakdown` gets a `### N.` heading with no
AC field of its own; its `**Testable Acceptance criteria**`
field lives instead in the `## Task Details` appendix, in a
`<details><summary>Task N - ...` entry. Nothing else joins the
three, so a row can cite an AC its task's entry never claims,
or a task can be missing its entry entirely (or vice versa).
check-ac-coverage.py does not cover this: in annotated form it
runs completeness against the spec only, and never reads the
task-side field at all.

This checker runs only at authoring time, from to-plan
self-review against a freshly written plan - never against an
old in-flight plan the way /implement's parsers do - so it
reads the Task Details appendix only; a task's old-location
body-side AC field (if any survives from before the doc
reshape) is not read.

Every section scan is fence-aware: a `### N.` heading or a
`<summary>Task N` line shown as sample markup inside a ``` or
~~~ fenced block is never mistaken for a real one.

Usage:
  check-ac-task-consistency.py <plan-path>

stdout: one `OK: ...` line on a consistent plan, naming what
        was checked
stderr: one `line <n>: T<k> lacks UTAC-<m>` (or DTAC-<m>) per citation
        mismatch, one `Task <n> has no Task Details entry` or
        `Task Details entry for Task <n> names no existing
        task` per pairing mismatch, or a diagnostic
exit: 0 consistent, or a Test Design reading "N/A - <reason>"
      over paired tasks; 1 at least one mismatch; 2 usage
      error, or a section that is absent or holds neither
      it() rows nor the N/A escape
"""

import re
import runpy
import subprocess
import sys
from pathlib import Path
from typing import NoReturn

SCRIPT_DIR = Path(__file__).resolve().parent
PLAN_READER = SCRIPT_DIR.parents[2] / "scripts" / "read-plan-tasks.py"
PLAN_TASKS_SCRIPTS = SCRIPT_DIR.parents[2] / "scripts" / "plan_tasks"

DESIGN_HEADING = re.compile(r"^## Test Design[ \t]*$")
TASKS_HEADING = re.compile(r"^## Task Breakdown[ \t]*$")
TASK_HEADING = re.compile(r"^### (\d+)\.")

# The plan template's per-section escape, matched by the same
# rule check-test-distribution.py applies, so the two gates
# agree on which Test Design designs no test.
#
# The word boundary keeps a typo like "N/Ax" from matching.
NA_ESCAPE = re.compile(r"^N/A([^a-zA-Z]|$)", re.IGNORECASE | re.MULTILINE)

# A load failure exits 2, the same as any other diagnostic here.
# The extractor is loaded by path because its hyphenated name
# blocks an import.
try:
    sys.path.insert(0, str(PLAN_TASKS_SCRIPTS))
    from plan_criteria import (
        DETAILS_HEADING,
        SECTION_HEADING,
        parse_fences,
        read_task_details,
        toggle_fence,
    )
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


def read_task_headings(lines):
    """The set of `### <n>.` task numbers declared under
    `## Task Breakdown`.

    Scoped to the Task Breakdown section: a `### <n>.` heading
    elsewhere in the plan (e.g. under `## Technical Decisions`)
    belongs to another section's numbering. A `### <n>.`
    heading shown as sample markup inside a fenced block is
    skipped entirely, the same way a fenced real heading never
    opens a phantom task."""
    headings = set()
    in_tasks = False
    in_fence = False
    fence_char = ""
    fence_len = 0

    for text in lines:
        in_fence, fence_char, fence_len = toggle_fence(
            text, in_fence, fence_char, fence_len
        )
        if not in_fence and SECTION_HEADING.match(text):
            if in_tasks:
                break
            in_tasks = bool(TASKS_HEADING.match(text))
            continue
        if not in_tasks or in_fence:
            continue

        heading = TASK_HEADING.match(text)
        if heading:
            headings.add(int(heading.group(1)))

    return headings


def find_pairing_mismatches(headings, detail_entries):
    """Every task/entry that has no counterpart on the other
    side."""
    mismatches = []

    for task in sorted(headings - detail_entries):
        mismatches.append(f"Task {task} has no Task Details entry")
    for task in sorted(detail_entries - headings):
        mismatches.append(
            f"Task Details entry for Task {task} names no existing task"
        )

    return mismatches


def read_annotation_rows(plan):
    """The plan's Test Design rows with their plan line numbers,
    read by the one shared extractor so both agree on which line
    is a row, or None when it finds no it() row at all."""
    try:
        rows = DESIGN_TESTS["read_design_rows"](str(plan))
    except DESIGN_TESTS["PlanSectionError"] as error:
        exit_with_usage_error(f"cannot read the Test Design rows of {plan}: {error.message}")
    return rows or None


def reads_test_design_na(plan):
    """Whether the plan's Test Design body is the
    "N/A - <reason>" escape, using the same section extraction
    as check-test-distribution.py."""
    result = subprocess.run(
        [
            str(PLAN_READER), "section",
            str(plan),
            "##",
            "^Test Design[[:space:]]*$",
        ],
        capture_output=True,
        text=True,
    )
    return bool(NA_ESCAPE.search(result.stdout))


def find_citation_mismatches(rows, headings, declared):
    """Every cited (task, AC) pair the task's Task Details
    entry does not declare, plus the count of pairs actually
    checked."""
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
    """One cited task's mismatches on a row, and how many of
    the row's ACs were checked against its declared set."""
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

    lines = plan.read_text(encoding="utf-8").splitlines()

    open_line = parse_fences.find_unclosed_fence(lines)
    if open_line is not None:
        exit_with_usage_error(
            f"unclosed code fence opened at line {open_line} in {plan}"
        )

    if not any(DESIGN_HEADING.match(text) for text in lines):
        exit_with_usage_error(f"no '## Test Design' section in {plan}")
    if not any(TASKS_HEADING.match(text) for text in lines):
        exit_with_usage_error(f"no '## Task Breakdown' section in {plan}")
    if not any(DETAILS_HEADING.match(text) for text in lines):
        exit_with_usage_error(f"no '## Task Details' section in {plan}")

    rows = read_annotation_rows(plan)
    is_design_na = False

    # An N/A Test Design cites no AC, but its tasks still owe
    # their Task Details pairing, so the run goes on with no
    # rows rather than exiting early.
    if rows is None:
        if not reads_test_design_na(plan):
            exit_with_usage_error(
                f"no it(\"...\") rows to check in the '## Test Design' "
                f"section of {plan}"
            )
        is_design_na = True
        rows = []

    headings = read_task_headings(lines)
    detail_entries, declared = read_task_details(lines)

    mismatches = find_pairing_mismatches(headings, detail_entries)
    citation_mismatches, checked = find_citation_mismatches(
        rows, headings, declared
    )
    mismatches.extend(citation_mismatches)

    if mismatches:
        for mismatch in mismatches:
            print(mismatch, file=sys.stderr)
        sys.exit(1)

    if is_design_na:
        print(
            "OK: Test Design reads 'N/A - ...', so there are no "
            "task-AC citations - nothing to check; every task is "
            "paired with a Task Details entry."
        )
        return

    print(
        f"OK: {len(rows)} Test Design rows, {checked} task-AC citations "
        f"checked; every cited AC is declared by its task, and every "
        f"task is paired with a Task Details entry."
    )


if __name__ == "__main__":
    main()

#!/usr/bin/env -S PYTHONCOERCECLOCALE=0 python3
import re
import runpy
import sys
from pathlib import Path


DESIGN_TESTS = runpy.run_path(str(Path(__file__).resolve().parent / "extract-design-tests.py"))
PLAN_SECTION = DESIGN_TESTS["PLAN_SECTION"]
PlanSectionError = DESIGN_TESTS["PlanSectionError"]
WRITE_ERROR = PLAN_SECTION["write_error"]

USAGE = "usage: extract-planned-tests-for-task.py <plan-path> <task-N>"
TASK_NUMBER = re.compile(r"[0-9]+")


def main(args):
    if args in (["-h"], ["--help"]):
        print_help()
        return 0
    if len(args) != 2:
        print(USAGE, file=sys.stderr)
        return 2

    plan_file, task_number = args
    try:
        titles = read_planned_tests(plan_file, task_number=task_number)
    except PlanSectionError as error:
        if error.message:
            WRITE_ERROR(error.message)
        return error.status

    sys.stdout.buffer.write("".join(title + "\n" for title in titles).encode("latin-1"))
    return 0


def read_planned_tests(plan_file, *, task_number):
    """Return the titles of the test leaves tagged with the
    task, in document order, or raise PlanSectionError: status 1
    for a missing task heading or a leaf with no task tag, 2 for
    a usage error or an unreadable plan."""
    if not Path(plan_file).is_file():
        raise PlanSectionError(2, f"error: plan file not found: {plan_file}")
    if not TASK_NUMBER.fullmatch(task_number):
        raise PlanSectionError(2, f"error: task-N must be a positive integer, got: {task_number}")

    body = PLAN_SECTION["read_plan_section"](plan_file, marker="###", pattern=f"^{task_number}[.]")
    if not any(body or []):
        raise PlanSectionError(1, f"error: no '### {task_number}.' task heading found in {plan_file}")

    rows = DESIGN_TESTS["read_design_rows"](plan_file)
    untagged = [row for row in rows if not row.task_tokens]
    if untagged:
        first = untagged[0]
        raise PlanSectionError(
            1,
            f'error: test leaf "{first.title}" in {first.file} under {first.acs[0]} carries no task tag',
        )
    wanted = f"T{task_number}"
    return [row.title for row in rows if wanted in row.task_tokens]


def print_help():
    print("""extract-planned-tests-for-task.py - list one task's planned test titles

Usage:
  read-plan-tasks.py planned-tests <plan-path> <task-N>
  extract-planned-tests-for-task.py <plan-path> <task-N>

Prints the title of every test leaf in the criteria's Automated tests
trees whose task tag names T<task-N>, in document order.

stdin: unused
stdout: one bare test title per line; empty when no leaf carries the
  task's tag
exit: 0 titles printed, 1 a missing task heading or a leaf with no
  task tag, 2 usage error, a task-N that is no positive integer, an
  unreadable plan, or an unclosed fence""")


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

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

# The C locale's [[:space:]] without the newline a line never holds.
BLANK = r"[ \t\v\f\r]"
TESTS_FIELD = re.compile(rf"\*\*Tests \(planned\)\*\*:{BLANK}*")
NOT_APPLICABLE = re.compile(r"n/a([^a-z]|$)")
BLOCK_END = re.compile(r"\*\*[A-Z]|### |---$")
BULLET = re.compile(rf"{BLANK}*[-*]{BLANK}+")
TRAILING_TAGS = (
    re.compile(rf"{BLANK}*\[on-demand\]{BLANK}*$"),
    re.compile(rf"{BLANK}*\[skip\]{BLANK}*$"),
)
QUOTED = re.compile(r"\".*\"|'.*'")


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
    """Return the task's planned test titles, or raise
    PlanSectionError: status 1 for a missing task heading or
    Tests (planned) field, 2 for a usage error."""
    if not Path(plan_file).is_file():
        raise PlanSectionError(2, f"error: plan file not found: {plan_file}")
    if not TASK_NUMBER.fullmatch(task_number):
        raise PlanSectionError(2, f"error: task-N must be a positive integer, got: {task_number}")

    # A missing task heading is a plan defect in either Test
    # Design form, so it is checked first.
    body = PLAN_SECTION["read_plan_section"](plan_file, marker="###", pattern=f"^{task_number}[.]")
    if not any(body or []):
        raise PlanSectionError(1, f"error: no '### {task_number}.' task heading found in {plan_file}")

    annotated_rows = read_annotated_rows(plan_file)
    if annotated_rows:
        wanted = f"T{task_number}"
        return [row.title for row in annotated_rows if wanted in row.task_tokens]

    lines = [record.decode("latin-1") for record in body]
    if not any(TESTS_FIELD.match(line) for line in lines):
        raise PlanSectionError(1, f"error: '**Tests (planned)**:' bullet missing in task {task_number}")
    return [title for title in map(clean_title, tests_block(lines)) if title]


def read_annotated_rows(plan_file):
    """The Test Design rows when any carries an AC or T token,
    else None: a plan with no annotation, or no it() row at all,
    lists its tests under each task instead."""
    try:
        rows = DESIGN_TESTS["read_design_rows"](plan_file)
    except PlanSectionError:
        return None
    is_annotated = any(row.acs or row.task_tokens for row in rows)
    return rows if is_annotated else None


def tests_block(lines):
    """Yield the lines under each "**Tests (planned)**:" field,
    up to the next bold field, "### " heading, or "---" divider.
    An inline "N/A - reason" ends the block with nothing more."""
    is_in_block = False
    for line in lines:
        field = TESTS_FIELD.match(line)
        if field:
            inline = line[field.end():]
            if NOT_APPLICABLE.match(inline.lower()):
                return
            is_in_block = True
            yield inline
        elif is_in_block and BLOCK_END.match(line):
            return
        elif is_in_block:
            yield line


def clean_title(line):
    """The bullet's text without its marker, its trailing
    [on-demand] or [skip] tag, and its surrounding quotes; empty
    for a line that is no bullet."""
    bullet = BULLET.match(line)
    if not bullet:
        return ""
    title = line[bullet.end():]
    for tag in TRAILING_TAGS:
        title = tag.sub("", title, count=1)
    return title[1:-1] if QUOTED.fullmatch(title) else title


def print_help():
    print("""extract-planned-tests-for-task.py - list one task's planned test titles

Usage:
  read-plan-tasks planned-tests <plan-path> <task-N>
  extract-planned-tests-for-task.py <plan-path> <task-N>

When any Test Design it() row carries an AC or T annotation, prints
every title whose T tokens name T<task-N>, in Test Design order.
Otherwise reads the bullets of the task's "**Tests (planned)**:"
field, without their marker, [on-demand] or [skip] tag, or quotes.

stdin: unused
stdout: one bare test title per line; empty when no title belongs
  to the task or the field reads "N/A"
exit: 0 titles printed, 1 a missing task heading or (list form) a
  missing "**Tests (planned)**:" field, 2 usage error, a task-N that
  is no positive integer, an unreadable plan, or an unclosed fence""")


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

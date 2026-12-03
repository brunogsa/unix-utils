#!/usr/bin/env -S PYTHONCOERCECLOCALE=0 python3
import re
import runpy
import sys
from pathlib import Path


PLAN_SECTION = runpy.run_path(str(Path(__file__).resolve().parent / "plan-section.py"))
PlanSectionError = PLAN_SECTION["PlanSectionError"]

USAGE = "usage: parse-task-dependencies.py <plan-file>"
TASK_BREAKDOWN_HEADING = r"^Task Breakdown[[:space:]]*$"
CANONICAL_GRAMMAR = (
    "  canonical grammar: '**Depends on**: none', or a bare '**Depends on**:' line followed by"
    " either a lone '- none' bullet or one '- Task N' bullet per dependency (never both)"
)

# The C locale's [[:space:]] without the newline a line never holds.
BLANK_CHARACTERS = " \t\v\f\r"
TASK_HEADING = re.compile(r"### ([0-9]+)\.")
DEPENDS_ON_FIELD = "**Depends on**:"
TASK_BULLET = re.compile(r"- Task [0-9]+")
TASK_LABEL = re.compile(r"Task [0-9]+")
NONE_BULLET = re.compile(r"- none[ \t\v\f\r]*$")


def main(args):
    if args in (["-h"], ["--help"]):
        print_help()
        return 0
    if len(args) != 1:
        print(USAGE, file=sys.stderr)
        return 2

    try:
        edges = read_task_edges(args[0])
    except PlanSectionError as error:
        if error.message:
            PLAN_SECTION["write_error"](error.message)
        return error.status

    rows = [f"{label}\t{deps}\n" for label, deps in edges]
    sys.stdout.buffer.write("".join(rows).encode("latin-1"))
    return 0


def read_task_edges(plan_file):
    """Return (label, comma-separated deps) per task, or raise
    PlanSectionError: status 1 for a plan finding, 2 for an
    unreadable plan."""
    body = PLAN_SECTION["read_plan_section"](
        plan_file, marker="##", pattern=TASK_BREAKDOWN_HEADING
    )
    if body is None:
        raise PlanSectionError(
            1, "error: Task Breakdown section missing: the plan has no '## Task Breakdown' heading"
        )

    tasks = parse_tasks(record.decode("latin-1") for record in body)
    ungrammatical = [task.label for task in tasks if not task.is_grammatical]
    if ungrammatical:
        raise PlanSectionError(
            1,
            f"error: unparsable **Depends on** field in: {', '.join(ungrammatical)}\n"
            + CANONICAL_GRAMMAR,
        )
    if not tasks:
        raise PlanSectionError(
            1, "error: Task Breakdown section found but no task entries could be parsed from it"
        )
    return [(task.label, ",".join(task.deps)) for task in tasks]


def parse_tasks(lines):
    # Lines before the first "### N." heading, such as a mermaid
    # diagram naming tasks, belong to no task.
    tasks = []
    for line in lines:
        heading = TASK_HEADING.match(line)
        if heading:
            tasks.append(TaskDependencies(f"Task {heading.group(1)}"))
        elif tasks:
            tasks[-1].read_line(line)
    return tasks


class TaskDependencies:
    """One task's **Depends on** field: an inline "none", or a
    bare field over a lone "- none" bullet or one "- Task N"
    bullet per dependency.

    The bullet block ends at the first line that is no bullet,
    so a blank line before the bullets leaves the field empty.
    Any other shape is ungrammatical, because reading it as
    dependency-free would pass a graph nobody checked.
    """

    def __init__(self, label):
        self.label = label
        self.deps = []
        self.has_field = False
        self.is_inline_none = False
        self.has_inline_dependencies = False
        self.none_bullets = 0
        self.is_reading_bullets = False

    def read_line(self, line):
        if line.startswith(DEPENDS_ON_FIELD):
            self.read_field(line[len(DEPENDS_ON_FIELD):].strip(BLANK_CHARACTERS))
        elif self.is_reading_bullets:
            self.read_bullet(line)

    def read_field(self, trailer):
        self.has_field = True
        self.is_reading_bullets = trailer == ""
        if trailer == "none":
            self.is_inline_none = True
        elif trailer:
            self.has_inline_dependencies = True

    def read_bullet(self, line):
        label = TASK_LABEL.search(line) if TASK_BULLET.match(line) else None
        if label:
            self.deps.append(label.group())
        elif NONE_BULLET.match(line):
            self.none_bullets += 1
        else:
            self.is_reading_bullets = False

    @property
    def is_grammatical(self):
        if self.has_inline_dependencies or self.none_bullets > 1:
            return False
        if self.none_bullets == 1:
            return not self.deps
        return not self.has_field or self.is_inline_none or bool(self.deps)


def print_help():
    print("""parse-task-dependencies.py - list each task's dependencies

Usage:
  read-plan-tasks task-dependencies <plan-file>
  parse-task-dependencies.py <plan-file>

Reads the "## Task Breakdown" section's "### N." task headings and
their **Depends on** field: an inline "none", or a bare field over
either a lone "- none" bullet or one "- Task N" bullet per dependency.

stdin: unused
stdout: one line per task, as Task N TAB <comma-separated Task labels>
exit: 0 edges printed, 1 a missing section, no task entry, or an
  unparsable **Depends on** field, 2 usage error, unreadable plan,
  or an unclosed code fence""")


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

#!/usr/bin/env -S PYTHONCOERCECLOCALE=0 python3
import runpy
import sys
from pathlib import Path


SCRIPT_DIR = Path(__file__).resolve().parent
TASK_DEPENDENCIES = runpy.run_path(str(SCRIPT_DIR / "parse-task-dependencies.py"))
DAG_CHECK = runpy.run_path(str(SCRIPT_DIR / "dag-check-helper.py"))
PlanSectionError = TASK_DEPENDENCIES["PlanSectionError"]

USAGE = "usage: check-tasks-dag.py <plan-file>"


def main(args):
    if args in (["-h"], ["--help"]):
        print_help()
        return 0
    if len(args) != 1:
        print(USAGE, file=sys.stderr)
        return 2

    try:
        edges = TASK_DEPENDENCIES["read_task_edges"](args[0])
    except PlanSectionError as error:
        if error.message:
            TASK_DEPENDENCIES["PLAN_SECTION"]["write_error"](error.message)
        return error.status

    return DAG_CHECK["check_dag"](edges, kind="task")


def print_help():
    print("""check-tasks-dag.py - check a plan's Task Breakdown dependency graph

Usage:
  read-plan-tasks.py validate-tasks <plan-file>
  check-tasks-dag.py <plan-file>

Reports duplicate task labels, a dependency naming an absent task,
and dependency cycles, after parse-task-dependencies.py reads the
**Depends on** fields.

stdin: unused
stdout: the OK summary
stderr: every failure found
exit: 0 valid, 1 a check failed or the Task Breakdown is unparsable,
  2 usage error, unreadable plan, or an unclosed code fence""")


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

#!/usr/bin/env -S PYTHONCOERCECLOCALE=0 python3
import runpy
import sys
from pathlib import Path


PR_BREAKDOWN = runpy.run_path(str(Path(__file__).resolve().parent / "parse-pr-breakdown.py"))
PlanSectionError = PR_BREAKDOWN["PlanSectionError"]
WRITE_ERROR = PR_BREAKDOWN["PLAN_SECTION"]["write_error"]

READ_TASK_LIST = PR_BREAKDOWN["read_task_list"]
USAGE ="usage: get-pr-tasks.py <plan-file> <PR-N>"


def main(args):
    if args in (["-h"], ["--help"]):
        print_help()
        return 0
    if len(args) != 2:
        print(USAGE, file=sys.stderr)
        return 2

    plan_file, pr_label = args
    try:
        entry = PR_BREAKDOWN["read_entries_by_label"](plan_file, pr_label=pr_label)[pr_label]
    except PlanSectionError as error:
        if error.message:
            WRITE_ERROR(error.message)
        return error.status
    if not entry.tasks:
        WRITE_ERROR(f"error: PR-N entry found but its Tasks: clause could not be parsed: {pr_label}")
        return 2

    sys.stdout.buffer.write((READ_TASK_LIST(entry.tasks) + "\n").encode("latin-1"))
    return 0


def print_help():
    print("""get-pr-tasks.py - print the task ids a PR Breakdown entry lists

Usage:
  read-plan-tasks.py pr-tasks <plan-file> <PR-N>
  get-pr-tasks.py <plan-file> <PR-N>

Prints the entry's "Tasks:" clause as the comma-separated list
implement takes as its <task-ids> argument; a clause written as
[Task <n>] shortcut links prints as their task numbers.

stdin: unused
stdout: the task-id list
exit: 0 found, 1 PR-N label not in the PR Breakdown, 2 usage error,
  unreadable plan, or an unparsable section or Tasks clause""")


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

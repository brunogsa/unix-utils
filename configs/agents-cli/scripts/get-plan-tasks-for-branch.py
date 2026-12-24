#!/usr/bin/env python3
# get-plan-tasks-for-branch.py - print the plan task ids one
#   branch's PR ships, for quality-gate's --tasks.
#
# Usage:
#   get-plan-tasks-for-branch.py <plan-path> <branch>
#
# stdin: none.
#
# stdout: the task ids of the "## PR Breakdown" entry whose
#   **Branch**: line equals <branch>, comma-separated with no
#   spaces (e.g. 10,11).
#
#   Empty when no entry names the branch or the plan has no
#   PR breakdown.
#
# exit: 0 success, 1 unreadable plan, branch named by 2+
#   entries, or the matching entry lists no task ids
import argparse
import re
import runpy
import sys
from pathlib import Path

SCRIPT_NAME = "get-plan-tasks-for-branch.py"

PR_BREAKDOWN = runpy.run_path(str(Path(__file__).parent / "plan_tasks" / "parse-pr-breakdown.py"))
BARE_BRANCH = re.compile(r"^\*\*Branch\*\*:\s*([^\s`]+)\s*$")


def fail(message):
    print(f"{SCRIPT_NAME}: {message}", file=sys.stderr)
    sys.exit(1)


def list_pr_entries(plan):
    try:
        section = PR_BREAKDOWN["PLAN_SECTION"]["read_plan_section"](
            plan, marker="##", pattern=PR_BREAKDOWN["PR_BREAKDOWN_HEADING"]
        )
        lines = [BARE_BRANCH.sub(r"**Branch**: `\1`", row.decode("utf-8")) for row in section or []]
        rows = PR_BREAKDOWN["label_rows"](lines, first_line=1)
        entries = PR_BREAKDOWN["parse_entries"](rows)
    except PR_BREAKDOWN["PlanSectionError"] as error:
        fail(error.message or f"cannot read {plan}")
    except UnicodeDecodeError as error:
        fail(f"cannot read {plan}: {error}")
    titles = [line.removeprefix("### ").strip() for _, line, label in rows if label]
    return [
        {
            "title": title,
            "branch": entry.branch or None,
            "tasks": PR_BREAKDOWN["read_task_list"](entry.tasks),
        }
        for title, entry in zip(titles, entries, strict=True)
    ]


def get_task_ids(entry):
    task_ids = [task_id.strip() for task_id in (entry["tasks"] or "").split(",")]
    return task_ids if all(task_id.isdecimal() for task_id in task_ids) else []


def main():
    parser = argparse.ArgumentParser(
        description="Print the comma-separated task ids of the plan's "
        "PR Breakdown entry for a branch; empty when none names it."
    )
    parser.add_argument("plan", help="path to a plan_<slug>.md")
    parser.add_argument("branch", help="branch name, matched exactly")
    arguments = parser.parse_args()

    entries = list_pr_entries(arguments.plan)
    matching_entries = [e for e in entries if e["branch"] == arguments.branch]
    if not matching_entries:
        return
    if len(matching_entries) > 1:
        titles = "; ".join(e["title"] for e in matching_entries)
        fail(f"branch {arguments.branch} must name one PR entry; named by: {titles}")
    entry = matching_entries[0]
    task_ids = get_task_ids(entry)
    if not task_ids:
        fail(f"PR entry '{entry['title']}' must list task ids on a **Tasks**: line")
    print(",".join(task_ids))


if __name__ == "__main__":
    main()

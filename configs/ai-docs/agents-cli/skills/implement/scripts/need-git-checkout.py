#!/usr/bin/env -S PYTHONCOERCECLOCALE=0 python3
import runpy
import sys
from pathlib import Path


PLAN_TASKS = Path(__file__).resolve().parents[3] / "scripts" / "plan_tasks"
PR_BREAKDOWN = runpy.run_path(str(PLAN_TASKS / "parse-pr-breakdown.py"))
PlanSectionError = PR_BREAKDOWN["PlanSectionError"]
WRITE_ERROR = PR_BREAKDOWN["PLAN_SECTION"]["write_error"]

USAGE = "usage: need-git-checkout.py <plan-file> <PR-N>"
BLANK_CHARACTERS = " \t\v\f\r"


def main(args):
    if args in (["-h"], ["--help"]):
        print_help()
        return 0
    if len(args) != 2:
        print(USAGE, file=sys.stderr)
        return 2

    plan_file, pr_label = args
    if not Path(plan_file).is_file():
        WRITE_ERROR(f"error: plan file not found: {plan_file}")
        return 2
    try:
        entries_by_label = PR_BREAKDOWN["read_entries_by_label"](plan_file, pr_label=pr_label)
    except PlanSectionError as error:
        if error.message:
            WRITE_ERROR(error.message)
        return error.status

    entries = entries_by_label.values()
    print("yes" if needs_checkout(entries_by_label[pr_label], entries=entries) else "no")
    return 0


def needs_checkout(entry, *, entries):
    """Only the first PR run in a worktree, when it is a DAG
    root, works on the branch already checked out: implement
    records a Branch clause on each PR it pushes, so any such
    clause means an earlier PR already ran here."""
    if entry.deps:
        return True
    return any(other.branch.strip(BLANK_CHARACTERS) for other in entries)


def print_help():
    print("""need-git-checkout.py - tell implement whether a PR needs its own branch

Usage:
  need-git-checkout.py <plan-file> <PR-N>

Prints "no" only when PR-N's entry reads "Depends on: none" and no PR
Breakdown entry carries a "Branch: `<name>`" clause yet. Prints "yes"
for a PR with any parent, or once any PR has recorded its branch.

stdin: unused
stdout: "yes" or "no"
exit: 0 answer printed, 1 PR-N not in the PR Breakdown, 2 usage error,
  missing plan, or an unparsable PR Breakdown""")


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

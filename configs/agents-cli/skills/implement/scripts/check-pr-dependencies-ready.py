#!/usr/bin/env -S PYTHONCOERCECLOCALE=0 python3
import re
import runpy
import subprocess
import sys
from pathlib import Path


PLAN_TASKS = Path(__file__).resolve().parents[3] / "scripts" / "plan_tasks"
PR_BREAKDOWN = runpy.run_path(str(PLAN_TASKS / "parse-pr-breakdown.py"))
PLAN_SECTION = PR_BREAKDOWN["PLAN_SECTION"]
PlanSectionError = PR_BREAKDOWN["PlanSectionError"]
WRITE_ERROR = PLAN_SECTION["write_error"]

USAGE = """usage: check-pr-dependencies-ready.py <plan-file> <PR-N> <worktree-path>
       check-pr-dependencies-ready.py --tasks <plan-file> <task-ids>"""
TASK_BREAKDOWN_HEADING = r"^Task Breakdown[[:space:]]*$"
TASK_HEADING = re.compile(r"### (?P<id>[0-9]+)\.")
TASK_STATUS = re.compile(r"\s*\[(?P<status>[^]]+)\]")
BLANK_CHARACTERS = " \t\v\f\r"


def main(args):
    if args in (["-h"], ["--help"]):
        print_help()
        return 0
    if len(args) != 3:
        print(USAGE, file=sys.stderr)
        return 2

    try:
        if args[0] == "--tasks":
            return check_unit_tasks(args[1], args[2])
        plan_file, pr_label, worktree = args
        check_paths(plan_file, worktree=worktree)
        entries_by_label = PR_BREAKDOWN["read_entries_by_label"](plan_file, pr_label=pr_label)
    except PlanSectionError as error:
        if error.message:
            WRITE_ERROR(error.message)
        return error.status

    entry = entries_by_label[pr_label]
    parent_labels = split_list(entry.deps)
    statuses = read_task_statuses(plan_file)
    check = ParentCheck(pr_label=pr_label, worktree=worktree, statuses=statuses)
    check.diagnostics.extend(check.outstanding_tasks(pr_label, task_ids=entry.gates))
    if check.diagnostics:
        WRITE_ERROR("\n".join(check.diagnostics))
        return 1
    if not parent_labels:
        print(f"OK: {pr_label} has no parents (DAG root).")
        return 0

    for parent_label in parent_labels:
        check.check_parent(entries_by_label.get(parent_label), label=parent_label)
    if check.diagnostics:
        WRITE_ERROR("\n".join(check.diagnostics))
        return 1
    return check_no_stray_commits(pr_label=pr_label, worktree=worktree, parent_branches=check.parent_branches)


def check_unit_tasks(plan_file, task_ids):
    selected = set(split_list(task_ids))
    if not selected or not all(task.isdecimal() for task in selected):
        raise PlanSectionError(2, USAGE)
    reader = runpy.run_path(str(PLAN_TASKS / "parse-task-dependencies.py"))
    try:
        edges = dict(reader["read_task_edges"](plan_file))
    except reader["PlanSectionError"] as error:
        raise PlanSectionError(error.status, error.message) from None
    statuses = read_task_statuses(plan_file)
    required = set()
    for task in selected:
        label = f"Task {task}"
        if label not in edges or task not in statuses:
            raise PlanSectionError(1, f"error: {label} was not found in the Task Breakdown")
        required.update(parent.removeprefix("Task ") for parent in split_list(edges[label]))
    required.difference_update(selected)
    for entry in PR_BREAKDOWN["read_pr_breakdown"](plan_file).entries:
        tasks = PR_BREAKDOWN["read_task_list"](entry.tasks)
        if selected.intersection(split_list(tasks)):
            required.update(split_list(entry.gates))
    pending = [task for task in sorted(required, key=int) if statuses.get(task) != "Done"]
    if pending:
        raise PlanSectionError(1, "error: expected [Done] for " + ", ".join(f"Task {n}" for n in pending))
    print("OK: outside task dependencies and PR gates are Done.")
    return 0


def check_paths(plan_file, *, worktree):
    if not Path(plan_file).is_file():
        raise PlanSectionError(2, f"error: plan file not found: {plan_file}")
    if not Path(worktree).is_dir():
        raise PlanSectionError(2, f"error: worktree path not found: {worktree}")


def split_list(text):
    items = (item.strip(BLANK_CHARACTERS) for item in text.split(","))
    return [item for item in items if item]


def read_task_statuses(plan_file):
    """Map each Task Breakdown "### N." heading's id to its
    "[status]" marker, "" for a heading with none. A heading
    quoted inside a fence is sample markup, never a task."""
    body = PLAN_SECTION["read_plan_section"](plan_file, marker="##", pattern=TASK_BREAKDOWN_HEADING)
    statuses = {}
    lines = [record.decode("latin-1") for record in body or []]
    for _, line in PR_BREAKDOWN["unfenced_rows"](enumerate(lines)):
        heading = TASK_HEADING.match(line)
        if heading:
            status = TASK_STATUS.match(line, heading.end())
            statuses.setdefault(heading.group("id"), status.group("status") if status else "")
    return statuses


class ParentCheck:
    """The diagnostics of every parent PR not yet safe to build
    on, and the recorded branch of each parent that pushed."""

    def __init__(self, *, pr_label, worktree, statuses):
        self.pr_label = pr_label
        self.worktree = worktree
        self.statuses = statuses
        self.diagnostics = []
        self.parent_branches = []

    def check_parent(self, entry, *, label):
        if entry is None:
            self.diagnostics.append(
                f"error: {self.pr_label} depends on {label}, which was not found in the PR Breakdown"
                " (dangling dependency)"
            )
            return
        self.diagnostics.extend(self.outstanding_tasks(entry.label, task_ids=entry.tasks))
        if not entry.branch:
            self.diagnostics.append(
                f"error: {label} has no Branch: clause on its PR Breakdown line"
                " (never pushed, so ancestry cannot be verified)"
            )
            return
        self.parent_branches.append(entry.branch)
        if not self.is_ancestor_of_head(entry.branch):
            self.diagnostics.append(
                f"error: worktree HEAD does not descend from {label}'s recorded branch: {entry.branch}"
            )

    def outstanding_tasks(self, label, *, task_ids):
        for task_id in split_list(task_ids):
            status = self.statuses.get(task_id)
            if status is None:
                yield f"error: {label}'s Task {task_id} was not found in the Task Breakdown"
            elif status != "Done":
                yield f"error: {label} has an outstanding task: Task {task_id} (status: {status or 'none'})"

    def is_ancestor_of_head(self, branch):
        ancestry = subprocess.run(
            ["git", "-C", self.worktree, "merge-base", "--is-ancestor", branch, "HEAD"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        return ancestry.returncode == 0


def check_no_stray_commits(*, pr_label, worktree, parent_branches):
    """Every parent descending into HEAD does not mean HEAD
    holds only their commits: HEAD left on a sibling PR's tip
    would carry that sibling into the new branch. Merge commits
    are left out, so a diamond PR's merges of its parents
    pass."""
    listing = subprocess.run(
        ["git", "-C", worktree, "log", "--no-merges", "--format=%h %s", "HEAD", "--not", *parent_branches],
        stdout=subprocess.PIPE,
    )
    branches = " ".join(parent_branches)
    if listing.returncode != 0:
        WRITE_ERROR(
            f"error: could not list the commits HEAD carries beyond {pr_label}'s parent branches: {branches}"
        )
        return 1

    stray_commits = listing.stdout.decode("latin-1").splitlines()
    if stray_commits:
        WRITE_ERROR(
            "\n".join(
                [
                    f"error: worktree HEAD carries {len(stray_commits)} commit(s) from none of"
                    f" {pr_label}'s parent branches ({branches}):",
                    *(f"  {commit}" for commit in stray_commits),
                    f"Branch {pr_label} from its parent's branch explicitly, e.g. git checkout -b"
                    f" <pr_branch> {parent_branches[0]}, then re-run this guard.",
                ]
            )
        )
        return 1

    print(
        f"OK: every parent of {pr_label} is Done and an ancestor of HEAD,"
        " and HEAD carries no commit from outside them."
    )
    return 0


def print_help():
    print("""check-pr-dependencies-ready.py - check a PR's parents before branching it

Usage:
  check-pr-dependencies-ready.py <plan-file> <PR-N> <worktree-path>
  check-pr-dependencies-ready.py --tasks <plan-file> <task-ids>

Use --tasks with comma-separated IDs before each unit, including
resumes. Checks [Done] for dependencies outside the unit and
linked PR gates without inspecting Git history.

Use the first form only for a fresh branch. Check linked gate tasks.
For every PR-M in PR-N's dependencies, checks that every task in
PR-M's "Tasks:" list carries a "[Done]" marker in the Task Breakdown,
and that the branch PR-M's "Branch: `<name>`" clause records is an
ancestor of the worktree's HEAD. Then checks that HEAD carries no
non-merge commit outside every parent's branch.

stdin: unused
stdout: one "OK: ..." line when PR-N is ready
stderr: one diagnostic per outstanding task, missing branch, ancestry
  mismatch, or stray commit
exit: 0 ready, 1 PR-N not in the PR Breakdown or a parent not ready,
  2 usage error, a missing plan or worktree, an unparsable PR
  Breakdown, or an unclosed code fence""")


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

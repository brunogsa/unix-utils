#!/usr/bin/env python3
"""check-pr-task-projection.py - self-review validator: the Task
Breakdown's dependency graph, projected onto the PR Breakdown's
partition, respects PR order.

Usage:
  check-pr-task-projection.py <plan-file>

check-tasks-dag.py validates the Task Breakdown's own graph.
check-pr-dag.py validates the PR Breakdown's own graph.
Neither validates the PROJECTION of one onto the other, so a
plan can pass both individually while still being wrong: a
task in an early PR can depend on a task that lives in a
later PR the early PR never lists as a dependency.
/implement's dispatch rule then treats that missing id as
"belongs to an earlier PR, already satisfied" and silently
dispatches the task before its real prerequisite has run.

Extracts "## Task Breakdown" and "## PR Breakdown" via
plan-section.py (never a per-line regex - PR Breakdown
entries wrap across physical lines, and a line-oriented
read silently drops the wrapped clause).
A "### N. [Clarify] ..." task settles a question only an
outside party can answer. A "### N. [Gate] ..." task is a
no-code check (a Stage proof, a read-only query, a prod
check) a PR names under its **Gates**:. Neither makes a
commit. A "### N. [Direct] ..." task commits straight to a
branch, outside any PR. So all three sit outside the PR
partition, and a dependency on any of them is satisfied
outside the PR graph. A plan-status marker may precede the
tag ("### N. [Done][Direct] ...").

Detects, each with its own diagnostic:
  - a task id claimed by no PR (a [Clarify], [Gate] or
    [Direct] task is exempt);
  - a task id claimed by more than one PR;
  - a PR entry naming a task id the Task Breakdown does not
    define;
  - a PR entry naming a [Clarify], [Gate] or [Direct] task;
  - a task whose dependency lives in a PR that is neither
    the same PR nor a transitive ancestor of it in the PR
    graph (the cross-level violation - subsumes both a
    cross-level cycle and the silent early-PR-assumption
    defect above). A dependency on a [Clarify], [Gate] or
    [Direct] task is never one.

Exit codes:
  0 - PR Breakdown is absent, reads "Single PR.", or every
      task's dependency projection onto the PR partition is
      consistent.
  1 - one of the five defects above was found, a task's
      "Depends on" field is written in none of the canonical
      shapes, or the Task Breakdown has no task entries
      (diagnostics on stderr).
  2 - usage error (wrong arg count, plan file missing, or a
      breakdown section carries real entries that could not
      be parsed).
"""
import re
import runpy
import subprocess
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
PLAN_SECTION = SCRIPT_DIR / "plan-section.py"
TASK_DEPENDENCIES = runpy.run_path(str(SCRIPT_DIR / "parse-task-dependencies.py"))
PlanSectionError = TASK_DEPENDENCIES["PlanSectionError"]

PR_HEADING_SPLIT_RE = re.compile(r"^###[ \t]+[^\n]*?PR-(\d+)", re.M)
PR_BOLD_SPAN_SPLIT_RE = re.compile(r"\*\*[^*]*PR-(\d+)[^*]*\*\*")

# A field ends at the next period or the line break, whichever
# comes first: the heading grammar gives each field its own
# line, while the older one-line grammar separates them with
# periods.
TASKS_FIELD_RE = re.compile(r"\*?\*?Tasks\*?\*?:\s*(?P<tasks>[^.\n]*)")
DEPENDS_FIELD_RE = re.compile(r"\*?\*?Depends on\*?\*?:\s*(?P<deps>[^.\n]*)")

# A plan-status marker ([Done], [Doing], ...) may sit
# between the task number and the tag.
NO_CODE_HEADING_RE = re.compile(
    r"^###[ \t]+(\d+)\.[ \t]*"
    r"(?:\[(?:Doing|Done|Blocked|Deferred|Dropped)\][ \t]*)?"
    r"\[(Clarify|Gate|Direct)\]",
    re.M,
)
NO_CODE_TAG_REASONS = {
    "Clarify": "has no commit and belongs to no PR",
    "Gate": "has no commit and belongs to no PR",
    "Direct": "lands its commits outside any PR",
}


def extract_section(plan_file: Path, heading_pattern: str) -> str:
    """Return one "##"-depth section's body via the shared
    extractor, so trailing "---" divider trimming stays in
    one place."""
    try:
        result = subprocess.run(
            [str(PLAN_SECTION), str(plan_file), "##", heading_pattern],
            capture_output=True,
            text=True,
            check=True,
        )
    except (OSError, subprocess.CalledProcessError) as exc:
        print(f"error: failed to extract plan section: {exc}", file=sys.stderr)
        sys.exit(2)
    return result.stdout


def parse_pr_entries(section: str):
    """Return (pr_tasks, pr_deps): PR-id -> claimed task ids,
    and PR-id -> the PR ids it depends on."""
    split_re = (
        PR_HEADING_SPLIT_RE
        if PR_HEADING_SPLIT_RE.search(section)
        else PR_BOLD_SPAN_SPLIT_RE
    )
    chunks = split_re.split(section)
    pr_tasks: dict[str, list[str]] = {}
    pr_deps: dict[str, list[str]] = {}
    for pid, body in zip(chunks[1::2], chunks[2::2]):
        # First occurrence wins: past its fields, an entry runs
        # into free prose that may name a task or a PR without
        # claiming it.
        tasks_match = TASKS_FIELD_RE.search(body)
        deps_match = DEPENDS_FIELD_RE.search(body)
        pr_tasks[pid] = re.findall(r"\d+", tasks_match.group("tasks")) if tasks_match else []
        pr_deps[pid] = re.findall(r"PR-(\d+)", deps_match.group("deps")) if deps_match else []
    return pr_tasks, pr_deps


def parse_task_entries(plan_file: Path) -> dict[str, list[str]]:
    """Return task id -> the task ids it depends on, read via
    parse-task-dependencies.py, the one **Depends on**
    parser. Any failure there ends this script with the
    parser's own exit code and diagnostic: 1 for a plan
    defect, 2 for a usage error."""
    try:
        edges = TASK_DEPENDENCIES["read_task_edges"](plan_file)
    except PlanSectionError as error:
        if error.message:
            TASK_DEPENDENCIES["PLAN_SECTION"]["write_error"](error.message)
        sys.exit(error.status)
    task_deps: dict[str, list[str]] = {}
    for label, deps in edges:
        task_deps[label.removeprefix("Task ")] = [
            dep.removeprefix("Task ") for dep in deps.split(",") if dep
        ]
    return task_deps


def get_ancestor_prs(pid: str, pr_deps: dict[str, list[str]]) -> set[str]:
    """Return every PR reachable by following "Depends on"
    edges from pid, cycle-safe via the visited set (a genuine
    PR-graph cycle is check-pr-dag.py's own diagnostic, not
    this script's)."""
    seen: set[str] = set()
    stack = list(pr_deps.get(pid, []))
    while stack:
        candidate = stack.pop()
        if candidate not in seen:
            seen.add(candidate)
            stack.extend(pr_deps.get(candidate, []))
    return seen


def parse_no_code_task_tags(plan_file: Path) -> dict[str, str]:
    """Return task id -> tag ("Clarify", "Gate" or "Direct") for
    every task headed "### N. [<tag>] ...", a plan-status marker
    allowed before the tag. None of them commits inside a PR, so
    all three sit outside the PR partition."""
    task_section = extract_section(plan_file, "^Task Breakdown[[:space:]]*$")
    return dict(NO_CODE_HEADING_RE.findall(task_section))


def collect_task_claims(pr_tasks):
    owning_prs: dict[str, list[str]] = {}
    for pid, task_ids in pr_tasks.items():
        for tid in task_ids:
            owning_prs.setdefault(tid, []).append(pid)

    return owning_prs


def resolve_task_owners(task_deps, owning_prs, no_code_tags):
    problems: list[str] = []
    owner: dict[str, str] = {}
    for tid in sorted(owning_prs, key=int):
        prs = owning_prs[tid]
        tag = no_code_tags.get(tid)
        if tag is not None:
            reason = NO_CODE_TAG_REASONS[tag]
            problems.extend(
                f"PR-{pid} Tasks: list names Task {tid}, a [{tag}] "
                f"task - a {tag.lower()} task {reason}"
                for pid in sorted(prs, key=int)
            )
            continue
        if tid not in task_deps:
            problems.extend(
                f"PR-{pid} Tasks: list names Task {tid}, which the "
                "Task Breakdown does not define"
                for pid in sorted(prs, key=int)
            )
            continue
        if len(prs) > 1:
            labels = ", ".join(f"PR-{p}" for p in sorted(prs, key=int))
            problems.append(
                f"Task {tid} is claimed by more than one PR: {labels}"
            )
            continue
        owner[tid] = prs[0]
    return owner, problems


def cross_pr_dependency_problems(task_deps, owner, pr_deps):
    problems: list[str] = []
    for tid in sorted(owner, key=int):
        home_pid = owner[tid]
        allowed = get_ancestor_prs(home_pid, pr_deps) | {home_pid}
        for dep_tid in task_deps.get(tid, []):
            dep_home = owner.get(dep_tid)
            if dep_home is None or dep_home in allowed:
                continue
            problems.append(
                f"Task {tid} in PR-{home_pid} depends on Task {dep_tid}, "
                f"which lives in PR-{dep_home} - PR-{dep_home} is neither "
                f"PR-{home_pid} nor an ancestor of it in the PR graph"
            )

    return problems


def find_projection_problems(task_deps, pr_tasks, pr_deps, no_code_tags) -> list[str]:
    """Return one diagnostic string per defect found, in a
    fixed category order (unowned,
    no-code-in-PR/duplicate/undefined, cross-level) with ids
    sorted numerically within each category for deterministic
    output. A [Clarify], [Gate] or [Direct] task is never
    unowned, and a dependency on one is satisfied outside the
    PR graph."""
    owning_prs = collect_task_claims(pr_tasks)
    unowned = sorted(set(task_deps) - set(owning_prs) - set(no_code_tags), key=int)
    problems = [
        f"Task {tid} is defined in the Task Breakdown but claimed by no PR"
        for tid in unowned
    ]
    owner, claim_problems = resolve_task_owners(
        task_deps=task_deps, owning_prs=owning_prs, no_code_tags=no_code_tags
    )
    problems.extend(claim_problems)
    problems.extend(
        cross_pr_dependency_problems(task_deps=task_deps, owner=owner, pr_deps=pr_deps)
    )
    return problems


def print_help():
    print("""check-pr-task-projection.py - check the Task Breakdown's dependencies against the PR order

Usage:
  read-plan-tasks.py validate-projection <plan-file>
  check-pr-task-projection.py <plan-file>

Reports a task claimed by no PR or by several, a PR naming an
undefined task, a PR naming a [Clarify], [Gate] or [Direct]
task, and a task depending on a task in a PR that is neither
its own PR nor an ancestor of it.
A [Clarify], [Gate] or [Direct] task sits outside the PR
partition, so no PR may claim it and it needs no PR.

stdin: unused
stdout: the OK summary
stderr: every defect found
exit: 0 consistent, or the PR Breakdown is absent or reads
  "Single PR."; 1 a defect found or the Task Breakdown is
  unparsable; 2 usage error, unreadable plan, or an unparsable
  PR Breakdown""")


def main() -> int:
    if sys.argv[1:] in (["-h"], ["--help"]):
        print_help()
        return 0
    if len(sys.argv) != 2:
        print(f"usage: {Path(sys.argv[0]).name} <plan-file>", file=sys.stderr)
        return 2

    plan_file = Path(sys.argv[1])
    if not plan_file.is_file():
        print(f"error: plan file not found: {plan_file}", file=sys.stderr)
        return 2

    pr_section = extract_section(plan_file, "^PR Breakdown[[:space:]]*$")
    trimmed = pr_section.strip()

    if not trimmed:
        print("OK: PR Breakdown has nothing to validate (section absent).")
        return 0
    if trimmed == "Single PR.":
        print("OK: PR Breakdown has nothing to validate (reads 'Single PR.').")
        return 0

    pr_tasks, pr_deps = parse_pr_entries(pr_section)
    if not pr_tasks:
        print(
            "error: PR Breakdown section found but no PR-N entries "
            "could be parsed from it",
            file=sys.stderr,
        )
        return 2

    task_deps = parse_task_entries(plan_file)

    no_code_tags = parse_no_code_task_tags(plan_file)
    problems = find_projection_problems(task_deps, pr_tasks, pr_deps, no_code_tags)
    if problems:
        print(
            "FAIL (task-to-PR projection): the task graph, projected "
            "onto the PR partition, is inconsistent:",
            file=sys.stderr,
        )
        for problem in problems:
            print(f"  - {problem}", file=sys.stderr)
        return 1

    print(
        f"OK: {len(task_deps)} task(s) across {len(pr_tasks)} PR(s), "
        "projection is consistent (no unowned, duplicate, undefined, "
        "or cross-level task)."
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())

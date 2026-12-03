#!/usr/bin/env -S PYTHONCOERCECLOCALE=0 python3
import runpy
import sys
from collections import Counter
from pathlib import Path


PLAN_TASKS = Path(__file__).resolve().parents[3] / "scripts" / "plan_tasks"
TASK_DEPENDENCIES = runpy.run_path(str(PLAN_TASKS / "parse-task-dependencies.py"))
PlanSectionError = TASK_DEPENDENCIES["PlanSectionError"]
WRITE_ERROR = TASK_DEPENDENCIES["PLAN_SECTION"]["write_error"]

ORDER_USAGE = "usage: resolve-task-order.py <plan-file> <task-ids>"
VERIFY_USAGE = "usage: resolve-task-order.py --verify <plan-file> <task-ids> <candidate-order>"
TASK_PREFIX = "Task "


def main(args):
    if args in (["-h"], ["--help"]):
        print_help()
        return 0
    is_verify = args[:1] == ["--verify"]
    operands = args[1:] if is_verify else args
    if len(operands) != (3 if is_verify else 2):
        print(VERIFY_USAGE if is_verify else ORDER_USAGE, file=sys.stderr)
        return 2

    plan_file, task_ids = operands[:2]
    candidate = split_ids(operands[2]) if is_verify else None
    try:
        parents = read_in_set_parents(plan_file, task_ids=task_ids, candidate=candidate)
    except PlanSectionError as error:
        if error.message:
            WRITE_ERROR(error.message)
        return error.status

    joins = find_joins(parents)
    if joins:
        WRITE_ERROR("\n".join(joins))
        return 1
    if is_verify:
        return verify_order(parents, candidate=candidate)

    order = topological_order(parents)
    if len(order) < len(parents):
        WRITE_ERROR(
            "error: topological sort could not place every requested task (unexpected residual dependency)"
        )
        return 2
    print(", ".join(order))
    return 0


def split_ids(text):
    """The ids of a "N, N" list in their given order, repeats
    kept; a missing space after a comma is tolerated."""
    items = (item.strip(" \t") for item in text.split(","))
    return [item for item in items if item]


def read_in_set_parents(plan_file, *, task_ids, candidate):
    """Map each requested task id, in Task Breakdown order, to
    its parents inside the requested set, or raise
    PlanSectionError with status 2 for any plan or id problem.

    A parent outside the set belongs to an earlier, already
    merged unit, so it can never form a join in this stack.
    """
    if not Path(plan_file).is_file():
        raise PlanSectionError(2, f"error: plan file not found: {plan_file}")
    try:
        edges = TASK_DEPENDENCIES["read_task_edges"](plan_file)
    except PlanSectionError as error:
        # This script's own exit 1 means a join, so a plan
        # finding must not pass the parser's 1 through.
        raise PlanSectionError(2, error.message) from None

    requested = sorted(set(split_ids(task_ids)))
    labels = {label.removeprefix(TASK_PREFIX) for label, _ in edges}
    unknown_ids = sorted(set(requested + (candidate or [])) - labels)
    if unknown_ids:
        raise PlanSectionError(
            2, "\n".join(["error: task id(s) not found in the Task Breakdown:", *bullets(unknown_ids)])
        )
    problems = permutation_problems(requested, candidate=candidate) if candidate is not None else []
    if problems:
        raise PlanSectionError(2, "\n".join(problems))

    requested_labels = {TASK_PREFIX + task_id for task_id in requested}
    return {
        label.removeprefix(TASK_PREFIX): [
            dep.removeprefix(TASK_PREFIX) for dep in split_ids(deps) if dep in requested_labels
        ]
        for label, deps in edges
        if label in requested_labels
    }


def bullets(task_ids):
    return [f"  - {task_id}" for task_id in task_ids]


def permutation_problems(requested, *, candidate):
    """The candidate must list every requested id exactly once;
    an id of another PR's stack is out of scope and never named."""
    duplicates = sorted(task_id for task_id, count in Counter(candidate).items() if count > 1)
    omitted = sorted(set(requested) - set(candidate))
    problems = []
    if duplicates:
        problems += ["error: task id(s) appear more than once in the candidate order:", *bullets(duplicates)]
    if omitted:
        problems += [
            "error: task id(s) from the requested task set are missing from the candidate order:",
            *bullets(omitted),
        ]
    return problems


def find_joins(parents):
    """A stack layer has exactly one parent, so a task with two
    or more in-set parents cannot ship as one linear stack."""
    joins = sorted((int(task_id), deps) for task_id, deps in parents.items() if len(deps) >= 2)
    return [
        f"error: task {task_id} depends on {len(deps)} in-set tasks ({', '.join(deps)})"
        " - a stack layer can have only one parent"
        for task_id, deps in joins
    ]


def verify_order(parents, *, candidate):
    positions = {task_id: position for position, task_id in enumerate(candidate)}
    violations = sorted(
        (int(task_id), deps[0])
        for task_id, deps in parents.items()
        if deps and positions[deps[0]] > positions[task_id]
    )
    if not violations:
        return 0
    WRITE_ERROR(
        "\n".join(
            f"error: task {task_id} is ordered before its dependency task {parent}"
            for task_id, parent in violations
        )
    )
    return 1


def topological_order(parents):
    """Kahn's algorithm, placing the lowest ready id first so
    the order is deterministic; a dependency cycle leaves its
    tasks out."""
    waiting = {task_id: set(deps) for task_id, deps in parents.items()}
    order = []
    while waiting:
        ready = [task_id for task_id, deps in waiting.items() if not deps]
        if not ready:
            break
        best = min(ready, key=int)
        order.append(best)
        del waiting[best]
        for deps in waiting.values():
            deps.discard(best)
    return order


def print_help():
    print("""resolve-task-order.py - order a task set as one linear PR stack

Usage:
  resolve-task-order.py <plan-file> <task-ids>
  resolve-task-order.py --verify <plan-file> <task-ids> <candidate-order>

<task-ids> and <candidate-order> are "N, N" lists, as get-pr-tasks
prints them. Each task keeps only its parents inside <task-ids>. A task
with two or more such parents cannot be one stack layer. The first form
prints a dependency order, lowest id first among ready tasks. --verify
checks that <candidate-order> lists every id of <task-ids> once, each
after its parent.

stdin: unused
stdout: the order as an "N, N" list; nothing for --verify
exit: 0 order printed or candidate valid, 1 a task with 2+ in-set
  parents, or (--verify) a task before its parent, 2 usage error,
  unreadable plan, an unknown id, or (--verify) an omitted or repeated
  id""")


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

#!/usr/bin/env -S PYTHONCOERCECLOCALE=0 python3
import os
import subprocess
import sys
from pathlib import Path


PLAN_TASKS = Path(__file__).resolve().parent / "plan_tasks"
OPERATION_SCRIPTS = {
    "pr-breakdown": "parse-pr-breakdown.py",
    "pr-tasks": "get-pr-tasks.py",
    "task-dependencies": "parse-task-dependencies.py",
    "planned-tests": "extract-planned-tests-for-task.py",
    "design-tests": "extract-design-tests.py",
    "section": "plan-section.py",
    "validate-prs": "check-pr-dag.py",
    "validate-tasks": "check-tasks-dag.py",
    "validate-projection": "check-pr-task-projection.py",
}
VALIDATE_GATES = ("check-tasks-dag.py", "check-pr-dag.py")
VALIDATE_LAST_GATE = "check-pr-task-projection.py"
USAGE = (
    "usage: read-plan-tasks.py {pr-breakdown|pr-tasks|task-dependencies|planned-tests|design-tests"
    "|section|validate|validate-prs|validate-tasks|validate-projection} [arguments...]"
)


def main(args):
    if args in (["-h"], ["--help"]):
        print_help()
        return 0
    operation, arguments = (args[0], args[1:]) if args else ("", [])
    if operation == "validate":
        return validate(arguments)
    if operation not in OPERATION_SCRIPTS:
        print(USAGE, file=sys.stderr)
        return 2
    run_last(OPERATION_SCRIPTS[operation], arguments=arguments)


def validate(arguments):
    """Run the task graph, PR graph and projection gates in
    order, stopping at the first that fails, since a later gate
    reads a graph an earlier one rejected."""
    for gate in VALIDATE_GATES:
        status = subprocess.run([str(PLAN_TASKS / gate), *arguments]).returncode
        if status != 0:
            return status
    run_last(VALIDATE_LAST_GATE, arguments=arguments)


def run_last(script, *, arguments):
    path = str(PLAN_TASKS / script)
    os.execv(path, [path, *arguments])


def print_help():
    print(f"""read-plan-tasks.py - read or validate a plan's tasks and PRs

{USAGE}

  pr-breakdown <plan>           PR Breakdown entries as TSV
  pr-tasks <plan> <PR-N>        one PR's task-id list
  task-dependencies <plan>      Task Breakdown dependency edges as TSV
  planned-tests <plan> <N>      one task's planned test titles
  design-tests [--pairs|--annotations] <plan>
                                Test Design titles and breadcrumbs
  section <plan> <marker> <heading-pattern>
                                one Markdown section's body
  validate-tasks <plan>         check the task dependency graph
  validate-prs <plan>           check the PR dependency graph
  validate-projection <plan>    check the PR and task graphs agree
  validate <plan>               the three checks above, in order

Each operation's own --help gives its stdout and exit codes.

exit: the operation's exit code; 2 for a missing or unknown operation""")


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

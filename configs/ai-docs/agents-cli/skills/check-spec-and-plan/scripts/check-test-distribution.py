#!/usr/bin/env -S PYTHONCOERCECLOCALE=0 python3
import os
import re
import subprocess
import sys
from pathlib import Path

PLAN_READER = Path(__file__).resolve().parents[3] / "scripts" / "read-plan-tasks.py"

USAGE = "usage: check-test-distribution.py <plan-path>"
TASK_HEADING = re.compile(rb"^### ([0-9]+)\.", re.MULTILINE)


class CheckError(Exception):
    """A check that cannot finish; message is None when the
    failing tool already wrote its own diagnostic."""

    def __init__(self, status, message):
        super().__init__(message)
        self.status = status
        self.message = message


class ReaderResult:
    def __init__(self, *, status, lines, stderr):
        self.status = status
        self.lines = lines
        self.stderr = stderr


def main(args):
    if args in (["-h"], ["--help"]):
        print_help()
        return 0
    if len(args) != 1:
        print(USAGE, file=sys.stderr)
        return 2

    plan = args[0]
    if not os.path.isfile(plan):
        print(f"error: plan file not found: {plan}", file=sys.stderr)
        return 2
    try:
        failures, success = check_distribution(plan)
    except CheckError as error:
        if error.message:
            write_stderr_lines([error.message])
        return error.status
    if failures:
        write_stderr_lines(failures)
        return 1
    print(success)
    return 0


def check_distribution(plan):
    """Return (failure lines, success line) for the plan."""
    leaves = read_leaves(plan)
    task_numbers = read_task_numbers(plan)
    invented = [f"{tag}: {title}" for title, tag in leaves if tag.removeprefix("T") not in task_numbers]
    if invented:
        return ["FAIL: test leaves tagged with a task the Task Breakdown never defines:", *bulleted(invented)], ""
    return [], f"OK: {len(leaves)} test leaves, all tagged with a task the Task Breakdown defines."


def read_task_numbers(plan):
    with open(plan, "rb") as document:
        numbers = {match.decode("latin-1") for match in TASK_HEADING.findall(document.read())}
    if not numbers:
        raise CheckError(1, f"error: no '### <N>.' task headings found in {plan}")
    return numbers


def read_leaves(plan):
    """Return (title, task tag) per test leaf. A reader failure,
    such as a leaf with no task tag, ends the check with the
    reader's status and its own diagnostic."""
    result = run_plan_reader(["design-tests", plan])
    if result.status != 0:
        sys.stderr.buffer.write(result.stderr)
        raise CheckError(result.status, None)
    rows = (line.split("\t") for line in result.lines if line)
    return [(row[0], row[3]) for row in rows]


def run_plan_reader(arguments):
    try:
        result = subprocess.run(
            [str(PLAN_READER), *arguments],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            check=False,
        )
    except OSError as error:
        raise CheckError(2, f"error: cannot run {PLAN_READER}: {error.strerror}") from None
    status = result.returncode if result.returncode >= 0 else 128 - result.returncode
    lines = result.stdout.decode("latin-1").rstrip("\n").split("\n")
    return ReaderResult(status=status, lines=lines, stderr=result.stderr or b"")


def bulleted(items):
    return [f"  - {item}" for item in items]


def write_stderr_lines(lines):
    sys.stderr.buffer.write("".join(line + "\n" for line in lines).encode("latin-1"))


def print_help():
    print("""Usage: check-test-distribution.py <plan-path>

Checks that every test leaf of the criteria's Automated tests trees
carries a // T<n> tag naming a '### <N>.' task of the Task Breakdown.

stdin: unused
stdout: an OK line naming the test leaf count
stderr: each test leaf whose tag names no task the plan defines
exit: 0 when every leaf is distributed, 1 for a tag naming no task, a
      plan with no task headings, or the leaf reader's own status when
      it fails (a leaf with no task tag), 2 for bad usage, a missing
      plan or a plan reader that cannot run""")


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

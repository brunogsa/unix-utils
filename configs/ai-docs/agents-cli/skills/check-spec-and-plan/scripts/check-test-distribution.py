#!/usr/bin/env -S PYTHONCOERCECLOCALE=0 python3
import os
import re
import subprocess
import sys
from pathlib import Path

PLAN_READER = Path(__file__).resolve().parents[3] / "scripts" / "read-plan-tasks"

USAGE = "usage: check-test-distribution.py <plan-path>"
TASK_HEADING = re.compile(rb"^### ([0-9]+)\.", re.MULTILINE)
NOT_APPLICABLE_LINE = re.compile(r"N/A([^a-zA-Z]|$)", re.IGNORECASE)
DESIGN_HEADING_PATTERN = "^Test Design[[:space:]]*$"
PLANNED_TESTS_LABEL = "**Tests (planned)**:"

# The C locale's [[:space:]], without the newline a line never
# holds.
BLANK_CHARACTERS = " \t\v\f\r"

# The extractor's status for a Test Design that yields no test
# titles, the one failure an 'N/A' Test Design explains.
NO_TITLES_STATUS = 1
STOP, RETURN, HOLD_STDERR = "stop", "return", "hold-stderr"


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
    designed = run_plan_reader(["design-tests", plan], on_failure=HOLD_STDERR)
    is_design_na = designed.status != 0 and is_design_not_applicable(designed, plan=plan)
    task_numbers = read_task_numbers(plan)
    if not is_design_na:
        annotation_rows = run_plan_reader(["design-tests", "--annotations", plan]).lines
        if any(any(fields[2:4]) for fields in (row.split("\t") for row in annotation_rows)):
            return annotated_failures(annotation_rows, task_numbers=task_numbers)

    planned = read_planned_tests(plan, task_numbers=task_numbers, is_design_na=is_design_na)
    if is_design_na:
        return not_applicable_failures(planned)
    return listed_failures(sorted(set(designed.lines)), planned=planned)


def is_design_not_applicable(designed, *, plan):
    """Tell whether a failed title extraction is explained by an
    'N/A' Test Design; any other failure ends the check with the
    extractor's status and diagnostic."""
    if designed.status == NO_TITLES_STATUS:
        section = run_plan_reader(["section", plan, "##", DESIGN_HEADING_PATTERN]).lines
        if any(NOT_APPLICABLE_LINE.match(line) for line in section if line.strip(BLANK_CHARACTERS)):
            return True
    sys.stderr.buffer.write(designed.stderr)
    raise CheckError(designed.status, f"error: could not extract Test Design breadcrumbs from {plan} (see above)")


def read_task_numbers(plan):
    with open(plan, "rb") as document:
        numbers = [match.decode("latin-1") for match in TASK_HEADING.findall(document.read())]
    if not numbers:
        raise CheckError(1, f"error: no '### <N>.' task headings found in {plan}")
    return numbers


def annotated_failures(annotation_rows, *, task_numbers):
    failures = []
    untagged = [row.split("\t")[0] for row in annotation_rows if not field(row, 4)]
    if untagged:
        failures += ["FAIL: designed tests with NO T<n> distribution tag:", *bulleted(untagged)]
    tokens = sorted({token for row in annotation_rows for token in cut_field(row, 4).split(" ") if token})
    invented = [token for token in tokens if token.removeprefix("T") not in task_numbers]
    if invented:
        failures += ["FAIL: T<n> tokens naming a task the Task Breakdown never defines:", *bulleted(invented)]
    success = f"OK: {len(annotation_rows)} designed tests, all distributed to tasks; no task invents a task number."
    return failures, success


def field(row, number):
    fields = row.split("\t")
    return fields[number - 1] if len(fields) >= number else ""


def cut_field(row, number):
    """cut -f's view of a row: the numbered tab field, or the
    whole row when it holds no tab."""
    return row if "\t" not in row else field(row, number)


def read_planned_tests(plan, *, task_numbers, is_design_na):
    """Return the sorted titles every task's
    '**Tests (planned)**:' bullet lists. Under an 'N/A' Test
    Design, a task without that bullet plans nothing."""
    titles = set()
    for number in task_numbers:
        if is_design_na:
            task_body = run_plan_reader(["section", plan, "###", f"^{number}[.]"]).lines
            if not any(PLANNED_TESTS_LABEL in line for line in task_body):
                continue
        planned = run_plan_reader(["planned-tests", plan, number], on_failure=RETURN)
        if planned.status != 0:
            raise CheckError(
                1,
                f"error: task {number} is malformed (missing '**Tests (planned)**:' bullet);"
                " see extractor output above",
            )
        titles.update(line for line in planned.lines if line.strip(BLANK_CHARACTERS))
    return sorted(titles)


def not_applicable_failures(planned):
    if planned:
        return [
            "FAIL: Test Design reads 'N/A' but tasks still plan tests (Tests-planned \\ Test Design):",
            *bulleted(planned),
        ], ""
    return [], "OK: Test Design has nothing to distribute (reads 'N/A - ...'), and no task plans a test."


def listed_failures(designed, *, planned):
    designed_only = [title for title in designed if title not in planned]
    planned_only = [title for title in planned if title not in designed]
    failures = []
    if designed_only:
        failures += ["FAIL: designed tests assigned to NO task (Test Design \\ Tests-planned):", *bulleted(designed_only)]
    if planned_only:
        failures += ["FAIL: tasks list tests ABSENT from Test Design (Tests-planned \\ Test Design):", *bulleted(planned_only)]
    return failures, f"OK: {len(designed)} designed tests, all distributed to tasks; no task invents a test."


def run_plan_reader(arguments, *, on_failure=STOP):
    """Run the plan reader. On failure, STOP ends the check with
    the reader's status, RETURN hands the status back, and
    HOLD_STDERR also captures stderr for the caller to replay or
    hold back."""
    try:
        result = subprocess.run(
            [str(PLAN_READER), *arguments],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE if on_failure == HOLD_STDERR else None,
            check=False,
        )
    except OSError as error:
        raise CheckError(2, f"error: cannot run {PLAN_READER}: {error.strerror}") from None
    status = result.returncode if result.returncode >= 0 else 128 - result.returncode
    if on_failure == STOP and status != 0:
        raise CheckError(status, None)
    lines = result.stdout.decode("latin-1").rstrip("\n").split("\n")
    return ReaderResult(status=status, lines=lines, stderr=result.stderr or b"")


def bulleted(items):
    return [f"  - {item}" for item in items]


def write_stderr_lines(lines):
    sys.stderr.buffer.write("".join(line + "\n" for line in lines).encode("latin-1"))


def print_help():
    print("""Usage: check-test-distribution.py <plan-path>

Checks that a plan distributes every Test Design title to a task. With
T<n> annotations, each title needs a tag naming a '### <N>.' task.
Otherwise the titles must equal the union of the tasks'
'**Tests (planned)**:' lists. An 'N/A' Test Design passes only while no
task plans a test.

stdin: unused
stdout: an OK line naming the designed test count
stderr: each undistributed, untagged or invented test or task
exit: 0 when every test is distributed, 1 for a distribution gap, a plan
      with no task headings or a malformed task, the title extractor's
      own status when it fails for a reason other than a Test Design
      with no titles, 2 for bad usage, a missing plan or a plan reader
      that cannot run""")


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

#!/usr/bin/env -S PYTHONCOERCECLOCALE=0 python3
import importlib
import runpy
import sys
from dataclasses import dataclass
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
criterion_grammar = importlib.import_module("criterion_grammar")

PLAN_SECTION = runpy.run_path(str(Path(__file__).resolve().parent / "plan-section.py"))
PlanSectionError = PLAN_SECTION["PlanSectionError"]

USAGE = "usage: extract-design-tests.py <plan-path>"
CRITERIA_SECTION = "Testable Acceptance Criteria"


@dataclass(frozen=True)
class DesignRow:
    """One test leaf of a criterion entry's Automated tests tree.

    line_number is the line of the entry's heading, since a leaf
    carries no line of its own."""

    line_number: int
    title: str
    file: str
    acs: list
    task_tokens: list


def main(args):
    if args in (["-h"], ["--help"]):
        print_help()
        return 0
    if len(args) != 1:
        print(USAGE, file=sys.stderr)
        return 2

    plan_file = args[0]
    try:
        rows = read_design_rows(plan_file)
    except PlanSectionError as error:
        if error.message:
            PLAN_SECTION["write_error"](error.message)
        return error.status

    untagged = [row for row in rows if not row.task_tokens]
    if untagged:
        for row in untagged:
            PLAN_SECTION["write_error"](
                f'error: test leaf "{row.title}" in {row.file} under {row.acs[0]} carries no task tag'
                " (end its line with // T<n>)"
            )
        return 1
    if not rows:
        PLAN_SECTION["write_error"](
            f"error: no test leaf found in the Automated tests trees of {plan_file}"
        )
        return 1

    output = "".join(f"{row.title}\t{row.file}\t{row.acs[0]}\t{row.task_tokens[0]}\n" for row in rows)
    sys.stdout.buffer.write(output.encode("latin-1", errors="replace"))
    return 0


def read_design_rows(plan_file):
    """Return one DesignRow per test leaf of every criterion
    entry's Automated tests tree, in document order, or raise
    PlanSectionError for an unreadable plan or an unclosed
    fence."""
    _, lines = PLAN_SECTION["read_fenced_plan"](plan_file)
    entries = criterion_grammar.read_entries("\n".join(lines), CRITERIA_SECTION)
    return [
        DesignRow(
            line_number=entry.line,
            title=test.title,
            file=test.file,
            acs=[entry.id],
            task_tokens=[test.task_tag] if test.task_tag else [],
        )
        for entry in entries
        if entry.kind != "legacy"
        for test in entry.tests
    ]


def print_help():
    print("""extract-design-tests.py - list a plan's planned test leaves

Usage:
  read-plan-tasks.py design-tests <plan-path>
  extract-design-tests.py <plan-path>

Reads every test leaf of the Automated tests tree of each
criterion entry under "## Testable Acceptance Criteria": a
backticked test file, then one it("title"); // T<n> leaf per test.
A leaf with no task tag fails, naming its title, file and criterion.

stdin: unused
stdout: one line per leaf, in document order:
  title TAB test file TAB criterion id TAB task tag
exit: 0 leaves printed, 1 a leaf with no task tag or no leaf at all,
  2 usage error, unreadable plan, or an unclosed code fence""")


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

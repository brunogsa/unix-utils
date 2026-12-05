#!/usr/bin/env python3
"""check-tac-verification.py - check that a plan's
`## Verification per TAC` table has one row for every
Testable Acceptance Criterion its spec defines.

A spec criterion is a `### AC-<n>:` heading; a
`### Retired: AC-<n>` heading needs no row. A row names its
criterion as `AC-<n>` at the start of its first cell; the
header row's first cell is `TAC`.

Fails when:
  - the plan has no `## Verification per TAC` section
  - the spec defines no criterion
  - a spec criterion has no row
  - a table row's first cell names no criterion

Usage:
  check-tac-verification.py <plan> <spec>

stdout: one `<file>[:<line>]: <finding>` per finding
stderr: a diagnostic on a usage error or an unreadable file
exit: 0 no finding; 1 at least one finding; 2 usage error, or
      a file missing, unreadable or not valid UTF-8
"""

import re
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
PLAN_TASKS_SCRIPTS = SCRIPT_DIR.parents[2] / "scripts" / "plan_tasks"
USAGE = "usage: check-tac-verification.py <plan> <spec>"

SECTION_HEADING = "## Verification per TAC"
VERIFICATION_HEADING = re.compile(r"^## Verification per TAC[ \t]*$")
SECTION_END = re.compile(r"^#{1,2} ")
TABLE_ROW = re.compile(r"^[ \t]*\|")
SEPARATOR_ROW = re.compile(r"^[ \t]*\|(?:[ \t]*:?-+:?[ \t]*\|)+[ \t]*$")
HEADER_CELL = "tac"
ROW_CRITERION = re.compile(r"^(AC-\d+)\b")

try:
    sys.path.insert(0, str(PLAN_TASKS_SCRIPTS))
    from plan_criteria import SPEC_CRITERION, read_unfenced_lines
except Exception as error:
    print(f"check-tac-verification.py: cannot load {PLAN_TASKS_SCRIPTS / 'plan_criteria.py'}: {error}", file=sys.stderr)
    sys.exit(2)


def read_spec_criteria(unfenced):
    """{criterion: line number} for every live spec
    criterion."""
    criteria = {}
    for number, text in unfenced:
        heading = SPEC_CRITERION.match(text)
        if heading:
            criteria.setdefault(heading.group(1), number)
    return criteria


def read_table_rows(unfenced):
    """(line number, text) of every table row inside the
    Verification per TAC section, or None when the plan has no
    such section."""
    in_section = False
    found = False
    rows = []
    for number, text in unfenced:
        if SECTION_END.match(text):
            in_section = bool(VERIFICATION_HEADING.match(text))
            found = found or in_section
        elif in_section and TABLE_ROW.match(text) and not SEPARATOR_ROW.match(text):
            rows.append((number, text))
    return rows if found else None


def first_cell(row):
    return row.strip().removeprefix("|").split("|", 1)[0].strip()


def find_findings(plan, plan_lines, spec, spec_lines):
    criteria = read_spec_criteria(read_unfenced_lines(spec_lines))
    rows = read_table_rows(read_unfenced_lines(plan_lines))
    findings = []
    if not criteria:
        findings.append(f"{spec}: defines no ### AC-<n>: criterion")
    if rows is None:
        return findings + [f"{plan}: has no {SECTION_HEADING} section; give every spec criterion a row"]

    covered = set()
    for number, text in rows:
        cell = first_cell(text)
        named = ROW_CRITERION.match(cell)
        if named:
            covered.add(named.group(1))
        elif cell.lower() != HEADER_CELL:
            findings.append(f"{plan}:{number}: row names no AC-<n> in its first cell: {text}")

    findings.extend(
        f"{plan}: {criterion} ({spec}:{line}) has no row in {SECTION_HEADING}"
        for criterion, line in criteria.items()
        if criterion not in covered
    )
    return findings


def read_lines(path):
    try:
        return Path(path).read_text(encoding="utf-8").splitlines()
    except FileNotFoundError:
        print(f"error: file not found: {path}", file=sys.stderr)
    except (OSError, UnicodeDecodeError) as error:
        print(f"error: cannot read {path}: {error}", file=sys.stderr)
    sys.exit(2)


def main(args):
    if args in (["-h"], ["--help"]):
        print(USAGE)
        return 0
    if len(args) != 2 or any(arg.startswith("-") for arg in args):
        print(USAGE, file=sys.stderr)
        return 2
    plan, spec = args
    findings = find_findings(plan, read_lines(plan), spec, read_lines(spec))
    for finding in findings:
        print(finding)
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

#!/usr/bin/env -S PYTHONCOERCECLOCALE=0 python3
import importlib
import os
import re
import runpy
import sys
from pathlib import Path

AGENTS_CLI = Path(__file__).resolve().parents[3]
FENCES = runpy.run_path(str(AGENTS_CLI / "scripts" / "parse-fences.py"))

USAGE = "usage: check-ac-coverage.py <plan-path> <spec-path>"
sys.path.insert(0, str(AGENTS_CLI / "scripts" / "plan_tasks"))
criterion_grammar = importlib.import_module("criterion_grammar")

SPEC_AC_HEADING = re.compile(r"### (UTAC-[0-9]+):")
PLAN_SECTION = "Testable Acceptance Criteria"


class CheckError(Exception):
    """A check that cannot finish; message is None when the
    failing tool already wrote its own diagnostic."""

    def __init__(self, status, message):
        super().__init__(message)
        self.status = status
        self.message = message


def main(args):
    if args in (["-h"], ["--help"]):
        print_help()
        return 0
    if len(args) != 2:
        print(USAGE, file=sys.stderr)
        return 2

    plan, spec = args
    try:
        return check_coverage(plan=plan, spec=spec)
    except CheckError as error:
        if error.message:
            write_stderr_lines([error.message])
        return error.status


def check_coverage(*, plan, spec):
    for path in (plan, spec):
        if not os.path.isfile(path):
            raise CheckError(2, f"error: file not found: {path}")
    plan_lines, spec_lines = read_fenced_lines(plan), read_fenced_lines(spec)

    legacy_headings = criterion_grammar.read_legacy_failures(spec, "\n".join(spec_lines))
    if legacy_headings:
        raise CheckError(1, "\n".join(legacy_headings))
    spec_acs = read_spec_acs(spec_lines, spec=spec)
    failures = coverage_failures(spec_acs, plan_entries=read_covered_criteria(plan_lines))
    if failures:
        write_stderr_lines(failures)
        return 1
    print(
        f"OK: all {len(spec_acs)} spec user criteria are covered by an Automated tests tree"
        " or a review check."
    )
    return 0


def read_fenced_lines(path):
    """Return the file's lines, failing on a code fence left
    open, since every later heading would then be ambiguous."""
    with open(path, "rb") as document:
        text = document.read().decode("latin-1")
    lines = text.split("\n")
    if text.endswith("\n"):
        lines.pop()
    _, opener_line = FENCES["scan_fence_events"](lines)
    if opener_line is not None:
        raise CheckError(2, f"error: unclosed code fence opened at line {opener_line} in {path}")
    return lines


def read_spec_acs(spec_lines, *, spec):
    section = acceptance_criteria_lines(spec_lines)
    if not "\n".join(section).rstrip("\n"):
        write_stderr_lines(
            [f"warning: no '## ...Acceptance Criteria...' heading in {spec}; scanning whole file for '### UTAC-N:'"]
        )
        section = spec_lines
    spec_acs = sorted({match.group(1) for match in map(SPEC_AC_HEADING.match, section) if match})
    if not spec_acs:
        raise CheckError(1, f"error: no '### UTAC-N:' definitions found in spec {spec}")
    return spec_acs


def acceptance_criteria_lines(lines):
    """Return the body of the first '## ' section whose heading
    names Acceptance Criteria, fenced lines included."""
    events, _ = FENCES["scan_fence_events"](lines)
    body, in_section = [], False
    for line, event in zip(lines, events):
        is_heading = not event.event and not event.in_fence and line.startswith("## ")
        if is_heading and in_section:
            break
        if is_heading and "acceptance criteria" in ascii_lower(line):
            in_section = True
        elif in_section:
            body.append(line)
    return body


def ascii_lower(text):
    return text.translate(str.maketrans("ABCDEFGHIJKLMNOPQRSTUVWXYZ", "abcdefghijklmnopqrstuvwxyz"))


def read_covered_criteria(plan_lines):
    """Return {criterion id: whether its entry holds a test leaf
    in its Automated tests tree or a review check proof}."""
    entries = criterion_grammar.read_entries("\n".join(plan_lines), PLAN_SECTION)
    return {
        entry.id: bool(entry.tests) or any(proof.review_check for proof in entry.proofs)
        for entry in entries
        if entry.kind != "legacy"
    }


def coverage_failures(spec_acs, *, plan_entries):
    failures = []
    uncovered = [ac for ac in spec_acs if not plan_entries.get(ac)]
    if uncovered:
        failures += [
            "FAIL (completeness): spec user criteria whose plan entry is missing, or lists no test leaf"
            " and no review check:",
            *bulleted(uncovered),
        ]
    spec_set = set(spec_acs)
    plan_only = sorted(ac for ac in plan_entries if ac.startswith("UTAC-") and ac not in spec_set)
    if plan_only:
        failures += [
            "FAIL (completeness): plan criterion entries naming a user criterion absent from the spec:",
            *bulleted(plan_only),
        ]
    return failures


def bulleted(items):
    return [f"  - {item}" for item in items]


def write_stderr_lines(lines):
    sys.stderr.buffer.write("".join(line + "\n" for line in lines).encode("latin-1"))


def print_help():
    print("""Usage: check-ac-coverage.py <plan-path> <spec-path>

Checks that the plan's criterion entries cover the spec's user criteria.
Every '### UTAC-N:' heading in the spec's acceptance criteria section
needs a plan entry under '## Testable Acceptance Criteria' whose
Automated tests tree lists a test leaf, or whose Proofs hold a review
check. A plan UTAC entry the spec never defines fails; a DTAC entry
needs no spec heading.

stdin: unused
stdout: an OK line naming the covered criterion count
stderr: each uncovered or unknown criterion; a spec with a legacy
        criterion heading fails naming the rename command
exit: 0 when every spec user criterion is covered, 1 for a coverage gap,
      a spec with no user criterion or a legacy heading, 2 for bad
      usage, a missing file or an unclosed code fence""")


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

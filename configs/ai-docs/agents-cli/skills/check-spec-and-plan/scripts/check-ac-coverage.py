#!/usr/bin/env -S PYTHONCOERCECLOCALE=0 python3
import importlib
import os
import re
import runpy
import subprocess
import sys
from pathlib import Path

AGENTS_CLI = Path(__file__).resolve().parents[3]
FENCES = runpy.run_path(str(AGENTS_CLI / "scripts" / "parse-fences.py"))
PLAN_READER = AGENTS_CLI / "scripts" / "read-plan-tasks.py"

USAGE = "usage: check-ac-coverage.py <plan-path> <spec-path>"
sys.path.insert(0, str(AGENTS_CLI / "scripts" / "plan_tasks"))
criterion_grammar = importlib.import_module("criterion_grammar")

SPEC_AC_HEADING = re.compile(r"### (UTAC-[0-9]+):")
AC_TOKEN = re.compile(r"(?:UTAC|DTAC)-[0-9]+")
PLAN_AC_HEADER = re.compile(r"- \*\*((?:UTAC|DTAC)-[0-9]+)\*\*")
CITED_TEST_PREFIX = re.compile(r'[ \t\v\f\r]+- "')
CITED_TEST_SUFFIX = re.compile(r'"[ \t\v\f\r]*$')
PROSE_AC_MARKER = re.compile(
    r"[ \t\v\f\r]*// (?:UTAC|DTAC)-[0-9]+ - prose, verified by direct-coder diff review, no test"
)
DESIGN_HEADING_PATTERN = "^Test Design[[:space:]]*$"
DESIGN_TESTS_ERROR = "error: could not extract Test Design breadcrumbs from {plan} (see above)"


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
    if not os.access(PLAN_READER, os.X_OK):
        raise CheckError(2, f"error: sibling script not found or not executable: {PLAN_READER}")

    legacy_headings = criterion_grammar.read_legacy_failures(spec, "\n".join(spec_lines))
    if legacy_headings:
        raise CheckError(1, "\n".join(legacy_headings))
    spec_acs = read_spec_acs(spec_lines, spec=spec)
    annotation_rows = run_plan_reader(["design-tests", "--annotations", plan], failure=DESIGN_TESTS_ERROR.format(plan=plan))
    if is_annotated(annotation_rows):
        failures = annotated_failures(spec_acs, annotation_rows=annotation_rows, plan=plan)
        success = f"OK: all {len(spec_acs)} spec ACs are annotated in Test Design."
    else:
        failures, cited_tests = listed_failures(spec_acs, plan_lines=plan_lines, plan=plan)
        success = (
            f"OK: all {len(spec_acs)} spec ACs have coverage headers;"
            f" all {len(cited_tests)} cited tests exist verbatim in Test Design."
        )
    if failures:
        write_stderr_lines(failures)
        return 1
    print(success)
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


def is_annotated(annotation_rows):
    return any(any(fields[2:4]) for fields in (row.split("\t") for row in annotation_rows))


def annotated_failures(spec_acs, *, annotation_rows, plan):
    it_acs = {token for row in annotation_rows for token in third_field(row).split(" ") if token}
    design_section = run_plan_reader(["section", plan, "##", DESIGN_HEADING_PATTERN], failure=None)
    prose_acs = {
        token for line in design_section if PROSE_AC_MARKER.fullmatch(line) for token in AC_TOKEN.findall(line)
    }
    spec_only = [ac for ac in spec_acs if ac not in it_acs | prose_acs]
    if not spec_only:
        return []
    return ["FAIL (completeness): spec ACs with NO annotation in Test Design:", *bulleted(spec_only)]


def third_field(row):
    fields = row.split("\t")
    if len(fields) == 1:
        return row
    return fields[2] if len(fields) > 2 else ""


def listed_failures(spec_acs, *, plan_lines, plan):
    """Return (failure lines, cited tests) for a plan that lists
    each AC's tests under a '- **AC-N**' coverage header."""
    plan_acs, cited_tests = read_coverage_headers(plan_lines)
    design_tests = set(run_plan_reader(["design-tests", plan], failure=DESIGN_TESTS_ERROR.format(plan=plan)))
    spec_set = set(spec_acs)
    failures = []
    spec_only = [ac for ac in spec_acs if ac not in plan_acs]
    if spec_only:
        failures += ["FAIL (completeness): spec ACs with NO coverage header in the plan:", *bulleted(spec_only)]
    plan_only = sorted(ac for ac in plan_acs - spec_set if not ac.startswith("DTAC-"))
    if plan_only:
        failures += [
            "FAIL (completeness): plan coverage headers naming an AC absent from the spec:",
            *bulleted(plan_only),
        ]
    cited_not_design = sorted(cited_tests - design_tests)
    if cited_not_design:
        failures += [
            "FAIL (honesty): tests cited under an AC but ABSENT (verbatim) from Test Design:",
            *bulleted(cited_not_design),
        ]
    return failures, cited_tests


def read_coverage_headers(lines):
    """Return (the ACs named by '- **AC-N**' headers, the quoted
    test titles listed under them). A '## ' heading or a '---'
    divider ends a header's list; fence lines never count."""
    events, _ = FENCES["scan_fence_events"](lines)
    plan_acs, cited_tests, in_ac = set(), set(), False
    for line, event in zip(lines, events):
        if event.event:
            continue
        if not event.in_fence and (line.startswith("## ") or line == "---"):
            in_ac = False
        header = PLAN_AC_HEADER.match(line)
        if header:
            plan_acs.add(header.group(1))
            in_ac = True
        elif in_ac and CITED_TEST_PREFIX.match(line):
            title = CITED_TEST_SUFFIX.sub("", CITED_TEST_PREFIX.sub("", line, count=1), count=1)
            if title:
                cited_tests.add(title)
    return plan_acs, cited_tests


def run_plan_reader(arguments, *, failure):
    """Return the reader's stdout lines; on failure exit 1 with
    the given message, or with the reader's own status when no
    message is given."""
    try:
        result = subprocess.run([str(PLAN_READER), *arguments], stdout=subprocess.PIPE, check=False)
    except OSError as error:
        raise CheckError(2, f"error: cannot run {PLAN_READER}: {error.strerror}") from None
    if result.returncode != 0:
        raise CheckError(1, failure) if failure else CheckError(result.returncode, None)
    return result.stdout.decode("latin-1").rstrip("\n").split("\n")


def bulleted(items):
    return [f"  - {item}" for item in items]


def write_stderr_lines(lines):
    sys.stderr.buffer.write("".join(line + "\n" for line in lines).encode("latin-1"))


def print_help():
    print("""Usage: check-ac-coverage.py <plan-path> <spec-path>

Checks that a plan covers every '### UTAC-N:' its spec defines. A plan
whose Test Design titles carry criterion annotations must annotate each
user criterion, or mark it with a '// UTAC-N - prose, verified by
direct-coder diff review, no test' line. Any other plan needs one
'- **UTAC-N**' coverage header per spec user criterion, no header for a
user criterion the spec lacks (a '- **DTAC-N**' header needs no spec
entry), and every test cited under a header present verbatim in Test
Design. A spec holding a legacy acceptance-criterion heading fails,
naming the rename-criterion-ids.py command.

stdin: unused
stdout: an OK line naming the AC and cited-test counts
stderr: each uncovered AC, unknown AC or missing cited test
exit: 0 when every AC is covered, 1 for a coverage gap, a spec with no
      ACs or unreadable Test Design titles, 2 for bad usage, a missing
      file, a missing plan reader or an unclosed code fence""")


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

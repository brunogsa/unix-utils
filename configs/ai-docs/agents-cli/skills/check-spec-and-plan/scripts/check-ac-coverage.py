#!/usr/bin/env -S PYTHONCOERCECLOCALE=0 python3
import importlib
import os
import runpy
import sys
from pathlib import Path

AGENTS_CLI = Path(__file__).resolve().parents[3]
FENCES = runpy.run_path(str(AGENTS_CLI / "scripts" / "parse-fences.py"))

USAGE = "usage: check-ac-coverage.py <plan-path> [<spec-path>]"
sys.path.insert(0, str(AGENTS_CLI / "scripts" / "plan_tasks"))
criterion_grammar = importlib.import_module("criterion_grammar")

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
    if len(args) not in (1, 2):
        print(USAGE, file=sys.stderr)
        return 2

    plan, spec = args[0], (args[1] if len(args) == 2 else None)
    try:
        return check_coverage(plan=plan, spec=spec)
    except CheckError as error:
        if error.message:
            write_stderr_lines([error.message])
        return error.status


def check_coverage(*, plan, spec):
    for path in (plan, spec):
        if path is not None and not os.path.isfile(path):
            raise CheckError(2, f"error: file not found: {path}")
    plan_lines = read_fenced_lines(plan)
    plan_text = "\n".join(plan_lines)
    legacy_headings = criterion_grammar.read_legacy_failures(plan, plan_text)
    spec_lines = read_fenced_lines(spec) if spec else []
    if spec:
        legacy_headings += criterion_grammar.read_legacy_failures(spec, "\n".join(spec_lines))
    if legacy_headings:
        raise CheckError(1, "\n".join(legacy_headings))

    plan_entries = read_plan_entries(plan_lines)
    spec_entries = read_user_criteria_by_id(spec_lines, spec=spec) if spec else None
    if not plan_entries and not spec:
        raise CheckError(1, f"error: no criterion entries found in plan {plan}")
    failures = coverage_failures(spec_entries, plan_entries=plan_entries)
    if failures:
        write_stderr_lines(failures)
        return 1
    if spec_entries is not None:
        print(
            f"OK: all {len(spec_entries)} spec user criteria are covered by an Automated tests tree"
            " or a review check."
        )
    else:
        print(
            f"OK: all {len(plan_entries)} plan criteria are covered by an Automated tests tree"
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


def read_user_criteria_by_id(spec_lines, *, spec):
    section = acceptance_criteria_lines(spec_lines)
    if not "\n".join(section).rstrip("\n"):
        write_stderr_lines(
            [f"warning: no '## ...Acceptance Criteria...' heading in {spec}; scanning whole file for '### UTAC-N:'"]
        )
        section = spec_lines
    entries = criterion_grammar.read_entries("\n".join(blank_fence_markers_and_fenced_lines(section)))
    spec_entries = {entry.id: entry for entry in entries if entry.kind == "user"}
    if not spec_entries:
        raise CheckError(1, f"error: no '### UTAC-N:' definitions found in spec {spec}")
    return spec_entries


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


def blank_fence_markers_and_fenced_lines(lines):
    events, _ = FENCES["scan_fence_events"](lines)
    return ["" if event.event or event.in_fence else line for line, event in zip(lines, events)]


def read_plan_entries(plan_lines):
    entries = criterion_grammar.read_entries("\n".join(blank_fence_markers_and_fenced_lines(plan_lines)), PLAN_SECTION)
    return [entry for entry in entries if entry.kind != "legacy"]


def is_complete_review_check(proof):
    return proof.review_check and bool(proof.questions) and proof.answer_slot is not None


def has_test_leaf_or_complete_review_check(entry):
    return bool(entry.tests) or any(is_complete_review_check(proof) for proof in entry.proofs)


def incomplete_review_checks(plan_entries):
    problems = []
    for entry in plan_entries:
        for proof in entry.proofs:
            if proof.review_check and not proof.questions:
                problems.append(f"{entry.id}: a review check holds no named question")
            if proof.review_check and proof.answer_slot is None:
                problems.append(f"{entry.id}: a review check holds no answer slot")
    return problems


def coverage_failures(spec_entries, *, plan_entries):
    failures = []
    plan_by_id = {entry.id: entry for entry in plan_entries}
    uncovered_spec = [
        ac for ac in sorted(spec_entries or ()) if ac not in plan_by_id or not has_test_leaf_or_complete_review_check(plan_by_id[ac])
    ]
    if uncovered_spec:
        failures += [
            "FAIL (completeness): spec user criteria whose plan entry is missing, or lists no test leaf"
            " and no review check:",
            *bulleted(uncovered_spec),
        ]
    uncovered_plan = [
        entry.id for entry in plan_entries if not has_test_leaf_or_complete_review_check(entry) and entry.id not in uncovered_spec
    ]
    if uncovered_plan:
        failures += [
            "FAIL (completeness): plan criteria that list no test leaf and no review check:",
            *bulleted(uncovered_plan),
        ]
    review_problems = incomplete_review_checks(plan_entries)
    if review_problems:
        failures += ["FAIL (review check): incomplete review checks:", *bulleted(review_problems)]
    if spec_entries:
        failures += spec_only_failures(spec_entries, plan_entries=plan_entries)
    return failures


def spec_only_failures(spec_entries, *, plan_entries):
    failures = []
    plan_only = sorted(
        entry.id for entry in plan_entries if entry.kind == "user" and entry.id not in spec_entries
    )
    if plan_only:
        failures += [
            "FAIL (completeness): plan criterion entries naming a user criterion absent from the spec:",
            *bulleted(plan_only),
        ]
    drifted = [
        entry.id
        for entry in plan_entries
        if entry.id in spec_entries and not is_verbatim_copy(entry, spec_entries[entry.id])
    ]
    if drifted:
        failures += [
            "FAIL (verbatim): plan user criteria whose title or scenario differs from the spec's:",
            *bulleted(drifted),
        ]
    return failures


def is_verbatim_copy(plan_entry, spec_entry):
    return (plan_entry.title, plan_entry.scenario) == (spec_entry.title, spec_entry.scenario)


def bulleted(items):
    return [f"  - {item}" for item in items]


def write_stderr_lines(lines):
    sys.stderr.buffer.write("".join(line + "\n" for line in lines).encode("latin-1"))


def print_help():
    print("""Usage: check-ac-coverage.py <plan-path> [<spec-path>]

Checks that every criterion entry under the plan's '## Testable
Acceptance Criteria' lists a test leaf in its Automated tests tree, or
holds a review check in its Proofs. A review check needs at least one
named question and an '**Answer**' slot.

With a spec, every '### UTAC-N:' heading in the spec's acceptance
criteria section also needs a plan entry, and that entry must keep the
spec's title and scenario verbatim. A plan UTAC entry the spec never
defines fails; a DTAC entry needs no spec heading.

stdin: unused
stdout: an OK line naming the covered criterion count
stderr: each uncovered, drifted or unknown criterion and each incomplete
        review check; a legacy criterion heading fails naming the
        rename command
exit: 0 when every criterion is covered, 1 for a coverage gap, a plan
      with no criterion entry, a spec with no user criterion or a
      legacy heading, 2 for bad usage, a missing file or an unclosed
      code fence""")


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

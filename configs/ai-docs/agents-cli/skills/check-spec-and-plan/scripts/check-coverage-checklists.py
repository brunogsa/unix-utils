#!/usr/bin/env -S PYTHONCOERCECLOCALE=0 python3
import os
import re
import runpy
import subprocess
import sys
import tempfile
from pathlib import Path

AGENTS_CLI = Path(__file__).resolve().parents[3]
FENCES = runpy.run_path(str(AGENTS_CLI / "scripts" / "parse-fences.py"))
PLAN_READER = AGENTS_CLI / "scripts" / "read-plan-tasks"
TAXONOMY_READER = AGENTS_CLI / "scripts" / "read-coverage-taxonomy"

USAGE = "usage: check-coverage-checklists.py <spec-file> [<taxonomy-file>]"
COVERAGE_PATTERN = "^Coverage Checklists[[:space:]]*$"
BULLET_PREFIX = "- "
ROW_VALUE = re.compile(r"covered \(.+\)|N/A - [^ \t\n\v\f\r]+")


class CheckError(Exception):
    """An input the check cannot trust; message is None when the
    failing tool already wrote its own diagnostic."""

    def __init__(self, status, message):
        super().__init__(message)
        self.status = status
        self.message = message


class Category:
    def __init__(self, *, name, taxonomy_heading, taxonomy_pattern, checklist_pattern):
        self.name = name
        self.taxonomy_heading = taxonomy_heading
        self.taxonomy_pattern = taxonomy_pattern
        self.checklist_pattern = checklist_pattern
        self.opt_out = re.compile(
            r"[ \t\v\f\r]*(-[ \t\v\f\r]+)?\*\*DECISION:\*\* Skip "
            + re.escape(name)
            + r" checklist because [^ \t\v\f\r]"
        )


CATEGORIES = (
    Category(
        name="boundary",
        taxonomy_heading="Corner cases",
        taxonomy_pattern="^Corner cases",
        checklist_pattern="^Boundary checklist[[:space:]]*$",
    ),
    Category(
        name="failure-category",
        taxonomy_heading="Failure modes",
        taxonomy_pattern="^Failure modes",
        checklist_pattern="^Failure category checklist[[:space:]]*$",
    ),
)


def main(args):
    if args in (["-h"], ["--help"]):
        print_help()
        return 0
    if len(args) not in (1, 2):
        print(USAGE, file=sys.stderr)
        return 2

    with tempfile.TemporaryDirectory() as work_dir:
        try:
            return check_spec(args, work_dir=Path(work_dir))
        except CheckError as error:
            if error.message:
                write_stderr_lines([error.message])
            return error.status


def check_spec(args, *, work_dir):
    spec_file = args[0]
    taxonomy_file = args[1] if len(args) == 2 else write_default_taxonomy(work_dir)
    for path in (spec_file, taxonomy_file):
        if not os.path.isfile(path):
            raise CheckError(2, f"error: file not found: {path}")

    labels = {category.name: read_taxonomy_labels(taxonomy_file, category) for category in CATEGORIES}
    coverage_section = read_section(spec_file, marker="##", pattern=COVERAGE_PATTERN)
    if not coverage_section:
        return 0

    section_file = work_dir / "coverage-section.md"
    section_file.write_bytes(coverage_section.encode("latin-1") + b"\n")
    violations = 0
    for category in CATEGORIES:
        checklist = read_section(str(section_file), marker="###", pattern=category.checklist_pattern)
        is_valid = not checklist or is_checklist_valid(
            category, labels=labels[category.name], checklist=checklist, spec_file=spec_file
        )
        if not is_valid:
            violations = 1
    return violations


def write_default_taxonomy(work_dir):
    taxonomy_file = work_dir / "taxonomy.md"
    try:
        with open(taxonomy_file, "wb") as output:
            result = subprocess.run(["bash", str(TAXONOMY_READER)], stdout=output, check=False)
        is_read = result.returncode == 0
    except OSError:
        is_read = False
    if not is_read:
        raise CheckError(2, "error: could not read coverage taxonomy from test-standards")
    return str(taxonomy_file)


def read_taxonomy_labels(taxonomy_file, category):
    section = read_section(taxonomy_file, marker="##", pattern=category.taxonomy_pattern)
    labels = [
        line.removeprefix(BULLET_PREFIX)
        for line in strip_fenced_lines(section, source=taxonomy_file)
        if line.startswith(BULLET_PREFIX)
    ]
    labels = [label for label in labels if label]
    if not labels:
        raise CheckError(
            2,
            f"error: coverage taxonomy {taxonomy_file} lists no '- ' rows under its"
            f" '## {category.taxonomy_heading}' section",
        )
    return labels


def read_section(path, *, marker, pattern):
    """Return the section body as a shell $(...) capture holds
    it: latin-1 text without its trailing newlines."""
    try:
        result = subprocess.run(
            [str(PLAN_READER), "section", path, marker, pattern],
            stdout=subprocess.PIPE,
            check=False,
        )
    except OSError as error:
        raise CheckError(2, f"error: cannot run {PLAN_READER}: {error.strerror}") from None
    if result.returncode != 0:
        raise CheckError(result.returncode, None)
    return result.stdout.decode("latin-1").rstrip("\n")


def strip_fenced_lines(text, *, source):
    lines = text.split("\n")
    events, opener_line = FENCES["scan_fence_events"](lines)
    if opener_line is not None:
        raise CheckError(2, f"error: unclosed code fence opened at line {opener_line} in {source}")
    return [line for line, event in zip(lines, events) if not event.event and not event.in_fence]


def is_checklist_valid(category, *, labels, checklist, spec_file):
    prose_lines = strip_fenced_lines(checklist, source=spec_file)
    bullets = [line.removeprefix(BULLET_PREFIX) for line in prose_lines if line.startswith(BULLET_PREFIX)]
    matches, extras = classify_rows(bullets, labels=labels)
    if not matches:
        return is_opted_out(category, labels=labels, prose_lines=prose_lines)

    extra_rows = [f"  - extra (unrecognized row): {bullet}" for bullet in extras if bullet]
    problems = [*label_problems(labels, matches=matches), *extra_rows]
    if problems:
        write_stderr_lines([*problems, f"FAIL: {category.name} checklist has violations (above)."])
        return False
    print(f"OK: {category.name} checklist is complete.")
    return True


def classify_rows(bullets, *, labels):
    """Split bullets into (label, value) rows naming a taxonomy
    label and the rows naming none."""
    matches, extras = [], []
    for bullet in bullets:
        label = next((label for label in labels if bullet.startswith(label + ":")), None)
        if label is None:
            extras.append(bullet)
        else:
            matches.append((label, bullet[len(label) + 1:].strip(" \t")))
    return matches, extras


def is_opted_out(category, *, labels, prose_lines):
    if any(category.opt_out.match(line) for line in prose_lines):
        print(f"OK: {category.name} checklist opted out (DECISION marker).")
        return True
    write_stderr_lines(
        [f"FAIL: {category.name} checklist has no rows and no opt-out:", *(f"  - missing: {label}" for label in labels)]
    )
    return False


def label_problems(labels, *, matches):
    problems = []
    for label in labels:
        values = [value for matched_label, value in matches if matched_label == label]
        if not values:
            problems.append(f"  - missing: {label}")
        elif len(values) > 1:
            problems.append(f"  - extra (instantiated {len(values)} times): {label}")
        elif not ROW_VALUE.fullmatch(values[0]):
            problems.append(f'  - malformed: {label} -> "{values[0]}"')
    return problems


def write_stderr_lines(lines):
    sys.stderr.buffer.write("".join(line + "\n" for line in lines).encode("latin-1"))


def print_help():
    print("""Usage: check-coverage-checklists.py <spec-file> [<taxonomy-file>]

Checks a spec's '## Coverage Checklists' against the coverage taxonomy.
Each of the boundary and failure-category checklists must hold one
'- <label>: covered (...)' or '- <label>: N/A - <reason>' row per taxonomy
label, or opt out with '**DECISION:** Skip <name> checklist because ...'.
Rows inside code fences are examples and are ignored. Without a taxonomy
file, the test-standards taxonomy is read.

stdin: unused
stdout: one OK line per checklist that passes
stderr: each missing, duplicated, malformed or unrecognized row
exit: 0 when every checklist passes or the spec has none, 1 for a
      checklist violation, 2 for bad usage, a missing or unreadable
      input, a taxonomy category with no rows or an unclosed code fence""")


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

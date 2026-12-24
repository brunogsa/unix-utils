#!/usr/bin/env python3

import importlib.util
import re
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
USAGE = "usage: check-ac-references.py <doc> [<doc>...]"

APPENDIX_HEADING = re.compile(r"^# Appendix\b")
SECTION_HEADING = re.compile(r"^## ")
BREAKDOWN_HEADING = re.compile(r"^## Task Breakdown[ \t]*$")
BREAKDOWN_ENTRY_HEADING = re.compile(r"^### ")

# A PR Breakdown entry's `**Covers**:` line is the PR coverage
# list, exempt as a whole line.
PR_COVERAGE_LIST = re.compile(r"^\*\*Covers\*\*:")
AC_FIELD = re.compile(r"\*\*Testable Acceptance criteria\*\*")

# The criteria field ends at the entry's next field marker or
# its next `### ` entry heading, never at a blank line between
# long criteria bullets.
FIELD_MARKER = re.compile(r"^\*\*[^*]+\*\*:")

# Each pattern matches only the anchor, so the rest of the line
# is still scanned.
LINE_ANCHORS = (
    re.compile(r"^### Retired: (?:UTAC|DTAC)-\d+"),
    re.compile(r"^[ \t]*- \*\*(?:UTAC|DTAC)-\d+\*\*"),
)

# check-ac-coverage.py's PROSE_AC_MARKER, the one line it
# accepts as coverage of a prose criterion.
PROSE_MARKER = re.compile(
    r"^[ \t]*// (?:UTAC|DTAC)-\d+ - prose, verified by direct-coder diff review, no test[ \t]*$"
)

# Every token is anchored by a literal (`AC-`, `T`, `[`), so the
# repeats cannot backtrack catastrophically on a long line.
TRAILING_ANNOTATION = re.compile(
    r"//[ \t]*(?:(?:UTAC|DTAC)-\d+[ \t]*)+(?:T\d+[ \t]*)*(?:\[on-demand\][ \t]*)?$"
)

# The fence rule is shared repo-wide; loaded by path because the
# hyphenated name blocks an import.
PARSE_FENCES = SCRIPT_DIR.parents[2] / "scripts" / "parse-fences.py"
_spec = importlib.util.spec_from_file_location("parse_fences", PARSE_FENCES)

try:
    if _spec is None or _spec.loader is None:
        raise ImportError("no import spec")
    parse_fences = importlib.util.module_from_spec(_spec)
    _spec.loader.exec_module(parse_fences)
except Exception as error:
    print(
        f"check-ac-references.py: cannot load {PARSE_FENCES}: {error}",
        file=sys.stderr,
    )
    sys.exit(2)

toggle_fence = parse_fences.toggle_fence

sys.path.insert(0, str(SCRIPT_DIR.parents[2] / "scripts" / "plan_tasks"))
criterion_grammar = importlib.import_module("criterion_grammar")


def strip_anchors(text, is_fenced):
    """The line with every anchor removed, leaving only the text
    an ID citation would be prose in."""
    if is_fenced:
        if PROSE_MARKER.match(text):
            return ""
        return TRAILING_ANNOTATION.sub("", text)
    if PR_COVERAGE_LIST.match(text):
        return ""
    heading = criterion_grammar.CRITERION_HEADING.match(text)
    if heading:
        return heading.group("title")
    for anchor in LINE_ANCHORS:
        text = anchor.sub("", text, count=1)
    return text


def read_field_state(text, in_breakdown, in_ac_field):
    """The `(in_breakdown, in_ac_field, is_field_line)` state
    after one unfenced line, where `is_field_line` marks a line
    inside the criteria field, exempt as a whole."""
    if SECTION_HEADING.match(text):
        return bool(BREAKDOWN_HEADING.match(text)), False, False
    if not in_breakdown:
        return False, False, False
    if BREAKDOWN_ENTRY_HEADING.match(text):
        return True, False, False

    # The field's tokens sit on the lines below its marker; the
    # marker line itself is never read, so an ID there is still
    # prose.
    if AC_FIELD.search(text):
        return True, True, False

    if FIELD_MARKER.match(text):
        return True, False, False
    return True, in_ac_field, in_ac_field


def find_citations(lines):
    """1-based numbers of the lines citing an ID outside an
    anchor."""
    citations = []
    in_fence = False
    fence_char = ""
    fence_len = 0
    in_breakdown = False
    in_ac_field = False
    in_appendix = False
    in_pr = False
    in_coverage = False

    for number, text in enumerate(lines, start=1):
        in_fence, fence_char, fence_len = toggle_fence(
            text, in_fence, fence_char, fence_len
        )
        if not in_fence and APPENDIX_HEADING.match(text):
            in_appendix = True

        is_field_line = False
        if not in_fence:
            if SECTION_HEADING.match(text):
                in_pr = text.rstrip() == "## PR Breakdown"
                in_coverage = False
            if FIELD_MARKER.match(text) or BREAKDOWN_ENTRY_HEADING.match(text) or text == "</details>":
                in_coverage = in_pr and text.rstrip() in ("**Acceptance criteria**:", "**Tests**:", "**Proofs**:")
            if in_coverage and re.fullmatch(r"- \[.+\]\(#[^\s()]+\)", text):
                continue
            in_breakdown, in_ac_field, is_field_line = read_field_state(
                text, in_breakdown, in_ac_field
            )
        if is_field_line or in_appendix:
            continue

        if criterion_grammar.CRITERION_ID.search(strip_anchors(text, in_fence)):
            citations.append(number)

    return citations


def find_legacy_ids(lines):
    """1-based numbers of the lines holding a legacy id
    anywhere, fenced or below the appendix line included."""
    return [
        number
        for number, text in enumerate(lines, start=1)
        if criterion_grammar.LEGACY_ID.search(text)
    ]


def read_lines(path):
    try:
        return Path(path).read_text(encoding="utf-8").splitlines()
    except FileNotFoundError:
        print(f"error: file not found: {path}", file=sys.stderr)
    except (OSError, UnicodeDecodeError) as error:
        print(f"error: cannot read {path}: {error}", file=sys.stderr)
    sys.exit(2)


def print_help():
    print(USAGE)
    print("""Flag UTAC and DTAC references in prose before the appendix.
Criterion headings, coverage lists, test annotations and task criteria
may use IDs. The rest of each criterion title is still checked.
Legacy criterion IDs fail anywhere in the document.
Exit 0 for no citations, 1 for findings and 2 for usage or read errors.""")


def main():
    args = sys.argv[1:]
    if args and args[0] in ("-h", "--help"):
        print_help()
        return 0
    if not args:
        print(USAGE, file=sys.stderr)
        return 2

    documents = [(path, read_lines(path)) for path in args]

    found = False
    for path, lines in documents:
        for number in find_legacy_ids(lines):
            print(criterion_grammar.legacy_failure(path, number, "id"))
            found = True
        for number in find_citations(lines):
            print(f"{path}:{number}: {lines[number - 1]}")
            found = True

    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())

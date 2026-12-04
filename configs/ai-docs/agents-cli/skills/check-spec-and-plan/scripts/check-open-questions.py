#!/usr/bin/env -S PYTHONCOERCECLOCALE=0 python3
import os
import re
import runpy
import subprocess
import sys
from pathlib import Path

AGENTS_CLI = Path(__file__).resolve().parents[3]
FENCES = runpy.run_path(str(AGENTS_CLI / "scripts" / "parse-fences.py"))
PLAN_READER = AGENTS_CLI / "scripts" / "read-plan-tasks"

USAGE = "usage: check-open-questions.py <plan-file> [<spec-file>]"
OPEN_QUESTIONS_PATTERN = "^Open Questions[[:space:]]*$"
OPEN_QUESTIONS_HEADING = re.compile(r"## Open Questions[ \t]*")
QUESTION_MARKER = "**QUESTION:**"


class CheckError(Exception):
    """A document the check cannot read; message is None when
    the failing tool already wrote its own diagnostic."""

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

    for doc in args:
        if not os.path.isfile(doc):
            print(f"error: file not found: {doc}", file=sys.stderr)
            return 2

    found = 0
    for doc in args:
        try:
            questions = find_unsettled_questions(doc)
        except CheckError as error:
            if error.message:
                print(error.message, file=sys.stderr)
            return error.status
        if questions:
            found = 1
            write_stderr_lines([f"unsettled Open Questions in {doc}:", *questions])
    return found


def find_unsettled_questions(doc):
    """Return the '**QUESTION:**' lines of the doc's Open
    Questions section that sit outside every code fence.

    Fences may be indented under a list item there, so the scan
    tolerates leading spaces and tabs.
    """
    section_lines = read_section_lines(doc)
    heading_line = find_heading_line(read_lines(doc))
    events, opener_line = FENCES["scan_fence_events"](section_lines, indent=True)
    if opener_line is not None:
        raise CheckError(
            2, f"error: unclosed code fence opened at line {opener_line + heading_line} in {doc}"
        )
    return [
        line
        for line, event in zip(section_lines, events)
        if not event.event and not event.in_fence and QUESTION_MARKER in line
    ]


def read_section_lines(doc):
    try:
        result = subprocess.run(
            [str(PLAN_READER), "section", doc, "##", OPEN_QUESTIONS_PATTERN],
            stdout=subprocess.PIPE,
            check=False,
        )
    except OSError as error:
        raise CheckError(2, f"error: cannot run {PLAN_READER}: {error.strerror}") from None
    if result.returncode != 0:
        raise CheckError(result.returncode, None)

    # A shell $(...) capture drops every trailing newline, and
    # the line numbers the fence error reports count from that
    # text.
    return result.stdout.decode("latin-1").rstrip("\n").split("\n")


def read_lines(doc):
    with open(doc, "rb") as document:
        text = document.read().decode("latin-1")
    lines = text.split("\n")
    if text.endswith("\n"):
        lines.pop()
    return lines


def find_heading_line(lines):
    """Return the document line number of the column-zero
    '## Open Questions' heading outside a fence, or 0."""
    events, _ = FENCES["scan_fence_events"](lines)
    for number, (line, event) in enumerate(zip(lines, events), start=1):
        if not event.in_fence and OPEN_QUESTIONS_HEADING.fullmatch(line):
            return number
    return 0


def write_stderr_lines(lines):
    sys.stderr.buffer.write("".join(line + "\n" for line in lines).encode("latin-1"))


def print_help():
    print("""Usage: check-open-questions.py <plan-file> [<spec-file>]

Fails while a plan or spec still holds an open question. Each
document's '## Open Questions' section must carry no '**QUESTION:**'
line outside a code fence. Fences there may be indented under a list
item.

stdin: unused
stdout: unused
stderr: each unsettled question, under the document it came from
exit: 0 when every question is settled, 1 when one is still open,
      2 for bad usage, a missing file or an unclosed code fence""")


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

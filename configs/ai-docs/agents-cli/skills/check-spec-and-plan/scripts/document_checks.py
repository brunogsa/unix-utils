import re
import sys
from pathlib import Path

DOC_KIND = re.compile(r"^# (Plan|Spec)\b")


class CheckError(Exception):
    """A check that cannot finish; message is None when the
    failing tool already wrote its own diagnostic."""

    def __init__(self, status, message):
        super().__init__(message)
        self.status = status
        self.message = message


def run_document_check(args, *, usage, print_help, check):
    if args == ["--help"]:
        print_help()
        return 0
    if len(args) != 1:
        print(usage, file=sys.stderr)
        return 2
    path = args[0]
    try:
        text = Path(path).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as error:
        print(f"error: cannot read {path}: {error}", file=sys.stderr)
        return 2
    kind = DOC_KIND.match(read_first_heading_line(text))
    if kind is None:
        print(f"error: {path} opens with neither '# Plan' nor '# Spec'", file=sys.stderr)
        return 2
    return check(path, text, kind.group(1))


def read_first_heading_line(text):
    lines = text.lstrip().split("\n")
    if lines[0].strip() == "---":
        closing = next((index for index, line in enumerate(lines[1:], start=1) if line.strip() == "---"), None)
        if closing is not None:
            lines = lines[closing + 1:]
    return next((line for line in lines if line.strip()), "")


def bulleted(items):
    return [f"  - {item}" for item in items]


def write_stderr_lines(lines):
    sys.stderr.buffer.write("".join(line + "\n" for line in lines).encode("latin-1"))

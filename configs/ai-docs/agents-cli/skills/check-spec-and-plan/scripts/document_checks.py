import re
import runpy
import sys
from functools import cache
from pathlib import Path

DOC_KIND = re.compile(r"^# (Plan|Spec)\b")


class CheckError(Exception):
    """A check that cannot finish; message is None when the
    failing tool already wrote its own diagnostic."""

    def __init__(self, status, message):
        super().__init__(message)
        self.status = status
        self.message = message


@cache
def section_reader():
    script = Path(__file__).resolve().parents[3] / "scripts" / "plan_tasks" / "plan-section.py"
    return runpy.run_path(str(script))


def read_section(path, *, marker, pattern):
    reader = section_reader()
    try:
        lines = reader["read_plan_section"](path, marker=marker, pattern=pattern)
    except reader["PlanSectionError"] as error:
        if error.message:
            reader["write_error"](error.message)
        raise CheckError(error.status, None) from error
    return b"\n".join(lines or []).decode("latin-1").rstrip("\n")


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

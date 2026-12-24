#!/usr/bin/env -S PYTHONCOERCECLOCALE=0 python3
import os
import re
import runpy
import string
import subprocess
import sys
from pathlib import Path


SCRIPTS = Path(__file__).resolve().parents[1]
FENCES = runpy.run_path(str(SCRIPTS / "parse-fences.py"))
FENCE_CLOSER_WHITESPACE = " \t"
USAGE = "usage: plan-section.py <plan-file> <marker> <heading-pattern>"
LINK_BULLET = re.compile(r"- \[(.+)\]\((#[^\s()]+)\)")
ESCAPED_PUNCTUATION = re.compile(r"\\([" + re.escape(string.punctuation) + r"])")
ENTRY_LINK = re.compile(r"(Task |PR-)([0-9]+)(?:\. .+)?")
STATUS = r"(?:\[(?:Doing|Done|Blocked|Deferred|Dropped)\][ \t]*)?"
SPLIT_TITLE = re.compile(STATUS + r"Forced refactors split out of (PR-\d+)")
FIELD = re.compile(r"\*\*([^*]+)\*\*:[ \t]*(.*)")


def main(args):
    if args in (["-h"], ["--help"]):
        print_help()
        return 0
    if len(args) != 3:
        print(USAGE, file=sys.stderr)
        return 2

    plan_file, marker, pattern = args
    try:
        body = read_plan_section(plan_file, marker=marker, pattern=pattern)
    except PlanSectionError as error:
        if error.message:
            write_error(error.message)
        return error.status

    for line in body or []:
        sys.stdout.buffer.write(line + b"\n")
    return 0


class PlanSectionError(Exception):
    """A plan the readers cannot trust; message is None when the
    failing tool already wrote its own diagnostic."""

    def __init__(self, status, message):
        super().__init__(message)
        self.status = status
        self.message = message


def linked_bullet(text):
    link = LINK_BULLET.fullmatch(text.rstrip())
    if not link or "](" in link[1]:
        return None
    return ESCAPED_PUNCTUATION.sub(r"\1", link[1]), link[2]


def linked_entry_fields(lines):
    fields = {}
    values = None
    for line in lines:
        field = FIELD.fullmatch(line)
        if field:
            values = [field[2]] if field[2] else []
            fields.setdefault(field[1], values)
        elif line.strip() == "</details>":
            values = None
        elif values is not None and line.strip():
            values.append(line)
    return fields


def entry_anchor(kind, *, number):
    return f"#{kind.lower()}-{number}"


def linked_ids(lines, *, allow_pr=False):
    tasks = []
    prs = []
    if lines == ["- none"]:
        return tasks, prs
    if not lines:
        raise PlanSectionError(1, "error: expected linked bullets or '- none'")
    for line in lines:
        link = linked_bullet(line)
        ref = ENTRY_LINK.fullmatch(link[0]) if link else None
        if not ref or (ref[1] == "PR-" and not allow_pr):
            raise PlanSectionError(1, f"error: invalid dependency or task link: {line}")
        kind = "task" if ref[1] == "Task " else "pr"
        if link[1] != entry_anchor(kind, number=ref[2]):
            raise PlanSectionError(1, f"error: link target disagrees with label: {line}")
        if kind == "task":
            tasks.append(ref[2])
        else:
            prs.append(f"PR-{ref[2]}")
    return tasks, prs


def read_plan_section(plan_file, *, marker, pattern):
    """Return the first matching section's lines as bytes, or
    None when no heading matches.

    """
    section = read_plan_section_with_start(plan_file, marker=marker, pattern=pattern)
    return section[1] if section is not None else None


def read_plan_section_with_start(plan_file, *, marker, pattern):
    records, fence_lines = read_fenced_plan(plan_file)
    try:
        return find_section(records, fence_lines=fence_lines, marker=marker, pattern=pattern)
    except subprocess.CalledProcessError as error:
        raise PlanSectionError(error.returncode, None) from None
    except OSError as error:
        raise PlanSectionError(
            2, f"error: cannot run awk to match plan headings in {plan_file}: {error.strerror}"
        ) from None


def read_fenced_plan(plan_file):
    """Return the plan's records as bytes and as latin-1 text.

    The whole plan must close every fence, because an unclosed
    one makes every later heading ambiguous.
    """
    try:
        records = read_records(plan_file)
    except FileNotFoundError:
        raise PlanSectionError(2, f"error: plan file not found: {plan_file}") from None
    except OSError as error:
        raise PlanSectionError(
            2, f"error: cannot read plan file {plan_file}: {error.strerror}"
        ) from None

    fence_lines = [record.decode("latin-1") for record in records]
    opener_line = FENCES["find_unclosed_fence"](
        fence_lines, closing_whitespace=FENCE_CLOSER_WHITESPACE
    )
    if opener_line is not None:
        raise PlanSectionError(
            2, f"error: unclosed code fence opened at line {opener_line} in {plan_file}"
        )
    return records, fence_lines


def read_records(plan_file):
    if not os.path.isfile(plan_file):
        raise FileNotFoundError(plan_file)

    with open(plan_file, "rb") as document:
        return [record.removesuffix(b"\n") for record in document]


def find_section(records, *, fence_lines, marker, pattern):
    prefix = os.fsencode(marker) + b" "
    headings = heading_rows(records, fence_lines=fence_lines, prefix=prefix)
    titles = [records[row][len(prefix):] for row in headings]
    matches = matching_rows(titles, pattern=pattern)
    if not matches:
        return None

    first_match = matches[0]
    start_row = headings[first_match] + 1
    next_heading = first_match + 1
    stop_row = headings[next_heading] if next_heading < len(headings) else len(records)
    return start_row + 1, without_trailing_formatting(records[start_row:stop_row])


def heading_rows(records, *, fence_lines, prefix):
    headings = []
    in_fence, fence_marker, fence_length = False, "", 0
    for row, (record, fence_line) in enumerate(zip(records, fence_lines)):
        in_fence, fence_marker, fence_length = FENCES["toggle_fence"](
            fence_line,
            in_fence,
            fence_marker,
            fence_length,
            closing_whitespace=FENCE_CLOSER_WHITESPACE,
        )
        if not in_fence and record.startswith(prefix):
            headings.append(row)
    return headings


def matching_rows(records, *, pattern):
    if not records:
        return []

    # Keep the host AWK's POSIX regex and locale rules.
    matched = subprocess.run(
        ["awk", "-v", f"pat={pattern}", "$0 ~ pat { print NR - 1 }"],
        input=b"\n".join(records) + b"\n",
        stdout=subprocess.PIPE,
        check=True,
    )
    return [int(number) for number in matched.stdout.splitlines()]


def without_trailing_formatting(body):
    formatting_rows = set(matching_rows(body, pattern=r"^(---)?[[:space:]]*$"))
    end = end_before_blank_lines(body, formatting_rows=formatting_rows, end=len(body))
    if end - 1 in formatting_rows:
        end = end_before_blank_lines(body, formatting_rows=formatting_rows, end=end - 1)
    return body[:end]


def end_before_blank_lines(body, *, formatting_rows, end):
    while end - 1 in formatting_rows and not body[end - 1].startswith(b"---"):
        end -= 1
    return end


def write_error(message):
    sys.stderr.buffer.write(os.fsencode(message + "\n"))


def print_help():
    print("""plan-section.py - extract the first matching Markdown section

Usage:
  read-plan-tasks.py section <plan-file> <marker> <heading-pattern>
  plan-section.py <plan-file> <marker> <heading-pattern>

Pass a heading marker such as ## or ###. The POSIX extended regular
expression matches the heading text after the marker and one space.
Anchor both ends for an exact match. Use [.] to match a literal dot.
The next heading at the same level ends the section. Fenced headings
are ignored. Trailing blank lines and a final divider are trimmed.

stdin: unused
stdout: section body, or empty if no heading matches
exit: 0 on success, 2 for invalid input or an unclosed code fence""")


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

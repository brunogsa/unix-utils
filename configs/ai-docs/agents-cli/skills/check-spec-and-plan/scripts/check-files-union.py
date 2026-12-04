#!/usr/bin/env -S PYTHONCOERCECLOCALE=0 python3
import os
import sys

USAGE = "usage: check-files-union.py <plan-file>"
TASK_DETAILS = "Task Details"
FILES_UNION = "Files to Create or Modify"
FILES_BLOCK_LABEL = "**Files (logical order)**:"
NOT_APPLICABLE_ROW = "- N/A"


def main(args):
    if args in (["-h"], ["--help"]):
        print_help()
        return 0
    if len(args) != 1:
        print(USAGE, file=sys.stderr)
        return 2

    plan_file = args[0]
    if not os.path.isfile(plan_file):
        print(f"error: plan file not found: {plan_file}", file=sys.stderr)
        return 2

    entries = read_file_entries(read_lines(plan_file))
    for heading in (TASK_DETAILS, FILES_UNION):
        if heading not in entries.seen_headings:
            print(f"error: no '## {heading}' section in {plan_file}", file=sys.stderr)
            return 2

    union = set(path_words(entries.union_spans))
    task_paths = path_words(entries.task_spans)
    missing = [path for path in task_paths if path not in union]
    if missing:
        write_stderr_lines(f"FAIL: per-task Files entry missing from files union: {path}" for path in missing)
        return 1
    print(f"OK: {len(task_paths)} per-task Files entries, all in the files union.")
    return 0


class FileEntries:
    def __init__(self):
        self.seen_headings = set()
        self.union_spans = []
        self.task_spans = []


def read_file_entries(lines):
    """Collect the first backtick span of each '- ' row under
    '## Files to Create or Modify', and of each '- ' row in a
    Task Details '**Files (logical order)**:' block. A blank
    line keeps the block open; any other line ends it."""
    entries = FileEntries()
    current_h2, in_files_block = "", False
    for line in lines:
        if line.startswith("## "):
            current_h2, in_files_block = line[3:], False
            entries.seen_headings.add(current_h2)
        elif current_h2 == FILES_UNION and line.startswith("- "):
            entries.union_spans.append(first_backtick_span(line))
        elif current_h2 == TASK_DETAILS:
            in_files_block = is_still_in_files_block(line, in_files_block=in_files_block)
            if in_files_block and line.startswith("- "):
                entries.task_spans.append(first_backtick_span(line))
    return entries


def is_still_in_files_block(line, *, in_files_block):
    if line.startswith(FILES_BLOCK_LABEL):
        return True
    return in_files_block and (line == "" or line.startswith("- "))


def first_backtick_span(line):
    if line.startswith(NOT_APPLICABLE_ROW) or line.count("`") < 2:
        return ""
    return line.split("`")[1]


def path_words(spans):
    """Split each span on blanks, as the shell's unquoted loop
    over the entries did, so a span holding a space yields one
    entry per word."""
    return [word for span in spans for word in span.replace("\t", " ").split(" ") if word]


def read_lines(path):
    with open(path, "rb") as document:
        text = document.read().decode("latin-1")
    lines = text.split("\n")
    if text.endswith("\n"):
        lines.pop()
    return lines


def write_stderr_lines(lines):
    sys.stderr.buffer.write("".join(line + "\n" for line in lines).encode("latin-1"))


def print_help():
    print("""Usage: check-files-union.py <plan-file>

Checks that every path a plan's '## Task Details' lists under a
'**Files (logical order)**:' block also appears in its
'## Files to Create or Modify' union. Each '- ' row's first backtick
span is its path; a '- N/A' row lists none.

stdin: unused
stdout: an OK line naming how many per-task entries were checked
stderr: each per-task path the union lacks
exit: 0 when the union holds every per-task path, 1 when one is
      missing, 2 for bad usage, a missing plan or a missing section""")


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

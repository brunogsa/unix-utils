#!/usr/bin/env python3
import re
import sys

import unified_diff


PROGRAM = "extract-commentable-lines.py"
USAGE = f"usage: {PROGRAM} <diff-file>   (see --help)"
HUNK_HEADER = re.compile(rb"^@@ -\d+(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")
NEW_FILE_HEADER = b"+++ "

# Git appends a tab to a ---/+++ label whose name contains a
# space.
NAME_WITH_SPACE_MARK = b"\t"


def print_help():
    print(f"""{PROGRAM} - list the new-file line numbers of
`+` lines in a unified diff.

Usage:
  {PROGRAM} <diff-file>
  gh pr diff 9 --repo owner/repo | {PROGRAM} -

Output: one `path:line` per `+` line (the set of lines safe
to anchor an inline comment on).

Examples:
  from file:
  {PROGRAM} /tmp/pr.diff

  from stdin:
  gh pr diff 1 --repo o/r | {PROGRAM} -
  {PROGRAM} /tmp/pr.diff | grep '^src/foo.ts:'""")


class AddedLineReader:
    """Read a unified diff line by line, returning "path:line"
    for each added line of a kept file."""

    def __init__(self):
        self.path = None
        self.line_number = 0
        self.old_lines_left = 0
        self.new_lines_left = 0

    def read(self, line):
        if self.old_lines_left > 0 or self.new_lines_left > 0:
            return self._read_hunk_line(line)
        self._read_header_line(line)
        return None

    def _read_hunk_line(self, line):
        marker = line[:1]
        if marker == b"+":
            self.new_lines_left -= 1
            return self._get_added_line_entry()
        if marker == b"-":
            self.old_lines_left -= 1
        elif marker == b" ":
            self.old_lines_left -= 1
            self.new_lines_left -= 1
            self.line_number += 1
        return None

    def _get_added_line_entry(self):
        number = self.line_number
        self.line_number += 1
        if self.path is None:
            return None
        return b"%s:%d" % (self.path, number)

    def _read_header_line(self, line):
        if line.startswith(NEW_FILE_HEADER):
            label = line[len(NEW_FILE_HEADER):].removesuffix(NAME_WITH_SPACE_MARK)
            self.path = unified_diff.get_side_path(label, b"b/")
            return
        hunk = HUNK_HEADER.match(line)
        if hunk:
            self.old_lines_left = int(hunk[1] or 1)
            self.line_number = int(hunk[2])
            self.new_lines_left = int(hunk[3] or 1)


def get_commentable_lines(diff):
    reader = AddedLineReader()
    entries = [reader.read(line) for line in diff.split(b"\n")]
    return b"".join(entry + b"\n" for entry in entries if entry is not None)


def main(args):
    if args[:1] in (["-h"], ["--help"]):
        print_help()
        return 0
    if len(args) != 1:
        print(USAGE, file=sys.stderr)
        return 1
    try:
        diff = unified_diff.read_diff(args[0])
    except OSError as error:
        print(f"{PROGRAM}: cannot read {args[0]}: {error.strerror or error}", file=sys.stderr)
        return 2
    sys.stdout.buffer.write(get_commentable_lines(diff))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

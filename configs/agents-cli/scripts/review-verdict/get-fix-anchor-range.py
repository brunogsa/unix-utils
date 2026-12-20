#!/usr/bin/env python3
"""get-fix-anchor-range.py - print the line range a finding's
**Fix anchor** pins in its fix commit."""

import re
import subprocess
import sys

HELP = """get-fix-anchor-range.py - Print the RIGHT-side line range of the fix commit's change to one path

Usage:
  get-fix-anchor-range.py <fix-sha> <path>

Run it inside the repo that holds the fix commit. The range is
read from `git diff -U0 <fix-sha>^ <fix-sha> -- <path>`: from
the first to the last line the fix changed in <path>, across
every hunk, counted in the fix commit's version of the file.

A hunk that only deletes lines changes no line of the new
version, so it counts as the line just before the deletion,
or line 1 when the deletion started at the top of the file.

stdout: "<start>-<end>", e.g. "42-43", for
  `**Fix anchor**: <fix-sha> <path>:<start>-<end> RIGHT`.
stderr: why no range could be printed.
exit: 0 on a range; 1 when the fix left <path> unchanged, or
  deleted or emptied it, leaving no line to anchor; 2 on a
  usage error or a git failure (unknown commit, a root commit
  with no parent, not a git repo)."""

# `@@ -a[,b] +c[,d] @@`: c is the first new-side line, d (1
# when omitted) the new-side line count.
HUNK_HEADER = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,(\d+))? @@", re.MULTILINE)
DELETED_FILE_TARGET = "\n+++ /dev/null\n"


def print_help():
    print(HELP)


def _git(*args):
    completed = subprocess.run(["git", *args], capture_output=True, text=True)
    if completed.returncode != 0:
        print(f"get-fix-anchor-range.py: git {args[0]} failed: {completed.stderr.strip()}", file=sys.stderr)
        sys.exit(2)
    return completed.stdout


def _hunk_lines(first, count):
    """The (first, last) new-side lines one hunk changed; a
    deletion-only hunk (count 0) names the line before it."""
    if count == 0:
        line = max(first, 1)
        return line, line
    return first, first + count - 1


def changed_range(diff_text):
    """(start, end) over every hunk of a -U0 diff of one path,
    or None when the diff holds no hunk."""
    hunks = [
        _hunk_lines(int(first), int(count) if count else 1)
        for first, count in HUNK_HEADER.findall(diff_text)
    ]
    if not hunks:
        return None
    return min(first for first, _ in hunks), max(last for _, last in hunks)


def _has_no_line_left(fix_sha, path, diff_text):
    if DELETED_FILE_TARGET in diff_text:
        return True
    return _git("cat-file", "-s", f"{fix_sha}:{path}").strip() == "0"


def main(args):
    if args in (["--help"], ["-h"]):
        print_help()
        return 0
    if len(args) != 2 or any(arg.startswith("-") for arg in args):
        print("usage: get-fix-anchor-range.py <fix-sha> <path>; see --help", file=sys.stderr)
        return 2
    fix_sha, path = args
    diff_text = _git("diff", "-U0", "--no-color", "--no-ext-diff", f"{fix_sha}^", fix_sha, "--", path)
    line_range = changed_range(diff_text)
    if line_range is None:
        print(f"get-fix-anchor-range.py: {fix_sha} left {path} unchanged", file=sys.stderr)
        return 1
    if _has_no_line_left(fix_sha, path, diff_text):
        print(f"get-fix-anchor-range.py: {fix_sha} leaves no line in {path} to anchor", file=sys.stderr)
        return 1
    print(f"{line_range[0]}-{line_range[1]}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

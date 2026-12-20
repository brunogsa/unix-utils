#!/usr/bin/env python3
"""Print the line numbers of a file that are new against HEAD
and, during a merge, against every merged commit too.

Callers read the result as the scope of --changed-only runs,
so the helper is also importable: `changed_lines(file)`
returns the same numbers and raises ChangedLinesError where
the command exits non-zero.
"""

import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

PROGRAM = "get-changed-lines.py"
EDITED_LINES_VARIABLE = "DOC_STANDARDS_EDITED_LINES"
DIGITS_AND_SPACES = re.compile(r"[0-9 ]*")
HUNK_HEADER = re.compile(r"^@@ \S+ \+(\d+)(?:,(\d+))? ", re.MULTILINE)
USAGE_STATUS = 2


class ChangedLinesError(Exception):
    """A scope that could not be determined. `str(error)` is
    the stderr line the command prints, empty when git already
    said it."""

    def __init__(self, message, status=USAGE_STATUS):
        super().__init__(message)
        self.status = status


def git(repo, *args):
    return subprocess.run(
        ["git", "-C", str(repo), *args],
        stdin=subprocess.DEVNULL,
        capture_output=True,
        check=False,
    )


def locate_in_repository(file):
    if shutil.which("git") is None:
        raise ChangedLinesError(f"{PROGRAM}: git not found")
    if not os.path.isfile(file):
        raise ChangedLinesError(f"{PROGRAM}: no such file: {file}")
    file_dir = os.path.realpath(os.path.dirname(file) or ".")
    abs_file = os.path.join(file_dir, os.path.basename(file))
    top_level = git(file_dir, "rev-parse", "--show-toplevel")
    if top_level.returncode != 0:
        if git(file_dir, "rev-parse", "--is-inside-work-tree").returncode != 0:
            raise ChangedLinesError(f"{PROGRAM}: not inside a git work tree")
        raise ChangedLinesError(os.fsdecode(top_level.stderr).strip(), top_level.returncode)
    repo_root = os.fsdecode(top_level.stdout).rstrip("\n")
    prefix = repo_root + "/"
    if not abs_file.startswith(prefix):
        raise ChangedLinesError(f"{PROGRAM}: {file} is outside the git work tree")
    return repo_root, abs_file[len(prefix) :]


def edited_line_numbers(environ):
    """The caller's edited-line set, or None when it is unset or
    anything but space-separated numbers, so a bad value never
    hides a line."""
    value = environ.get(EDITED_LINES_VARIABLE, "")
    if not re.search(r"\d", value) or not DIGITS_AND_SPACES.fullmatch(value):
        return None
    return sorted({int(token) for token in value.split(" ") if token})


def count_lines(path):
    content = Path(path).read_bytes()
    return content.count(b"\n") + (1 if content and not content.endswith(b"\n") else 0)


def is_untracked(repo_root, rel_file):
    listing = git(repo_root, "ls-files", "--others", "--exclude-standard", "--", rel_file)
    return listing.stdout.rstrip(b"\n") != b""


def rename_source(repo_root, rel_file, commit):
    """Without the rename source, a renamed file is absent at
    `commit` and every line reads as changed. Paths are
    NUL-separated so spaces and quotes survive."""
    listing = git(repo_root, "diff", "-M", "-z", "--name-status", commit)
    fields = listing.stdout.split(b"\0")[:-1]
    target = os.fsencode(rel_file)
    index = 0
    while index + 1 < len(fields):
        is_rename = fields[index].startswith(b"R")
        if is_rename and index + 2 < len(fields) and fields[index + 2] == target:
            return os.fsdecode(fields[index + 1])
        index += 3 if is_rename else 2
    return None


def lacks_baseline(repo_root, rel_file):
    in_head = git(repo_root, "cat-file", "-e", f"HEAD:{rel_file}").returncode == 0
    return not in_head and rename_source(repo_root, rel_file, "HEAD") is None


def merged_commits(repo_root):
    merge_head = git(repo_root, "rev-parse", "--git-path", "MERGE_HEAD")
    if merge_head.returncode != 0:
        raise ChangedLinesError(os.fsdecode(merge_head.stderr).strip(), merge_head.returncode)
    merge_head_file = Path(repo_root, os.fsdecode(merge_head.stdout).rstrip("\n"))
    if not merge_head_file.is_file():
        return []
    return [line.strip() for line in merge_head_file.read_text().splitlines() if line.strip()]


def added_lines_against(repo_root, rel_file, commit):
    source = rename_source(repo_root, rel_file, commit)
    paths = [source, rel_file] if source else [rel_file]
    diff = git(repo_root, "diff", "-U0", "-M", commit, "--", *paths)
    if diff.returncode != 0:
        raise ChangedLinesError("", diff.returncode)
    added = set()
    for match in HUNK_HEADER.finditer(os.fsdecode(diff.stdout)):
        start = int(match.group(1))
        count = 1 if match.group(2) is None else int(match.group(2))
        added.update(range(start, start + count))
    return added


def changed_lines(file, environ=None):
    environ = os.environ if environ is None else environ
    repo_root, rel_file = locate_in_repository(file)
    edited = edited_line_numbers(environ)
    if is_untracked(repo_root, rel_file):
        if edited is not None:
            return edited
        return list(range(1, count_lines(Path(repo_root, rel_file)) + 1))
    if edited is not None and lacks_baseline(repo_root, rel_file):
        return edited
    commits = ["HEAD", *merged_commits(repo_root)]
    new_against_each = [added_lines_against(repo_root, rel_file, commit) for commit in commits]
    return sorted(set.intersection(*new_against_each))


def read_only_changed_lines(file, scope=None):
    if scope is None:
        return set(changed_lines(file))
    if file not in scope:
        scope[file] = set(changed_lines(file))
    return scope[file]


def print_help():
    print(f"""{PROGRAM} - print a file's lines that are new in git

usage: {PROGRAM} <file>

A line counts as new when it is new against HEAD and, during
a merge, against every merged commit too. An untracked file
counts every line, or only the {EDITED_LINES_VARIABLE} set.

env: {EDITED_LINES_VARIABLE}, space-separated line numbers
stdout: one line number per row
exit: 0 on success, 2 on bad input, git's status on git errors""")


def main(argv):
    if argv in (["--help"], ["-h"]):
        print_help()
        return 0
    if len(argv) != 1:
        print(f"usage: {PROGRAM} <file>", file=sys.stderr)
        return USAGE_STATUS
    try:
        lines = changed_lines(argv[0])
    except ChangedLinesError as error:
        if str(error):
            print(error, file=sys.stderr)
        return error.status
    sys.stdout.write("".join(f"{number}\n" for number in lines))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

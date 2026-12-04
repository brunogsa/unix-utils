#!/usr/bin/env python3
from pathlib import Path
import sys

import unified_diff


PROGRAM = "extract-skipped-files.py"
USAGE = f"usage: {PROGRAM} <diff-file> <output-dir>   (see --help)"
GIT_HEADER = b"diff --git "
DELETED_FILE_MODE = b"deleted file mode "
BINARY_FILES = b"Binary files "
BINARY_DIFFER = b" differ"
GIT_BINARY_PATCH = b"GIT binary patch"
BINARY_LIST = "skipped-binary.txt"
DELETED_LIST = "skipped-deleted.txt"


def print_help():
    print(f"""{PROGRAM} - list binary and deleted files from a
unified diff.

Usage:
  {PROGRAM} <diff-file> <output-dir>
  gh pr diff 1234 --repo owner/repo \\
    | {PROGRAM} - <output-dir>

Output: writes two files into <output-dir>:
  {BINARY_LIST}   - one path per line, files the diff
                         reports as binary

  {DELETED_LIST}  - one path per line, files removed by
                         the diff

Examples:
  {PROGRAM} /tmp/pr.diff /tmp/pr-review-42/
  gh pr diff 1 --repo o/r | {PROGRAM} - /tmp/work/""")


def get_old_header_path(line):
    old, _ = unified_diff.get_name_pair(line[len(GIT_HEADER):], b" ")
    return unified_diff.get_side_path(old, b"a/")


def get_binary_path(line):
    names = line[len(BINARY_FILES):].removesuffix(BINARY_DIFFER)
    old, new = unified_diff.get_name_pair(names, b" and ")
    return unified_diff.get_side_path(old, b"a/") or unified_diff.get_side_path(new, b"b/")


def get_skipped_paths(diff):
    """Return (binary, deleted) path lists in diff order."""
    binary, deleted, header_path = [], [], None
    for line in diff.split(b"\n"):
        if line.startswith(GIT_HEADER):
            header_path = get_old_header_path(line)
        elif line.startswith(BINARY_FILES):
            binary.append(get_binary_path(line))
        elif line == GIT_BINARY_PATCH and header_path is not None:
            binary.append(header_path)
        elif line.startswith(DELETED_FILE_MODE) and header_path is not None:
            deleted.append(header_path)
    return binary, deleted


def write_list(path, entries):
    path.write_bytes(b"".join(entry + b"\n" for entry in entries))


def main(args):
    if args[:1] in (["-h"], ["--help"]):
        print_help()
        return 0
    if len(args) != 2:
        print(USAGE, file=sys.stderr)
        return 1
    source, out_dir = args
    try:
        diff = unified_diff.read_diff(source)
    except OSError as error:
        print(f"{PROGRAM}: cannot read {source}: {error.strerror or error}", file=sys.stderr)
        return 2
    binary, deleted = get_skipped_paths(diff)
    try:
        Path(out_dir).mkdir(parents=True, exist_ok=True)
        write_list(Path(out_dir) / BINARY_LIST, binary)
        write_list(Path(out_dir) / DELETED_LIST, deleted)
    except OSError as error:
        print(f"{PROGRAM}: cannot write the lists into {out_dir}: {error.strerror or error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

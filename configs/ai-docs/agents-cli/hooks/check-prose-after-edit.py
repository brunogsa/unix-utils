#!/usr/bin/env python3
# PostToolUse surfaces findings to the author through stderr
# with exit 2.

import json
import os
import sys
from pathlib import Path

CHECK_PROSE = Path(__file__).resolve().parent.parent / "scripts" / "check-prose-file.py"
WRITE_TOOLS = ("Write", "Edit")


def read_payload():
    try:
        payload = json.load(sys.stdin)
    except (OSError, ValueError):
        return {}
    return payload if isinstance(payload, dict) else {}


def locate_edited_lines(tool_input, file_path):
    """Return the line numbers an Edit's new_string occupies in
    the post-edit file, every occurrence, space-separated;
    empty when new_string is empty or absent.

    Every occurrence, even without replace_all: the payload
    never says which copy the Edit wrote. The match is a
    substring one, so a short new_string also marks any other
    line containing it, re-reporting that line's old violations.
    """
    new = tool_input.get("new_string")
    if not isinstance(new, str) or not new:
        return ""
    try:
        with open(file_path, encoding="utf-8", errors="surrogateescape", newline="") as handle:
            text = handle.read()
    except (OSError, ValueError):
        return ""
    written = new[:-1] if new.endswith("\n") else new
    line_count = written.count("\n") + 1
    lines = set()
    start = text.find(new)
    while start != -1:
        first = text.count("\n", 0, start) + 1
        lines.update(range(first, first + line_count))
        start = text.find(new, start + len(new))
    return " ".join(str(number) for number in sorted(lines))


def main():
    payload = read_payload()
    tool_name = payload.get("tool_name")
    if tool_name not in WRITE_TOOLS:
        return 0
    tool_input = payload.get("tool_input")
    if not isinstance(tool_input, dict):
        return 0
    file_path = tool_input.get("file_path")
    if not isinstance(file_path, str) or not file_path:
        return 0

    # why: an untracked or staged-new file has no git
    # baseline, so without the Edit's own lines every
    # pre-existing violation in it gets reported.
    #
    # get-changed-lines.py applies the set to such files
    # only, so a file in HEAD keeps its git-diff scope.
    #
    # A new_string not found, a read failure, or a Write leaves
    # the set empty, which checks the whole untracked file.
    edited_lines = ""
    if tool_name == "Edit" and os.path.isfile(file_path):
        edited_lines = locate_edited_lines(tool_input, file_path)

    try:
        os.execv(CHECK_PROSE, [str(CHECK_PROSE), "--worktree", file_path, edited_lines])
    except (OSError, ValueError) as error:
        print(f"check-prose-after-edit: cannot run {CHECK_PROSE} on {file_path}: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())

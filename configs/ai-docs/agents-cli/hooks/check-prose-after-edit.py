#!/usr/bin/env python3
# check-prose-after-edit - check Markdown after
# a Write or Edit.
#
# Usage (Claude Code hooks):
#   PostToolUse matcher Write|Edit -> read the stdin
#   payload, check the file(s) just written, report or stay
#   silent.
#
# PostToolUse surfaces findings to the author through stderr
# with exit 2.
#
# Scope: only lines this session itself added
# (--changed-only on every checker), never pre-existing
# content - "I just dont wanna us fixing what is already
# there."
#
# A file outside any git work tree has no baseline to diff
# against, so every line counts as new: it is checked whole,
# without --changed-only.
#
# Fail-open is the safety property this hook lives or dies
# by: a missing file, a missing checker, a checker that
# errors (e.g. a non-UTF-8 file), or an unreadable payload
# must all read as "no signal" and exit 0, never as a block.
#
# Any checker exit code other than 0 (clean) or 1
# (violations) is treated exactly that way, one checker at a
# time, so one broken checker never silences the others.
#
# Examples:
#   echo '{"tool_name":"Write",
#     "tool_input":{"file_path":"/tmp/x.md"}}' \
#     | python3 check-prose-after-edit.py
#
#   echo '{"tool_name":"Read",
#     "tool_input":{"file_path":"a.md"}}' \
#     | python3 check-prose-after-edit.py
#     # not a write -> silent

import json
import os
import sys

CHECK_PROSE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "scripts", "check-prose-file.py")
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
    if not os.access(CHECK_PROSE, os.X_OK):
        return 0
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
        os.execv(CHECK_PROSE, [CHECK_PROSE, "--worktree", file_path, edited_lines])
    except (OSError, ValueError):
        return 0


if __name__ == "__main__":
    sys.exit(main())

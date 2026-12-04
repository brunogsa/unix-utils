#!/usr/bin/env python3
# check-prose-after-shell-changes - run the prose format checker
# on every work-tree file a Bash command changed.
#
# Usage (Claude Code hooks, matcher Bash):
#   PreToolUse         -> --mark stamps a marker
#   PostToolUse        -> checks files newer than it
#   PostToolUseFailure -> the same check
#
# PostToolUseFailure needs the check too: a trailing `false`
# would otherwise hide any write before it.
#
# check-shell-file-writes.sh decides before the command runs,
# from its text and the disk as it is then. An earlier part
# of the same command can change the disk first, as in
# `mkdir d && cp a.md d`, so only what landed tells the truth.
#
# A changed file is a dirty or untracked, not git-ignored one
# whose mtime or ctime is newer than the marker: mv keeps the
# mtime, so only the ctime shows a move.
#
# The marker is keyed by tool_use_id, so parallel Bash calls
# never share one. Each file goes to
# the shared prose checker by file path, so
# findings reach the model on stderr with exit 2 the same way.
#
# Known limits:
#
# - Writes into another repo are not checked: only the cwd's
#   work tree is listed.
#
# - Another process writing the work tree during the command
#   (a parallel Claude session, an editor) is reported as if
#   this command wrote it: a stamp cannot tell who wrote.
#
#   A flagged file the command never touched is someone
#   else's write - leave it to its owner.
#
# - A file inside a directory moved in whole keeps both its
#   stamps; the write guard blocks a directory copy it sees.
#
# Fails open like the Edit/Write after-check: no marker, no
# work tree, no git, or an unreadable payload all exit 0
# silently.
#
# stdin: the hook payload JSON, read for tool_use_id
# exit: 2 when a changed file has findings, else 0

import json
import os
import re
import subprocess
import sys

CHECK_PROSE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "scripts", "check-prose-file.py")
MARKER_DIR = os.path.join(os.environ.get("TMPDIR") or "/tmp", "claude-bash-prose-aftercheck")

# why: the prose hook's own fix line says to re-issue the
# Write/Edit, which must not reach another session's file.
NOT_OUR_FILE_LINE = (
    "A flagged file this command never wrote may be another session's: leave it to its owner, do not edit it."
)

# why: the id becomes a file name, so a "/" or ".." in it
# could reach outside the marker directory.
PLAIN_ID = re.compile(r"[A-Za-z0-9_-]+")


def read_tool_use_id():
    try:
        payload = json.load(sys.stdin)
    except (OSError, ValueError):
        return ""
    tool_use_id = payload.get("tool_use_id") if isinstance(payload, dict) else None
    if isinstance(tool_use_id, str) and PLAIN_ID.fullmatch(tool_use_id):
        return tool_use_id
    return ""


def stamp_marker(marker):
    try:
        os.makedirs(MARKER_DIR, exist_ok=True)
        with open(marker, "wb"):
            pass
    except OSError:
        pass


def list_work_tree_paths():
    """Git's NUL-separated dirty or untracked, not-ignored
    paths; this is the hook's one git call, so it is also the
    work-tree check. ":/" lists the whole tree from a subdir."""
    try:
        listed = subprocess.run(
            ["git", "ls-files", "-m", "-o", "--exclude-standard", "-z", "--", ":/"],
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            check=False,
        )
    except OSError:
        return []
    return listed.stdout.split(b"\0")


def changed_since_marker(paths, marker):
    """Return those paths, absolute, whose mtime or ctime is
    newer than the marker's. A listed path that no longer
    exists, such as a deleted tracked file, is skipped."""
    try:
        marker_ns = os.stat(marker).st_mtime_ns
    except OSError:
        return []
    changed = []
    seen = set()
    for path in paths:
        if not path or path in seen:
            continue
        seen.add(path)
        try:
            stat = os.stat(path)
        except OSError:
            continue
        if max(stat.st_mtime_ns, stat.st_ctime_ns) > marker_ns:
            changed.append(os.path.abspath(path))
    return changed


def check_file(path):
    try:
        return subprocess.run([CHECK_PROSE, "--worktree", path], check=False).returncode
    except (OSError, ValueError):
        return 0


def main():
    if not os.access(CHECK_PROSE, os.X_OK):
        return 0
    tool_use_id = read_tool_use_id()
    if not tool_use_id:
        return 0
    marker = os.path.join(MARKER_DIR, tool_use_id)

    if sys.argv[1:2] == ["--mark"]:
        stamp_marker(marker)
        return 0

    if not os.path.isfile(marker):
        return 0

    status = 0
    for changed_path in changed_since_marker(list_work_tree_paths(), marker):
        if check_file(changed_path) != 0:
            status = 2

    try:
        os.remove(marker)
    except OSError:
        pass
    if status != 0:
        print(NOT_OUR_FILE_LINE, file=sys.stderr)
    return status


if __name__ == "__main__":
    sys.exit(main())

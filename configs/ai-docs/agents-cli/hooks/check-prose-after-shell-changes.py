#!/usr/bin/env python3
# PostToolUseFailure needs the check too: a trailing `false`
# would otherwise hide any write before it.
#
# check-shell-file-writes.py decides before the command runs,
# from its text and the disk as it is then. An earlier part
# of the same command can change the disk first, as in
# `mkdir d && cp a.md d`, so only what landed tells the truth.
#
# A changed file is a dirty or untracked, not git-ignored one
# whose mtime or ctime is newer than the marker: mv keeps the
# mtime, so only the ctime shows a move.
#
# The marker is keyed by tool_use_id, so parallel Bash calls
# never share one.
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

import json
import os
import re
import subprocess
import sys
from pathlib import Path

CHECK_PROSE = Path(__file__).resolve().parent.parent / "scripts" / "check-prose-file.py"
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
        return subprocess.run([str(CHECK_PROSE), "--worktree", path], check=False).returncode
    except (OSError, ValueError) as error:
        print(f"check-prose-after-shell-changes: cannot run {CHECK_PROSE} on {path}: {error}", file=sys.stderr)
        return 2


def main():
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

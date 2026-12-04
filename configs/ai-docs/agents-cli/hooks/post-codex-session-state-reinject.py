#!/usr/bin/env python3
# post-codex-session-state-reinject - Put a Codex session's
# tasklist and notes back in context after compaction or resume.
#
# Usage:
#   post-codex-session-state-reinject.py   (Codex SessionStart hook)
#
# stdin: the SessionStart hook JSON, with session_id and source.
#
# stdout: SessionStart additionalContext JSON with the tasklist's
#   open tasks and the notes, from the session scratchpad;
#   nothing when neither file exists or the scratchpad cannot
#   be resolved. The scratchpad lives in a shared /tmp, so a
#   dir or file that is a symlink, not this user's, or group-
#   or world-writable is skipped rather than injected.
#
# stderr: why stdin or a scratchpad file was unusable or skipped.
#
# exit: 0 always, so no outcome blocks the session start.

import errno
import json
import os
import stat
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

from codex_scratchpad import reuse_legacy_scratchpad, scratchpad_path
from codex_tasklist import task_rows

THREAD_ID_ENV = "CODEX_THREAD_ID"
NOTES_CAP_BYTES = 6000
HEADER = "This session's tasklist and notes, re-read from its Codex scratchpad."
EDIT_LINE = (
    "Edit it only through: python3 ~/unix-utils/configs/ai-docs/agents-cli/scripts/run-tasklist.py"
    " <add|start|done|cancel|drop|block|edit|list|validate>"
)
SKILL_LINE = "Load the track-session-tasks skill if you need the tasklist rules."
SHARED_WRITE_BITS = stat.S_IWGRP | stat.S_IWOTH


def session_id_from_stdin(stdin, environ):
    payload = json.loads(stdin.read())
    if not isinstance(payload, dict):
        raise ValueError(f"SessionStart stdin is not a JSON object: {payload!r}")
    return payload.get("session_id") or environ.get(THREAD_ID_ENV)


def note_skipped(path, reason):
    print(f"post-codex-session-state-reinject: skipped {path}: {reason}", file=sys.stderr)


def untrusted_reason(status):
    if status.st_uid != os.getuid():
        return f"owned by uid {status.st_uid}, not {os.getuid()}"
    if status.st_mode & SHARED_WRITE_BITS:
        return f"group- or world-writable ({stat.filemode(status.st_mode)})"
    return None


def open_trusted_scratchpad(scratchpad):
    # The dir fd pins the checked dir, so a swap after the check cannot redirect the file reads.
    try:
        fd = os.open(scratchpad, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    except FileNotFoundError:
        return None
    reason = untrusted_reason(os.fstat(fd))
    if reason is not None:
        os.close(fd)
        note_skipped(scratchpad, reason)
        return None
    return fd


def read_trusted_file(scratchpad_fd, path):
    # O_NONBLOCK keeps a planted FIFO from hanging the session start.
    try:
        fd = os.open(path.name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=scratchpad_fd)
    except FileNotFoundError:
        return None
    except OSError as error:
        note_skipped(path, "a symlink" if error.errno == errno.ELOOP else error)
        return None
    with os.fdopen(fd, "rb") as file:
        status = os.fstat(file.fileno())
        reason = "not a regular file" if not stat.S_ISREG(status.st_mode) else untrusted_reason(status)
        if reason is not None:
            note_skipped(path, reason)
            return None
        return file.read()


def tasklist_section(path, markdown):
    rows = task_rows(markdown.decode("utf-8"), open_only=True)
    open_tasks = "Open tasks:\n" + "".join(f"{row}\n" for row in rows) if rows else "Open tasks: none\n"
    return f"Tasklist: {path}\n{open_tasks}{EDIT_LINE}\n{SKILL_LINE}\n"


def notes_section(path, notes):
    kept = notes[:NOTES_CAP_BYTES].decode("utf-8", errors="replace")
    section = f"Notes: {path}\n{kept}"
    if len(notes) > NOTES_CAP_BYTES:
        section += (
            f"\n[notes cut at {NOTES_CAP_BYTES} of {len(notes)} bytes; read the rest in {path}]\n"
        )
    return section


def session_state(scratchpad):
    scratchpad_fd = open_trusted_scratchpad(scratchpad)
    if scratchpad_fd is None:
        return None
    try:
        tasklist_path = scratchpad / "tasklist.md"
        notes_path = scratchpad / "notes.md"
        markdown = read_trusted_file(scratchpad_fd, tasklist_path)
        notes = read_trusted_file(scratchpad_fd, notes_path)
    finally:
        os.close(scratchpad_fd)
    sections = []
    if markdown is not None:
        sections.append(tasklist_section(tasklist_path, markdown))
    if notes is not None:
        sections.append(notes_section(notes_path, notes))
    return "\n".join([HEADER + "\n", *sections]) if sections else None


def main(stdin, environ):
    try:
        scratchpad = scratchpad_path(session_id_from_stdin(stdin, environ))
        if scratchpad is None:
            return 0
        reuse_legacy_scratchpad(scratchpad)
        context = session_state(scratchpad)
    except (OSError, ValueError) as error:
        print(f"post-codex-session-state-reinject: {error}", file=sys.stderr)
        return 0
    if context is not None:
        output = {"hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": context}}
        print(json.dumps(output))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.stdin, os.environ))

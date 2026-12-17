#!/usr/bin/env python3
# post-codex-session-state-reinject - Put a Codex session's
# tasklist and notes back in context after compaction or resume.
#
# Usage (Codex SessionStart hook):
#   post-codex-session-state-reinject.py
#
# stdin: the SessionStart hook JSON, with session_id and source.
#
# stdout: SessionStart additionalContext JSON with the
# tasklist's
#   open tasks and the notes, from the session scratchpad;
#
#   nothing when neither file exists or the scratchpad cannot
#   be resolved. The scratchpad lives in a shared /tmp, so a
#   dir or file that is a symlink, not this user's, or group-
#   or world-writable is skipped rather than injected.
#
# stderr: why stdin or a scratchpad file was unusable or
# skipped.
#
# exit: 0 always, so no outcome blocks the session start.

import json
import os
import sys
from pathlib import Path
from typing import TYPE_CHECKING

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from lib.lib_modules import load_lib_module

if TYPE_CHECKING:
    from ..scripts.codex_scratchpad import reuse_legacy_scratchpad, scratchpad_path
    from ..scripts.codex_tasklist import progress_checkpoint, task_rows
else:
    from codex_scratchpad import reuse_legacy_scratchpad, scratchpad_path
    from codex_tasklist import progress_checkpoint, task_rows

trusted_scratchpad = load_lib_module("trusted_scratchpad")

THREAD_ID_ENV = "CODEX_THREAD_ID"
HEADER = "This session's tasklist and notes, re-read from its Codex scratchpad."
EDIT_LINE = (
    "Edit it only through: python3 ~/unix-utils/configs/ai-docs/agents-cli/scripts/run-tasklist.py"
    " <add|start|done|cancel|drop|block|edit|progress|list|validate>"
)
SKILL_LINE = "Load the track-session-tasks skill if you need the tasklist rules."
PROGRESS_LINE_LIMIT = 2000


def session_id_from_stdin(stdin, environ):
    payload = json.loads(stdin.read())
    if not isinstance(payload, dict):
        raise ValueError(f"SessionStart stdin is not a JSON object: {payload!r}")
    return payload.get("session_id") or environ.get(THREAD_ID_ENV)


def note_skipped(path, reason):
    print(f"post-codex-session-state-reinject: skipped {path}: {reason}", file=sys.stderr)


def progress_section(markdown):
    checkpoint = progress_checkpoint(markdown)
    if not checkpoint:
        return ""
    lines = (
        line if len(line) <= PROGRESS_LINE_LIMIT else line[:PROGRESS_LINE_LIMIT] + "…"
        for line in checkpoint.split("\n")
    )
    return "\n".join(lines) + "\n\n"


def tasklist_section(path, markdown):
    text = markdown.decode("utf-8")
    rows = task_rows(text, open_only=True)
    open_tasks = "Open tasks:\n" + "".join(f"{row}\n" for row in rows) if rows else "Open tasks: none\n"
    return f"Tasklist: {path}\n{progress_section(text)}{open_tasks}{EDIT_LINE}\n{SKILL_LINE}\n"


def session_state(scratchpad):
    scratchpad_fd = trusted_scratchpad.open_trusted_dir(scratchpad, note_skipped=note_skipped)
    if scratchpad_fd is None:
        return None
    try:
        tasklist_path = scratchpad / "tasklist.md"
        notes_path = scratchpad / "notes.md"
        markdown = trusted_scratchpad.read_trusted_file(scratchpad_fd, tasklist_path, note_skipped=note_skipped)
        notes = trusted_scratchpad.read_trusted_file(scratchpad_fd, notes_path, note_skipped=note_skipped)
    finally:
        os.close(scratchpad_fd)
    sections = []
    if markdown is not None:
        sections.append(tasklist_section(tasklist_path, markdown))
    if notes is not None:
        sections.append(trusted_scratchpad.notes_section(notes_path, notes))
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

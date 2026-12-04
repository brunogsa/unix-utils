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
#   be resolved.
#
# stderr: why stdin or a scratchpad file was unusable.
#
# exit: 0 always, so no outcome blocks the session start.

import json
import os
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


def session_id_from_stdin(stdin, environ):
    payload = json.loads(stdin.read())
    if not isinstance(payload, dict):
        raise ValueError(f"SessionStart stdin is not a JSON object: {payload!r}")
    return payload.get("session_id") or environ.get(THREAD_ID_ENV)


def tasklist_section(path):
    rows = task_rows(path.read_text(encoding="utf-8"), open_only=True)
    open_tasks = "Open tasks:\n" + "".join(f"{row}\n" for row in rows) if rows else "Open tasks: none\n"
    return f"Tasklist: {path}\n{open_tasks}{EDIT_LINE}\n{SKILL_LINE}\n"


def notes_section(path):
    notes = path.read_bytes()
    kept = notes[:NOTES_CAP_BYTES].decode("utf-8", errors="replace")
    section = f"Notes: {path}\n{kept}"
    if len(notes) > NOTES_CAP_BYTES:
        section += (
            f"\n[notes cut at {NOTES_CAP_BYTES} of {len(notes)} bytes; read the rest in {path}]\n"
        )
    return section


def session_state(scratchpad):
    tasklist = scratchpad / "tasklist.md"
    notes = scratchpad / "notes.md"
    sections = []
    if tasklist.is_file():
        sections.append(tasklist_section(tasklist))
    if notes.is_file():
        sections.append(notes_section(notes))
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

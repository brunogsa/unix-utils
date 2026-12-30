#!/usr/bin/env python3
# post-codex-session-state-reinject - Put a Codex session's
# tasklist and notes back in context after compaction or resume.
#
# Usage (Codex SessionStart hook):
#   post-codex-session-state-reinject.py
#
# stdin: the SessionStart hook JSON, with session_id and source.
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
    from ..scripts.codex_scratchpad import TASKLIST_FILENAME, durable_tasklist_path, open_legacy_scratchpad, scratchpad_path
    from ..scripts.codex_tasklist import progress_checkpoint, task_rows
else:
    from codex_scratchpad import TASKLIST_FILENAME, durable_tasklist_path, open_legacy_scratchpad, scratchpad_path
    from codex_tasklist import progress_checkpoint, task_rows

trusted_scratchpad = load_lib_module("trusted_scratchpad")

THREAD_ID_ENV = "CODEX_THREAD_ID"
HEADER = "This session's tasklist and notes, re-read from its Codex scratchpad."
DURABLE_HEADER = "This session's Codex tasklist and scratchpad notes."
EDIT_LINE = (
    "Edit it only through: python3 ~/unix-utils/configs/agents-cli/scripts/run-tasklist.py"
    " <add|start|done|cancel|drop|block|edit|progress|list|validate>"
)
SKILL_LINE = "Load the tasklist skill if you need the tasklist rules."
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
    rows = task_rows(text, open_only=True, recovery=True)
    open_tasks = "Open tasks:\n" + "".join(f"{row}\n" for row in rows) if rows else "Open tasks: none\n"
    return f"Tasklist: {path}\n{progress_section(text)}{open_tasks}{EDIT_LINE}\n{SKILL_LINE}\n"


def read_scratchpad(scratchpad, *, tasklist_path, notes_path):
    scratchpad_fd = open_legacy_scratchpad(scratchpad, note_skipped=note_skipped)
    if scratchpad_fd is None:
        return None, None
    try:
        markdown = None
        if tasklist_path is not None:
            markdown = trusted_scratchpad.read_trusted_file(scratchpad_fd, tasklist_path, note_skipped=note_skipped)
        notes = trusted_scratchpad.read_trusted_file(scratchpad_fd, notes_path, note_skipped=note_skipped)
        return markdown, notes
    finally:
        os.close(scratchpad_fd)


def session_state(durable, *, scratchpad):
    try:
        markdown = durable.read_bytes()
    except FileNotFoundError:
        markdown = None

    legacy = scratchpad / TASKLIST_FILENAME if markdown is None else None
    notes_path = scratchpad / "notes.md"
    legacy_markdown, notes = read_scratchpad(scratchpad, tasklist_path=legacy, notes_path=notes_path)
    sections = []
    if markdown is not None:
        sections.append(tasklist_section(durable, markdown))
    elif legacy_markdown is not None:
        sections.append(tasklist_section(legacy, legacy_markdown))
    if notes is not None:
        sections.append(trusted_scratchpad.notes_section(notes_path, notes))
    header = DURABLE_HEADER if markdown is not None else HEADER
    return "\n".join([header + "\n", *sections]) if sections else None


def main(stdin, environ):
    try:
        thread_id = session_id_from_stdin(stdin, environ)
        durable = durable_tasklist_path(thread_id)
        scratchpad = scratchpad_path(thread_id)
        if durable is None or scratchpad is None:
            return 0
        context = session_state(durable, scratchpad=scratchpad)
    except (OSError, ValueError) as error:
        print(f"post-codex-session-state-reinject: {error}", file=sys.stderr)
        return 0
    if context is not None:
        output = {"hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": context}}
        print(json.dumps(output))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.stdin, os.environ))

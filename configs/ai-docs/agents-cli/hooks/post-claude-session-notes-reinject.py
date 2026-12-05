#!/usr/bin/env python3
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from lib.lib_modules import load_lib_module

trusted_scratchpad = load_lib_module("trusted_scratchpad")

HOOK_NAME = "post-claude-session-notes-reinject"
HEADER = "This session's notes, re-read from its Claude Code scratchpad."


def note_skipped(path, reason):
    print(f"{HOOK_NAME}: skipped {path}: {reason}", file=sys.stderr)


def scratchpad_from_stdin(stdin):
    payload = json.loads(stdin.read())
    if not isinstance(payload, dict):
        raise ValueError(f"SessionStart stdin is not a JSON object: {payload!r}")

    # scratchpad_dir is absent when the session has no
    # scratchpad:
    # https://code.claude.com/docs/en/hooks#common-input-fields
    scratchpad_dir = payload.get("scratchpad_dir")
    if not isinstance(scratchpad_dir, str) or not os.path.isabs(scratchpad_dir):
        return None
    return Path(scratchpad_dir)


def session_notes(scratchpad):
    scratchpad_fd = trusted_scratchpad.open_trusted_dir(scratchpad, note_skipped=note_skipped)
    if scratchpad_fd is None:
        return None
    notes_path = scratchpad / "notes.md"
    try:
        notes = trusted_scratchpad.read_trusted_file(scratchpad_fd, notes_path, note_skipped=note_skipped)
    finally:
        os.close(scratchpad_fd)
    if notes is None:
        return None
    return f"{HEADER}\n\n" + trusted_scratchpad.notes_section(notes_path, notes)


def main(stdin):
    try:
        scratchpad = scratchpad_from_stdin(stdin)
        context = session_notes(scratchpad) if scratchpad is not None else None
    except (OSError, ValueError) as error:
        print(f"{HOOK_NAME}: {error}", file=sys.stderr)
        return 0
    if context is not None:
        output = {"hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": context}}
        print(json.dumps(output))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.stdin))

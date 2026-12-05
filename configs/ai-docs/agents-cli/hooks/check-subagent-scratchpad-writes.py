#!/usr/bin/env python3
# check-subagent-scratchpad-writes - Deny a subagent's
# Write/Edit to the main session's scratchpad notes.md.
#
# Usage (PreToolUse hook, every write-capable tool's matcher
# in settings.json):
#   check-subagent-scratchpad-writes.py < tool-call.json
#
# stdin: the PreToolUse JSON payload.
#
# stdout: a deny decision as JSON when a subagent targets
#   notes.md in the session scratchpad the payload's
#   scratchpad_dir names, or any <dir>/scratchpad/notes.md
#   when the payload names no absolute scratchpad_dir (a
#   Codex payload or an older Claude Code), or sends a Codex
#   patch that cannot be read; nothing otherwise
#
# exit: 0 always; the deny lives in the JSON, and malformed
#   input fails open

import json
import os
import sys
import unicodedata

from lib.lib_modules import load_lib_module

NOTES_FILENAME = "notes.md"
SCRATCHPAD_DIRNAME = "scratchpad"
PATH_FIELDS = ("file_path", "notebook_path")


def names_scratchpad_notes(path):
    filename = os.path.basename(path).casefold()
    parent_dir = os.path.basename(os.path.dirname(path)).casefold()
    return filename == NOTES_FILENAME and parent_dir == SCRATCHPAD_DIRNAME


def get_folded_spelling(path):
    # APFS matches file names case- and
    # normalization-insensitively.
    return unicodedata.normalize("NFC", path).casefold()


def is_same_existing_file(path, other_path):
    try:
        return os.path.samefile(path, other_path)
    except (OSError, ValueError):
        return False


def get_absolute_path_against(cwd):
    if not isinstance(cwd, str) or not os.path.isabs(cwd):
        return os.path.normpath
    return lambda path: os.path.normpath(os.path.join(cwd, path))


def get_session_notes_matcher(payload):
    # https://code.claude.com/docs/en/hooks#common-input-fields
    scratchpad_dir = payload.get("scratchpad_dir")
    if not isinstance(scratchpad_dir, str) or not os.path.isabs(scratchpad_dir):
        return names_scratchpad_notes

    session_notes = os.path.join(scratchpad_dir, NOTES_FILENAME)
    session_notes_spellings = {get_folded_spelling(os.path.normpath(session_notes))}
    try:
        resolved_notes = os.path.join(os.path.realpath(scratchpad_dir), NOTES_FILENAME)
        session_notes_spellings.add(get_folded_spelling(resolved_notes))
    except (OSError, ValueError):
        pass
    get_absolute_path = get_absolute_path_against(payload.get("cwd"))

    def names_session_notes(path):
        absolute_path = get_absolute_path(path)
        return (
            get_folded_spelling(absolute_path) in session_notes_spellings
            or is_same_existing_file(absolute_path, session_notes)
        )

    return names_session_notes


def is_main_session_notes(file_path, names_session_notes):
    # The raw spelling is checked on its own, so a path
    # realpath cannot resolve still denies instead of
    # crashing the hook into an allow.
    if names_session_notes(os.path.normpath(file_path)):
        return True

    # realpath folds symlinked dirs, and casefold covers
    # APFS's default case-insensitivity, so no spelling
    # that opens the same file slips past.
    try:
        resolved = os.path.realpath(file_path)
    except (OSError, ValueError):
        return False

    return names_session_notes(resolved)


def deny_with(reason):
    return {
        "hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "deny",
            "permissionDecisionReason": reason,
        }
    }


def build_deny(file_path, agent_type):
    own_notes = f"{agent_type or 'subagent'}-notes.md"
    return deny_with(
        f"Subagents must not write {file_path}: that notes.md is the main "
        f"session's working notes. Keep yours in your own work dir, or in "
        f"{own_notes} beside it."
    )


def build_unreadable_patch_deny(problem, remedy):
    return deny_with(
        f"Patch not checked against the main session's notes.md: "
        f"{problem}. {remedy}"
    )


def main():
    # Unparseable hook input fails open on purpose: it names
    # no caller and no path, and denying it would block every
    # Write/Edit in every session, main included.
    raw = sys.stdin.read()
    try:
        payload = json.loads(raw)
    except (json.JSONDecodeError, UnicodeDecodeError):
        return

    if not isinstance(payload, dict):
        return

    # Only agent_id marks a subagent call; agent_type is
    # also set on a main session started with --agent,
    # which owns the file.
    is_subagent_call = bool(payload.get("agent_id"))
    if not is_subagent_call:
        return

    # Each call is checked in its Claude shape: an apply_patch
    # on Codex arrives as one Write or Edit per patched file.
    try:
        deny = deny_for_subagent_call(payload)
    except Exception as error:
        # fail open for Claude, so a bug never blocks writes
        if not is_codex_apply_patch(payload):
            return

        # fail closed: Codex may still apply the patch
        deny = build_unreadable_patch_deny(
            f"{type(error).__name__}: {error}",
            "The guard crashed reading the patch; report this "
            "to the user and do not rewrite the patch.",
        )
    if deny:
        print(json.dumps(deny))


def deny_for_subagent_call(payload):
    adapter = load_lib_module("hook_vendor_adapter")
    try:
        calls = adapter.hook_call_of(payload).edit_calls()
    except adapter.UnknownPatchMarker as unknown_marker:
        # fail closed: Codex may still apply the patch
        return build_unreadable_patch_deny(
            unknown_marker,
            "Use only Add File, Update File, Delete File and Move "
            "to markers.",
        )

    names_session_notes = get_session_notes_matcher(payload)
    for _, tool_input in calls:
        file_path = notes_path_in(tool_input, names_session_notes)
        if file_path:
            return build_deny(file_path, payload.get("agent_type"))
    return None


def notes_path_in(tool_input, names_session_notes):
    # NotebookEdit names its target notebook_path; every other
    # write-capable tool names it file_path. Each field is
    # checked, so one present field never hides another.
    if not isinstance(tool_input, dict):
        return None
    for field in PATH_FIELDS:
        file_path = tool_input.get(field)
        if isinstance(file_path, str) and is_main_session_notes(file_path, names_session_notes):
            return file_path
    return None


# Loaded apart from the adapter, which may be what crashed.
is_codex_apply_patch = load_lib_module("codex_apply_patch").is_codex_apply_patch


if __name__ == "__main__":
    main()

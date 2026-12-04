"""Tests for the hooks the versioned Claude Code settings.json
registers.

SessionStart matchers select the session's source, as the Claude
Code hooks reference documents:
https://code.claude.com/docs/en/hooks#sessionstart

Reads the working-tree settings.json, since hook wiring is never
written per session, so a wiring change is red before it lands.

Usage:
  ./run-tests.py <this file>
"""

import json
import re
from pathlib import Path

import pytest

SETTINGS_JSON = Path(__file__).resolve().parents[2] / "settings.json"
NOTES_REINJECT_COMMAND = "python3 ~/.claude/hooks/post-claude-session-notes-reinject.py"


def session_start_groups():
    return json.loads(SETTINGS_JSON.read_text(encoding="utf-8"))["hooks"]["SessionStart"]


def session_start_commands_for(source):
    """Every SessionStart command whose matcher selects source,
    or that has no matcher and so runs for every source."""
    return [
        hook["command"]
        for group in session_start_groups()
        if group.get("matcher") is None or re.fullmatch(group["matcher"], source)
        for hook in group["hooks"]
    ]


@pytest.mark.parametrize("source", ["compact", "resume"])
def test_reinjects_the_session_notes_after_a_claude_compaction_or_resume(source):
    assert NOTES_REINJECT_COMMAND in session_start_commands_for(source)


@pytest.mark.parametrize("source", ["startup", "clear", "fork"])
def test_leaves_a_fresh_cleared_or_forked_claude_session_without_the_notes_reinjection(source):
    assert NOTES_REINJECT_COMMAND not in session_start_commands_for(source)


def test_registers_the_notes_reinjection_as_its_own_compact_and_resume_entry_that_never_blocks():
    registered = [
        (group.get("matcher"), hook["command"])
        for group in session_start_groups()
        for hook in group["hooks"]
        if "post-claude-session-notes-reinject.py" in hook["command"]
    ]

    assert registered == [("compact|resume", NOTES_REINJECT_COMMAND)]

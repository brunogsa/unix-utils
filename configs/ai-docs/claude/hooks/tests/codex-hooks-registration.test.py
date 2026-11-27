"""Tests for the guards codex/hooks.json registers.

The matchers follow the Codex hooks guide, where apply_patch is
the file-edit tool and Bash the shell tool:
https://learn.chatgpt.com/docs/hooks

Usage:
  ./run-tests.py <this file>
"""

import json
import re
from pathlib import Path

HOOKS_JSON = Path(__file__).resolve().parents[2] / "codex" / "hooks.json"
GIT_GUARD_COMMAND = "python3 ~/.claude/hooks/claude-git-guard.py || exit 2"
DASH_GUARD_COMMAND = "python3 ~/.claude/hooks/dash-guard.py || exit 2"
NOTES_GUARD_COMMAND = "python3 ~/.claude/hooks/subagent-notes-guard.py || exit 2"
TYPE_CAST_GUARD_COMMAND = "python3 ~/.claude/hooks/type-cast-guard.py || exit 2"
SECRET_READ_GUARD_COMMAND = "python3 ~/.claude/hooks/secret-read-guard.py || exit 2"
EXPLORE_MANDATE_SCRIPT = "claude-explore-mandate-hook.sh"


def load_hooks_file():
    return json.loads(HOOKS_JSON.read_text(encoding="utf-8"))


def commands_for_matcher(event, tool_name):
    """Every command registered on `event` under a matcher that
    selects tool_name."""
    commands = []
    for group in load_hooks_file()["hooks"].get(event, []):
        matcher = group.get("matcher")
        if matcher is not None and re.fullmatch(matcher, tool_name):
            commands.extend(hook["command"] for hook in group["hooks"])
    return commands


def test_runs_the_git_guard_on_every_codex_shell_command():
    assert GIT_GUARD_COMMAND in commands_for_matcher("PreToolUse", "Bash")


def test_runs_the_secret_read_guard_on_every_codex_shell_command():
    assert SECRET_READ_GUARD_COMMAND in commands_for_matcher("PreToolUse", "Bash")


def test_runs_the_dash_and_subagent_notes_guards_on_a_codex_apply_patch_edit():
    commands = commands_for_matcher("PreToolUse", "apply_patch")

    assert DASH_GUARD_COMMAND in commands
    assert NOTES_GUARD_COMMAND in commands


def test_runs_the_type_cast_guard_on_a_codex_apply_patch_edit():
    assert TYPE_CAST_GUARD_COMMAND in commands_for_matcher("PreToolUse", "apply_patch")


def test_blocks_the_call_when_a_codex_apply_patch_guard_crashes():
    commands = commands_for_matcher("PreToolUse", "apply_patch")

    assert commands
    assert all(command.endswith(" || exit 2") for command in commands)


def test_names_the_grep_glob_guard_as_not_ported_because_codex_has_no_such_tools():
    hooks_file = load_hooks_file()
    registered = json.dumps(hooks_file["hooks"])

    assert EXPLORE_MANDATE_SCRIPT not in registered
    assert "Grep|Glob guard is not ported" in hooks_file["description"]

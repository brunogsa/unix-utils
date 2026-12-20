"""Tests that the versioned Claude Code settings.json and Codex
hooks.json both run the headless-agent launch guard on every Bash
call, with the fail-closed command form the sibling Bash guards use.

Usage:
  ./run-tests.py <this file>
"""

import json
import os
import subprocess
from pathlib import Path

import pytest

HARNESS = Path(__file__).resolve().parents[2]
GUARD = HARNESS / "hooks" / "check-headless-agent-launch.py"
REGISTERED_COMMANDS = {
    "claude": "python3 ~/.claude/hooks/check-headless-agent-launch.py || exit 2",
    "codex": "python3 ~/unix-utils/configs/ai-docs/agents-cli/hooks/check-headless-agent-launch.py || exit 2",
}
CONFIG_PATHS = {
    "claude": HARNESS / "settings.json",
    "codex": HARNESS / "codex" / "hooks.json",
}


def registered_bash_commands(client):
    config = json.loads(CONFIG_PATHS[client].read_text(encoding="utf-8"))
    return [
        hook["command"]
        for entry in config["hooks"]["PreToolUse"]
        if entry.get("matcher") == "Bash"
        for hook in entry["hooks"]
        if GUARD.name in hook["command"]
    ]


def hook_input(command, client, cwd):
    payload = {
        "hook_event_name": "PreToolUse",
        "tool_name": "Bash",
        "tool_input": {"command": command},
        "cwd": str(cwd),
    }
    if client == "codex":
        payload["turn_id"] = "turn-1"
    return json.dumps(payload)


def link_installed_hooks(home, client):
    if client == "claude":
        claude_config = home / ".claude"
        claude_config.mkdir()
        (claude_config / "hooks").symlink_to(HARNESS / "hooks")
    else:
        (home / "unix-utils").symlink_to(CONFIG_PATHS["codex"].resolve().parents[4])


@pytest.mark.parametrize("client", ["claude", "codex"])
def test_registers_the_guard_once_on_bash_with_the_fail_closed_command_form(client):
    assert registered_bash_commands(client) == [REGISTERED_COMMANDS[client]]


@pytest.mark.parametrize("client", ["claude", "codex"])
def test_registered_hook_denies_a_headless_claude_launch_that_skips_permissions(tmp_path, client):
    link_installed_hooks(tmp_path, client)
    env = {**os.environ, "HOME": str(tmp_path)}
    env.pop("BASH_ENV", None)
    command = "claude -p --dangerously-skip-permissions 'summarize the diff'"

    commands = registered_bash_commands(client)
    decisions = []
    for hook_command in commands:
        result = subprocess.run(
            ["/bin/bash", "-c", hook_command],
            check=False,
            input=hook_input(command, client, tmp_path),
            capture_output=True,
            text=True,
            env=env,
            timeout=10,
        )
        assert result.returncode == 0, result.stderr
        if result.stdout:
            decisions.append(json.loads(result.stdout)["hookSpecificOutput"]["permissionDecision"])

    assert commands
    assert decisions == ["deny"] * len(commands)

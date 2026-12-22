import json
import os
import re
import runpy
import subprocess
from pathlib import Path

import pytest
import yaml


CONFIG = Path(__file__).resolve().parents[2]
CLAUDE_DISPATCH = "python3 ~/.claude/hooks/check-subagent-dispatch-policy.py"
CODEX_DISPATCH = "python3 ~/unix-utils/configs/agents-cli/hooks/check-subagent-dispatch-policy.py || exit 2"
REVIEWER_BASH = "python3 ~/unix-utils/configs/agents-cli/hooks/check-reviewer-writes.py || exit 2"
MODEL_MAP = runpy.run_path(str(CONFIG / "scripts/render-codex-agents.py"))["MODEL_MAP"]


@pytest.fixture
def isolated_home(tmp_path):
    home = tmp_path / "home"
    agents = home / ".claude/agents"
    agents.mkdir(parents=True)
    (agents.parent / "hooks").symlink_to(CONFIG / "hooks", target_is_directory=True)
    checkout_link = home / "unix-utils/configs/agents-cli"
    checkout_link.parent.mkdir(parents=True)
    checkout_link.symlink_to(CONFIG, target_is_directory=True)
    for name, model in [("harness-reviewer", "opus"), ("spec-writer", "sonnet")]:
        (agents / f"{name}.md").write_text(f"---\nname: {name}\nmodel: {model}\n---\n", encoding="utf-8")
    return home


def registered_commands(config_file, tool_name, guard):
    source = (CONFIG / config_file).read_text(encoding="utf-8")
    config = yaml.safe_load(source.split("---\n")[1]) if config_file.endswith(".md") else json.loads(source)
    return [
        hook["command"]
        for group in config["hooks"]["PreToolUse"]
        if re.search(group.get("matcher", ".*"), tool_name)
        for hook in group["hooks"]
        if hook["type"] == "command" and guard in hook["command"]
    ]


def run_registered_guard(config_file, expected_command, guard, payload, home):
    commands = registered_commands(config_file, payload["tool_name"], guard)
    assert commands == [expected_command]
    return subprocess.run(
        ["bash", "-c", commands[0]],
        input=json.dumps(payload),
        capture_output=True,
        text=True,
        cwd=home,
        env={**os.environ, "HOME": str(home)},
    )


def dispatch_decision(result):
    assert result.returncode == 0, result.stderr
    if not result.stdout.strip():
        return "allow", ""
    decision = json.loads(result.stdout)["hookSpecificOutput"]
    return decision["permissionDecision"], decision.get("permissionDecisionReason", "")


@pytest.mark.parametrize("config_file,tool_name,guard", [
    ("settings.json", "Bash", "check-subagent-dispatch-policy.py"),
    ("settings.json", "Read", "check-subagent-dispatch-policy.py"),
    ("codex/hooks.json", "Bash", "check-subagent-dispatch-policy.py"),
    ("codex/hooks.json", "request_user_input", "check-subagent-dispatch-policy.py"),
    ("codex/hooks.json", "not_spawn_agent", "check-subagent-dispatch-policy.py"),
    ("agents/harness-reviewer.md", "Read", "check-reviewer-writes.py"),
    ("agents/harness-reviewer.md", "Agent", "check-reviewer-writes.py"),
])
def test_unrelated_tools_do_not_trigger_the_registered_guard(config_file, tool_name, guard):
    assert registered_commands(config_file, tool_name, guard) == []


@pytest.mark.parametrize("caller,expected", [
    ("general-purpose", "allow"),
    ("harness-reviewer", "deny"),
])
def test_claude_dispatch_allows_the_parent_and_blocks_reviewer_child_dispatch(isolated_home, caller, expected):
    payload = {
        "hook_event_name": "PreToolUse",
        "tool_name": "Agent",
        "agent_type": caller,
        "tool_input": {"subagent_type": "spec-writer", "model": "sonnet"},
    }
    result = run_registered_guard(
        "settings.json", CLAUDE_DISPATCH, "check-subagent-dispatch-policy.py", payload, isolated_home,
    )
    decision, reason = dispatch_decision(result)
    assert decision == expected
    if expected == "deny":
        assert "harness-reviewer" in reason


@pytest.mark.parametrize("tool_name", ["spawn_agent", "collaborationspawn_agent"])
@pytest.mark.parametrize("caller,history,expected,reason_fragment", [
    ("worker", "none", "allow", ""),
    ("worker", "all", "deny", 'fork_turns="none"'),
    ("harness-reviewer", "none", "deny", "cannot delegate"),
], ids=["fresh-review", "inherited-review", "reviewer-child"])
def test_codex_dispatch_requires_fresh_review_and_blocks_reviewer_children(
    isolated_home, tool_name, caller, history, expected, reason_fragment,
):
    payload = {
        "hook_event_name": "PreToolUse",
        "turn_id": "019a7c3e-5b21-7d40-9f8e-2c6b1a4d8e90",
        "tool_name": tool_name,
        "agent_type": caller,
        "tool_input": {"agent_type": "harness-reviewer", "fork_turns": history, "model": MODEL_MAP["opus"]},
    }
    result = run_registered_guard(
        "codex/hooks.json", CODEX_DISPATCH, "check-subagent-dispatch-policy.py", payload, isolated_home,
    )
    decision, reason = dispatch_decision(result)
    assert decision == expected
    assert reason_fragment in reason


@pytest.mark.parametrize("command,expected_exit", [
    ("cat configs/agents-cli/AGENTS.md", 0),
    ("printf replacement > configs/agents-cli/AGENTS.md", 2),
], ids=["read-source", "write-source"])
def test_claude_reviewer_bash_hook_allows_reads_and_blocks_source_writes(isolated_home, command, expected_exit):
    payload = {"hook_event_name": "PreToolUse", "tool_name": "Bash", "tool_input": {"command": command}}
    result = run_registered_guard(
        "agents/harness-reviewer.md", REVIEWER_BASH, "check-reviewer-writes.py", payload, isolated_home,
    )
    assert result.returncode == expected_exit, result.stderr
    if expected_exit == 2:
        assert "configs/agents-cli/AGENTS.md" in result.stderr

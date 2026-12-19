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

import pytest

HOOKS_JSON = Path(__file__).resolve().parents[2] / "codex" / "hooks.json"
GIT_GUARD_COMMAND = "python3 ~/unix-utils/configs/ai-docs/agents-cli/hooks/check-git-commands.py || exit 2"
DASH_GUARD_COMMAND = "python3 ~/unix-utils/configs/ai-docs/agents-cli/hooks/check-new-en-and-em-dashes.py || exit 2"
NOTES_GUARD_COMMAND = "python3 ~/unix-utils/configs/ai-docs/agents-cli/hooks/check-subagent-scratchpad-writes.py || exit 2"
TYPE_CAST_GUARD_COMMAND = "python3 ~/unix-utils/configs/ai-docs/agents-cli/hooks/check-new-typescript-casts.py || exit 2"
RM_GUARD_COMMAND = "python3 ~/unix-utils/configs/ai-docs/agents-cli/hooks/check-file-removal-recoverability.py || exit 2"
SECRET_READ_GUARD_COMMAND = "python3 ~/unix-utils/configs/ai-docs/agents-cli/hooks/check-shell-secret-paths.py || exit 2"
SUBAGENT_MODEL_GUARD_COMMAND = "python3 ~/unix-utils/configs/ai-docs/agents-cli/hooks/check-subagent-dispatch-policy.py || exit 2"
RENDER_AGENTS_HOOK_COMMAND = "python3 ~/unix-utils/configs/ai-docs/agents-cli/hooks/render-codex-agents-on-edit-or-start.py"
TDD_CODER_GATE_COMMAND = (
    "python3 ~/unix-utils/configs/ai-docs/agents-cli/hooks/run-committed-hook.py"
    " ~/unix-utils/configs/ai-docs/agents-cli/hooks/check-tdd-green-coder-commit-evidence.py || true"
)
TDD_CODER_PATCH_GATE_COMMAND = TDD_CODER_GATE_COMMAND.replace(" || true", " || exit 2")
EXPLORE_MANDATE_SCRIPT = "check-repeated-main-session-searches"
IMPLEMENT_REMINDER_COMMAND = "python3 ~/unix-utils/configs/ai-docs/agents-cli/hooks/post-implement-progress-reminder.py"
TMUX_COMPACT_COMMAND = "python3 ~/unix-utils/configs/ai-docs/agents-cli/hooks/render-codex-tmux-compaction-count.py"
TMUX_STATE_COMMAND = "python3 ~/unix-utils/configs/ai-docs/agents-cli/hooks/post-codex-tmux-attention-state.py"
SESSION_STATE_REINJECT_COMMAND = (
    "python3 ~/unix-utils/configs/ai-docs/agents-cli/hooks/post-codex-session-state-reinject.py"
)
EXIT_2_FALLBACK = re.compile(r"\|\|\s*exit\s+2\s*$")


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


def test_runs_the_rm_guard_on_every_codex_shell_command():
    assert RM_GUARD_COMMAND in commands_for_matcher("PreToolUse", "Bash")


def test_runs_the_tdd_green_coder_commit_evidence_gate_on_every_codex_shell_command():
    # Codex has no per-agent hooks, so the gate runs on every
    # shell call and itself skips any caller but
    # tdd-green-coder.
    assert TDD_CODER_GATE_COMMAND in commands_for_matcher("PreToolUse", "Bash")


def test_runs_the_tdd_green_coder_pin_store_screen_on_every_codex_apply_patch_edit():
    # apply_patch is how a Codex tdd-green-coder would write a
    # forged RED pin, and a crash here must block like the
    # other guards.
    assert TDD_CODER_PATCH_GATE_COMMAND in commands_for_matcher("PreToolUse", "apply_patch")


def test_runs_the_dash_and_subagent_notes_guards_on_a_codex_apply_patch_edit():
    commands = commands_for_matcher("PreToolUse", "apply_patch")

    assert DASH_GUARD_COMMAND in commands
    assert NOTES_GUARD_COMMAND in commands


def test_runs_the_type_cast_guard_on_a_codex_apply_patch_edit():
    assert TYPE_CAST_GUARD_COMMAND in commands_for_matcher("PreToolUse", "apply_patch")


@pytest.mark.parametrize("tool_name", ["spawn_agent", "collaborationspawn_agent"])
def test_runs_the_subagent_model_guard_on_every_codex_subagent_spawn(tool_name):
    assert SUBAGENT_MODEL_GUARD_COMMAND in commands_for_matcher("PreToolUse", tool_name)


def test_blocks_the_call_when_a_codex_apply_patch_guard_crashes():
    commands = commands_for_matcher("PreToolUse", "apply_patch")

    assert commands
    assert all(command.endswith(" || exit 2") for command in commands)


def commands_for_every_source(event):
    """Every command registered on `event` with no matcher, so
    it runs whatever the event's source."""
    return [
        hook["command"]
        for group in load_hooks_file()["hooks"].get(event, [])
        if group.get("matcher") is None
        for hook in group["hooks"]
    ]


def test_rerenders_the_codex_agents_on_every_codex_session_start():
    assert RENDER_AGENTS_HOOK_COMMAND in commands_for_every_source("SessionStart")


def test_rerenders_the_codex_agents_after_a_codex_apply_patch_edit():
    assert RENDER_AGENTS_HOOK_COMMAND in commands_for_matcher("PostToolUse", "apply_patch")


def maps_a_crash_to_exit_2(command):
    return EXIT_2_FALLBACK.search(command) is not None


@pytest.mark.parametrize("command", ["run.py || exit 2", "run.py ||exit 2"], ids=["spaced", "unspaced"])
def test_spots_a_crash_mapped_to_exit_2_with_or_without_a_space(command):
    assert maps_a_crash_to_exit_2(command)


def test_lets_codex_go_on_when_the_agent_rerender_hook_crashes():
    registered = [
        hook["command"]
        for groups in load_hooks_file()["hooks"].values()
        for group in groups
        for hook in group["hooks"]
        if "render-codex-agents-on-edit-or-start.py" in hook["command"]
    ]

    assert registered
    assert not any(maps_a_crash_to_exit_2(command) for command in registered)


def test_registers_no_grep_glob_guard_because_codex_has_no_such_tools():
    registered = json.dumps(load_hooks_file()["hooks"])

    assert EXPLORE_MANDATE_SCRIPT not in registered


@pytest.mark.parametrize("trigger", ["manual", "auto"])
def test_updates_the_title_as_soon_as_codex_compacts(trigger):
    assert TMUX_COMPACT_COMMAND in commands_for_matcher("PostCompact", trigger)


def test_startup_uses_the_codex_goal_title_reminder():
    commands = commands_for_matcher("SessionStart", "startup")
    assert any(command.endswith("post-tmux-title-reminder.py --codex") for command in commands)


def test_compact_session_start_keeps_the_implement_reminder_without_updating_the_title():
    commands = commands_for_matcher("SessionStart", "compact")
    commands += commands_for_every_source("SessionStart")

    assert IMPLEMENT_REMINDER_COMMAND in commands
    assert all("tmux" not in command for command in commands)


@pytest.mark.parametrize("source", ["compact", "resume"])
def test_reinjects_the_session_tasklist_and_notes_after_a_codex_compaction_or_resume(source):
    assert SESSION_STATE_REINJECT_COMMAND in commands_for_matcher("SessionStart", source)


@pytest.mark.parametrize("source", ["startup", "clear", "fork"])
def test_leaves_a_fresh_or_forked_codex_session_without_the_tasklist_and_notes_reinjection(source):
    commands = commands_for_matcher("SessionStart", source) + commands_for_every_source("SessionStart")

    assert SESSION_STATE_REINJECT_COMMAND not in commands


def test_registers_the_tasklist_and_notes_reinjection_as_its_own_entry_beside_the_compact_implement_reminder():
    groups = load_hooks_file()["hooks"]["SessionStart"]
    reinject_groups = [
        group for group in groups
        if SESSION_STATE_REINJECT_COMMAND in [hook["command"] for hook in group["hooks"]]
    ]
    implement_reminder_groups = [
        group for group in groups
        if IMPLEMENT_REMINDER_COMMAND in [hook["command"] for hook in group["hooks"]]
    ]

    assert [group["matcher"] for group in reinject_groups] == ["compact|resume"]
    assert [group["matcher"] for group in implement_reminder_groups] == ["compact"]


@pytest.mark.parametrize(
    ("event", "tool_name"),
    [("PreToolUse", "request_user_input"), ("PostToolUse", "request_user_input_async")],
)
def test_routes_structured_questions_to_the_tmux_attention_hook(event, tool_name):
    assert TMUX_STATE_COMMAND in commands_for_matcher(event, tool_name)

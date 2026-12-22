"""Guards and output shared by the SessionStart hooks that hand
the top-level Claude a tmux window-title directive."""

import json
import subprocess
import sys
from pathlib import Path

TITLE_SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "tmux-window-title.py"
INTERACTIVE_ENTRYPOINT = "cli"


def is_interactive_tmux_session(env):
    """Whether the hook runs in an interactive Claude inside
    tmux.

    Claude Code sets CLAUDE_CODE_ENTRYPOINT to "cli" only for a
    terminal launch; `claude -p`, SDK and eval runs inherit TMUX
    from their shell but have no window to title. An unset
    entrypoint predates the variable, so it counts as
    interactive.
    """
    entrypoint = env.get("CLAUDE_CODE_ENTRYPOINT", "")
    return bool(env.get("TMUX")) and entrypoint in ("", INTERACTIVE_ENTRYPOINT)


def is_subagent_event(stdin_text):
    """Whether the hook event came from a subagent.

    Only agent_id tells a subagent apart: it inherits its
    parent's session_id, and agent_type is also set on a main
    session started with --agent. An unreadable event counts as
    the top-level session.
    """
    try:
        event = json.loads(stdin_text)
    except ValueError:
        return False
    if not isinstance(event, dict):
        return False
    agent_id = event.get("agent_id")
    return not (agent_id is None or agent_id is False or agent_id == "")


def title_script_agrees(flag, *, session_start=None):
    """Whether tmux-window-title.py exits 0 for an ownership
    `flag` such as --claim-owner."""
    command = [sys.executable, str(TITLE_SCRIPT), flag]
    if session_start is not None:
        command.append("--hook-session")
    completed = subprocess.run(command, input=session_start or "", text=True, check=False)
    return completed.returncode == 0


def session_start_output(directive):
    """The hook JSON that adds `directive` to the session's
    context."""
    output = {"hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": directive}}
    return json.dumps(output, indent=2, ensure_ascii=False)

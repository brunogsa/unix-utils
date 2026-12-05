#!/usr/bin/env python3
# post-codex-tmux-attention-state.py - Tint the tmux window for
# Codex.
#
# Usage:
#   post-codex-tmux-attention-state.py
#
# stdin: the Codex hook event JSON
# stdout: nothing
# exit: 0 on success or outside tmux, 1 on any failure
#       (never 2, which makes Codex re-prompt the model)

import json
import os
import subprocess
import sys
from pathlib import Path

TINT_SCRIPT = Path(__file__).resolve().parent / "post-tmux-attention-notification.py"
WAITING_STATE = "notification"
DONE_STATE = "done"
PERMISSION_EVENT = "PermissionRequest"
STOP_EVENT = "Stop"
USER_INPUT_TOOL = "request_user_input"
ASYNC_USER_INPUT_TOOL = "request_user_input_async"


def is_async_question_accepted(response):
    if isinstance(response, str):
        try:
            response = json.loads(response)
        except json.JSONDecodeError:
            return False
    return isinstance(response, dict) and response.get("accepted") is True


def pick_state(payload):
    if payload.get("agent_id"):
        return None

    event_name = payload.get("hook_event_name")
    if event_name == PERMISSION_EVENT:
        return WAITING_STATE
    if event_name == STOP_EVENT:
        last_message = payload.get("last_assistant_message") or ""
        return WAITING_STATE if last_message.rstrip().endswith("?") else DONE_STATE

    tool_name = payload.get("tool_name")
    is_question = (event_name, tool_name) == ("PreToolUse", USER_INPUT_TOOL)
    if is_question:
        return WAITING_STATE
    is_async_question = (event_name, tool_name) == ("PostToolUse", ASYNC_USER_INPUT_TOOL)
    if is_async_question and is_async_question_accepted(payload.get("tool_response")):
        return WAITING_STATE
    return None


def pane_is_unknown_to_tmux(pane):
    # display-message exits 0 with empty output for an unknown
    # pane, so membership in the live pane list decides instead.
    listing = subprocess.run(
        ["tmux", "list-panes", "-a", "-F", "#{pane_id}"],
        capture_output=True,
        text=True,
    )
    if listing.returncode != 0:
        return False
    return pane not in listing.stdout.split()


def main():
    pane = os.environ.get("TMUX_PANE")
    if not os.environ.get("TMUX") or not pane:
        return 0

    try:
        payload = json.load(sys.stdin)
        state = pick_state(payload)
        if state is None:
            return 0

        # Daemon sessions can retain a closed pane's tmux state.
        if pane_is_unknown_to_tmux(pane):
            print(
                f"post-codex-tmux-attention-state: pane {pane} not found "
                "(stale daemon env?), skipping tint",
                file=sys.stderr,
            )
            return 0

        subprocess.run(
            [sys.executable, str(TINT_SCRIPT), state, "--pane-attention"],
            input=json.dumps(payload),
            text=True,
            capture_output=True,
            check=True,
        )
    except subprocess.CalledProcessError as error:
        reason = (error.stderr or "").strip() or repr(error)
        print(f"post-codex-tmux-attention-state: {reason}", file=sys.stderr)
        return 1
    except Exception as error:
        print(f"post-codex-tmux-attention-state: {error!r}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
# post-codex-tmux-state.py - Tint the tmux window for Codex.
#
# Usage:
#   post-codex-tmux-state.py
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

TINT_SCRIPT = Path(__file__).resolve().parent / "claude-tmux-notification.sh"
WAITING_STATE = "notification"
DONE_STATE = "done"
PERMISSION_EVENT = "PermissionRequest"


def pick_state(*, event_name, last_message):
    if event_name == PERMISSION_EVENT:
        return WAITING_STATE
    if last_message.strip().endswith("?"):
        return WAITING_STATE
    return DONE_STATE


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
    if not os.environ.get("TMUX"):
        return 0

    # Hooks inherit the daemon's env, so a daemon-backed
    # session carries a TMUX_PANE that may no longer exist.
    pane = os.environ.get("TMUX_PANE")
    if pane and pane_is_unknown_to_tmux(pane):
        print(
            f"post-codex-tmux-state: pane {pane} not found "
            "(stale daemon env?), skipping tint",
            file=sys.stderr,
        )
        return 0

    try:
        payload = json.load(sys.stdin)
        state = pick_state(
            event_name=payload.get("hook_event_name", ""),
            last_message=payload.get("last_assistant_message") or "",
        )
        subprocess.run(
            [str(TINT_SCRIPT), state],
            input=json.dumps(payload),
            text=True,
            capture_output=True,
            check=True,
        )
    except subprocess.CalledProcessError as error:
        reason = (error.stderr or "").strip() or repr(error)
        print(f"post-codex-tmux-state: {reason}", file=sys.stderr)
        return 1
    except Exception as error:
        print(f"post-codex-tmux-state: {error!r}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3

import json
import os
import re
import subprocess
import sys
from pathlib import Path

TITLE_SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "tmux-window-title.py"


def compaction_flag(payload):
    if payload.get("hook_event_name") != "PostCompact":
        return None
    if payload.get("trigger") not in ("manual", "auto"):
        return None
    if payload.get("agent_id"):
        return "--bump-subagent-counter"
    return "--bump-counter"


def is_live_tmux_pane(*, pane, tmux):
    tmux_fields = tmux.rsplit(",", maxsplit=2)
    if len(tmux_fields) != 3 or not re.fullmatch(r"%[0-9]+", pane):
        return False
    socket, server_pid, _ = tmux_fields
    result = subprocess.run(
        ["tmux", "-S", socket, "display-message", "-p", "-t", pane,
         "#{pane_id} #{pid} #{window_id}"],
        capture_output=True,
        text=True,
    )
    live_window = re.fullmatch(r"(%[0-9]+) ([0-9]+) @([0-9]+)", result.stdout.strip())
    return bool(live_window and live_window.group(1, 2) == (pane, server_pid))


def bump_title(*, flag, session_id):
    subprocess.run(
        [sys.executable, str(TITLE_SCRIPT), flag, "--hook-session"], stdout=subprocess.DEVNULL,
        input=json.dumps({"session_id": session_id}), text=True, check=True,
    )


def main():
    pane = os.environ.get("TMUX_PANE")
    tmux = os.environ.get("TMUX")
    if not pane or not tmux:
        return
    try:
        payload = json.load(sys.stdin)
        flag = compaction_flag(payload)
        if not flag:
            return
        if is_live_tmux_pane(pane=pane, tmux=tmux):
            bump_title(flag=flag, session_id=payload.get("session_id"))
    except (AttributeError, ValueError, OSError, subprocess.CalledProcessError) as error:
        print(f"render-codex-tmux-compaction-count: {error}", file=sys.stderr)


if __name__ == "__main__":
    main()

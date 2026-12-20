#!/usr/bin/env python3

import fcntl
import json
import os
import re
import subprocess
import sys
import tempfile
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


def tmux_window_key(*, pane, tmux):
    tmux_fields = tmux.rsplit(",", maxsplit=2)
    if len(tmux_fields) != 3 or not re.fullmatch(r"%[0-9]+", pane):
        return None
    socket, server_pid, _ = tmux_fields
    result = subprocess.run(
        ["tmux", "-S", socket, "display-message", "-p", "-t", pane,
         "#{pane_id} #{pid} #{window_id}"],
        capture_output=True,
        text=True,
    )
    live_window = re.fullmatch(r"(%[0-9]+) ([0-9]+) @([0-9]+)", result.stdout.strip())
    if not live_window or live_window.group(1, 2) != (pane, server_pid):
        return None
    return f"{server_pid}-{live_window[3]}"


def bump_title(*, window_key, flag):
    lock_dir = Path(tempfile.gettempdir()) / f"agent-cli-tmux-title-{os.getuid()}"
    lock_dir.mkdir(mode=0o700, exist_ok=True)
    lock_path = lock_dir / f"{window_key}.lock"
    descriptor = os.open(lock_path, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    with os.fdopen(descriptor, "rb") as lock:
        # Each bump reads and rewrites the title, so concurrent
        # hooks share a lock.
        fcntl.flock(lock, fcntl.LOCK_EX)
        subprocess.run(
            [sys.executable, str(TITLE_SCRIPT), flag], stdout=subprocess.DEVNULL,
            pass_fds=(lock.fileno(),), check=True,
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
        window_key = tmux_window_key(pane=pane, tmux=tmux)
        if window_key:
            bump_title(window_key=window_key, flag=flag)
    except (AttributeError, ValueError, OSError, subprocess.CalledProcessError) as error:
        print(f"render-codex-tmux-compaction-count: {error}", file=sys.stderr)


if __name__ == "__main__":
    main()

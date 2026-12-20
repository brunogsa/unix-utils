#!/usr/bin/env python3
"""Notification/Stop hook: flag the Claude tmux window and tint
its pane when Claude waits for input or finishes a turn.

Usage: post-tmux-attention-notification.py <notification|done>
[--pane-attention]

The window gets @claude_state, which tmux.conf renders as a
colored icon, and a pane the user is not looking at gets a
background tint and @claude_pane_state. A sound plays when the
alert target is off screen. --pane-attention counts a waiting
pane in an unfocused split as off screen, for Codex sharing a
window with the user's work. Set CLAUDE_TMUX_HOOK_DEBUG=1 to
append each raw event to /tmp/claude-tmux-hook.log.
"""

import json
import os
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Callable, Mapping, TextIO

STATES = ("notification", "done")
PANE_ATTENTION_FLAG = "--pane-attention"
WINDOW_STATE_OPTION = "@claude_state"
PANE_STATE_OPTION = "@claude_pane_state"

# A muted hue keeps the theme's light text readable over a full
# pane.
TINT_COLORS = {"notification": "#653f1c", "done": "#2a4a2e"}
MACOS_SOUNDS = {"notification": "Tink", "done": "Purr"}
FREEDESKTOP_SOUNDS = {"notification": "message", "done": "complete"}
DEBUG_LOG = Path("/tmp/claude-tmux-hook.log")
MISSING_COMMAND_CODE = 127


@dataclass
class Io:
    env: Mapping[str, str]
    read_stdin: Callable[[], str]
    err: TextIO
    run_tmux: Callable[[list[str]], tuple[int, str]]
    which: Callable[[str], object]
    spawn: Callable[[list[str]], None]
    debug_log: Path
    now: Callable[[], str]


@dataclass
class Viewing:
    is_window_viewed: bool
    is_pane_viewed: bool


def is_idle_reminder(payload):
    """Claude Code sends an idle_prompt notification about 60s
    after every turn; it is not actionable. Any other or unknown
    type counts as actionable."""
    try:
        event = json.loads(payload)
    except ValueError:
        return False
    return isinstance(event, dict) and event.get("notification_type") == "idle_prompt"


def append_debug_line(io, state, payload):
    if io.env.get("CLAUDE_TMUX_HOOK_DEBUG") and payload:
        with io.debug_log.open("a", encoding="utf-8") as log:
            log.write(f"[{io.now()}] state={state} payload={payload}\n")


def read_viewing(io, pane, counts_any_client):
    """Whether the user sees the window and the pane `pane`
    lives in.

    A failed tmux read leaves every field empty, so nothing
    counts as viewed. `counts_any_client` accepts any positive
    client count as a viewer, for a session shared by several
    clients.
    """
    code, out = io.run_tmux(["display-message", "-t", pane, "-p", "#{pane_active} #{window_active} #{session_attached}"])
    fields = (out.split() if code == 0 else []) + ["", "", ""]
    pane_active, window_active, attached = fields[:3]
    if counts_any_client:
        has_viewing_client = re.fullmatch(r"[1-9][0-9]*", attached) is not None
    else:
        has_viewing_client = attached == "1"
    is_window_viewed = window_active == "1" and has_viewing_client
    return Viewing(is_window_viewed, is_window_viewed and pane_active == "1")


def mark_pane(io, pane, state, viewing):
    """Set the window flag and pane tint the user cannot already
    see. Returns tmux's exit code from the first failing write,
    else 0."""
    writes = []
    if not viewing.is_window_viewed:
        writes.append(["set-option", "-w", "-t", pane, WINDOW_STATE_OPTION, state])

    # `set-option -p window-style`, never `select-pane -P`,
    # which activates the target pane and steals the user's
    # focus.
    if not viewing.is_pane_viewed:
        writes.append(["set-option", "-p", "-t", pane, "window-style", f"bg={TINT_COLORS[state]}"])
        writes.append(["set-option", "-p", "-t", pane, PANE_STATE_OPTION, state])
    for argv in writes:
        code, _out = io.run_tmux(argv)
        if code != 0:
            return code
    return 0


def sound_command(io, state):
    if io.which("afplay"):
        return ["afplay", f"/System/Library/Sounds/{MACOS_SOUNDS[state]}.aiff"]
    name = FREEDESKTOP_SOUNDS[state]
    if io.which("canberra-gtk-play"):
        return ["canberra-gtk-play", "-i", name]
    if io.which("paplay"):
        return ["paplay", f"/usr/share/sounds/freedesktop/stereo/{name}.oga"]
    return None


def main(arguments, io):
    state = arguments[0] if arguments else ""
    if state not in STATES:
        io.err.write(f"post-tmux-attention-notification: invalid state '{state}' (expected: notification|done)\n")
        return 1
    is_pane_scope = state == "notification" and arguments[1:2] == [PANE_ATTENTION_FLAG]
    payload = io.read_stdin().rstrip("\n")
    append_debug_line(io, state, payload)
    if state == "notification" and is_idle_reminder(payload):
        return 0
    pane = io.env.get("TMUX_PANE", "")
    if not io.env.get("TMUX") or not pane:
        return 0
    viewing = read_viewing(io, pane, counts_any_client=is_pane_scope)
    code = mark_pane(io, pane, state, viewing)
    if code != 0:
        return code
    is_alert_target_viewed = viewing.is_pane_viewed if is_pane_scope else viewing.is_window_viewed
    command = None if is_alert_target_viewed else sound_command(io, state)
    if command:
        io.spawn(command)
    return 0


def run_tmux(argv):
    try:
        completed = subprocess.run(["tmux", *argv], stdout=subprocess.PIPE, text=True, check=False)
    except FileNotFoundError:
        sys.stderr.write("post-tmux-attention-notification: tmux: command not found\n")
        return MISSING_COMMAND_CODE, ""
    return completed.returncode, completed.stdout


def read_stdin():
    if sys.stdin is None or sys.stdin.isatty():
        return ""
    return sys.stdin.read()


def spawn_detached(argv):
    """Start the player in its own session so the sound outlives
    the hook."""
    try:
        subprocess.Popen(
            argv, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True,
        )
    except OSError:
        pass


def system_io():
    return Io(
        env=os.environ,
        read_stdin=read_stdin,
        err=sys.stderr,
        run_tmux=run_tmux,
        which=shutil.which,
        spawn=spawn_detached,
        debug_log=DEBUG_LOG,
        now=lambda: datetime.now().astimezone().isoformat(timespec="seconds"),
    )


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:], system_io()))

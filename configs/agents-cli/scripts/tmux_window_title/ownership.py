"""Which pane's Claude may title the window: the window option
@claude_title_owner holds that pane's id."""

import fcntl
import json
import os
import re
import tempfile
from contextlib import contextmanager
from pathlib import Path

from .pane import LAST_OPTION, OWNER_OPTION, SESSION_OPTION

PROCESS_ENDING_REASONS = frozenset({"other", "logout", "prompt_input_exit"})


@contextmanager
def window_lock(pane, *, tmux):
    fields = tmux.rsplit(",", maxsplit=2)
    window_id = pane.window_id()
    if not window_id:
        yield
        return
    has_server_id = len(fields) == 3 and fields[1].isdecimal()
    if not has_server_id or not re.fullmatch(r"@[0-9]+", window_id):
        raise OSError("cannot identify the tmux server and window for the title lock")
    lock_dir = Path(tempfile.gettempdir()) / f"agent-cli-tmux-title-{os.getuid()}"
    lock_dir.mkdir(mode=0o700, exist_ok=True)
    lock_path = lock_dir / f"{fields[1]}-{window_id[1:]}.lock"
    descriptor = os.open(lock_path, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    with os.fdopen(descriptor, "rb") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        yield


def is_owner(pane):
    return pane.window_option(OWNER_OPTION) == pane.pane_id


def is_stale_owner(pane, owner):
    """Whether the `owner` pane is gone or moved to another
    window; tmux shows a gone pane's window id as empty."""
    own_window = pane.window_id()
    owner_window = pane.window_id_of(owner)
    return owner_window == "" or owner_window != own_window


def claim(pane, *, session_id):
    """Take a free or stale window for this pane, and return
    whether this pane owns the window afterwards.

    A recorded owner equal to this pane counts as ours, so a
    Claude relaunched in the same pane keeps its window."""
    owner = pane.window_option(OWNER_OPTION)
    if owner and owner != pane.pane_id and is_stale_owner(pane, owner):
        pane.unset_window_option(OWNER_OPTION)
    has_claim = pane.set_window_option_if_unset(OWNER_OPTION, pane.pane_id) or is_owner(pane)
    if has_claim and session_id:
        pane.set_option(SESSION_OPTION, session_id)
    return has_claim


def hook_event(stdin_text):
    try:
        payload = json.loads(stdin_text)
    except ValueError:
        return {}
    return payload if isinstance(payload, dict) else {}


def event_session_id(stdin_text):
    session_id = hook_event(stdin_text).get("session_id")
    if isinstance(session_id, str) and re.fullmatch(r"[a-zA-Z0-9_-]{1,128}", session_id):
        return session_id
    return ""


def ensure_bump_owner(pane, *, hook_session_id):
    if hook_session_id is None:
        return is_owner(pane)
    session = pane.option(SESSION_OPTION)
    has_session_conflict = bool(session) and session != hook_session_id
    if not hook_session_id or has_session_conflict:
        return False
    owner = pane.window_option(OWNER_OPTION)
    if owner:
        return owner == pane.pane_id
    last = pane.option(LAST_OPTION)
    can_reclaim = bool(session) and bool(last) and last == pane.current_title()
    if not can_reclaim:
        return False
    return pane.set_window_option_if_unset(OWNER_OPTION, pane.pane_id)


def release(pane, stdin_text):
    """Free the window when this pane's Claude process exits.

    `clear` and `resume` keep it, as the same process continues;
    an unknown reason keeps it too, so a live Claude never loses
    it."""
    event = hook_event(stdin_text)
    reason = event.get("reason")
    if not isinstance(reason, str) or reason not in PROCESS_ENDING_REASONS:
        return
    session = pane.option(SESSION_OPTION)
    if session and session != event.get("session_id"):
        return
    if session:
        pane.unset_option(SESSION_OPTION)
    if is_owner(pane):
        pane.unset_window_option(OWNER_OPTION)

"""Which pane's Claude may title the window: the window option
@claude_title_owner holds that pane's id."""

import json

from .pane import OWNER_OPTION

PROCESS_ENDING_REASONS = frozenset({"other", "logout", "prompt_input_exit"})


def is_owner(pane):
    return pane.window_option(OWNER_OPTION) == pane.pane_id


def is_stale_owner(pane, owner):
    """Whether the `owner` pane is gone or moved to another
    window; tmux shows a gone pane's window id as empty."""
    own_window = pane.window_id()
    owner_window = pane.window_id_of(owner)
    return owner_window == "" or owner_window != own_window


def claim(pane):
    """Take a free or stale window for this pane, and return
    whether this pane owns the window afterwards.

    A recorded owner equal to this pane counts as ours, so a
    Claude relaunched in the same pane keeps its window."""
    owner = pane.window_option(OWNER_OPTION)
    if owner and owner != pane.pane_id and is_stale_owner(pane, owner):
        pane.unset_window_option(OWNER_OPTION)
    return pane.set_window_option_if_unset(OWNER_OPTION, pane.pane_id) or is_owner(pane)


def session_end_reason(stdin_text):
    """SessionEnd's {"reason": ...}, or "" for any other
    input."""
    try:
        payload = json.loads(stdin_text)
    except ValueError:
        return ""
    reason = payload.get("reason") if isinstance(payload, dict) else None
    return reason if isinstance(reason, str) else ""


def release(pane, stdin_text):
    """Free the window when this pane's Claude process exits.

    `clear` and `resume` keep it, as the same process continues;
    an unknown reason keeps it too, so a live Claude never loses
    it."""
    if session_end_reason(stdin_text) in PROCESS_ENDING_REASONS and is_owner(pane):
        pane.unset_window_option(OWNER_OPTION)

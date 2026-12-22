"""The three ways the window name changes: a title Claude
passes, a compaction bump, and the SessionStart reset."""

from . import ownership
from .counter import (
    ROOT_SEPARATOR,
    compact_focus_base,
    counter_body,
    has_no_main_compaction,
    joined_counter,
    main_count,
    subagent_count,
    without_counter,
)
from .pane import FIRST_TITLE_OPTION, LAST_OPTION, PREV_AUTO_RENAME_OPTION, PREV_NAME_OPTION, ROOT_OPTION
from .render import adopt_root_name, render_title, sanitize_title

MAIN_HALF = "main"
SUBAGENT_HALF = "subagent"
NO_ROOT_NOTE = (
    "tmux-window-title: this window has no root title yet. Pass the session goal as your next title, "
    "not the current sub-goal: that title becomes the window's root.\n"
)
REFUSAL_PREFIX = "tmux-window-title: title refused (expected, not an error): "
NOT_OWNER_REFUSAL = "another Claude in this tmux window owns its title. Do not retry."
SPENT_REFUSAL = "this session already set its first title and may not re-title before its first compaction. Do not retry."
DOTTED_REFUSAL = "the window name starts with a dot, which protects it from re-titling. Do not retry."
DOT = "."


class TitleRejected(Exception):
    """A title that sanitized to nothing: caller misuse, exit
    1."""


def freeze_root(pane, base):
    """Freeze `base` as the session's root unless one is frozen.

    A base equal to the pre-Claude name is the user's shell
    title, so it freezes nothing, unless it is dotted: Claude
    never writes a leading dot, so a dotted name is the user's
    chosen label."""
    if pane.option(ROOT_OPTION):
        return
    if base == pane.option(PREV_NAME_OPTION) and not base.startswith(DOT):
        return
    pane.set_option(ROOT_OPTION, base)


def bump_source(pane):
    """The counter body and label a bump starts from, and
    whether the user renamed the window since the script last
    wrote it."""
    current = pane.current_title()
    last = pane.option(LAST_OPTION)
    pane.capture_prev_name()
    if not last:
        return counter_body(current), compact_focus_base(current), False
    if current == last:
        return counter_body(last), compact_focus_base(last), False
    return counter_body(last), adopt_root_name(current), True


def bump(pane, half, out):
    """Add one compaction to `half` of the counter and
    re-render.

    The first main compaction freezes the then-current label as
    the root; after it, a hand rename becomes the new root."""
    body, base, is_hand_rename = bump_source(pane)
    if has_no_main_compaction(body):
        if half == MAIN_HALF:
            freeze_root(pane, base)
            if not pane.option(ROOT_OPTION):
                out.write(NO_ROOT_NOTE)
    elif is_hand_rename:
        pane.set_option(ROOT_OPTION, base)
    main, subagent = int(main_count(body)), int(subagent_count(body))
    if half == MAIN_HALF:
        main += 1
    else:
        subagent += 1
    pane.apply_title(render_title(base, joined_counter(main, subagent), pane.option(ROOT_OPTION)))


def reset_base(current):
    """The bare label a reset keeps: the compact focus, or a
    dotted first segment, which is the user's own root and its
    only record on a window tmux-resurrect restored."""
    first_segment = without_counter(current).partition(ROOT_SEPARATOR)[0]
    return first_segment if first_segment.startswith(DOT) else compact_focus_base(current)


def reset(pane, *, session_id):
    """Drop the counter, the root and the first-title flag, so
    the next session titles the window afresh; only the owner
    may."""
    if not ownership.claim(pane, session_id=session_id):
        return
    for name in (ROOT_OPTION, FIRST_TITLE_OPTION, PREV_NAME_OPTION, PREV_AUTO_RENAME_OPTION):
        pane.unset_option(name)
    current = pane.current_title()
    if not counter_body(current):
        pane.set_option(LAST_OPTION, current)
        return
    pane.apply_title(render_title(reset_base(current), ""))


def existing_counter(pane, current, last):
    """The counter body a title keeps; after a main compaction a
    hand rename since the last write also becomes the root."""
    if not last:
        return counter_body(current)
    body = counter_body(last)
    if current != last and not has_no_main_compaction(body):
        pane.set_option(ROOT_OPTION, adopt_root_name(current))
    return body


def first_title_refusal(pane, current):
    """Why a title before the first main compaction is refused,
    or "" when it may be set."""
    if pane.has_option(FIRST_TITLE_OPTION):
        return SPENT_REFUSAL
    if current.startswith(DOT):
        return DOTTED_REFUSAL
    return ""


def set_title(pane, raw_title):
    """Set the title Claude passed, keeping the counter, and
    return the refusal reason when the window stays as it is."""
    clean = sanitize_title(raw_title)
    if not clean:
        raise TitleRejected(raw_title)
    if not ownership.is_owner(pane):
        return NOT_OWNER_REFUSAL
    current, last = pane.current_title(), pane.option(LAST_OPTION)
    body = existing_counter(pane, current, last)
    is_before_first_compaction = has_no_main_compaction(body)
    if not is_before_first_compaction and not pane.option(ROOT_OPTION):
        pane.set_option(ROOT_OPTION, clean)
    refusal = first_title_refusal(pane, current) if is_before_first_compaction else ""
    if refusal:
        return refusal
    pane.capture_prev_name()
    pane.apply_title(render_title(clean, body, pane.option(ROOT_OPTION)))
    if is_before_first_compaction:
        pane.set_option(FIRST_TITLE_OPTION, "1")
    return ""

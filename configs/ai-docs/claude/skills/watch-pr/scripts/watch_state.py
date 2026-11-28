#!/usr/bin/env python3
# watch_state.py - Keep one atomic state file per watched PR.
#
# Usage: watch_state.write_state(folder, "owner/repo#12", state)
#   watch_state.read_state(folder, "owner/repo#12")
#   watch_state.start_new_watch(earlier_state_or_None, start)
#   watch_state.start_watch(lock_folder, session_id, pr_keys)
#
# stdin: none
# stdout: none; a library module, not a command
# exit: not applicable; failures raise WatchStateError

import json
import os
import re
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

WATCH_KEY_PATTERN = re.compile(r"^[\w.-]+/[\w.-]+#[0-9]+$")

# What a new watch reuses from an earlier watch on the same PR.
REUSED_KEYS = ("open_fix_prs", "carried_layers", "assigned_reasons")

# A watch polls for 4 hours, and its last poll waits 45 minutes
# after the last push, so its lock lasts that long.
LOCK_LIFETIME = timedelta(hours=4, minutes=45)

ALREADY_WATCHED = "already watched"
NOT_FOUND = "not found"


class WatchStateError(Exception):
    """A state file is unreadable or a watch key is bad."""


def get_state_path(folder, watch_key):
    if not WATCH_KEY_PATTERN.match(watch_key):
        raise WatchStateError(
            f"watch key must be <owner>/<repo>#<number>; got {watch_key!r}"
        )
    file_name = watch_key.replace("/", "__").replace("#", "-") + ".json"
    return Path(folder) / file_name


def write_state(folder, watch_key, state):
    # A temp file plus a rename leaves the old file or the new
    # one after a crash, never half of one.
    state_path = get_state_path(folder, watch_key)
    state_path.parent.mkdir(parents=True, exist_ok=True)
    handle, temp_name = tempfile.mkstemp(dir=state_path.parent)
    try:
        with os.fdopen(handle, "w", encoding="utf-8") as temp_file:
            json.dump(state, temp_file, sort_keys=True)
        os.replace(temp_name, state_path)
    except BaseException:
        Path(temp_name).unlink(missing_ok=True)
        raise


def read_state(folder, watch_key):
    """Return the state, or None when the watch never started.

    An unreadable file raises, so the watch fails closed instead
    of restarting from empty caps.
    """
    state_path = get_state_path(folder, watch_key)
    try:
        state = json.loads(state_path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None
    except (OSError, ValueError) as error:
        raise WatchStateError(f"{state_path} is unreadable: {error}") from error
    if not isinstance(state, dict):
        raise WatchStateError(f"{state_path} does not hold a state object")
    return state


def start_new_watch(earlier_state, window_start):
    """Return a state with fresh caps and a new window.

    Fix PRs, carried layers and assigned reasons from the
    earlier watch carry over, so its open work is reused.
    """
    earlier_state = earlier_state or {}
    fresh = {
        "window_start": window_start,
        "rounds_spent": 0,
        "reruns_spent": 0,
        "reviewed_shas": [],
        "open_fix_prs": [],
        "carried_layers": {},
        "assigned_reasons": {},
    }
    for key in REUSED_KEYS:
        if key in earlier_state:
            fresh[key] = earlier_state[key]
    return fresh


def get_lock_path(lock_folder, watch_key):
    return get_state_path(lock_folder, watch_key).with_suffix(".lock")


def get_current_time():
    return datetime.now(timezone.utc)


def is_lock_unexpired(owner, now):
    """Default liveness probe: the lock's window has not ended.

    The watch outlives every python3 call it makes, so a pid
    would read as gone once the call that took the lock exits.
    """
    try:
        return now < datetime.fromisoformat(owner["expires_at"])
    except (KeyError, TypeError, ValueError):
        return False


def is_process_running(owner):
    """Liveness probe a caller may pass: the pid still runs."""
    try:
        os.kill(owner["pid"], 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except (KeyError, TypeError, ValueError, OverflowError):
        return False
    return True


def read_lock_owner(lock_path):
    """Return the owner a lock records, or None when absent.

    An unreadable lock also gives None, so a corrupt one never
    blocks a start.
    """
    try:
        owner = json.loads(lock_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return owner if isinstance(owner, dict) else None


def is_held_by_other_live_watch(lock_folder, watch_key, session_id, is_owner_alive):
    owner = read_lock_owner(get_lock_path(lock_folder, watch_key))
    return (
        owner is not None
        and owner.get("session_id") != session_id
        and is_owner_alive(owner)
    )


def create_lock_atomically(lock_path, owner):
    """Link a fully written temp file to the lock name.

    The link fails when the lock exists, so only one of two
    racing starts wins.
    """
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    handle, temp_name = tempfile.mkstemp(dir=lock_path.parent, suffix=".tmp")
    try:
        with os.fdopen(handle, "w", encoding="utf-8") as temp_file:
            json.dump(owner, temp_file)
        os.link(temp_name, lock_path)
    finally:
        Path(temp_name).unlink(missing_ok=True)


def claim_lock(lock_folder, watch_key, session_id, is_owner_alive, expires_at):
    """Take the lock; False when another live watch holds it.

    A lock whose owner is gone is removed and taken over. Two
    starts reclaiming one stale lock in the same instant can
    both succeed, a narrow window this module accepts.
    """
    lock_path = get_lock_path(lock_folder, watch_key)
    owner = {"session_id": session_id, "expires_at": expires_at.isoformat()}
    for _attempt in range(2):
        try:
            create_lock_atomically(lock_path, owner)
            return True
        except FileExistsError:
            if is_held_by_other_live_watch(
                lock_folder, watch_key, session_id, is_owner_alive
            ):
                return False
            if (read_lock_owner(lock_path) or {}).get("session_id") == session_id:
                return True
            lock_path.unlink(missing_ok=True)
    return False


def start_watch(
    lock_folder,
    session_id,
    pr_keys,
    is_owner_alive=None,
    *,
    find_pr=None,
):
    """Take the locks of the PRs this watch may cover.

    Return {"watching": [...], "refused": {pr_key: reason}}.

    A lock lasts LOCK_LIFETIME from now; with no is_owner_alive,
    a lock counts as held until then.

    find_pr looks a PR up: None when it does not exist, else the
    keys of every layer of the stack it belongs to ([] when it
    is in no stack). A PR is refused as "not found" when find_pr
    gives None, and as "already watched" when a live watch holds
    it or holds another layer of its stack.
    """
    now = get_current_time()
    if is_owner_alive is None:

        def is_owner_alive(owner):
            return is_lock_unexpired(owner, now)

    watching = []
    refused = {}
    for watch_key in pr_keys:
        layers = [] if find_pr is None else find_pr(watch_key)
        if layers is None:
            refused[watch_key] = NOT_FOUND
            continue
        has_busy_layer = any(
            is_held_by_other_live_watch(lock_folder, layer, session_id, is_owner_alive)
            for layer in layers
            if layer != watch_key
        )
        if has_busy_layer or not claim_lock(
            lock_folder, watch_key, session_id, is_owner_alive, now + LOCK_LIFETIME
        ):
            refused[watch_key] = ALREADY_WATCHED
            continue
        watching.append(watch_key)
    return {"watching": watching, "refused": refused}


def release_watch(lock_folder, session_id, pr_keys):
    """Drop this session's locks once its watch ends."""
    for watch_key in pr_keys:
        lock_path = get_lock_path(lock_folder, watch_key)
        owner = read_lock_owner(lock_path) or {}
        if owner.get("session_id") == session_id:
            lock_path.unlink(missing_ok=True)


def next_carry_layer(state, fix_id):
    """Return the stack layer an open fix is carried to next."""
    return max(state["carried_layers"].get(fix_id, [1])) + 1

#!/usr/bin/env python3
# watch_state.py - Keep one atomic state file per watched PR.
#
# Usage: watch_state.write_state(folder, "owner/repo#12", state)
#   watch_state.read_state(folder, "owner/repo#12")
#   watch_state.start_new_watch(earlier_state_or_None, start)
#   watch_state.start_watch(pr_keys, pr_exists=lookup)
#
# stdin: none
# stdout: none; a library module, not a command
# exit: not applicable; failures raise WatchStateError

import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "scripts"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from quality_metrics.atomic_write import write_text_atomically

WATCH_KEY_PATTERN = re.compile(r"^[\w.-]+/[\w.-]+#[0-9]+$")

# What a new watch reuses from an earlier watch on the same PR.
REUSED_KEYS = ("open_fix_prs", "carried_layers", "assigned_reasons")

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
    write_text_atomically(
        state_path, json.dumps(state, sort_keys=True), "watch-state-"
    )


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


def review_decision(state, *, expected_assignment, actual_revision):
    return None


def start_new_watch(earlier_state, window_start):
    """Return a state with fresh caps and a new window.

    Fix PRs, carried layers and assigned reasons from the
    earlier watch carry over, so its open work is reused.
    """
    earlier_state = earlier_state or {}
    fresh = {
        "window_start": window_start,
        "rounds_spent": 0,
        "reviewed_shas": [],
        "open_fix_prs": [],
        "carried_layers": {},
        "assigned_reasons": {},
    }
    for key in REUSED_KEYS:
        if key in earlier_state:
            fresh[key] = earlier_state[key]
    return fresh


def start_watch(pr_keys, *, pr_exists):
    """Return {"watching": [...], "refused": {pr_key:
    reason}}."""
    watching = []
    refused = {}
    for watch_key in pr_keys:
        if not pr_exists(watch_key):
            refused[watch_key] = NOT_FOUND
            continue
        watching.append(watch_key)
    return {"watching": watching, "refused": refused}


def next_carry_layer(state, fix_id):
    """Return the stack layer an open fix is carried to next."""
    return max(state["carried_layers"].get(fix_id, [1])) + 1

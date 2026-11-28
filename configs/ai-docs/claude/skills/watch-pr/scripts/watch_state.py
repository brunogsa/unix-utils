#!/usr/bin/env python3
# watch_state.py - Keep one atomic state file per watched PR.
#
# Usage:
#   watch_state.write_state(folder, "owner/repo#12", state)
#   watch_state.read_state(folder, "owner/repo#12")
#
# stdin: none
# stdout: none; a library module, not a command
# exit: not applicable; failures raise WatchStateError

import json
import os
import re
import tempfile
from pathlib import Path

WATCH_KEY_PATTERN = re.compile(r"^[\w.-]+/[\w.-]+#[0-9]+$")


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

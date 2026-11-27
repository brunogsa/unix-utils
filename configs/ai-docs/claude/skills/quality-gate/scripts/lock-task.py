#!/usr/bin/env python3
# lock-task.py - Per-item lock files, each verb under a flock.
#
# Usage:
#   lock-task.py take|beat|check|release --store DIR
#       --item ID --owner NAME [--rule heartbeat]
#       [--now EPOCH_SECONDS]
#
# stdin: unused
# stdout: silent
# stderr: names the holder when a verb is refused;
#
# exit: 0 when the verb succeeded;
#
#   1 when another owner holds a live lock or the owner
#   holds none;
#
#   3 from check only: another owner took the item over, so
#   the caller lost its lock (stderr: "lost lock: #<item>");
#
#   2 on bad arguments or an unreadable lock file

import argparse
import fcntl
import json
import os
import re
import sys
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path

HEARTBEAT_STALE_SECONDS = 30 * 60
ITEM_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")


def heartbeat_is_live(lock, now):
    """A lock lives until its heartbeat is 30 minutes old."""
    return now - lock["heartbeat"] < HEARTBEAT_STALE_SECONDS


# Each rule maps a lock record and the time to "still held".
# A caller whose locks die another way adds its rule here.
LIVENESS_RULES = {"heartbeat": heartbeat_is_live}


class LockFileError(Exception):
    pass


def lock_path(store, item):
    return Path(store) / f"{item}.json"


@contextmanager
def exclusive_flock(path):
    """Hold a flock on the sibling .lock file, never on the
    JSON, so the JSON can be replaced while it is held."""
    path.parent.mkdir(parents=True, exist_ok=True)
    guard = path.with_suffix(".lock")
    with open(guard, "a") as handle:
        fcntl.flock(handle, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(handle, fcntl.LOCK_UN)


def read_lock(path):
    """The lock record, or None when the item has no lock."""
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None
    except (ValueError, OSError) as error:
        raise LockFileError(f"unreadable lock file {path}: {error}")


def write_lock(path, item, owner, now):
    record = {"item": item, "owner": owner, "heartbeat": now}
    handle, temp_name = tempfile.mkstemp(dir=path.parent)
    with os.fdopen(handle, "w", encoding="utf-8") as temp:
        json.dump(record, temp)
    os.replace(temp_name, path)


def live_lock(path, is_live, now):
    """The lock record when it exists and is live, else None."""
    lock = read_lock(path)
    if lock is None or not is_live(lock, now):
        return None
    return lock


def refuse_held_by(lock):
    print(f"held by {lock['owner']}", file=sys.stderr)
    return 1


def verb_take(path, args, is_live):
    lock = live_lock(path, is_live, args.now)
    if lock is not None and lock["owner"] != args.owner:
        return refuse_held_by(lock)
    write_lock(path, args.item, args.owner, args.now)
    return 0


def verb_beat(path, args, _is_live):
    lock = read_lock(path)
    if lock is None or lock["owner"] != args.owner:
        return 1
    write_lock(path, args.item, args.owner, args.now)
    return 0


def verb_check(path, args, is_live):
    """Exit 0 for a live lock the caller owns, 3 when another
    owner took the item over, 1 when the caller holds none.
    Never writes, so a woken owner cannot take its lock back."""
    lock = read_lock(path)
    if lock is None:
        return 1
    if lock["owner"] != args.owner:
        print(f"lost lock: #{args.item}", file=sys.stderr)
        return 3
    return 0 if is_live(lock, args.now) else 1


def verb_release(path, args, _is_live):
    lock = read_lock(path)
    if lock is None:
        return 0
    if lock["owner"] != args.owner:
        return refuse_held_by(lock)
    path.unlink()
    return 0


VERBS = {
    "take": verb_take,
    "beat": verb_beat,
    "check": verb_check,
    "release": verb_release,
}


def build_parser():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("verb", choices=sorted(VERBS))
    parser.add_argument("--store", required=True)
    parser.add_argument("--item", required=True)
    parser.add_argument("--owner", required=True)
    parser.add_argument(
        "--rule", choices=sorted(LIVENESS_RULES), default="heartbeat"
    )
    parser.add_argument("--now", type=float, default=None)
    return parser


def main(argv):
    parser = build_parser()
    args = parser.parse_args(argv)
    if not ITEM_PATTERN.match(args.item):
        parser.error(f"--item must be a plain file-name token: {args.item}")
    if args.now is None:
        args.now = time.time()
    path = lock_path(args.store, args.item)
    is_live = LIVENESS_RULES[args.rule]
    try:
        with exclusive_flock(path):
            return VERBS[args.verb](path, args, is_live)
    except LockFileError as error:
        print(error, file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

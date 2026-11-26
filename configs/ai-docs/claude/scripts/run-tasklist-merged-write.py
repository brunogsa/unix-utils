#!/usr/bin/env python3
# run-tasklist-merged-write.py - snapshot a tasklist file, then
# write swept content back without losing a later append.
#
# Usage:
#   run-tasklist-merged-write.py --snapshot <file>
#   run-tasklist-merged-write.py --write <file>
#
# stdin: the swept content, with --write
# stdout: the file content at snapshot time, with --snapshot
# exit: 0 ok, 1 file changed or no state file (file left
#   unchanged), 2 usage error
import argparse
import hashlib
import json
import os
import sys
from pathlib import Path

STATE_DIR_ENV = "TASKLIST_WRITE_STATE_DIR"

HARNESS_ROOT = Path(__file__).resolve().parents[4]

DEFAULT_STATE_DIR = HARNESS_ROOT / ".generated" / "tasklist-merged-write"


def state_file_for(tasklist):
    state_dir = Path(os.environ.get(STATE_DIR_ENV, DEFAULT_STATE_DIR))
    key = hashlib.sha256(str(tasklist.resolve()).encode()).hexdigest()
    return state_dir / f"{key}.json"


def take_snapshot(tasklist):
    content = tasklist.read_bytes()
    state_file = state_file_for(tasklist)
    state_file.parent.mkdir(parents=True, exist_ok=True)
    state_file.write_text(
        json.dumps(
            {
                "length": len(content),
                "sha256": hashlib.sha256(content).hexdigest(),
            }
        )
    )
    sys.stdout.buffer.write(content)


def write_swept(tasklist):
    state_file = state_file_for(tasklist)
    if not state_file.exists():
        print(
            f"{state_file}: no snapshot state file, {tasklist} left unchanged",
            file=sys.stderr,
        )
        return 1
    snapshot = json.loads(state_file.read_text())
    current = tasklist.read_bytes()
    prefix = current[: snapshot["length"]]
    if hashlib.sha256(prefix).hexdigest() != snapshot["sha256"]:
        print(
            f"{tasklist}: changed since the snapshot, left unchanged",
            file=sys.stderr,
        )
        return 1
    grown_tail = current[snapshot["length"] :]
    swept = sys.stdin.buffer.read()
    tasklist.write_bytes(swept + grown_tail)
    return 0


def main():
    parser = argparse.ArgumentParser(
        description="Snapshot a tasklist, then write swept content "
        "back while keeping any entry appended since."
    )
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--snapshot", metavar="FILE")
    mode.add_argument("--write", metavar="FILE")
    args = parser.parse_args()
    if args.snapshot:
        take_snapshot(Path(args.snapshot))
        return 0
    return write_swept(Path(args.write))


if __name__ == "__main__":
    sys.exit(main())

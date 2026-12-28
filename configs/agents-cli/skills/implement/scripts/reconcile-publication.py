#!/usr/bin/env python3
import json
from pathlib import Path
import sys


sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))

from supervision.checkpoint import CheckpointError, _unique_fields
from supervision.publication import reconcile


def print_help():
    print("usage: reconcile-publication.py /absolute/path/to/implement_SESSION.json")
    print("From the workflow repository, provide one JSON request on stdin with client and action.")
    print("Actions: initialize, inspect, begin, legacy, reconcile. Outputs one JSON decision.")
    print("PR-labelled workflows require publication_plan with the absolute path of the private 0600 plan.")
    print("Use kind create or edit, target {repository, head, revision, base}, number for edits and layer for stacks.")
    print("For begin and reconcile, copy owner and original from the latest inspection and send its version as expected_version.")
    print("For begin or legacy provide private body_file and title_file (edits use previous_body_file instead).")
    print("After prepared, use begin with the latest cursor and identical inputs for another readback.")
    print("For begun, create or edit use the returned target and private draft paths verbatim.")
    print("Only the coordinator may authorize writes. This command performs readback and local recording.")


def main(args):
    if args in (["--help"], ["-h"]):
        print_help()
        return 0
    if len(args) != 1:
        print("Supply one absolute workflow path. See --help.", file=sys.stderr)
        return 1
    try:
        request = json.load(sys.stdin, object_pairs_hook=_unique_fields)
        result = reconcile(path=Path(args[0]), request=request)
    except (CheckpointError, ValueError, RecursionError):
        result = {"action": "hold", "reason": "Check the publication request JSON before proceeding."}
    print(json.dumps(result))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

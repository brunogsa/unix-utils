#!/usr/bin/env python3
import json
from pathlib import Path
import sys


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "lib"))


def print_help():
    print("supervise-execution.py --activate REVISION | --rollback REVISION | --client CLIENT --version VERSION")
    print("Pin or revoke a reviewed installation, or inspect a Stop event from stdin. Outputs JSON.")


def main(args):
    if not (ROOT / "lib/supervision/activation.py").is_file():
        return {}
    from supervision.activation import is_active, set_approval
    if len(args) == 2 and args[0] in ("--activate", "--rollback"):
        return {"active": set_approval(revision=args[1], activate=args[0] == "--activate")}
    if len(args) != 4 or args[::2] != ["--client", "--version"] or not is_active():
        return {}
    from supervision.decision import Client
    from supervision.stops import stop
    try:
        from supervision.checkpoint import CheckpointError, _unique_fields
        payload = json.load(sys.stdin, object_pairs_hook=_unique_fields)
        if not isinstance(payload, dict) or not payload.get("session_id"):
            return {}
        return stop(client=Client(args[1]), version=args[3], payload=payload)
    except (CheckpointError, ValueError, RecursionError):
        return {}


if __name__ == "__main__":
    if sys.argv[1:] in (["--help"], ["-h"]):
        print_help()
    else:
        print(json.dumps(main(sys.argv[1:])))

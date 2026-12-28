#!/usr/bin/env python3
import argparse
import json
import sys
from pathlib import Path
from typing import TYPE_CHECKING

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))

if TYPE_CHECKING:
    from supervision.events import Owners


def registration() -> "Owners":
    from supervision.decision import Client
    from supervision.events import Owners

    parser = argparse.ArgumentParser(description="Probe a client hook without sending a reply.")
    parser.add_argument("--client", required=True, choices=list(Client), type=Client)
    parser.add_argument("--version", required=True, help="Client version from the hook registration")
    args = parser.parse_args()
    return Owners(client=args.client, version=args.version)


def main() -> int:
    from supervision.events import parse_event

    owners = registration()
    try:
        raw = json.load(sys.stdin)
    except (ValueError, RecursionError):
        raw = None
    result = parse_event(raw, owners)
    print(f"Supervision {result.decision.action} ({result.decision.reason}). Check the current run before resuming.",
          file=sys.stderr)
    print("{}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

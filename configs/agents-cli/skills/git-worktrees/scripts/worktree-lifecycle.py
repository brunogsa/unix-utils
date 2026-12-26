#!/usr/bin/env python3
import argparse
import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "scripts"))
from worktree_capacity import reserve


def parse_arguments():
    parser = argparse.ArgumentParser(description="Print a JSON reservation or queue decision for this repository.")
    parser.add_argument("action", choices=["reserve"])
    parser.add_argument("--run", required=True)
    parser.add_argument("--item", required=True)
    parser.add_argument("--helpers", required=True, type=int, help="Peak extra checkouts needed alongside the item")
    return parser.parse_args()


def main() -> int:
    args = parse_arguments()
    try:
        result = reserve(Path.cwd(), run=args.run, item=args.item, helpers=args.helpers)
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        print(error, file=sys.stderr)
        return 1
    print(json.dumps(result))
    return 0


if __name__ == "__main__":
    sys.exit(main())

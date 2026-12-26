#!/usr/bin/env python3
import argparse
import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "scripts"))
from worktree_capacity import reserve


def parse_arguments():
    parser = argparse.ArgumentParser(description="Reserve worktree slots or create a reserved checkout.")
    actions = parser.add_subparsers(dest="action", required=True)
    owner = argparse.ArgumentParser(add_help=False)
    owner.add_argument("--run", required=True)
    owner.add_argument("--item", required=True)
    reservation = actions.add_parser("reserve", parents=[owner])
    reservation.add_argument("--helpers", required=True, type=int, help="Peak extra checkouts needed alongside the item")
    creation = actions.add_parser("create", parents=[owner])
    creation.add_argument("--slot", required=True)
    creation.add_argument("--base", required=True)
    creation.add_argument("--kind", choices=["task", "pr"], default="task")
    creation.add_argument("--require", action="append", default=[])
    mode = creation.add_mutually_exclusive_group(required=True)
    mode.add_argument("--branch")
    mode.add_argument("--detach", action="store_true")
    return parser.parse_args()


def create(repo: Path, args: argparse.Namespace) -> dict:
    return {}


def main() -> int:
    args = parse_arguments()
    if args.action == "create":
        result = create(Path.cwd(), args)
        print(json.dumps(result))
        return int(result.get("status") == "refused")
    try:
        result = reserve(Path.cwd(), run=args.run, item=args.item, helpers=args.helpers)
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        print(error, file=sys.stderr)
        return 1
    print(json.dumps(result))
    return 0


if __name__ == "__main__":
    sys.exit(main())

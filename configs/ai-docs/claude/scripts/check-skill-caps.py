#!/usr/bin/env python3
# check-skill-caps.py - fail when a skill or agent declares a
#   cap that breaks its key's format
#
# Usage:
#   check-skill-caps.py [--root DIR]...
#
# stdin: none
# stdout: none
# stderr: one line per invalid cap, naming its file and key
# exit: 0 when every declared cap is valid, 1 otherwise

import argparse
import sys
from pathlib import Path

import skill_caps


def parse_args(argv):
    parser = argparse.ArgumentParser(
        description="Exit non-zero when a declared cap breaks its"
        " key's format."
    )
    parser.add_argument(
        "--root",
        action="append",
        type=Path,
        help="directory holding skills and agents (default: the"
        " skills and agents directories beside this script)",
    )
    return parser.parse_args(argv)


def main(argv):
    args = parse_args(argv)
    roots = args.root or [
        skill_caps.CLAUDE_DIR / "skills",
        skill_caps.CLAUDE_DIR / "agents",
    ]
    errors = [
        error
        for entry in skill_caps.collect_caps(roots).values()
        for error in entry["errors"]
    ]
    for error in errors:
        print(error, file=sys.stderr)
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

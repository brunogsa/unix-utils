#!/usr/bin/env python3
# skill_caps.py - read the caps that each skill and agent
#   declares in its frontmatter, as one shared parser
#
# Usage:
#   skill_caps.py [--root DIR]... [NAME...]
#
# stdin: none
# stdout: JSON keyed by skill or agent name, each value
#   holding the file path, the caps and the errors
# exit: 0 on success, 2 on bad input

import argparse
import json
import re
import sys
from pathlib import Path

CLAUDE_DIR = Path(__file__).resolve().parent.parent

USD_CAP_KEY = "cap-usd"
CAP_KEYS = (USD_CAP_KEY, "cap-developer-minutes", "cap-harness-minutes")

MINUTES_FORMAT = re.compile(r"\d+")
USD_FORMAT = re.compile(r"\d+(\.\d{1,2})?")
KEY_FORMAT = {
    USD_CAP_KEY: USD_FORMAT,
    "cap-developer-minutes": MINUTES_FORMAT,
    "cap-harness-minutes": MINUTES_FORMAT,
}
EXPECTED_FORMAT = {
    USD_CAP_KEY: "a number with at most 2 decimals and no unit sign",
    "cap-developer-minutes": "whole minutes with no unit sign",
    "cap-harness-minutes": "whole minutes with no unit sign",
}

FRONTMATTER_FENCE = "---"
KEY_VALUE_LINE = re.compile(r"^([A-Za-z0-9_-]+):\s*(.*?)\s*$")


def read_frontmatter(path):
    # Return the key/value pairs between the opening fences.
    lines = path.read_text().splitlines()
    if not lines or lines[0].strip() != FRONTMATTER_FENCE:
        return {}
    pairs = {}
    for line in lines[1:]:
        if line.strip() == FRONTMATTER_FENCE:
            break
        match = KEY_VALUE_LINE.match(line)
        if match:
            pairs[match.group(1)] = match.group(2)
    return pairs


def parse_number(text):
    number = float(text)
    return int(number) if number.is_integer() else number


def format_error(path, key, value):
    return f"{path}: {key} must be {EXPECTED_FORMAT[key]}; got {value!r}"


def read_caps(path):
    # Return the caps and errors one skill or agent declares.
    # A malformed cap becomes an error, never an exception, so
    # a caller can go on with the other skills.
    pairs = read_frontmatter(path)
    caps = {}
    errors = []
    for key in CAP_KEYS:
        if key not in pairs:
            continue
        if KEY_FORMAT[key].fullmatch(pairs[key]):
            caps[key] = parse_number(pairs[key])
        else:
            errors.append(format_error(path, key, pairs[key]))
    return {"path": str(path), "caps": caps, "errors": errors}


def cap_files(root):
    # Yield (name, file) per skill directory and agent file.
    for skill_file in sorted(root.glob("*/SKILL.md")):
        yield skill_file.parent.name, skill_file
    for agent_file in sorted(root.glob("*.md")):
        yield agent_file.stem, agent_file


def collect_caps(roots):
    # Return every skill's and agent's caps, keyed by name.
    found = {}
    for root in roots:
        for name, path in cap_files(Path(root)):
            found[name] = read_caps(path)
    return found


def parse_args(argv):
    parser = argparse.ArgumentParser(
        description="Print each skill's and agent's caps as JSON."
    )
    parser.add_argument(
        "--root",
        action="append",
        type=Path,
        help="directory holding skills and agents (default: the"
        " skills and agents directories beside this script)",
    )
    parser.add_argument(
        "names", nargs="*", help="limit the output to these names"
    )
    return parser.parse_args(argv)


def main(argv):
    args = parse_args(argv)
    roots = args.root or [CLAUDE_DIR / "skills", CLAUDE_DIR / "agents"]
    found = collect_caps(roots)
    missing = [name for name in args.names if name not in found]
    if missing:
        print(f"unknown skill or agent: {', '.join(missing)}", file=sys.stderr)
        return 2
    shown = {name: found[name] for name in args.names} if args.names else found
    for entry in shown.values():
        for error in entry["errors"]:
            print(error, file=sys.stderr)
    print(json.dumps(shown, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

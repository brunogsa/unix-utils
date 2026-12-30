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

SCRIPTS_DIR = Path(__file__).resolve().parent
CLAUDE_DIR = SCRIPTS_DIR.parent

USD_CAP_KEY = "cap-usd"
MINUTES_CAP_KEYS = ("cap-developer-minutes", "cap-harness-minutes")
RUNS_SUFFIX = "-runs"

MINUTES_FORMAT = re.compile(r"\d+")
USD_FORMAT = re.compile(r"\d+(\.\d{1,2})?")
KEY_FORMAT = {USD_CAP_KEY: USD_FORMAT}
EXPECTED_FORMAT = {
    USD_CAP_KEY: "a positive number with at most 2 decimals and no unit sign",
}
for _minutes_key in MINUTES_CAP_KEYS:
    KEY_FORMAT[_minutes_key] = MINUTES_FORMAT
    KEY_FORMAT[_minutes_key + RUNS_SUFFIX] = MINUTES_FORMAT
    EXPECTED_FORMAT[_minutes_key] = "positive whole minutes with no unit sign"
    EXPECTED_FORMAT[_minutes_key + RUNS_SUFFIX] = "a positive whole number of runs"

FRONTMATTER_FENCE = "---"
KEY_VALUE_LINE = re.compile(r"^([A-Za-z0-9_-]+):\s*(.*?)\s*$")
DEFAULT_WORDS_BUDGET_CEILING = 4096
IMPLEMENT_WORDS_BUDGET_CEILING = 8192


def words_budget_ceiling(name):
    if name == "implement":
        return IMPLEMENT_WORDS_BUDGET_CEILING
    return DEFAULT_WORDS_BUDGET_CEILING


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


def read_positive_value(*, path, pairs, key):
    # Return (value, None) when the key's value is a positive
    # number in the key's format, else (None, error).
    value = pairs[key]
    if KEY_FORMAT[key].fullmatch(value) and parse_number(value) > 0:
        return parse_number(value), None
    return None, format_error(path, key, value)


def read_minutes_cap(*, path, pairs, minutes_key):
    # Return (caps, errors) for a minutes cap and its runs key,
    # which count only as a valid pair.
    runs_key = minutes_key + RUNS_SUFFIX
    declared = [key for key in (minutes_key, runs_key) if key in pairs]
    valid = {}
    errors = []
    for key in declared:
        value, error = read_positive_value(path=path, pairs=pairs, key=key)
        if error is None:
            valid[key] = value
        else:
            errors.append(error)
    if len(declared) == 1:
        other = runs_key if declared[0] == minutes_key else minutes_key
        errors.append(f"{path}: {declared[0]} needs {other} beside it")
    caps = valid if len(declared) == 2 and len(valid) == 2 else {}
    return caps, errors


def read_caps(path):
    # Return the caps and errors one skill or agent declares.
    # An invalid cap becomes an error, never an exception, so
    # a caller can go on with the other skills.
    pairs = read_frontmatter(path)
    caps = {}
    errors = []
    if USD_CAP_KEY in pairs:
        value, error = read_positive_value(
            path=path, pairs=pairs, key=USD_CAP_KEY
        )
        if error is None:
            caps[USD_CAP_KEY] = value
        else:
            errors.append(error)
    for minutes_key in MINUTES_CAP_KEYS:
        minutes_caps, minutes_errors = read_minutes_cap(
            path=path, pairs=pairs, minutes_key=minutes_key
        )
        caps.update(minutes_caps)
        errors.extend(minutes_errors)
    return {"path": str(path), "caps": caps, "errors": errors}


def cap_files(root):
    # Yield (name, file) per skill directory and agent file.
    # A skill folder git ignores is no skill to read.
    if str(SCRIPTS_DIR) not in sys.path:
        sys.path.insert(0, str(SCRIPTS_DIR))
    from git_ignored import drop_ignored

    for skill_file in drop_ignored(sorted(root.glob("*/SKILL.md"))):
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

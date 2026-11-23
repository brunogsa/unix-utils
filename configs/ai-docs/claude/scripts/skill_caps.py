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

import re
import sys
from pathlib import Path

CLAUDE_DIR = Path(__file__).resolve().parent.parent

USD_CAP_KEY = "cap-usd"
CAP_KEYS = (USD_CAP_KEY, "cap-developer-minutes", "cap-harness-minutes")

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


def read_caps(path):
    # Return the caps and errors one skill or agent declares.
    pairs = read_frontmatter(path)
    caps = {key: parse_number(pairs[key]) for key in CAP_KEYS if key in pairs}
    return {"path": str(path), "caps": caps, "errors": []}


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

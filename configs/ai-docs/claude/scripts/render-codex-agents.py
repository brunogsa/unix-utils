#!/usr/bin/env python3
# render-codex-agents.py - Render agents to Codex agent TOML.
#
# Usage:
#   render-codex-agents.py [--agents-dir D] [--out-dir D]
#   render-codex-agents.py --check [--agents-dir D]
#       [--out-dir D]
#
# Default dirs come from this file's location, not a name.
# Agents are read from agents/*.md.
# Output goes to .generated/codex-agents/<name>.toml.
#
# stdin: unused.
#
# stdout: one line per rendered file (render mode only).
#
# exit: 0 on success or when every rendered file is current.
# 1 when --check finds a missing or stale rendered file,
# each named on stderr.
# 2 on bad input.

import argparse
import json
import sys
from pathlib import Path

HARNESS = Path(__file__).resolve().parent.parent
FRONTMATTER_FENCE = "---"
RERENDER_COMMAND = "scripts/render-codex-agents.py"


def split_frontmatter(text, source):
    lines = text.split("\n")
    if lines[0] != FRONTMATTER_FENCE or FRONTMATTER_FENCE not in lines[1:]:
        raise ValueError(f"{source}: no frontmatter block")
    end = lines.index(FRONTMATTER_FENCE, 1)
    fields = {}
    for line in lines[1:end]:
        key, separator, value = line.partition(":")
        if separator and not line.startswith((" ", "-")):
            fields[key.strip()] = value.strip()
    body = "\n".join(lines[end + 1 :])
    return fields, body


def toml_string(value):
    # A JSON string is a TOML basic string, except raw DEL.
    return json.dumps(value).replace("\x7f", "\\u007f")


def render_agent(source):
    fields, body = split_frontmatter(source.read_text(), source)
    for required in ("name", "description"):
        if not fields.get(required):
            raise ValueError(f"{source}: frontmatter has no {required}")
    return (
        f"name = {toml_string(fields['name'])}\n"
        f"description = {toml_string(fields['description'])}\n"
        f"developer_instructions = {toml_string(body)}\n"
    )


def render_all(agents_dir):
    rendered = {}
    for source in sorted(agents_dir.glob("*.md")):
        fields, _ = split_frontmatter(source.read_text(), source)
        rendered[f"{fields.get('name', source.stem)}.toml"] = render_agent(source)
    return rendered


def find_stale(rendered, out_dir):
    stale = []
    for filename, expected in rendered.items():
        path = out_dir / filename
        if not path.is_file() or path.read_text() != expected:
            stale.append(path)
    return stale


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--agents-dir", type=Path, default=HARNESS / "agents")
    parser.add_argument(
        "--out-dir", type=Path, default=HARNESS / ".generated" / "codex-agents"
    )
    args = parser.parse_args()
    try:
        rendered = render_all(args.agents_dir)
    except (OSError, ValueError) as error:
        print(error, file=sys.stderr)
        return 2
    if args.check:
        stale = find_stale(rendered, args.out_dir)
        for path in stale:
            print(f"stale: {path}", file=sys.stderr)
        if stale:
            print(f"re-render with: {RERENDER_COMMAND}", file=sys.stderr)
        return 1 if stale else 0
    args.out_dir.mkdir(parents=True, exist_ok=True)
    for filename, content in rendered.items():
        (args.out_dir / filename).write_text(content)
        print(args.out_dir / filename)
    return 0


if __name__ == "__main__":
    sys.exit(main())

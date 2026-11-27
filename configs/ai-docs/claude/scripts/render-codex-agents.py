#!/usr/bin/env python3
# render-codex-agents.py - Render agents to Codex agent TOML.
#
# Usage:
#   render-codex-agents.py [--agents-dir D]
#       [--codex-agents-dir D] [--out-dir D]
#
#   render-codex-agents.py --check [--agents-dir D]
#       [--codex-agents-dir D] [--out-dir D]
#
# Default dirs come from this file's location, not a name.
# Agents are read from agents/*.md.
#
# Codex-only agents are read from codex/agents/*.toml and
# copied verbatim.
#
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
        if not line.strip() or line.startswith((" ", "-", "#")):
            continue
        key, separator, value = line.partition(":")
        if not separator:
            raise ValueError(f"{source}: malformed frontmatter line: {line}")
        fields[key.strip()] = value.strip()
    body = "\n".join(lines[end + 1 :])
    return fields, body


# Claude tier -> OpenAI tier, paired by Terminal-Bench 4.0
# score (https://www.vals.ai/benchmarks/terminal-bench-4).
# Luna scores far below Haiku, so no Claude tier maps to it.
MODEL_MAP = {
    "fable": "gpt-6.2-astra",
    "opus": "gpt-6.2-astra",
    "sonnet": "gpt-6.2-sol",
    "haiku": "gpt-6.1-terra",
}


def codex_model(claude_model, source):
    if claude_model not in MODEL_MAP:
        raise ValueError(f"{source}: no Codex model for model {claude_model}")
    return MODEL_MAP[claude_model]


def toml_string(value):
    # A JSON string is a TOML basic string, with two exceptions:
    # raw DEL, and a character above U+FFFF, which JSON escapes
    # as a surrogate pair that TOML rejects.
    return json.dumps(value, ensure_ascii=False).replace("\x7f", "\\u007f")


# A Codex agent TOML takes no per-agent tool allow or deny list,
# so each Claude limit is named as a gap comment instead of
# being dropped.
TOOL_LIMIT_KEYS = ("tools", "disallowedTools")


def tool_limit_gaps(fields):
    return "".join(
        f"# gap: Codex cannot restrict {key}: {fields[key]}\n"
        for key in TOOL_LIMIT_KEYS
        if fields.get(key)
    )


def render_agent(source):
    fields, body = split_frontmatter(source.read_text(), source)
    for required in ("name", "description"):
        if not fields.get(required):
            raise ValueError(f"{source}: frontmatter has no {required}")
    header = (
        f"name = {toml_string(fields['name'])}\n"
        f"description = {toml_string(fields['description'])}\n"
    )
    if fields.get("model"):
        header += f"model = {toml_string(codex_model(fields['model'], source))}\n"
    if fields.get("effort"):
        header += f"model_reasoning_effort = {toml_string(fields['effort'])}\n"
    header += tool_limit_gaps(fields)
    return header + f"developer_instructions = {toml_string(body)}\n"


def render_all(agents_dir, codex_agents_dir):
    rendered = {}
    for source in sorted(agents_dir.glob("*.md")):
        fields, _ = split_frontmatter(source.read_text(), source)
        rendered[f"{fields.get('name', source.stem)}.toml"] = render_agent(source)
    for source in sorted(codex_agents_dir.glob("*.toml")):
        rendered[source.name] = source.read_text()
    return rendered


def find_stale(rendered, out_dir):
    stale = []
    for filename, expected in rendered.items():
        path = out_dir / filename
        if not path.is_file() or path.read_text() != expected:
            stale.append(path)
    return stale + find_orphans(rendered, out_dir)


def find_orphans(rendered, out_dir):
    # A render whose source is gone would stay a live agent.
    return [
        path
        for path in sorted(out_dir.glob("*.toml"))
        if path.name not in rendered
    ]


def main():
    parser = argparse.ArgumentParser(
        description="Render agents to Codex agent TOML."
    )
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--agents-dir", type=Path, default=HARNESS / "agents")
    parser.add_argument(
        "--codex-agents-dir", type=Path, default=HARNESS / "codex" / "agents"
    )
    parser.add_argument(
        "--out-dir", type=Path, default=HARNESS / ".generated" / "codex-agents"
    )
    args = parser.parse_args()
    try:
        rendered = render_all(args.agents_dir, args.codex_agents_dir)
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
    for orphan in find_orphans(rendered, args.out_dir):
        orphan.unlink()
    for filename, content in rendered.items():
        (args.out_dir / filename).write_text(content)
        print(args.out_dir / filename)
    return 0


if __name__ == "__main__":
    sys.exit(main())

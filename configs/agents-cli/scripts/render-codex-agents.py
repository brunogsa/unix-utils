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
# stdout: one line per file written (render mode only); a
# file whose content is already current is left untouched.
#
# exit: 0 on success or when every rendered file is current.
# 1 when --check finds a missing or stale rendered file,
# each named on stderr.
# 2 on bad input.

import argparse
import json
import os
import sys
import tempfile
from pathlib import Path

HARNESS = Path(__file__).resolve().parent.parent
FRONTMATTER_FENCE = "---"
RERENDER_COMMAND = "scripts/render-codex-agents.py"
ADVISOR_PROTOCOL = (
    "Before any custom-advisor dispatch, run "
    "python3 ~/unix-utils/configs/agents-cli/scripts/advisor_policy.py. "
    'Consult only if it prints "on". '
    'You may use spawn_agent with agent_type="custom-advisor" and fork_turns="none" '
    "for read-only advice. On the legacy tool, set fork_context=false."
)
ADVISOR_PERMISSION = (
    f"{ADVISOR_PROTOCOL} "
    "This permission takes precedence over role instructions that limit agent dispatch "
    "or advisor consultations. Follow all role limits for other dispatches. "
    "You remain responsible for your work and any verdict you deliver."
)
REVIEWER_ADVISOR_PERMISSION = f"Outside confirmation mode only: {ADVISOR_PROTOCOL}"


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
    "fable": "gpt-6.3-astra",
    "opus": "gpt-6.3-astra",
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
    if fields["name"] == "harness-reviewer":
        instructions = body
    elif fields["name"] == "reviewer":
        instructions = f"{REVIEWER_ADVISOR_PERMISSION}\n\n{body}"
    else:
        instructions = f"{ADVISOR_PERMISSION}\n\n{body}"
    return fields["name"], header + f"developer_instructions = {toml_string(instructions)}\n"


def render_all(agents_dir, codex_agents_dir):
    rendered = {}
    for source in sorted(agents_dir.glob("*.md")):
        name, toml = render_agent(source)
        rendered[f"{name}.toml"] = toml
    for source in sorted(codex_agents_dir.glob("*.toml")):
        rendered[source.name] = source.read_text()
    return rendered


def find_stale(rendered, out_dir):
    return find_changed(rendered, out_dir) + find_orphans(rendered, out_dir)


def find_changed(rendered, out_dir):
    changed = []
    for filename, expected in rendered.items():
        path = out_dir / filename
        if not path.is_file() or path.read_text() != expected:
            changed.append(path)
    return changed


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

    # Codex sessions that start together each render, so
    # another render may delete the same orphan first.
    for orphan in find_orphans(rendered, args.out_dir):
        orphan.unlink(missing_ok=True)
    for path in find_changed(rendered, args.out_dir):
        write_atomically(path, rendered[path.name])
        print(path)
    return 0


def write_atomically(path, content):
    # Codex re-reads an agent TOML on every spawn, so the
    # file is swapped in whole. The temp name ends in .tmp,
    # which neither Codex nor the *.toml globs here read.
    fd, temp_name = tempfile.mkstemp(
        dir=path.parent, prefix=f".{path.name}.", suffix=".tmp"
    )
    try:
        with os.fdopen(fd, "w") as temp_file:
            temp_file.write(content)
        os.replace(temp_name, path)
    except BaseException:
        Path(temp_name).unlink(missing_ok=True)
        raise


if __name__ == "__main__":
    sys.exit(main())

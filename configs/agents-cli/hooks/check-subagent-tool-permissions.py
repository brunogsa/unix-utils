#!/usr/bin/env python3
import json
import re
import sys
from pathlib import Path

AGENTS_DIR = Path.home() / ".claude" / "agents"
GATED_TOOLS = ("Agent", "Workflow")
FRONTMATTER_KEYS = ("name", "disallowedTools", "allowedSubagents")


def parse_agent_frontmatter(path):
    """Extract the flat name:/disallowedTools: keys between ---
    delimiters.

    Raises ValueError when the frontmatter block never closes
    (the file is truncated or genuinely malformed) instead of
    returning the partial fields seen so far -- a caller
    relying on a partial read could wrongly conclude
    disallowedTools is absent when the real value sits past
    the point the read stopped.
    """
    lines = path.read_text().splitlines()
    if not lines or lines[0].strip() != "---":
        raise ValueError(f"{path} has no opening frontmatter delimiter")
    fields = {}
    closed = False
    for line in lines[1:]:
        if line.strip() == "---":
            closed = True
            break
        match = re.match(r"^(\w+):\s*(.*)$", line)
        if not match:
            continue
        key, value = match.group(1), match.group(2).strip()
        if key in FRONTMATTER_KEYS and key not in fields:
            fields[key] = value
    if not closed:
        raise ValueError(f"{path} frontmatter never closes")
    return fields


def parse_comma_list(raw):
    """Split a comma-separated frontmatter value into stripped
    names.

    Shared by disallowedTools and allowedSubagents -- both are
    the same flat comma-list shape, just gating a different
    axis (tool name vs. dispatched subagent_type).
    """
    return [name.strip() for name in raw.split(",") if name.strip()]


def resolve_agent_file(agent_type):
    """Find agent_type's .md file by filename stem, else
    frontmatter name.

    The stem check is a plain path existence test -- it never
    reads the file, so a malformed file is still correctly
    resolved (found) here and only fails later when its
    frontmatter is actually parsed for disallowedTools. Returns
    None only when no candidate file exists under AGENTS_DIR at
    all.
    """
    if not AGENTS_DIR.is_dir():
        return None

    by_stem = AGENTS_DIR / f"{agent_type}.md"
    if by_stem.is_file():
        return by_stem

    for md_file in AGENTS_DIR.glob("*.md"):
        try:
            fields = parse_agent_frontmatter(md_file)
        except Exception:
            # not readable/parseable by name; not our candidate
            continue
        if fields.get("name") == agent_type:
            return md_file
    return None


def deny(reason):
    print(json.dumps({
        "hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "deny",
            "permissionDecisionReason": reason,
        }
    }))


def main():
    try:
        payload = json.load(sys.stdin)
    except Exception:
        # fail open: can't even parse the hook's own stdin
        return

    tool_name = payload.get("tool_name")
    if tool_name not in GATED_TOOLS:
        return  # not our matcher's concern; allow silently

    agent_type = payload.get("agent_type")
    if not agent_type:
        # main-session call: no calling-agent file to restrict
        return

    try:
        agent_file = resolve_agent_file(agent_type)
    except Exception:
        agent_file = None

    if agent_file is None:
        if tool_name == "Agent":
            deny(f"Cannot verify allowedSubagents for {agent_type}.")
        return

    try:
        fields = parse_agent_frontmatter(agent_file)
    except Exception:
        deny(
            f"'{agent_type}' resolves to {agent_file}, but its "
            f"frontmatter could not be read or parsed, so whether it "
            f"disallows {tool_name} cannot be confirmed. Failing "
            f"closed rather than assuming unrestricted -- this hook "
            f"exists so a real disallowedTools restriction can never "
            f"silently do nothing, and treating an unparseable file "
            f"as unrestricted would reproduce that exact bug here. "
            f"Report this block: a human needs to fix that file's "
            f"frontmatter before this dispatch can be retried."
        )
        return

    disallowed = parse_comma_list(fields.get("disallowedTools", ""))
    if tool_name in disallowed:
        deny(
            f"'{agent_type}' ({agent_file}) disallows the {tool_name} "
            f"tool in its frontmatter. That restriction binds "
            f"immediately through this hook rather than waiting for "
            f"the next session start, so it applies even though the "
            f"frontmatter may have been cached before this edit. "
            f"Report this block instead of retrying: only the caller "
            f"that owns this subagent's dispatch (its orchestrator) "
            f"can decide to widen the frontmatter."
        )
        return

    if tool_name == "Agent":
        allowed_subagents = parse_comma_list(fields.get("allowedSubagents", ""))
        requested_subagent_type = (payload.get("tool_input") or {}).get("subagent_type")
        if requested_subagent_type not in allowed_subagents:
            deny(f"{agent_type} must declare {requested_subagent_type!r} in allowedSubagents in {agent_file}.")


if __name__ == "__main__":
    main()

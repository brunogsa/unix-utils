"""Tell which tool called a guard hook and answer in its format.

A guard reads its stdin once through read_hook_call, then
answers through the returned call, so it never branches on the
vendor itself.
"""

import json
import sys
from dataclasses import dataclass

# Codex response shape, from its PreToolUse hook schemas:
# https://raw.githubusercontent.com/openai/codex/main/codex-rs/hooks/schema/generated/pre-tool-use.command.output.schema.json
# https://raw.githubusercontent.com/openai/codex/main/codex-rs/hooks/schema/generated/pre-tool-use.command.input.schema.json
#
# The input schema carries turn_id and Claude Code's payload has
# none, which tells the two tools apart.
#
# Claude Code decision shape:
# https://code.claude.com/docs/en/hooks

VENDOR_CLAUDE = "claude"
VENDOR_CODEX = "codex"

# What a deny message tells each tool's commit to end with;
# the check that accepts it lives in
# check-commit-subject-length.py.
ATTRIBUTION_TRAILER_HINTS = {
    VENDOR_CLAUDE: "Co-Authored-By: Claude ...",
    VENDOR_CODEX: "Co-Authored-By: <model name> <noreply@openai.com>",
}

DECISION_DENY = "deny"
DECISION_ASK = "ask"

# Exit 2 with the reason on stderr blocks on both tools, and any
# other non-zero exit lets the call run.
#
# Codex hooks guide:
# https://learn.chatgpt.com/docs/hooks
#
# Claude Code hooks reference, section Exit code 2:
# https://code.claude.com/docs/en/hooks
BLOCKING_EXIT_CODE = 2


@dataclass(frozen=True)
class HookCall:
    vendor: str
    payload: dict

    def answer(self, decision, reason):
        """Build the PreToolUse response for this tool.

        Codex cannot ask from a hook and would run the tool, so
        an ask there becomes a deny whose reason names what the
        user must approve.
        """
        if decision == DECISION_ASK and self.vendor == VENDOR_CODEX:
            decision = DECISION_DENY
            reason = (
                "Needs the user's approval, which a Codex hook "
                f"cannot ask for. Ask the user to approve: {reason}"
            )
        return {
            "hookSpecificOutput": {
                "hookEventName": "PreToolUse",
                "permissionDecision": decision,
                "permissionDecisionReason": reason,
            }
        }

    def edit_calls(self):
        """List this call's (tool_name, tool_input) pairs.

        The pairs use Claude Code's Write and Edit shapes. A
        Codex apply_patch becomes one Write per added file and
        one Edit per updated file; any other call is its own
        single pair.
        """
        tool_name = self.payload.get("tool_name")
        tool_input = self.payload.get("tool_input")
        if not isinstance(tool_input, dict):
            return []
        patch = tool_input.get("command")
        if tool_name == APPLY_PATCH_TOOL and isinstance(patch, str):
            return parse_apply_patch(patch)
        return [(tool_name, tool_input)]


# apply_patch text, per the Codex hooks guide (the patch sits in
# tool_input.command): https://learn.chatgpt.com/docs/hooks
APPLY_PATCH_TOOL = "apply_patch"
ADD_FILE_PREFIX = "*** Add File: "
UPDATE_FILE_PREFIX = "*** Update File: "
MOVE_TO_PREFIX = "*** Move to: "
FILE_SECTION_PREFIX = "*** "


def parse_apply_patch(patch):
    """Turn apply_patch text into Write and Edit calls.

    A deleted file yields no call, as it adds no text to check.
    """
    calls = []
    section = None
    for line in patch.splitlines():
        if line.startswith(ADD_FILE_PREFIX):
            section = {"kind": "Write", "path": line[len(ADD_FILE_PREFIX):], "old": [], "new": []}
            calls.append(section)
        elif line.startswith(UPDATE_FILE_PREFIX):
            section = {"kind": "Edit", "path": line[len(UPDATE_FILE_PREFIX):], "old": [], "new": []}
            calls.append(section)
        elif line.startswith(MOVE_TO_PREFIX) and section:
            section["path"] = line[len(MOVE_TO_PREFIX):]
        elif line.startswith(FILE_SECTION_PREFIX):
            section = None
        elif section is not None:
            _add_hunk_line(section, line)
    return [_as_claude_call(section) for section in calls]


def _add_hunk_line(section, line):
    if line.startswith("+"):
        section["new"].append(line[1:])
    elif line.startswith("-"):
        section["old"].append(line[1:])
    elif line.startswith(" "):
        section["old"].append(line[1:])
        section["new"].append(line[1:])


def _as_claude_call(section):
    if section["kind"] == "Write":
        return ("Write", {"file_path": section["path"], "content": "\n".join(section["new"])})
    return (
        "Edit",
        {
            "file_path": section["path"],
            "old_string": "\n".join(section["old"]),
            "new_string": "\n".join(section["new"]),
        },
    )


def read_hook_call(stdin):
    """Parse stdin once; block unless it is a JSON object."""
    raw = stdin.read()
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError:
        payload = None
    if not isinstance(payload, dict):
        _block_loudly(raw)
    return HookCall(vendor=vendor_of(payload), payload=payload)


def vendor_of(payload):
    """Name the tool that sent an already-parsed payload."""
    return VENDOR_CODEX if "turn_id" in payload else VENDOR_CLAUDE


def _block_loudly(raw):
    print(
        f"hook stdin is not a JSON object, call blocked: {raw[:200]!r}",
        file=sys.stderr,
    )
    sys.exit(BLOCKING_EXIT_CODE)

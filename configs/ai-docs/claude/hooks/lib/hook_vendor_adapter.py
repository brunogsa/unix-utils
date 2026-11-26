"""Tell which tool called a guard hook and answer in its format.

A guard reads its stdin once through read_hook_call, then
answers through the returned call, so it never branches on the
vendor itself.
"""

import json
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

DECISION_DENY = "deny"
DECISION_ASK = "ask"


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


def read_hook_call(stdin):
    """Parse stdin once and report which tool made the call."""
    payload = json.loads(stdin.read())
    vendor = VENDOR_CODEX if "turn_id" in payload else VENDOR_CLAUDE
    return HookCall(vendor=vendor, payload=payload)

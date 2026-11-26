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


def read_hook_call(stdin):
    """Parse stdin once; block unless it is a JSON object."""
    raw = stdin.read()
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError:
        payload = None
    if not isinstance(payload, dict):
        _block_loudly(raw)
    vendor = VENDOR_CODEX if "turn_id" in payload else VENDOR_CLAUDE
    return HookCall(vendor=vendor, payload=payload)


def _block_loudly(raw):
    print(
        f"hook stdin is not a JSON object, call blocked: {raw[:200]!r}",
        file=sys.stderr,
    )
    sys.exit(BLOCKING_EXIT_CODE)

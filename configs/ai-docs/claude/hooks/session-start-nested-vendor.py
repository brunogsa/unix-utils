#!/usr/bin/env python3
# session-start-nested-vendor - Ask which tool runs a nested
# session.
#
# Usage:
#   session-start-nested-vendor.py   (SessionStart hook)
#
# stdin: the SessionStart hook JSON, with session_id.
#
# stdout: SessionStart additionalContext JSON when a Codex
#   marker and the Claude Code marker are both set; nothing
#   otherwise.
#
# stderr: a warning when stdin is not a JSON object or the
#   payload has no session_id
#
# exit: 0 on success and when stdin is not a JSON object, so
#   a bad payload never blocks session start; 1 when the
#   payload has no session_id

import importlib.util
import json
import os
import sys
from pathlib import Path

HARNESS_DIR = Path(__file__).resolve().parent.parent


def load_vendor_script():
    path = HARNESS_DIR / "scripts" / "get-agent-vendor.py"
    spec = importlib.util.spec_from_file_location("get_agent_vendor", path)
    if spec is None or spec.loader is None:
        raise ImportError(f"cannot load the vendor script at {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def read_payload(stdin):
    """Return the stdin JSON object, or None after warning."""
    raw = stdin.read()
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError:
        payload = None
    if not isinstance(payload, dict):
        print(
            f"SessionStart stdin is not a JSON object: {raw!r}",
            file=sys.stderr,
        )
        return None
    return payload


def build_instruction(vendor_file):
    return (
        "Codex and Claude Code markers are both set, so this "
        "session is one tool nested in the other and the tool "
        "cannot be told from the environment. Ask the user which "
        "tool is running this session, then write "
        '{"vendor": "codex"} or {"vendor": "claude"}, matching '
        f"the answer, to {vendor_file}."
    )


def main():
    payload = read_payload(sys.stdin)
    if payload is None:
        return 0
    vendor_script = load_vendor_script()
    markers = vendor_script.CODEX_MARKERS
    has_codex_marker = any(marker in os.environ for marker in markers)
    if not (has_codex_marker and vendor_script.CLAUDE_MARKER in os.environ):
        return 0
    session_id = payload.get("session_id")
    if not session_id:
        print("SessionStart payload has no session_id", file=sys.stderr)
        return 1
    vendor_file = vendor_script.nested_vendor_file(session_id)
    print(
        json.dumps(
            {
                "hookSpecificOutput": {
                    "hookEventName": "SessionStart",
                    "additionalContext": build_instruction(vendor_file),
                }
            }
        )
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())

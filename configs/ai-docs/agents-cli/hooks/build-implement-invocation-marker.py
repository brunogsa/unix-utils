#!/usr/bin/env python3
import re
import sys
from pathlib import Path

from lib.hook_vendor_adapter import get_field_text
from lib.stop_hook_contract import read_stop_payload

IMPLEMENT_COMMAND = re.compile(r"[ \t\n\r\f\v]*/implement(?:[ \t\n\r\f\v]|\Z)")
ALLOWED = 0


def get_marker_text(session_id):
    return (
        f"/implement was invoked in session {session_id}; implement/SKILL.md §2.3 "
        f"must write /tmp/implement_{session_id}.json\n"
    )


def write_implement_expected_marker(session_id):
    try:
        Path(f"/tmp/implement_{session_id}.expected").write_text(get_marker_text(session_id), encoding="utf-8")
    except OSError:
        pass


def main(args, stdin=sys.stdin.buffer):
    payload = read_stop_payload(stdin)
    session_id = get_field_text(payload.get("session_id"))
    prompt = get_field_text(payload.get("prompt"))
    if session_id and IMPLEMENT_COMMAND.match(prompt):
        write_implement_expected_marker(session_id)
    return ALLOWED


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

#!/usr/bin/env python3
import contextlib
import glob
import json
import sys
from pathlib import Path

from lib.hook_vendor_adapter import BLOCKING_EXIT_CODE, get_field_text, read_payload_or_empty
from lib.stop_hook_contract import count_waking_background_tasks, is_reentered_stop, print_block

MID_FLIGHT_PHASES = ("tasks", "gates", "tails")
CHECK_FLAG = "--check"
EXIT_UNIT_MID_FLIGHT = 0
EXIT_NO_UNIT_MID_FLIGHT = 1
ALLOWED = 0


def get_missing_state_reason(session_id):
    return (
        f"Implement run (session {session_id}): /implement was invoked in this "
        f"session, but no state file exists at /tmp/implement_{session_id}.json (nor any "
        f"/tmp/implement_{session_id}_pr<N>.json). The implement skill's §2.3 was "
        "skipped, so implement-loop-state.py, this Stop gate and the compact reminder "
        "are all blind and the batch can run to the end unrecorded. Write the §2.3 state "
        "file now - its version-4 shape is in the implement skill - before doing anything "
        "else. If /implement is NOT running here (pre-flight aborted at §1.1 or §1.3, or "
        "the invocation never started the skill), clear the guard instead with: trash "
        f"/tmp/implement_{session_id}.expected"
    )


def get_mid_flight_reason(session_id, units):
    first_unit, first_phase = units[0]
    remaining_note = f" ({len(units) - 1} more unit(s) still mid-flight)" if len(units) > 1 else ""
    return (
        f"Implement run (session {session_id}): {first_unit} is still in phase "
        f"'{first_phase}'{remaining_note} - the batch isn't done yet. Keep working the task "
        "loop (see the implement skill and implement-loop-state.py) instead of stopping; "
        "each unit finishes on its own once its phase reaches presented, or halts for the "
        "human (halted/blocked)."
    )


def read_state_object_or_none(path):
    try:
        state = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, ValueError):
        return None
    return state if isinstance(state, dict) else None


def get_mid_flight_unit_phases(state_files):
    units = []
    for path in state_files:
        state = read_state_object_or_none(path) or {}
        phase = get_field_text(state.get("phase"))
        if phase in MID_FLIGHT_PHASES:
            pr_label = get_field_text(state.get("pr_label"))
            units.append((f"PR '{pr_label}'" if pr_label else "the plain run", phase))
    return units


def is_check_mode_or_none(args):
    if not args:
        return False
    if args[0] == CHECK_FLAG:
        return True
    return None


def answer_check(payload):
    session_id = get_field_text(payload.get("session_id"))
    state_files = get_state_files(session_id) if session_id else []
    return EXIT_UNIT_MID_FLIGHT if get_mid_flight_unit_phases(state_files) else EXIT_NO_UNIT_MID_FLIGHT


def get_state_files(session_id):
    return [Path(path) for path in sorted(glob.glob(f"/tmp/implement_{glob.escape(session_id)}*.json"))]


def get_block_reason_or_none(session_id, payload):
    state_files = get_state_files(session_id)
    marker = Path(f"/tmp/implement_{session_id}.expected")
    if not state_files:
        return get_missing_state_reason(session_id) if marker.is_file() else None
    if marker.is_file():
        with contextlib.suppress(OSError):
            marker.unlink()
    units = get_mid_flight_unit_phases(state_files)
    if not units or count_waking_background_tasks(payload) > 0:
        return None
    return get_mid_flight_reason(session_id, units)


def main(args, stdin=sys.stdin.buffer):
    is_check = is_check_mode_or_none(args)
    if is_check is None:
        print(
            f"check-unfinished-implement-units: unknown argument '{args[0]}' (expected no argument, or --check)",
            file=sys.stderr,
        )
        return BLOCKING_EXIT_CODE
    payload = read_payload_or_empty(stdin)
    if is_check:
        return answer_check(payload)
    session_id = get_field_text(payload.get("session_id"))
    if is_reentered_stop(payload) or not session_id:
        return ALLOWED
    reason = get_block_reason_or_none(session_id, payload)
    if reason is not None:
        print_block(reason)
    return ALLOWED


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

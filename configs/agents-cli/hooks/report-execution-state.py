#!/usr/bin/env python3

from dataclasses import asdict
from enum import Enum
import json
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
from supervision.activation import STATE_ROOT, is_active
from supervision.checkpoint import (
    Checkpoint, CheckpointError, Need, Snapshot, _identifier, _private_file, _private_root, _unique_fields,
)
from supervision.decision import Client, GoalStatus, Owner
from supervision.events import _VERSIONS


class Record(str, Enum):
    CURRENT = "current.json"
    CRASH = "crash.json"
    DISPLAY = "display.json"
    REPLY = "reply.json"


START = "SessionStart"
STARTUP = "startup"
MAX_BYTES = 1024 * 1024
HOLD = "Verify the session, checkpoint and local evidence before resuming the affected operation."
INVALID = (OSError, ValueError, TypeError, KeyError, RecursionError, CheckpointError)


def record(folder: Path, name: Record) -> dict:
    with _private_root(folder) as directory:
        with _private_file(directory=directory, name=name.value) as descriptor:
            with os.fdopen(descriptor, "rb", closefd=False) as stream:
                raw = stream.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise ValueError("Session record exceeds the read limit")
    data = json.loads(raw.decode(), object_pairs_hook=_unique_fields)
    if not isinstance(data, dict):
        raise ValueError("Expected a session record")
    return data


def matches(data: dict, snapshot: Snapshot) -> bool:
    version = data.get("version")
    return type(version) is int and version == snapshot.version and data.get("owner") == asdict(snapshot.owner)


def observation(folder: Path, name: Record, snapshot: Snapshot) -> dict:
    try:
        data = record(folder, name)
    except INVALID:
        return {}
    return data if matches(data, snapshot) else {}


def progress(snapshot: Snapshot) -> str:
    if not snapshot.outcomes:
        return "No verified step yet."
    last = snapshot.outcomes[-1]
    retries = snapshot.spent_operations
    recovered = sum((snapshot.owner.run, result.intent.operation) in retries for result in snapshot.outcomes)
    return f"Last verified step: {last.step} ({last.evidence}). Recovered operations: {recovered}."


def pending_work(snapshot: Snapshot) -> str:
    messages = []
    for need in snapshot.needs:
        action = "read back the result" if need.need == Need.READBACK else "provide input"
        messages.append(f"Pending write ({need.outcome.value}): {action}.")
    if len(snapshot.pending) > len(snapshot.needs):
        messages.append("Read back remaining pending writes before deciding what to do.")
    return " ".join(dict.fromkeys(messages))


def summary(snapshot: Snapshot, goal: GoalStatus, confirmed_crash: bool) -> str:
    reason = "Confirmed crash." if confirmed_crash else "Interruption with unknown cause."
    if goal != GoalStatus.ABSENT:
        reason = f"Goal {goal.value}. Automatic failure recovery unavailable."
    return " ".join(filter(None, [reason, progress(snapshot), pending_work(snapshot)]))


def current_snapshot(folder: Path, event: dict, client: Client) -> tuple[Snapshot, GoalStatus]:
    current = record(folder, Record.CURRENT)
    identity_fields = current["owner"]
    owner = Owner(**(identity_fields | {"client": Client(identity_fields["client"])}))
    identity = (client, event["session_id"], event["cwd"])
    if (owner.client, owner.session, owner.repository) != identity:
        raise ValueError("Session ownership mismatch")
    snapshot = Checkpoint(STATE_ROOT / "checkpoints", owner).read()
    if not matches(current, snapshot):
        raise ValueError("Stale session record")
    return snapshot, GoalStatus(current["goal"])


def delivered(folder: Path, snapshot: Snapshot, message: str) -> bool:
    display = observation(folder, Record.DISPLAY, snapshot)
    if display.get("visible") is True and display.get("warning") == message:
        return True
    reply = observation(folder, Record.REPLY, snapshot)
    confirmed = reply.get("visible") is True and reply.get("committed") is True
    text = reply.get("text")
    return confirmed and reply.get("role") == "assistant" and isinstance(text, str) and message in text


def warning(event: dict, client: Client) -> str:
    session = _identifier(event.get("session_id"))
    folder = STATE_ROOT / "sessions" / client.value / session
    if event["source"] == STARTUP:
        try:
            with _private_root(folder):
                pass
        except FileNotFoundError:
            return ""
    if event.get("agent_id") is not None or event.get("agent_type") is not None:
        return HOLD
    snapshot, goal = current_snapshot(folder, event, client)
    crash = observation(folder, Record.CRASH, snapshot)
    message = summary(snapshot, goal, crash.get("event") == "abnormal_exit")
    if delivered(folder, snapshot, message):
        return ""
    if current_snapshot(folder, event, client) != (snapshot, goal):
        return HOLD
    return message


def response(message: str) -> dict:
    return {
        "systemMessage": message,
        "hookSpecificOutput": {
            "hookEventName": START,
            "additionalContext": (
                "Include this warning verbatim in your first visible reply. "
                f"Pause only the affected operation. Continue independent authorized work.\n{message}"
            ),
        },
    }


def on_start(event: dict, client: Client) -> dict:
    if event.get("hook_event_name") != START or event.get("source") not in (STARTUP, "resume"):
        return {}
    try:
        message = warning(event, client)
    except INVALID:
        message = HOLD
    if message and is_active():
        return response(message)
    return {}


def main(arguments: list[str]) -> dict:
    if len(arguments) != 4 or arguments[::2] != ["--client", "--version"]:
        return {}
    client = Client(arguments[1])
    if arguments[3] != _VERSIONS[client] or not is_active():
        return {}
    event = json.load(sys.stdin, object_pairs_hook=_unique_fields)
    return on_start(event, client) if isinstance(event, dict) else {}


if __name__ == "__main__":
    try:
        print(json.dumps(main(sys.argv[1:])))
    except INVALID:
        print("{}")

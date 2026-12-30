#!/usr/bin/env python3

from collections import Counter
from dataclasses import asdict, dataclass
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
from supervision.publication_scope import coordinator_snapshots
from supervision.stops import failure_notice


class Record(str, Enum):
    CURRENT = "current.json"
    CRASH = "crash.json"
    DISPLAY = "display.json"
    REPLY = "reply.json"


START = "SessionStart"
STARTUP = "startup"
UNKNOWN_GOALS = (GoalStatus.UNKNOWN, GoalStatus.STATUS_UNKNOWN)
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
    verified = f"Last verified step: {last.step} ({last.evidence})."
    recovered = [
        result for result in snapshot.outcomes
        if (snapshot.owner.run, result.intent.operation) in snapshot.spent_operations
    ]
    total = len(recovered)
    report = f"{verified} Recovered operations: {total}."
    if total == 0:
        return report
    latest = recovered[-1]
    if latest != last:
        report += f" Last recovery: {latest.step} ({latest.evidence})."
    else:
        report += " The last verified step was the latest recovery."
    earlier = total - 1
    if earlier:
        omitted = "recovery" if earlier == 1 else "recoveries"
        report += f" Omitted details for {earlier} earlier {omitted}."
    return report


def pending_work(snapshot: Snapshot) -> str:
    counts = Counter((item.outcome, item.need) for item in snapshot.needs)
    messages = []
    for (outcome, need), count in sorted(counts.items()):
        action = "read back the result" if need == Need.READBACK else "provide input"
        messages.append(f"Pending writes: {count} {outcome.value}. Please {action}.")
    remaining = len(snapshot.pending) - len(snapshot.needs)
    if remaining:
        writes = "write" if remaining == 1 else "writes"
        messages.append(f"Read back the result of {remaining} other pending {writes}.")
    return " ".join(messages)


@dataclass(frozen=True)
class RunStatus:
    snapshot: Snapshot
    goal: GoalStatus
    is_cancelled: bool | None


def return_reason(*, status: RunStatus, confirmed_crash: bool) -> str:
    if status.is_cancelled is True:
        return "Operation cancelled."
    cause = "Confirmed crash." if confirmed_crash else "Interruption with unknown cause."
    if status.goal == GoalStatus.ACTIVE:
        return f"Goal active. {cause} Automatic failure recovery unavailable."
    if status.goal in UNKNOWN_GOALS and status.snapshot.pending:
        return f"Goal {status.goal.value}. {cause}"
    if status.goal != GoalStatus.ABSENT:
        return f"Goal {status.goal.value}."
    return cause if status.snapshot.pending else "Run status unknown."


def summary(*, status: RunStatus, confirmed_crash: bool) -> str:
    reason = return_reason(status=status, confirmed_crash=confirmed_crash)
    snapshot = status.snapshot
    return " ".join(filter(None, [reason, progress(snapshot), pending_work(snapshot)]))


def current_snapshot(folder: Path, event: dict, client: Client) -> RunStatus:
    current = record(folder, Record.CURRENT)
    identity_fields = current["owner"]
    owner = Owner(**(identity_fields | {"client": Client(identity_fields["client"])}))
    identity = (client, event["session_id"], event["cwd"])
    if (owner.client, owner.session, owner.repository) != identity:
        raise ValueError("Session ownership mismatch")
    snapshot = Checkpoint(STATE_ROOT / "checkpoints", owner).read()
    if not matches(current, snapshot):
        raise ValueError("Stale session record")
    cancellation = current.get("is_cancelled")
    if cancellation is not None and not isinstance(cancellation, bool):
        raise ValueError("Expected a boolean or unknown cancellation status")
    return RunStatus(
        snapshot=snapshot,
        goal=GoalStatus(current["goal"]),
        is_cancelled=cancellation,
    )


def delivered(folder: Path, snapshot: Snapshot, message: str) -> bool:
    display = observation(folder, Record.DISPLAY, snapshot)
    if display.get("visible") is True and display.get("warning") == message:
        return True
    reply = observation(folder, Record.REPLY, snapshot)
    confirmed = reply.get("visible") is True and reply.get("committed") is True
    text = reply.get("text")
    return confirmed and reply.get("role") == "assistant" and isinstance(text, str) and message in text


def coordinator_warning(*, event: dict, client: Client, folder: Path) -> str:
    identity = dict(client=client, session=folder.name, repository=event["cwd"])
    report = coordinator_snapshots(**identity)
    if not report.records and not report.needs_verification:
        if event["source"] == STARTUP and not folder.exists():
            return ""
        return HOLD
    messages = []
    for label, snapshot in report.records.items():
        heading = label or "Publication"
        messages.append(" ".join(filter(None, [heading, progress(snapshot), pending_work(snapshot)])))
    if report.needs_verification:
        messages.append(HOLD)
    message = "\n".join(messages)
    acknowledged = any(delivered(folder, snapshot, message) for snapshot in report.records.values())
    if coordinator_snapshots(**identity) != report or (folder / Record.CURRENT.value).exists():
        return HOLD
    return "" if acknowledged else message


def warning(event: dict, client: Client) -> str:
    if event.get("agent_id") is not None or event.get("agent_type") is not None:
        return "" if event["source"] == STARTUP else HOLD
    session = _identifier(event.get("session_id"))
    folder = STATE_ROOT / "sessions" / client.value / session
    try:
        status = current_snapshot(folder, event, client)
    except FileNotFoundError:
        if (folder / Record.CURRENT.value).is_symlink() or (folder / Record.CURRENT.value).exists():
            return HOLD
        notice = failure_notice(event=event, client=client)
        publication = coordinator_warning(event=event, client=client, folder=folder)
        return "\n".join(filter(None, [notice, publication]))
    crash = observation(folder, Record.CRASH, status.snapshot)
    message = summary(status=status, confirmed_crash=crash.get("event") == "abnormal_exit")
    acknowledged = delivered(folder, status.snapshot, message)
    if current_snapshot(folder, event, client) != status:
        return HOLD
    return "" if acknowledged else message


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

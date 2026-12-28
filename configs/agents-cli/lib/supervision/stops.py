import hashlib
import json
import os
import re
import stat

from . import live
from .activation import STATE_ROOT
from .checkpoint import CheckpointError, Snapshot, _MAX_RECORD_BYTES, _private_file, _private_root, _unique_fields
from .decision import Action, Client, Decision, GoalStatus, decide
from .events import parse_event
from .recovery import Candidate, bound_state, check_link, check_workflow, require, reserve_once
from .session import INVALID, Session, linked_session, publish_session_record, read_session_record


SILENT = ("stop_reentry", "completed", "goal_completed")
MID_FLIGHT_PHASES = ("tasks", "gates", "tails")
FAILURE_LABELS = ("rate_limit", "authentication_failed", "billing_error", "overloaded", "server_error", "timeout")


def _unfinished_unit(path: str, *, session: str | None) -> str | None:
    try:
        with _private_file(directory=None, name=path) as descriptor:
            status = os.fstat(descriptor)
            if stat.S_IMODE(status.st_mode) != 0o600:
                return None
            with os.fdopen(descriptor, "rb", closefd=False) as stream:
                raw = stream.read(_MAX_RECORD_BYTES + 1)
        if len(raw) > _MAX_RECORD_BYTES:
            return None
        state = json.loads(raw.decode(), object_pairs_hook=_unique_fields)
        if not isinstance(state, dict) or state.get("phase") not in MID_FLIGHT_PHASES:
            return None
        if session is not None and state.get("session_id") != session:
            return None
        return f"{os.path.basename(path)}:{status.st_dev}:{status.st_ino}"
    except INVALID:
        return None


def _unfinished_units(session: str, *, require_owner: bool):
    unit = re.compile(rf"implement_{re.escape(session)}(?:_pr[1-9][0-9]*)?\.json")
    with os.scandir("/tmp") as entries:
        for entry in entries:
            if not unit.fullmatch(entry.name) or not entry.is_file(follow_symlinks=False):
                continue
            identity = _unfinished_unit(entry.path, session=session if require_owner else None)
            if identity:
                yield identity


def _notice_name(event: dict) -> str:
    cwd = event["cwd"]
    if not isinstance(cwd, str) or not os.path.isabs(cwd) or not cwd.isprintable():
        raise ValueError("Invalid working directory")
    identity = json.dumps([event["session_id"], cwd])
    return "claude-failure-" + hashlib.sha256(identity.encode()).hexdigest()


def _save_failure(payload: dict) -> None:
    session = payload["session_id"]
    unit = next(_unfinished_units(session, require_owner=True), None)
    if unit is None or not payload.get("cwd"):
        return
    code = payload.get("error")
    label = code if code in FAILURE_LABELS else "unknown"
    with _private_root(STATE_ROOT) as directory:
        publish_session_record(directory, dict(unit=unit, error=label), name=_notice_name(payload))


def failure_notice(*, event: dict, client: Client) -> str:
    if client != Client.CLAUDE:
        return ""
    session = event["session_id"]
    try:
        with _private_root(STATE_ROOT) as directory:
            notice = read_session_record(directory, _notice_name(event))
    except INVALID:
        return ""
    unit = notice.get("unit")
    if not isinstance(unit, str) or unit not in _unfinished_units(session, require_owner=True):
        return ""
    code = notice.get("error")
    label = code if code in FAILURE_LABELS else "unknown"
    return f"Claude stopped during unfinished implementation work ({label}). Check the pending task before resuming."


def _unlinked_notice(*, client: Client, payload: dict) -> dict:
    if payload.get("agent_id") is not None or payload.get("agent_type") is not None:
        return {}
    if client == Client.CLAUDE and payload.get("hook_event_name") == "StopFailure":
        if payload.get("session_id"):
            _save_failure(payload)
        return {}
    if payload.get("hook_event_name") != "Stop" or payload.get("stop_hook_active") is not False:
        return {}
    if not payload.get("session_id"):
        return {"systemMessage": "The session ID is missing. Check the current session before resuming."}
    if client == Client.CODEX and any(_unfinished_units(payload["session_id"], require_owner=False)):
        return {"systemMessage": "Implement work is unfinished. Check the session owner before resuming."}
    return {}


def _observe(*, session: Session, payload: dict, snapshot: Snapshot, version: str) -> Candidate:
    owner = session.owner
    owners = live.read_owners(owner.client, owner.session)
    if owners is None:
        raise CheckpointError("owner_unknown")
    require(owners.client == owner.client and owners.version == version, "registration_mismatch")
    probe = parse_event(payload, owners)
    if probe.event is None or probe.state is None:
        return Candidate(probe.event, probe.decision)
    if probe.decision.reason == "completed" and session.current["goal"] == GoalStatus.COMPLETED:
        require(owners.original == owner and owners.unit == session.current["unit"], "owner_or_unit_mismatch")
        require(probe.state.step == snapshot.step, "step_mismatch")
        return Candidate(probe.event, probe.decision)
    check_link(session=session, owners=owners)
    state = bound_state(state=probe.state, snapshot=snapshot)
    decision = decide(probe.event, state)
    if decision.action == Action.CONTINUE:
        require(not snapshot.pending, "unresolved_effects")
        check_workflow(owners=owners)
    return Candidate(probe.event, decision)


def _reply(decision: Decision) -> dict:
    if decision.action == Action.DEFER or decision.reason in SILENT:
        return {}
    if decision.action == Action.CONTINUE:
        return {"decision": "block", "reason": "Resume the verified implementation step under existing permissions."}
    if decision.reason == "owner_unknown":
        return {"systemMessage": "I cannot verify the active session owner. Check the pending work before resuming."}
    if decision.reason == "unresolved_effects":
        return {"systemMessage": "A write is still pending. Check the result at its destination before repeating it."}
    return {"systemMessage": f"Automatic recovery paused ({decision.reason}). Check the current task before resuming."}


def stop(*, client: Client, version: str, payload: dict) -> dict:
    try:
        session_id = payload.get("session_id")
        session = linked_session(client, session_id) if session_id else None
        if session is None:
            return _unlinked_notice(client=client, payload=payload)
        snapshot = session.read()

        def observe() -> Candidate:
            return _observe(session=session, payload=payload, snapshot=snapshot, version=version)

        return _reply(reserve_once(session=session, snapshot=snapshot, initial=observe(), observe=observe))
    except CheckpointError as error:
        return _reply(Decision(Action.HOLD, str(error)))
    except INVALID:
        return _reply(Decision(Action.HOLD, "workflow_unverified"))

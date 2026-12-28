import json
import os
import re
import stat

from . import live
from .checkpoint import CheckpointError, Snapshot, _MAX_RECORD_BYTES, _private_file, _unique_fields
from .decision import Action, Client, Decision, GoalStatus, decide
from .events import parse_event
from .recovery import Candidate, bound_state, check_link, check_workflow, require, reserve_once
from .session import INVALID, Session, linked_session


SILENT = ("stop_reentry", "completed", "goal_completed")
MID_FLIGHT_PHASES = ("tasks", "gates", "tails")


def _is_unfinished(path: str) -> bool:
    try:
        with _private_file(directory=None, name=path) as descriptor:
            if stat.S_IMODE(os.fstat(descriptor).st_mode) != 0o600:
                return False
            with os.fdopen(descriptor, "rb", closefd=False) as stream:
                raw = stream.read(_MAX_RECORD_BYTES + 1)
        if len(raw) > _MAX_RECORD_BYTES:
            return False
        state = json.loads(raw.decode(), object_pairs_hook=_unique_fields)
        return isinstance(state, dict) and state.get("phase") in MID_FLIGHT_PHASES
    except INVALID:
        return False


def _has_unfinished_work(session: str) -> bool:
    unit = re.compile(rf"implement_{re.escape(session)}(?:_pr[1-9][0-9]*)?\.json")
    with os.scandir("/tmp") as entries:
        return any(
            _is_unfinished(entry.path)
            for entry in entries
            if unit.fullmatch(entry.name) and entry.is_file(follow_symlinks=False)
        )


def _unlinked_notice(*, client: Client, payload: dict) -> dict:
    if payload.get("hook_event_name") != "Stop" or payload.get("stop_hook_active") is not False:
        return {}
    if payload.get("agent_id") is not None or payload.get("agent_type") is not None:
        return {}
    if not payload.get("session_id"):
        return {"systemMessage": "The session ID is missing. Check the current session before resuming."}
    if client == Client.CODEX and _has_unfinished_work(payload["session_id"]):
        return {"systemMessage": "Implement work is unfinished. Check the session owner before resuming."}
    return {}


def _observe(*, session: Session, payload: dict, snapshot: Snapshot, version: str) -> Candidate:
    owner = session.owner
    owners = live.read_owners(owner.client, owner.session)
    require(owners is not None, "owner_unknown")
    require(owners.client == owner.client and owners.version == version, "registration_mismatch")
    probe = parse_event(payload, owners)
    if probe.event is None:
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

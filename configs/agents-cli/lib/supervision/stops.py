from . import live
from .checkpoint import CheckpointError, Snapshot
from .decision import Action, Client, Decision, GoalStatus, decide
from .events import parse_event
from .recovery import Candidate, bound_state, check_link, check_workflow, require, reserve_once
from .session import INVALID, Session, linked_session


SILENT = ("stop_reentry", "completed", "goal_completed")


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
        session = linked_session(client, payload["session_id"])
        if session is None:
            return {}
        snapshot = session.read()

        def observe() -> Candidate:
            return _observe(session=session, payload=payload, snapshot=snapshot, version=version)

        return _reply(reserve_once(session=session, snapshot=snapshot, initial=observe(), observe=observe))
    except CheckpointError as error:
        return _reply(Decision(Action.HOLD, str(error)))
    except INVALID:
        return _reply(Decision(Action.HOLD, "workflow_unverified"))

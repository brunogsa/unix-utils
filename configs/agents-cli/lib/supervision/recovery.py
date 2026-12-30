from dataclasses import asdict, dataclass, replace
from importlib.util import module_from_spec, spec_from_file_location
import json
from pathlib import Path
import sys
from types import ModuleType
from typing import Callable

from . import live
from .activation import is_active
from .checkpoint import CheckpointError, Intent, Key, Snapshot, _unique_fields
from .decision import Action, Decision, Event, EventKind, Owner, State, authority_veto, decide
from .events import Owners, _bound_state, _check_registration
from .session import INVALID, Session, decode_owner, linked_session, start_session


LOOP = Path(__file__).resolve().parents[2] / "skills/implement/scripts/implement-loop-state.py"


def require(condition: bool, reason: str) -> None:
    if not condition:
        raise CheckpointError(reason)


def _workflow_module() -> ModuleType:
    spec = spec_from_file_location("implement_loop_state", LOOP)
    if spec is None or spec.loader is None:
        raise ValueError("Cannot load the implementation workflow")
    loop = module_from_spec(spec)
    spec.loader.exec_module(loop)
    return loop


def _workflow_owner(owners: Owners) -> Owner:
    if owners.original is None:
        raise ValueError("Missing workflow owner")
    return owners.original


def check_workflow(*, owners: Owners, expected: Path | None = None) -> None:
    owner = _workflow_owner(owners)
    path = live.workflow_path(owner)
    if path is None or (expected is not None and path != expected):
        raise CheckpointError("workflow_mismatch")
    loop = _workflow_module()
    state = loop.dispatch_state(loop.parse_json(path.read_text()))
    require(state.get("session_id") == owner.session, "workflow_mismatch")
    tasks = [task for task in state["tasks"] if task["id"] == owners.unit]
    require(len(tasks) == 1 and state["verdicts"][owners.unit].action in ("retry", "pass"), "unit_unavailable")
    loop.reservations.require_dispatch_authority(
        task=tasks[0], dispatch=state, exhausted=loop.compute_budget_status(state).exhausted,
    )


def _owner_state(owners: Owners) -> State:
    if owners.state is None:
        raise ValueError("Missing session state")
    return owners.state


def check_link(*, session: Session, owners: Owners) -> None:
    current = session.current
    require(owners.original == session.owner, "owner_mismatch")
    require(current["unit"] == owners.unit, "unit_mismatch")
    require(current["goal"] == _owner_state(owners).goal, "goal_mismatch")
    require(current.get("is_cancelled") is not True, "cancelled")
    require(current.get("is_cancelled") is False, "cancellation_unverified")


def bound_state(*, state: State, snapshot: Snapshot) -> State:
    require(state.step == snapshot.step, "step_mismatch")
    return replace(state, spent_steps=state.spent_steps | snapshot.spent_steps,
                   spent_operations=state.spent_operations | snapshot.spent_operations)


@dataclass(frozen=True)
class Candidate:
    event: Event | None
    decision: Decision


def reserve_once(*, session: Session, snapshot: Snapshot, initial: Candidate, observe: Callable[[], Candidate]) -> Decision:
    decision = initial.decision
    if decision.action not in (Action.CONTINUE, Action.RETRY):
        return decision
    event = initial.event
    if event is None:
        raise ValueError("Missing reservation event")
    value = event.operation if decision.action == Action.RETRY else event.step
    require(is_active(), "approval_changed")
    if value is None:
        raise CheckpointError("Expected a verified step or operation identifier")
    charged = session.store.reserve(key=Key(decision.action, value), expected_version=snapshot.version)
    session.publish(charged)
    fresh = observe()
    if fresh.decision.action not in (Action.CONTINUE, Action.RETRY):
        return fresh.decision
    require(initial == fresh, "event_changed")
    linked = linked_session(session.owner.client, session.owner.session)
    require(linked is not None and linked.current == session.current | {"version": charged.version}, "session_changed")
    require(session.store.read() == charged and is_active(), "checkpoint_or_approval_changed")
    return decision


def operation_candidate(*, owners: Owners, session: Session, intent: Intent, snapshot: Snapshot) -> Candidate:
    check_link(session=session, owners=owners)
    state = bound_state(state=_owner_state(owners), snapshot=snapshot)
    event = live.read_operation(session.owner, intent)
    if event is None or event.kind != EventKind.OPERATION_FAILURE:
        raise CheckpointError("operation_unknown")
    require(event.operation == intent.operation, "operation_mismatch")
    return Candidate(event, decide(event, state))


def _retry(*, owners: Owners, session: Session, snapshot: Snapshot, intent: Intent) -> dict:
    require(intent in snapshot.pending, "operation_not_pending")
    require(all(item.intent != intent for item in snapshot.needs), "readback_required")

    def observe(facts: Owners) -> Candidate:
        candidate = operation_candidate(owners=facts, session=session, intent=intent, snapshot=snapshot)
        if candidate.decision.action == Action.RETRY:
            check_workflow(owners=facts)
        return candidate

    result = reserve_once(session=session, snapshot=snapshot, initial=observe(owners),
                          observe=lambda: observe(current_owners(session.owner)))
    version = session.store.read().version
    require(is_active(), "approval_changed")
    return asdict(result) | {"version": version}


def current_owners(owner: Owner) -> Owners:
    owners = live.read_owners(owner.client, owner.session)
    if owners is None:
        raise CheckpointError("owner_unknown")
    require(owners.original == owner, "owner_mismatch")
    _check_registration(owners)
    return replace(owners, state=_bound_state(owners))


def _confirm(*, session: Session, snapshot: Snapshot, intent: Intent) -> Snapshot:
    require(intent in snapshot.pending, "operation_not_pending")
    result = live.read_confirmation(session.owner, intent)
    if result is None or result.intent != intent:
        raise CheckpointError("confirmation_unavailable")
    require(is_active(), "approval_changed")
    return session.store.confirm(intent=intent, expected_version=snapshot.version,
                                 step=result.step, evidence=result.evidence)


def _updated(snapshot: Snapshot, action: str) -> dict:
    return {"action": action, "version": snapshot.version}


def _change(*, owners: Owners, request: dict) -> dict:
    owner = _workflow_owner(owners)
    session = linked_session(owner.client, owner.session)
    action = request["action"]
    version = request["expected_version"]
    require(type(version) is int, "version_invalid")
    if action == "start":
        require(session is None and version == 0 and live.is_new_run(owner), "new_run_unverified")
        return _updated(start_session(owners), "started")
    if session is None:
        raise CheckpointError("session_unknown")
    check_link(session=session, owners=owners)
    snapshot = session.read()
    require(snapshot.version == version, "stale_version")
    require(_owner_state(owners).step == snapshot.step, "step_mismatch")
    intent = Intent(**request["intent"])
    require(not intent.original.startswith("publication-"), "use_reconcile_publication")
    if action == "retry":
        return _retry(owners=owners, session=session, snapshot=snapshot, intent=intent)
    if action == "confirm":
        updated = _confirm(session=session, snapshot=snapshot, intent=intent)
        result = "confirmed"
    else:
        require(action == "begin" and is_active(), "begin_unavailable")
        updated = session.store.begin(intent=intent, expected_version=version)
        result = "begun"
    session.publish(updated)
    return _updated(updated, result)


def run_operation(*, state_file: Path, request: dict) -> dict:
    try:
        require(is_active(), "approval_missing")
        owner = decode_owner(request["owner"])
        owners = current_owners(owner)
        veto = authority_veto(owner=owner, state=_owner_state(owners))
        if veto:
            return asdict(veto)
        check_workflow(owners=owners, expected=state_file)
        return _change(owners=owners, request=request)
    except CheckpointError as error:
        reason = str(error)
        if reason == "owner_unknown":
            reason = "Cannot verify the active session owner. Check the pending work before resuming."
        return asdict(Decision(Action.HOLD, reason))
    except INVALID:
        return asdict(Decision(Action.HOLD, "workflow_unverified"))


def supervise(args: list[str]) -> int:
    try:
        require(len(args) == 1, "state_file_required")
        request = json.load(sys.stdin, object_pairs_hook=_unique_fields)
        reply = run_operation(state_file=Path(args[0]), request=request)
    except INVALID:
        reply = asdict(Decision(Action.HOLD, "invalid_request"))
    print(json.dumps(reply))
    return 0

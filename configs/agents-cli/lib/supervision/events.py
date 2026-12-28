from dataclasses import dataclass, fields, replace
from enum import Enum
from pathlib import PurePosixPath
from typing import TypeGuard

from .decision import (
    Action, Cause, Channel, Client, Decision, Event, EventKind, GoalStatus, Owner, State, decide,
)


_VERSIONS = {Client.CLAUDE: "2.1.353", Client.CODEX: "0.180.0"}
_POLICY_CODES = ("cyberPolicy", "cyber_policy", "bioPolicy", "misalignmentPolicyViolation")


class Source(Enum):
    HOOK = "hook"
    TERMINAL = "terminal"


@dataclass(frozen=True)
class Owners:
    client: Client
    version: str
    original: Owner | None = None
    state: State | None = None
    unit: str | None = None
    verdict: dict[str, str] | None = None
    turn_id: str | None = None
    channel: Channel | None = None
    source: Source = Source.HOOK


@dataclass(frozen=True)
class Probe:
    event: Event | None
    state: State | None
    unit: str | None
    decision: Decision


@dataclass(frozen=True)
class _Observation:
    kind: EventKind
    channel: Channel | None = None
    cause: Cause = Cause.UNKNOWN
    has_workers: bool = False
    has_schedule: bool = False
    is_interrupted: bool = False
    has_denial: bool = False


class _Gap(ValueError):
    pass


def _is_identifier(value: object) -> TypeGuard[str]:
    return type(value) is str and bool(value.strip()) and value.isprintable()


def _record(*, value: object, field: str) -> dict[str, object]:
    if not isinstance(value, dict):
        raise _Gap(f"{field}_invalid")
    return value


def _match(*, observed: object, expected: str | None, field: str) -> None:
    if not _is_identifier(expected):
        raise _Gap(f"{field}_unknown")
    if not _is_identifier(observed) or observed != expected:
        raise _Gap(f"{field}_mismatch")


def _check_registration(owners: Owners) -> None:
    if not isinstance(owners, Owners) or not isinstance(owners.client, Client):
        raise _Gap("unsupported_client")
    if type(owners.version) is not str or owners.version != _VERSIONS[owners.client]:
        raise _Gap("unsupported_version")
    if not isinstance(owners.source, Source):
        raise _Gap("unsupported_source")
    if owners.channel is not None and not isinstance(owners.channel, Channel):
        raise _Gap("channel_invalid")


def _check_owner(*, owner: Owner | None, client: Client) -> Owner:
    if not isinstance(owner, Owner):
        raise _Gap("owner_unknown")
    if owner.client is not client:
        raise _Gap("owner_mismatch")
    for field in ("repository", "session", "instance", "run"):
        if not _is_identifier(getattr(owner, field)):
            raise _Gap(f"{field}_unknown")
    if not PurePosixPath(owner.repository).is_absolute():
        raise _Gap("repository_invalid")
    return owner


def _is_reservation(key: object) -> bool:
    if type(key) is not tuple or len(key) != 2:
        return False
    return all(_is_identifier(part) for part in key)


def _check_state(state: State) -> None:
    if not isinstance(state.goal, GoalStatus):
        raise _Gap("goal_invalid")
    if state.step is not None and not _is_identifier(state.step):
        raise _Gap("step_invalid")
    for field in fields(state):
        value = getattr(state, field.name)
        if field.type == (bool | None) and type(value) not in (bool, type(None)):
            raise _Gap(f"{field.name}_invalid")
    for name in ("spent_steps", "spent_operations"):
        keys = getattr(state, name)
        if type(keys) is not frozenset or any(not _is_reservation(key) for key in keys):
            raise _Gap(f"{name}_invalid")


def _bound_state(owners: Owners) -> State:
    state = owners.state
    if not isinstance(state, State) or state.owner is None:
        raise _Gap("owner_unknown")
    if state.owner != owners.original:
        raise _Gap("owner_mismatch")
    _check_owner(owner=state.owner, client=owners.client)
    _check_state(state)
    if owners.unit is None and owners.verdict is None:
        if state.goal not in (GoalStatus.ABSENT, GoalStatus.UNKNOWN):
            return state
    if not _is_identifier(owners.unit):
        raise _Gap("unit_unknown")
    if owners.verdict is None:
        return state
    return _with_verdict(state=state, owners=owners)


def _with_verdict(*, state: State, owners: Owners) -> State:
    verdict = _record(value=owners.verdict, field="verdict")
    if not _is_identifier(verdict.get("reason")):
        raise _Gap("verdict_reason_unknown")
    action = verdict.get("action")
    if not _is_identifier(action):
        raise _Gap("verdict_action_unknown")
    task = verdict.get("task")
    is_batch_halt = action == "halt-budget" and task == ""
    if not is_batch_halt:
        _match(observed=task, expected=owners.unit, field="unit")
    match action:
        case "halt-budget":
            return replace(state, has_budget=False)
        case "retry":
            return state
        case "stuck":
            return replace(state, is_eligible=False)
        case _:
            raise _Gap("unsupported_verdict")


def _failed_turn(code: object) -> _Observation:
    if not _is_identifier(code):
        raise _Gap("failure_code_unknown")
    cause = Cause.POLICY if code in _POLICY_CODES else Cause.UNKNOWN
    return _Observation(EventKind.TURN_FAILURE, cause=cause)


def _terminal(*, raw: dict[str, object], owners: Owners, owner: Owner) -> _Observation:
    if owners.client is not Client.CODEX or "hook_event_name" in raw:
        raise _Gap("unsupported_source")
    if raw.get("method") != "turn/completed":
        raise _Gap("unsupported_event")
    params = _record(value=raw.get("params"), field="params")
    turn = _record(value=params.get("turn"), field="turn")
    _match(observed=params.get("threadId"), expected=owner.session, field="session")
    _match(observed=turn.get("id"), expected=owners.turn_id, field="turn")
    if turn.get("status") == "interrupted":
        return _Observation(EventKind.STOP, is_interrupted=True)
    if turn.get("status") != "failed":
        raise _Gap("unsupported_turn_status")
    error = _record(value=turn.get("error"), field="turn_error")
    code = error.get("codexErrorInfo")
    if isinstance(code, dict) and list(code) == ["httpConnectionFailed"]:
        details = _record(value=code["httpConnectionFailed"], field="httpConnectionFailed")
        status = details.get("httpStatusCode")
        if "httpStatusCode" not in details or type(status) not in (int, type(None)):
            raise _Gap("http_status_invalid")
        return _Observation(EventKind.TURN_FAILURE)
    return _failed_turn(code)


def _has_entries(*, raw: dict[str, object], field: str) -> bool:
    entries = raw.get(field)
    if not isinstance(entries, list):
        raise _Gap(f"{field}_invalid")
    for entry in entries:
        if not isinstance(entry, dict) or not _is_identifier(entry.get("id")):
            raise _Gap(f"{field}_invalid")
    return bool(entries)


def _stop(*, raw: dict[str, object], owners: Owners) -> _Observation:
    active = raw.get("stop_hook_active")
    if type(active) is not bool:
        raise _Gap("stop_hook_active_invalid")
    if active:
        raise _Gap("stop_reentry")
    if owners.client is Client.CLAUDE:
        return _Observation(
            EventKind.STOP, owners.channel,
            has_workers=_has_entries(raw=raw, field="background_tasks"),
            has_schedule=_has_entries(raw=raw, field="session_crons"),
        )
    return _Observation(EventKind.STOP, owners.channel)


def _claude_interrupt(raw: dict[str, object]) -> _Observation:
    if raw.get("source") not in ("user", "session", "system"):
        raise _Gap("interrupt_source_invalid")
    reason = raw.get("reason")
    if reason not in ("stop", "permission_denied", "rewind", "other"):
        raise _Gap("interrupt_reason_invalid")
    if "via" in raw and raw["via"] not in ("terminal", "client"):
        raise _Gap("interrupt_via_invalid")
    return _Observation(EventKind.STOP, is_interrupted=True, has_denial=reason == "permission_denied")


def _hook_owner(*, raw: dict[str, object], owners: Owners, name: object) -> Owner:
    if "method" in raw:
        raise _Gap("unsupported_source")
    if raw.get("agent_id") is not None or raw.get("agent_type") is not None:
        raise _Gap("unsupported_agent")
    if name == "StopFailure" and owners.client is not Client.CLAUDE:
        raise _Gap("unsupported_event")
    if name == "StopFailure" and owners.original is None:
        raise _Gap("turn_failure_owner_unknown")
    return _check_owner(owner=owners.original, client=owners.client)


def _hook(*, raw: dict[str, object], owners: Owners, owner: Owner, name: object) -> _Observation:
    _match(observed=raw.get("session_id"), expected=owner.session, field="session")
    _match(observed=raw.get("cwd"), expected=owner.repository, field="repository")
    if owners.client is Client.CODEX and name != "SessionStart":
        _match(observed=raw.get("turn_id"), expected=owners.turn_id, field="turn")
    match name:
        case "Stop":
            return _stop(raw=raw, owners=owners)
        case "StopFailure":
            return _failed_turn(raw.get("error"))
        case "Interrupt":
            if owners.client is Client.CLAUDE:
                return _claude_interrupt(raw)
            denied = raw.get("reason") == "permission_denied"
            return _Observation(EventKind.STOP, is_interrupted=True, has_denial=denied)
        case "SessionStart" if raw.get("source") in ("resume", "compact", "fork"):
            return _Observation(EventKind.STOP)
        case _:
            raise _Gap("unsupported_event")


def _with_observations(*, state: State, observed: _Observation) -> State:
    if observed.has_workers:
        state = replace(state, has_workers=True)
    if observed.has_schedule:
        state = replace(state, has_scheduled_continuation=True)
    if observed.is_interrupted:
        state = replace(state, is_interrupted=True)
    if observed.has_denial:
        state = replace(state, has_denial=True)
    if observed.cause is Cause.POLICY:
        state = replace(state, has_policy_stop=True)
    return state


def parse_event(raw: object, owners: Owners) -> Probe:
    try:
        _check_registration(owners)
        payload = _record(value=raw, field="input")
        if owners.source is Source.TERMINAL:
            owner = _check_owner(owner=owners.original, client=owners.client)
            observed = _terminal(raw=payload, owners=owners, owner=owner)
        else:
            name = payload.get("hook_event_name")
            owner = _hook_owner(raw=payload, owners=owners, name=name)
            observed = _hook(raw=payload, owners=owners, owner=owner, name=name)
        state = _bound_state(owners)
    except _Gap as gap:
        return Probe(None, None, None, Decision(Action.HOLD, str(gap)))
    if state.is_current is not True:
        reason = "stale_event" if state.is_current is False else "is_current_unknown"
        event = Event(owner, observed.kind, None, state.step)
        return Probe(event, state, owners.unit, Decision(Action.HOLD, reason))
    state = _with_observations(state=state, observed=observed)
    event = Event(owner, observed.kind, observed.channel, state.step, cause=observed.cause)
    decision = decide(event, state)
    if decision.action in (Action.CONTINUE, Action.RETRY):
        decision = Decision(Action.HOLD, "probe_only")
    return Probe(event, state, owners.unit, decision)

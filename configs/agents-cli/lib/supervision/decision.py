from dataclasses import dataclass
from enum import Enum


class _StringEnum(str, Enum):
    __str__ = str.__str__


class Client(_StringEnum):
    CLAUDE = "claude"
    CODEX = "codex"


class EventKind(_StringEnum):
    STOP = "stop"
    OPERATION_FAILURE = "operation_failure"
    TURN_FAILURE = "turn_failure"


class Channel(_StringEnum):
    STOP_REPLY = "stop_reply"
    LIVE_OWNER = "live_owner"


class Cause(_StringEnum):
    TEMPORARY = "temporary"
    PERMANENT = "permanent"
    UNKNOWN = "unknown"
    POLICY = "policy"


class GoalStatus(_StringEnum):
    ABSENT = "absent"
    ACTIVE = "active"
    STATUS_UNKNOWN = "status_unknown"
    UNKNOWN = "unknown"
    PAUSED = "paused"
    BLOCKED = "blocked"
    USAGE_LIMITED = "usage_limited"
    COMPLETED = "completed"


class Action(_StringEnum):
    DEFER = "defer"
    HOLD = "hold"
    REPORT = "report"
    CONTINUE = "continue"
    RETRY = "retry"


@dataclass(frozen=True)
class Owner:
    client: Client
    repository: str
    session: str
    instance: str
    run: str


@dataclass(frozen=True)
class Event:
    owner: Owner
    kind: EventKind
    channel: Channel | None
    step: str | None
    operation: str | None = None
    cause: Cause = Cause.UNKNOWN
    can_repeat: bool | None = None
    is_within_deadline: bool | None = None


@dataclass(frozen=True)
class State:
    owner: Owner | None
    goal: GoalStatus
    is_current: bool | None
    is_authorized: bool | None
    is_eligible: bool | None
    has_budget: bool | None
    is_paused: bool | None
    is_cancelled: bool | None
    is_complete: bool | None
    is_interrupted: bool | None
    has_policy_stop: bool | None
    has_denial: bool | None
    is_typing: bool | None
    has_queued_input: bool | None
    has_question: bool | None
    has_pending_consent: bool | None
    has_workers: bool | None
    is_compacting: bool | None
    is_waiting_for_resources: bool | None
    has_scheduled_continuation: bool | None
    has_native_retry: bool | None
    has_safe_effects: bool | None
    has_checkpoint: bool | None
    step: str | None
    spent_steps: frozenset[tuple[str, str]]
    spent_operations: frozenset[tuple[str, str]]


@dataclass(frozen=True)
class Decision:
    action: Action
    reason: str


_GOAL_DECISIONS = {
    GoalStatus.ACTIVE: Decision(Action.DEFER, "native_goal"),
    GoalStatus.STATUS_UNKNOWN: Decision(Action.DEFER, "native_goal"),
    GoalStatus.PAUSED: Decision(Action.HOLD, "goal_paused"),
    GoalStatus.BLOCKED: Decision(Action.HOLD, "goal_blocked"),
    GoalStatus.USAGE_LIMITED: Decision(Action.HOLD, "goal_usage_limited"),
    GoalStatus.COMPLETED: Decision(Action.REPORT, "goal_completed"),
}


_REQUIREMENTS = (
    ("is_cancelled", False, Decision(Action.HOLD, "cancelled")),
    ("is_paused", False, Decision(Action.HOLD, "paused")),
    ("has_policy_stop", False, Decision(Action.HOLD, "policy_stop")),
    ("has_denial", False, Decision(Action.HOLD, "denied")),
    ("is_complete", False, Decision(Action.REPORT, "completed")),
    ("is_interrupted", False, Decision(Action.HOLD, "interrupted")),
    ("is_typing", False, Decision(Action.HOLD, "typing")),
    ("has_queued_input", False, Decision(Action.HOLD, "queued_input")),
    ("has_question", False, Decision(Action.HOLD, "question")),
    ("has_pending_consent", False, Decision(Action.HOLD, "pending_consent")),
    ("is_current", True, Decision(Action.HOLD, "stale_event")),
    ("is_authorized", True, Decision(Action.HOLD, "unauthorized")),
    ("has_budget", True, Decision(Action.HOLD, "budget_exhausted")),
    ("has_checkpoint", True, Decision(Action.HOLD, "checkpoint_unavailable")),
    ("has_safe_effects", True, Decision(Action.HOLD, "unresolved_effects")),
    ("is_eligible", True, Decision(Action.HOLD, "ineligible")),
    ("has_workers", False, Decision(Action.DEFER, "workers")),
    ("is_compacting", False, Decision(Action.DEFER, "compaction")),
    ("is_waiting_for_resources", False, Decision(Action.DEFER, "resource_wait")),
    ("has_scheduled_continuation", False, Decision(Action.DEFER, "scheduled_continuation")),
    ("has_native_retry", False, Decision(Action.DEFER, "native_retry")),
)


def authority_veto(*, owner: Owner, state: State) -> Decision | None:
    if state.goal != GoalStatus.ABSENT:
        return _GOAL_DECISIONS.get(state.goal, Decision(Action.HOLD, "goal_unknown"))
    if state.owner is None:
        return Decision(Action.HOLD, "owner_unknown")
    if owner != state.owner:
        return Decision(Action.HOLD, "owner_mismatch")
    for field, expected, veto in _REQUIREMENTS:
        actual = getattr(state, field)
        if type(actual) is not bool:
            return Decision(Action.HOLD, f"{field}_unknown")
        if actual is not expected:
            return veto
    return None


def _retry_decision(event: Event) -> Decision:
    if event.cause == Cause.POLICY:
        return Decision(Action.HOLD, "policy_stop")
    if event.cause == Cause.PERMANENT:
        return Decision(Action.HOLD, "permanent_failure")
    if event.cause != Cause.TEMPORARY:
        return Decision(Action.HOLD, "unknown_cause")
    if event.channel != Channel.LIVE_OWNER:
        return Decision(Action.HOLD, "live_owner_required")
    if not event.operation or not event.operation.strip():
        return Decision(Action.HOLD, "operation_unknown")
    if event.can_repeat is not True:
        reason = "unsafe_repeat" if event.can_repeat is False else "repeatability_unknown"
        return Decision(Action.HOLD, reason)
    if event.is_within_deadline is not True:
        reason = "deadline_expired" if event.is_within_deadline is False else "deadline_unknown"
        return Decision(Action.HOLD, reason)
    return Decision(Action.RETRY, "temporary_failure")


def _continuation_decision(
    *, event: Event, step: str, spent_steps: frozenset[tuple[str, str]],
) -> Decision:
    if event.kind != EventKind.STOP or event.channel != Channel.STOP_REPLY:
        return Decision(Action.HOLD, "stop_reply_required")
    if event.operation is not None or event.cause != Cause.UNKNOWN:
        return Decision(Action.HOLD, "unexpected_failure_details")
    if (event.owner.run, step) in spent_steps:
        return Decision(Action.HOLD, "continuation_spent")
    return Decision(Action.CONTINUE, "early_stop")


def decide(event: Event, state: State) -> Decision:
    veto = authority_veto(owner=event.owner, state=state)
    if veto:
        return veto
    if event.kind == EventKind.TURN_FAILURE:
        return Decision(Action.REPORT, "turn_failure")
    if not event.step or not event.step.strip():
        return Decision(Action.HOLD, "step_unknown")
    if event.step != state.step:
        return Decision(Action.HOLD, "step_mismatch")
    if event.operation is not None and (event.owner.run, event.operation) in state.spent_operations:
        return Decision(Action.HOLD, "retry_spent")
    if event.kind == EventKind.OPERATION_FAILURE:
        return _retry_decision(event)
    return _continuation_decision(event=event, step=event.step, spent_steps=state.spent_steps)

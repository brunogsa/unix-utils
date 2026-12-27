from dataclasses import dataclass
from typing import Literal


@dataclass(frozen=True)
class Owner:
    client: Literal["claude", "codex"]
    repository: str
    session: str
    instance: str
    run: str


@dataclass(frozen=True)
class Event:
    owner: Owner
    kind: Literal["stop", "operation_failure", "turn_failure"]
    channel: Literal["stop_reply", "live_owner"] | None
    step: str | None
    operation: str | None = None
    cause: Literal["temporary", "permanent", "unknown", "policy"] = "unknown"
    can_repeat: bool | None = None
    is_within_deadline: bool | None = None


@dataclass(frozen=True)
class State:
    owner: Owner | None
    goal: Literal["absent", "active", "status_unknown", "unknown", "paused",
                  "blocked", "usage_limited", "completed"]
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
    action: Literal["defer", "hold", "report", "continue", "retry"]
    reason: str


_GOAL_DECISIONS = {
    "active": Decision("defer", "native_goal"),
    "status_unknown": Decision("defer", "native_goal"),
    "paused": Decision("hold", "goal_paused"),
    "blocked": Decision("hold", "goal_blocked"),
    "usage_limited": Decision("hold", "goal_usage_limited"),
    "completed": Decision("report", "goal_completed"),
}


_REQUIREMENTS = (
    ("is_cancelled", False, Decision("hold", "cancelled")),
    ("is_paused", False, Decision("hold", "paused")),
    ("has_policy_stop", False, Decision("hold", "policy_stop")),
    ("has_denial", False, Decision("hold", "denied")),
    ("is_complete", False, Decision("report", "completed")),
    ("is_interrupted", False, Decision("hold", "interrupted")),
    ("is_typing", False, Decision("hold", "typing")),
    ("has_queued_input", False, Decision("hold", "queued_input")),
    ("has_question", False, Decision("hold", "question")),
    ("has_pending_consent", False, Decision("hold", "pending_consent")),
    ("is_current", True, Decision("hold", "stale_event")),
    ("is_authorized", True, Decision("hold", "unauthorized")),
    ("has_budget", True, Decision("hold", "budget_exhausted")),
    ("has_checkpoint", True, Decision("hold", "checkpoint_unavailable")),
    ("has_safe_effects", True, Decision("hold", "unresolved_effects")),
    ("is_eligible", True, Decision("hold", "ineligible")),
    ("has_workers", False, Decision("defer", "workers")),
    ("is_compacting", False, Decision("defer", "compaction")),
    ("is_waiting_for_resources", False, Decision("defer", "resource_wait")),
    ("has_scheduled_continuation", False, Decision("defer", "scheduled_continuation")),
    ("has_native_retry", False, Decision("defer", "native_retry")),
)


def _authority_veto(event: Event, state: State) -> Decision | None:
    if state.goal != "absent":
        return _GOAL_DECISIONS.get(state.goal, Decision("hold", "goal_unknown"))
    if state.owner is None:
        return Decision("hold", "owner_unknown")
    if event.owner != state.owner:
        return Decision("hold", "owner_mismatch")
    for field, expected, veto in _REQUIREMENTS:
        actual = getattr(state, field)
        if type(actual) is not bool:
            return Decision("hold", f"{field}_unknown")
        if actual is not expected:
            return veto
    return None


def _retry_decision(event: Event) -> Decision:
    if event.cause == "policy":
        return Decision("hold", "policy_stop")
    if event.cause == "permanent":
        return Decision("hold", "permanent_failure")
    if event.cause != "temporary":
        return Decision("hold", "unknown_cause")
    if event.channel != "live_owner":
        return Decision("hold", "live_owner_required")
    if not event.operation or not event.operation.strip():
        return Decision("hold", "operation_unknown")
    if event.can_repeat is not True:
        reason = "unsafe_repeat" if event.can_repeat is False else "repeatability_unknown"
        return Decision("hold", reason)
    if event.is_within_deadline is not True:
        reason = "deadline_expired" if event.is_within_deadline is False else "deadline_unknown"
        return Decision("hold", reason)
    return Decision("retry", "temporary_failure")


def _continuation_decision(
    *, event: Event, step: str, spent_steps: frozenset[tuple[str, str]],
) -> Decision:
    if event.kind != "stop" or event.channel != "stop_reply":
        return Decision("hold", "stop_reply_required")
    if event.operation is not None or event.cause != "unknown":
        return Decision("hold", "unexpected_failure_details")
    if (event.owner.run, step) in spent_steps:
        return Decision("hold", "continuation_spent")
    return Decision("continue", "early_stop")


def decide(event: Event, state: State) -> Decision:
    veto = _authority_veto(event=event, state=state)
    if veto:
        return veto
    if event.kind == "turn_failure":
        return Decision("report", "turn_failure")
    if not event.step or not event.step.strip():
        return Decision("hold", "step_unknown")
    if event.step != state.step:
        return Decision("hold", "step_mismatch")
    if event.operation is not None and (event.owner.run, event.operation) in state.spent_operations:
        return Decision("hold", "retry_spent")
    if event.kind == "operation_failure":
        return _retry_decision(event)
    return _continuation_decision(event=event, step=event.step, spent_steps=state.spent_steps)

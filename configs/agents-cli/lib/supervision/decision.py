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


def decide(event: Event, state: State) -> Decision:
    return Decision("hold", "")

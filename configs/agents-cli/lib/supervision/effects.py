from dataclasses import dataclass
from enum import Enum

from .decision import Action, Decision


class ReadStatus(Enum):
    FOUND = "found"
    CONFIRMED_ABSENT = "confirmed_absent"
    STALE = "stale"
    PARTIAL = "partial"
    DENIED = "denied"
    UNAVAILABLE = "unavailable"
    TIMED_OUT = "timed_out"
    UNAUTHORIZED = "unauthorized"
    UNSUPPORTED = "unsupported"


class Outcome(Enum):
    MATCH = "match"
    ABSENT = "absent"
    CONFLICT = "conflict"
    UNKNOWN = "unknown"


@dataclass(frozen=True)
class Target:
    repository: str
    head: str
    revision: str
    base: str


@dataclass(frozen=True)
class Create:
    target: Target
    body: str
    number: int | None = None


@dataclass(frozen=True)
class Edit:
    target: Target
    body: str
    number: int
    previous_body: str


@dataclass(frozen=True)
class PullRequest:
    target: Target
    number: int
    body: str


@dataclass(frozen=True)
class Readback:
    target: Target
    status: ReadStatus
    requests: tuple[PullRequest, ...]
    number: int | None = None


@dataclass(frozen=True)
class Assessment:
    outcome: Outcome
    can_retry: bool


def _has_complete_target(target: Target) -> bool:
    fields = (target.repository, target.head, target.revision, target.base)
    return all(field.strip() for field in fields)


def _is_request_number(number: int) -> bool:
    return type(number) is int and number > 0


def _compare_request(intent: Create | Edit, request: PullRequest) -> Outcome:
    if not _is_request_number(request.number):
        return Outcome.UNKNOWN
    if not _has_complete_target(request.target):
        return Outcome.UNKNOWN
    if request.target != intent.target:
        return Outcome.CONFLICT
    if intent.number is not None and request.number != intent.number:
        return Outcome.CONFLICT
    if request.body == intent.body:
        return Outcome.MATCH
    if isinstance(intent, Edit) and request.body == intent.previous_body:
        return Outcome.ABSENT
    return Outcome.CONFLICT


def _outcome(intent: Create | Edit, readback: Readback) -> Outcome:
    if readback.target != intent.target or readback.number != intent.number:
        return Outcome.UNKNOWN
    if not _has_complete_target(readback.target):
        return Outcome.UNKNOWN
    if readback.number is not None and not _is_request_number(readback.number):
        return Outcome.UNKNOWN
    if readback.status is ReadStatus.CONFIRMED_ABSENT and readback.requests == ():
        return Outcome.ABSENT if isinstance(intent, Create) else Outcome.CONFLICT
    if readback.status is ReadStatus.FOUND and len(readback.requests) == 1:
        return _compare_request(intent, readback.requests[0])
    return Outcome.UNKNOWN


def assess(intent: Create | Edit, readback: Readback, decision: Decision) -> Assessment:
    outcome = _outcome(intent, readback)
    can_retry = outcome is Outcome.ABSENT and decision.action is Action.RETRY
    return Assessment(outcome=outcome, can_retry=can_retry)

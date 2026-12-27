from dataclasses import dataclass
from enum import Enum

from .decision import Decision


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


def assess(intent: Create | Edit, readback: Readback, decision: Decision) -> Assessment:
    return None

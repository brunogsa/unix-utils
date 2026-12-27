from __future__ import annotations

from typing import NamedTuple


class InvalidHistory(ValueError):
    pass


class Assignment(NamedTuple):
    review_id: str
    scope: str
    criteria: tuple[str, ...]
    reviewers: tuple[str, ...]
    checks: tuple[str, ...]
    mode: str
    revision: str
    base: str


class Candidate(NamedTuple):
    id: str
    aliases: tuple[str, ...]
    category: str
    evidence: str
    ruling: str | None
    reason: str | None


class Result(NamedTuple):
    round: int
    revision: str
    name: str
    outcome: str
    evidence: str


class Challenge(NamedTuple):
    id: str
    round: int
    reason: str
    prior_diagnosis: str
    revised_diagnosis: str
    revised_approach: str
    decision: str
    decision_reason: str


class Recovery(NamedTuple):
    id: str
    round: int
    status: str
    attempts: int
    evidence: str
    reason: str


class ReviewRound(NamedTuple):
    review_id: str
    index: int
    revision: str
    prior_revision: str | None
    previous_verdict: str | None
    comparison: str
    verdict: str
    candidates: tuple[Candidate, ...]
    attempted: tuple[str, ...]
    repairs: dict[str, str]
    closed: tuple[str, ...]
    remaining: tuple[str, ...]
    specialists: tuple[Result, ...]
    checks: tuple[Result, ...]
    challenges: tuple[Challenge, ...]
    recoveries: tuple[Recovery, ...]


class History(NamedTuple):
    assignment: Assignment
    rounds: tuple[ReviewRound, ...]
    legacy_attempts: tuple[dict, ...]
    unresolved_legacy_ids: tuple[str, ...]
    rounds_spent: int
    canonical_ids: dict[str, str]


def validate_history(record: object, *, expected_assignment: dict, actual_revision: str) -> History | None:
    return None

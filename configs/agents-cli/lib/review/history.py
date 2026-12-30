from __future__ import annotations

from collections.abc import Iterator, Mapping
from dataclasses import dataclass, replace
from enum import Enum
import json
import re
from types import MappingProxyType
from typing import NamedTuple

from .review_inputs import (
    Assignment, Candidate, Focus, InvalidHistory, is_blocker as is_blocker,
    _BLOCKING_CATEGORIES, _CONFIRMED, _assignment, _candidates, _choice, _focus,
    _ids, _items, _key, _known_id, _known_ids, _names, _object, _require,
    _retains_focus, _text, _unique,
)


def _unique_object(pairs: list[tuple[str, object]]) -> dict:
    fields = {}
    for key, value in pairs:
        if key in fields:
            raise InvalidHistory(f"Duplicate JSON key {key}")
        fields[key] = value
    return fields


def parse_json(text: str) -> dict:
    return _object(json.loads(text, object_pairs_hook=_unique_object), "review input")


def _legacy_head(value):
    head = _text(value, "legacy head")
    if not re.fullmatch(r"[0-9a-f]{40}", head):
        raise InvalidHistory(f"Legacy head {head!r} must contain 40 lowercase hexadecimal digits")
    return head


def _legacy(data, canonical):
    attempts = _items(data.get("legacy_attempts", []), "legacy_attempts")
    unresolved = {}
    closures: dict[str, int] = {}
    for value in attempts:
        attempt = _object(value, "legacy attempt")
        _require(attempt, "result", "fail")
        if "review" not in attempt:
            _text(attempt.get("signature"), "legacy failure signature")
            continue
        review = _object(attempt["review"], "legacy review")
        head = _legacy_head(review.get("head"))
        opened = _ids(review, "open", canonical)
        resolved = _ids(review, "resolved", canonical)
        if not opened:
            raise InvalidHistory(f"Legacy failure at {head} requires open defects")
        for key in resolved:
            if key in opened or key not in unresolved or unresolved[key] == head:
                raise InvalidHistory(f"{key} requires a verified closure on a different revision")
            del unresolved[key]
            closures[key] = closures.get(key, 0) + 1
        for key in opened:
            canonical[key] = key
            unresolved[key] = head
    return tuple(_frozen_mapping(attempt) for attempt in attempts), tuple(unresolved), MappingProxyType(closures)


class _FrozenList(tuple):
    def __eq__(self, other):
        if isinstance(other, list):
            return tuple(self) == tuple(other)
        return super().__eq__(other)


def _frozen_mapping(value: dict) -> Mapping:
    return MappingProxyType({key: _frozen(item) for key, item in value.items()})


def _frozen(value):
    if isinstance(value, dict):
        return _frozen_mapping(value)
    if isinstance(value, list):
        return _FrozenList(_frozen(item) for item in value)
    return value


def _repairs(data, attempted, canonical):
    repairs = {}
    for name, evidence in _object(data.get("repairs"), "repairs").items():
        key = _key(name)
        identity = canonical.get(key, key)
        if identity in repairs or identity not in attempted:
            raise InvalidHistory(f"{identity} needs exactly one attempted repair")
        repairs[identity] = _text(evidence, f"{identity} repair")
    for identity in attempted:
        if identity not in repairs:
            raise InvalidHistory(f"Missing repair for {identity}")
    return MappingProxyType(repairs)


class _Outcome(str, Enum):
    PASS = "pass"
    FAIL = "fail"
    PENDING = "pending"
    BLOCKED = "blocked"
    BASELINE = "baseline"


_FINDING_IDS = "finding_ids"
_OUTCOMES = tuple(entry.value for entry in _Outcome)
_VERDICTS = (_Outcome.PENDING, _Outcome.PASS, _Outcome.FAIL, _Outcome.BLOCKED)


class Result(NamedTuple):
    round: int
    revision: str
    name: str
    outcome: str
    evidence: str
    finding_ids: tuple[str, ...] = ()


def _failure_findings(item, *, canonical, verdict, outcome) -> tuple[str, ...]:
    if _FINDING_IDS not in item:
        return ()
    can_cite_findings = canonical is not None and verdict == _Outcome.FAIL and outcome == _Outcome.FAIL
    if not can_cite_findings:
        raise InvalidHistory("Only failed checks in a failed round can cite findings")
    ids = _known_ids(item, field=_FINDING_IDS, canonical=canonical)
    if not ids:
        raise InvalidHistory("A failed check must cite at least one finding when attributed")
    return ids


def _results(data, field, required, *, canonical=None):
    results = {}
    for value in _items(data.get(field), field):
        item = _object(value, field)
        _require(item, "revision", data["revision"])
        _require(item, "round", data["index"])
        name = _choice(item.get("name"), field, required)
        outcome = _choice(item.get("outcome"), f"{name} outcome", _OUTCOMES)
        result = Result(
            item["round"], item["revision"], name, outcome,
            _text(item.get("evidence"), f"{name} evidence"),
            _failure_findings(item, canonical=canonical, verdict=data["verdict"], outcome=outcome),
        )
        if name in results and result != results[name]:
            raise InvalidHistory(f"Conflicting {field} for {name}")
        results[name] = result
    return tuple(results.values())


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
    revision: str | None = None
    investigator: str | None = None
    cause: str | None = None
    causal_evidence: str | None = None
    approach: str | None = None
    confirmation: Mapping[str, str] | None = None
    authorized: bool | None = None
    repair_reserved: bool | None = None

    def has_progress(self) -> bool:
        return any(value is not None for value in (
            self.investigator, self.cause, self.causal_evidence, self.approach,
            self.confirmation, self.authorized, self.repair_reserved,
        ))


@dataclass(frozen=True)
class ReviewRound:
    review_id: str
    index: int
    revision: str
    prior_revision: str | None
    previous_verdict: str | None
    comparison: str
    verdict: str
    candidates: tuple[Candidate, ...]
    attempted: tuple[str, ...]
    repairs: Mapping[str, str]
    closed: tuple[str, ...]
    remaining: tuple[str, ...]
    specialists: tuple[Result, ...]
    checks: tuple[Result, ...]
    challenges: tuple[Challenge, ...]
    recoveries: tuple[Recovery, ...]
    focus: Focus | None
    full_review: bool

    def needs_judgment(self, claim: Candidate, *, previous: Candidate | None) -> bool:
        if self.full_review:
            return True
        if claim.category not in _BLOCKING_CATEGORIES or claim.severity != "Important":
            return False
        if previous is None or previous.evidence.split() != claim.evidence.split():
            return True
        return self.focus is not None and claim.id in self.focus.disputes

    def outstanding_results(self, assignment: Assignment) -> tuple[tuple[str, ...], tuple[str, ...]]:
        completed = {check.name for check in self.checks if check.outcome == _Outcome.PASS or check.finding_ids}
        allowed = (_Outcome.PASS, _Outcome.FAIL) if self.verdict == _Outcome.FAIL else (_Outcome.PASS,)
        finished = {entry.name for entry in self.specialists if entry.outcome in allowed}
        checks = tuple(name for name in assignment.checks if name not in completed)
        reviewers = tuple(name for name in assignment.reviewers if name not in finished)
        return checks, reviewers


def _confirmation(value: object, *, defect_id: str) -> Mapping[str, str]:
    field = f"{defect_id} confirmation"
    data = _object(value, field)
    required = ("name", "revision", "cause", "evidence")
    if data.keys() != set(required):
        raise InvalidHistory(f"{field} requires {required}")
    return MappingProxyType({name: _text(data[name], f"{field} {name}") for name in required})


def _record_field(value: object, *, name: str, defect_id: str):
    field = f"{defect_id} {name}"
    if name == "attempts":
        if type(value) is not int or value < 0:
            raise InvalidHistory(f"{field} must be a nonnegative integer")
    elif name == "decision":
        return _choice(value, field, ("accepted", "rejected", "pending"))
    elif name == "status":
        return _choice(value, field, ("open", "pending"))
    elif name in ("authorized", "repair_reserved"):
        if type(value) is not bool:
            raise InvalidHistory(f"{field} must be a boolean")
    elif name == "confirmation":
        return _confirmation(value, defect_id=defect_id)
    elif name != "round":
        return _text(value, field)
    return value


def _round_records(data, field, record_type, canonical):
    records = []
    for value in _items(data.get(field), field):
        item = _object(value, field)
        _require(item, "round", data["index"])
        key = _key(item.get("id"))
        fields = dict(item, id=_known_id(key, field, canonical))
        required = set(record_type._fields) - record_type._field_defaults.keys()
        if not required <= fields.keys() <= set(record_type._fields):
            raise InvalidHistory(f"{field} for {key} requires {sorted(required)} and allows {record_type._fields}")
        validated = {
            name: _record_field(value, name=name, defect_id=fields["id"]) for name, value in fields.items()
        }
        records.append(record_type(**validated))
    _unique([entry.id for entry in records], field)
    return tuple(records)


def _reuse_specialist_passes(*, current: ReviewRound, previous: ReviewRound | None) -> ReviewRound:
    focus = current.focus
    if not focus or not focus.unchanged_inputs:
        return current
    if previous is None or current.full_review or current.comparison != "delta":
        raise InvalidHistory("unchanged_inputs requires a delta with unchanged scope and criteria")
    excluded = set(focus.affected_reviewers)
    excluded.update(result.name for result in current.specialists)
    passes = {result.name: result for result in previous.specialists if result.outcome == _Outcome.PASS}
    reused = []
    for name in focus.unchanged_inputs:
        if name.strip().casefold() == "harness-reviewer" or name in excluded:
            raise InvalidHistory(f"unchanged_inputs cannot skip required or submitted specialist {name}")
        if name not in passes:
            raise InvalidHistory(f"unchanged_inputs requires a previous pass for {name}")
        reused.append(passes[name])
    return replace(current, specialists=current.specialists + tuple(reused))


def _review_round(data, assignment, canonical, *, prior, full_review):
    _require(data, "review_id", assignment.review_id)
    attempted = _known_ids(data, field="attempted", canonical=canonical)
    closed = _known_ids(data, field="closed", canonical=canonical)
    candidates = _candidates(data, canonical)
    remaining = _known_ids(data, field="remaining", canonical=canonical)
    overlap = set(closed).intersection(remaining)
    if overlap:
        raise InvalidHistory(f"Defects both closed and remaining: {sorted(overlap)}")
    current = ReviewRound(
        review_id=data["review_id"], index=data["index"],
        revision=_text(data.get("revision"), "revision"),
        prior_revision=data["prior_revision"], previous_verdict=data["previous_verdict"],
        comparison=_choice(data.get("comparison"), "comparison", ("full", "delta")),
        verdict=_choice(data.get("verdict"), "verdict", _VERDICTS),
        candidates=candidates, attempted=attempted, repairs=_repairs(data, attempted, canonical),
        closed=closed, remaining=remaining,
        specialists=_results(data, "specialists", assignment.reviewers),
        checks=_results(data, "checks", assignment.checks, canonical=canonical),
        challenges=_round_records(data, "challenges", Challenge, canonical),
        recoveries=_round_records(data, "recoveries", Recovery, canonical),
        focus=_focus(data=data, assignment=assignment, prior=prior), full_review=full_review,
    )
    if current.focus is None:
        return current
    for claim in candidates:
        if claim.ruling == _CONFIRMED and not current.needs_judgment(claim, previous=prior.get(claim.id)):
            raise InvalidHistory(f"{claim.submitted_id} requires new evidence or a dispute and severity Important")
    return current


class History(NamedTuple):
    assignment: Assignment
    rounds: tuple[ReviewRound, ...]
    legacy_attempts: tuple[Mapping, ...]
    unresolved_legacy_ids: tuple[str, ...]
    rounds_spent: int
    canonical_ids: Mapping[str, str]
    legacy_closures: Mapping[str, int]


def same_json(*, saved: dict | None, proposed: dict | None) -> bool:
    return json.dumps(saved, sort_keys=True) == json.dumps(proposed, sort_keys=True)


def distinct_rounds(data: dict) -> Iterator[dict]:
    previous = None
    for value in _items(data.get("rounds"), "rounds"):
        item = _object(value, "round")
        index = item.get("index")
        if type(index) is not int:
            raise InvalidHistory(f"Round index must be an integer, received {index!r}")
        if previous is not None and index == previous["index"]:
            if not same_json(saved=previous, proposed=item):
                raise InvalidHistory(f"Conflicting duplicate round index {index}")
            continue
        yield item
        previous = item


def _retains_recovery(*, saved: dict, proposed: dict) -> bool:
    evidence = dict(saved)
    if saved["status"] == "pending":
        evidence.pop("status")
    if saved.get("repair_reserved") is False and proposed.get("repair_reserved") is True:
        evidence.pop("repair_reserved")
    return evidence.items() <= proposed.items()


def _retains_item(*, field: str, item, after: dict) -> bool:
    entries = after[field]
    if item in entries:
        return True
    if field == "candidates" and not item.get("ruling"):
        mutable = ("ruling", "reason")
    elif field in ("checks", "specialists") and item["outcome"] == "pending":
        mutable = ("outcome", "evidence")
    elif field == "challenges" and item["decision"] == "pending":
        mutable = ("decision", "decision_reason", "revised_diagnosis", "revised_approach")
    elif field == "recoveries":
        return any(_retains_recovery(saved=item, proposed=entry) for entry in entries)
    else:
        return False
    evidence = {key: value for key, value in item.items() if key not in mutable}
    return any(evidence.items() <= entry.items() for entry in entries)


def _require_saved_evidence(*, before: dict, after: dict, prior_remaining: tuple[str, ...], current: ReviewRound) -> None:
    pending = before["verdict"] == "pending"
    additions = {"challenges", "recoveries"}
    if pending:
        additions.update(("candidates", "checks", "specialists", "remaining", "closed", "verdict"))
        if _retains_focus(before=before, after=after):
            additions.add("focus")
    for field, value in before.items():
        if field not in additions and after.get(field) != value:
            raise InvalidHistory(f"Round {before['index']} changed {field}")
    repaired = set(current.closed).intersection(current.attempted)
    if set(prior_remaining).difference(current.remaining, repaired):
        raise InvalidHistory(f"Round {before['index']} lost evidence in remaining")
    for field in additions - {"verdict", "remaining", "focus"}:
        for item in before[field]:
            if not _retains_item(field=field, item=item, after=after):
                raise InvalidHistory(f"Round {before['index']} lost evidence in {field}")


def _require_follow_up_focus(current: ReviewRound, *, saved: tuple[Candidate, ...]) -> None:
    if current.full_review or current.focus is not None:
        return
    for claim in current.candidates:
        if claim.ruling == _CONFIRMED and claim.severity is not None and claim not in saved:
            raise InvalidHistory(f"{claim.submitted_id} requires focus to confirm severity Important")


def require_continuity(*, previous: dict, history: dict, saved: History, proposed: History) -> None:
    assignment = previous["assignment"]
    for field in ("review_id", "base", "mode"):
        if assignment[field] != history["assignment"][field]:
            raise InvalidHistory(f"Review assignment changed {field}")
    prior = list(distinct_rounds(previous))
    rounds = list(distinct_rounds(history))
    if len(rounds) < len(prior):
        raise InvalidHistory("Earlier rounds must match the saved review")
    if prior:
        last = len(prior) - 1
        if rounds[:last] != prior[:last]:
            raise InvalidHistory("Earlier rounds must match the saved review")
        _require_saved_evidence(before=prior[last], after=rounds[last],
                                prior_remaining=saved.rounds[last].remaining, current=proposed.rounds[last])
        _require_follow_up_focus(proposed.rounds[last], saved=saved.rounds[last].candidates)
    for current in proposed.rounds[len(prior):]:
        _require_follow_up_focus(current, saved=())


def _ordered_rounds(data, assignment, canonical):
    rounds = []
    previous = None
    prior = {}
    previous_coverage = None
    for index, item in enumerate(distinct_rounds(data), start=1):
        _require(item, "index", index)
        _require(item, "prior_revision", previous.revision if previous else None)
        _require(item, "previous_verdict", previous.verdict if previous else None)
        if previous and previous.verdict == "pending":
            raise InvalidHistory(f"Round {previous.index} still has a pending verdict")
        coverage = (item.get("scope"), item.get("criteria"))
        current = _review_round(item, assignment, canonical, prior=prior, full_review=coverage != previous_coverage)
        previous = _reuse_specialist_passes(current=current, previous=previous)
        previous_coverage = coverage
        prior.update((claim.id, claim) for claim in previous.candidates if claim.ruling)
        rounds.append(previous)
    if previous and previous.revision != assignment.revision:
        raise InvalidHistory(f"Round {previous.index} revision must match {assignment.revision}")
    return tuple(rounds)


def validate_history(record: object, *, expected_assignment: dict | None, actual_revision: str | None) -> History:
    data = _object(record, "history")
    assignment = _assignment(data.get("assignment"))
    expected = _assignment(expected_assignment)
    for field, value in expected._asdict().items():
        _require(assignment._asdict(), field, value)
    _require(data["assignment"], "revision", actual_revision)
    canonical = {}
    legacy, unresolved, closures = _legacy(data, canonical)
    rounds = _ordered_rounds(data, assignment, canonical)
    if any(check.finding_ids for current in rounds for check in current.checks):
        _validate_failure_links(data, rounds, legacy_count=len(legacy))
    return History(assignment, rounds, legacy, unresolved, len(legacy) + len(rounds), MappingProxyType(canonical), closures)


def _validate_rulings(data: dict, current: ReviewRound) -> None:
    for item, candidate in zip(data["candidates"], current.candidates):
        if candidate.ruling is None:
            if current.verdict != "pending":
                raise InvalidHistory(f"Missing ruling for {candidate.submitted_id}")
            continue
        _require(item, "ruling_id", candidate.submitted_id)
        _require(item, "ruling_revision", current.revision)
        _require(item, "ruling_round", current.index)


def _validate_failure_links(data: dict, rounds: tuple[ReviewRound, ...], *, legacy_count: int) -> None:
    confirmed = set()
    for item, current in zip(distinct_rounds(data), rounds):
        _validate_rulings(item, current)
        confirmed.intersection_update(current.remaining)
        confirmed.difference_update(candidate.id for candidate in current.candidates)
        repeated = confirmed.intersection(current.attempted)
        fresh = {
            candidate.id for candidate in current.candidates
            if is_blocker(candidate, round_number=legacy_count + current.index)
        }
        fresh.intersection_update(current.remaining)
        confirmed.update(fresh)
        for check in current.checks:
            unexplained = set(check.finding_ids).difference(fresh, repeated)
            if unexplained:
                raise InvalidHistory(f"{check.name} requires confirmed open blockers for {sorted(unexplained)}")


def _validate_prior_results(current: ReviewRound, assignment: Assignment) -> None:
    checks, reviewers = current.outstanding_results(assignment)
    if checks:
        raise InvalidHistory(f"Round {current.index} requires passing checks for {checks}")
    if reviewers:
        raise InvalidHistory(f"Round {current.index} requires completed specialists for {reviewers}")
    if current.verdict != "fail":
        raise InvalidHistory(f"Round {current.index} requires a failed verdict before another review")


def _validate_coverage(record: dict, history: History) -> None:
    assignment = history.assignment
    outstanding = history.unresolved_legacy_ids
    for data, current in zip(distinct_rounds(record), history.rounds):
        _text(data.get("scope"), "scope")
        _names(data, "criteria")
        if current.index == len(history.rounds):
            _require(data, "scope", assignment.scope)
            _require(data, "criteria", list(assignment.criteria))
        if current.full_review and current.comparison != "full":
            raise InvalidHistory(f"Round {current.index} requires a full assessment of scope and criteria")
        _validate_rulings(data, current)
        omitted = set(outstanding).difference(current.remaining, current.closed)
        if omitted and current.verdict != "pending":
            raise InvalidHistory(f"Round {current.index} lacks outcomes for {sorted(omitted)}")
        if current.index < len(history.rounds):
            _validate_prior_results(current, assignment)
        outstanding = current.remaining


def validate_record(record: dict, *, expected_assignment: dict | None, actual_revision: str | None) -> History:
    history = validate_history(record, expected_assignment=expected_assignment, actual_revision=actual_revision)
    _validate_coverage(record, history)
    return history

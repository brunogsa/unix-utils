from __future__ import annotations

from collections.abc import Mapping
from types import MappingProxyType
from typing import NamedTuple


class InvalidHistory(ValueError):
    pass


def _object(value, field):
    if not isinstance(value, dict):
        raise InvalidHistory(f"{field} requires an object")
    return value


def _items(value, field):
    if not isinstance(value, list):
        raise InvalidHistory(f"{field} requires a list")
    return value


def _text(value: object, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise InvalidHistory(f"{field} cannot be blank")
    return value


def _choice(value: object, field: str, choices: tuple[str, ...]) -> str:
    if not isinstance(value, str) or value not in choices:
        raise InvalidHistory(f"Unknown {field} {value!r}, expected one of {choices}")
    return value


def _unique(values, field):
    seen = set()
    for value in values:
        if value in seen:
            raise InvalidHistory(f"Duplicate {field} {value}")
        seen.add(value)
    return tuple(values)


def _names(data, field):
    values = _items(data.get(field), field)
    if not values:
        raise InvalidHistory(f"{field} must have at least one entry")
    return _unique([_text(value, field) for value in values], field)


def _key(value):
    return _text(value, "defect ID").strip().casefold()


def _ids(data, field, canonical):
    values = _items(data.get(field), field)
    keys = [_key(value) for value in values]
    return _unique([canonical.get(key, key) for key in keys], field)


def _known_id(key, field, canonical):
    if key not in canonical:
        raise InvalidHistory(f"{field} requires a registered defect for {key}")
    return canonical[key]


def _known_ids(data, *, field, canonical):
    values = _items(data.get(field), field)
    return _unique([_known_id(_key(value), field, canonical) for value in values], field)


def _register_aliases(canonical, key, aliases):
    names = _unique([key, *aliases], "alias")
    identity = canonical.get(key, key)
    for name in aliases:
        if name in canonical and canonical[name] != identity:
            raise InvalidHistory(f"Alias {name} already belongs to {canonical[name]}")
    canonical.update(dict.fromkeys(names, identity))
    return identity


class Assignment(NamedTuple):
    review_id: str
    scope: str
    criteria: tuple[str, ...]
    reviewers: tuple[str, ...]
    checks: tuple[str, ...]
    mode: str
    revision: str
    base: str


def _assignment(value):
    data = _object(value, "assignment")
    return Assignment(
        review_id=_text(data.get("review_id"), "review_id"),
        scope=_text(data.get("scope"), "scope"),
        criteria=_names(data, "criteria"),
        reviewers=_names(data, "reviewers"),
        checks=_names(data, "checks"),
        mode=_choice(data.get("mode"), "mode", ("single", "automatic")),
        revision=_text(data.get("revision"), "revision"),
        base=_text(data.get("base"), "base"),
    )


class Candidate(NamedTuple):
    id: str
    submitted_id: str
    aliases: tuple[str, ...]
    category: str
    evidence: str
    ruling: str | None
    reason: str | None
    severity: str | None


_CONFIRMED = "confirmed"
_BLOCKING_CATEGORIES = ("regression", "requirement", "safety")
_CATEGORIES = (*_BLOCKING_CATEGORIES, "suggestion", "unrelated")


def is_blocker(candidate: Candidate, *, round_number: int) -> bool:
    if candidate.ruling != _CONFIRMED:
        return False
    return candidate.category in _BLOCKING_CATEGORIES or (round_number == 1 and candidate.category == "unrelated")


def _candidates(data, canonical):
    candidates = []
    for value in _items(data.get("candidates"), "candidates"):
        item = _object(value, "candidate")
        submitted_id = _text(item.get("id"), "defect ID")
        key = _key(submitted_id)
        aliases = _ids(item, "aliases", {})
        identity = _register_aliases(canonical, key, aliases)
        ruling = item.get("ruling")
        reason = item.get("reason")
        if ruling is not None or reason is not None:
            _choice(ruling, f"{key} ruling", (_CONFIRMED, "rejected", "duplicate"))
            _text(reason, f"{key} reason")
        candidates.append(Candidate(
            identity, submitted_id, aliases, _choice(item.get("category"), f"{key} category", _CATEGORIES),
            _text(item.get("evidence"), f"{key} evidence"), ruling, reason, item.get("severity"),
        ))
    _unique([candidate.id for candidate in candidates], "candidate")
    return tuple(candidates)


def _require(data, field, expected):
    if field not in data or type(data[field]) is not type(expected) or data[field] != expected:
        raise InvalidHistory(f"{field} must equal {expected!r}, received {data.get(field)!r}")


class Focus(NamedTuple):
    changed_paths: tuple[str, ...]
    affected_reviewers: tuple[str, ...]
    applied_advisories: tuple[str, ...]
    disputes: Mapping[str, str]
    unchanged_inputs: Mapping[str, str]


def _validate_advisory_evidence(*, data, applied) -> None:
    if "advisory_evidence" not in data and (not applied or data["verdict"] not in ("pass", "fail")):
        return
    evidence = _object(data.get("advisory_evidence"), "advisory_evidence")
    if set(evidence) != set(applied):
        raise InvalidHistory("advisory_evidence must cover every applied advisory exactly once")
    for key, value in evidence.items():
        item = _object(value, f"advisory_evidence for {key}")
        _require(item, "round", data["index"])
        _require(item, "revision", data["revision"])
        _text(item.get("evidence"), f"advisory_evidence for {key}")


def _focus(*, data, assignment, prior: Mapping[str, Candidate]) -> Focus | None:
    if "focus" not in data:
        return None
    focus = _object(data["focus"], "focus")
    paths = _items(focus.get("changed_paths"), "changed_paths")
    reviewers = _items(focus.get("affected_reviewers"), "affected_reviewers")
    applied = _ids(focus, "applied_advisories", {})
    disputes = _object(focus.get("disputes"), "disputes")
    unchanged = _object(focus.get("unchanged_inputs", {}), "unchanged_inputs")
    for name, reason in unchanged.items():
        _choice(name, "unchanged_inputs", assignment.reviewers)
        _text(reason, f"unchanged_inputs for {name}")
    for key in applied:
        suggestion = prior.get(key)
        if not suggestion or suggestion.category != "suggestion" or suggestion.ruling != _CONFIRMED:
            raise InvalidHistory(f"applied_advisories requires a confirmed suggestion for {key}")
    for key, reason in disputes.items():
        if key not in prior:
            raise InvalidHistory(f"disputes requires a previous judgment for {key}")
        _text(reason, "disputes")
    _validate_advisory_evidence(data=data, applied=applied)
    return Focus(
        _unique([_text(path, "changed_paths") for path in paths], "changed_paths"),
        _unique([_choice(name, "affected_reviewers", assignment.reviewers) for name in reviewers], "affected_reviewers"),
        applied, MappingProxyType(disputes.copy()), MappingProxyType(unchanged.copy()),
    )


def _retains_focus(*, before: dict, after: dict) -> bool:
    if "focus" not in before or "focus" not in after:
        return False
    saved = before["focus"]
    proposed = after["focus"]
    return (saved["disputes"].items() <= proposed["disputes"].items()
            and dict(saved, disputes=proposed["disputes"]) == proposed)

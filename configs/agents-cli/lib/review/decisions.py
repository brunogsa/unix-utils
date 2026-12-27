from collections.abc import Mapping
from enum import Enum
from typing import NamedTuple

from .history import Challenge, History, ReviewRound


class Decision(NamedTuple):
    round: int
    result: str
    open_ids: tuple[str, ...]
    closed_ids: tuple[str, ...]
    stalls: Mapping[str, int]
    recurrences: Mapping[str, int]
    actions: Mapping[str, str]
    reasons: tuple[str, ...]
    pending_checks: tuple[str, ...]
    pending_work: tuple[str, ...]
    can_review: bool


class _Action(str, Enum):
    REPAIR = "repair"
    CHALLENGE = "challenge"
    RECOVERY = "recovery"


_MAX_ROUNDS = 8
_CHALLENGE_AT = 2
_RECOVER_AT = 3


class _Defect(NamedTuple):
    closed: bool = False
    stalls: int = 0
    recurrences: int = 0
    last_repair: str = ""
    accepted_approach: str | None = None

    def action(self) -> _Action:
        if self.stalls >= _RECOVER_AT:
            return _Action.RECOVERY
        if self.stalls == _CHALLENGE_AT and not self.accepted_approach:
            return _Action.CHALLENGE
        return _Action.REPAIR

    def reassess(self, challenge: Challenge) -> "_Defect":
        if self.closed or self.stalls != _CHALLENGE_AT:
            return self
        has_revision = (
            challenge.decision == "accepted"
            and challenge.revised_diagnosis.strip() != challenge.prior_diagnosis.strip()
            and challenge.revised_approach.strip() != self.last_repair.strip()
        )
        return self._replace(accepted_approach=challenge.revised_approach if has_revision else None)

    def reopen(self) -> "_Defect":
        if not self.closed:
            return self
        return _Defect(stalls=self.stalls + 1, recurrences=self.recurrences + 1)

    def after_repair(self, verified: bool) -> "_Defect":
        if verified:
            return _Defect(closed=True, stalls=self.stalls if self.recurrences else 0, recurrences=self.recurrences)
        return self._replace(stalls=self.stalls + 1, accepted_approach=None)


def _review_repairs(*, defects: dict[str, _Defect], current: ReviewRound) -> list[str]:
    reasons = []
    for key in current.attempted:
        defect = defects.get(key)
        if defect is None or defect.closed:
            reasons.append(f"{key} requires an open defect before repair")
            continue
        repair = current.repairs[key]
        if defect.action() != _Action.REPAIR:
            reasons.append(f"{key} requires {defect.action().value} before further repairs")
            continue
        if defect.accepted_approach and repair != defect.accepted_approach:
            reasons.append(f"{key} requires the accepted repair approach")
            continue
        defects[key] = defect.after_repair(key in current.closed)._replace(last_repair=repair)
    return reasons


def _replay(history: History) -> tuple[dict[str, _Defect], tuple[str, ...]]:
    reasons = []
    defects = {key: _Defect() for key in history.unresolved_legacy_ids}
    for current in history.rounds[:max(0, _limit(history) - len(history.legacy_attempts))]:
        if current.verdict == "pending":
            break
        reasons.extend(_review_repairs(defects=defects, current=current))
        for candidate in current.candidates:
            if candidate.ruling == "confirmed":
                defects[candidate.id] = defects.get(candidate.id, _Defect()).reopen()
        for challenge in current.challenges:
            if challenge.id in defects:
                defects[challenge.id] = defects[challenge.id].reassess(challenge)
    return defects, tuple(reasons)


def _limit(history: History) -> int:
    return 1 if history.assignment.mode == "single" else _MAX_ROUNDS


def _outcome(*, history: History, open_ids: tuple[str, ...], reasons: tuple[str, ...]) -> str:
    if history.rounds_spent > _limit(history) or reasons:
        return "blocked"
    if not history.rounds:
        return "pending"
    verdict = history.rounds[-1].verdict
    if open_ids and verdict == "pass":
        return "blocked"
    if history.rounds_spent == _MAX_ROUNDS and verdict == "fail":
        return "blocked"
    return verdict


def _missing_checks(history: History) -> tuple[str, ...]:
    checks = history.rounds[-1].checks if history.rounds else ()
    finished = {check.name for check in checks if check.outcome != "pending"}
    return tuple(name for name in history.assignment.checks if name not in finished)


def decide(history: History) -> Decision:
    defects, reasons = _replay(history)
    open_ids = tuple(key for key, defect in defects.items() if not defect.closed)
    closed_ids = tuple(key for key, defect in defects.items() if defect.closed)
    result = _outcome(history=history, open_ids=open_ids, reasons=reasons)
    has_allowance = history.rounds_spent < _limit(history)
    can_review = has_allowance and (not history.rounds or result == "fail")
    actions = {key: defects[key].action().value for key in open_ids} if can_review else {}
    pending_checks = _missing_checks(history)
    if history.rounds_spent > _limit(history):
        reasons += (f"Review exceeds the {_limit(history)} round allowance",)
    elif result == "blocked" and not has_allowance:
        reasons += ("The review allowance is exhausted",)
    return Decision(
        round=history.rounds_spent,
        result=result,
        open_ids=open_ids,
        closed_ids=closed_ids,
        stalls={key: defect.stalls for key, defect in defects.items()},
        recurrences={key: defect.recurrences for key, defect in defects.items()},
        actions=actions,
        reasons=reasons,
        pending_checks=pending_checks,
        pending_work=open_ids + pending_checks,
        can_review=can_review,
    )

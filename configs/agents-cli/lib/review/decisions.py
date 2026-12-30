from collections.abc import Mapping
from enum import Enum
from typing import NamedTuple

from .history import Challenge, History, Recovery, ReviewRound, is_blocker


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


def dispatch(*, history: History, decision: Decision) -> dict:
    current = history.rounds[-1]
    focus = current.focus
    reviewers = dict.fromkeys(history.assignment.reviewers, "full")
    changed_paths = focus.changed_paths if focus else ()
    if not current.full_review:
        affected = focus.affected_reviewers if focus else history.assignment.reviewers
        reviewers = {name: "delta" if name in affected else "confirm" for name in reviewers}
        if focus is None:
            changed_paths = None
        else:
            reviewers.update(dict.fromkeys(focus.unchanged_inputs, "skip"))
    prior = {claim.id: claim for review in history.rounds[:-1] for claim in review.candidates}
    return {
        "assignment": history.assignment._asdict(),
        "prior_revision": current.prior_revision,
        "changed_paths": changed_paths,
        "open_ids": decision.open_ids,
        "selected_ids": current.attempted + (focus.applied_advisories if focus else ()),
        "reviewers": reviewers,
        "judge_ids": [
            claim.submitted_id for claim in current.candidates
            if not claim.ruling and current.needs_judgment(claim, previous=prior.get(claim.id))
        ],
    }


class _Action(str, Enum):
    REPAIR = "repair"
    CHALLENGE = "challenge"
    RECOVERY = "recovery"
    INVESTIGATE = "investigate"
    RESERVE_REPAIR = "reserve_repair"


_MAX_ROUNDS = 8
_CHALLENGE_AT = 2
_RECOVER_AT = 3


class _Defect(NamedTuple):
    closed: bool = False
    stalls: int = 0
    recurrences: int = 0
    last_repair: str = ""
    accepted_approach: str | None = None
    recovery: Recovery | None = None

    def action(self, history: History | None = None) -> _Action:
        if self.recovery:
            return self.recovery_action(history)
        if self.stalls >= _RECOVER_AT:
            return _Action.RECOVERY
        if self.stalls == _CHALLENGE_AT and not self.accepted_approach:
            return _Action.CHALLENGE
        return _Action.REPAIR

    def original_recovery(self, current: ReviewRound | None) -> Recovery | None:
        entry = self.recovery
        if current is None or entry is None:
            return None
        is_original = (
            entry.status == "open" and entry.revision == current.revision and entry.round == current.index
            and entry.attempts == self.stalls == _RECOVER_AT and entry.id in current.attempted
        )
        return entry if is_original else None

    def recovery_action(self, history: History | None) -> _Action:
        if not history or not history.rounds:
            return _Action.RECOVERY
        entry = self.original_recovery(history.rounds[-1])
        if entry is None:
            return _Action.RECOVERY
        if not entry.has_progress():
            return _Action.INVESTIGATE
        if entry.repair_reserved is False and _confirmed_repair(entry, history=history):
            return _Action.RESERVE_REPAIR
        return _Action.RECOVERY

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
        return self._replace(closed=False, stalls=self.stalls + 1, recurrences=self.recurrences + 1)

    def after_repair(self, verified: bool) -> "_Defect":
        if verified:
            return _Defect(closed=True, stalls=self.stalls if self.recurrences else 0,
                           recurrences=self.recurrences, recovery=self.recovery)
        return self._replace(stalls=self.stalls + 1, accepted_approach=None)


def _reserved_repair_matches(*, defect: _Defect, current: ReviewRound, history: History) -> bool:
    entry = defect.recovery
    if entry is None or entry.round + 1 != current.index:
        return False
    stalled = history.rounds[entry.round - 1]
    return (
        defect.original_recovery(stalled) is not None and entry.repair_reserved is True
        and _confirmed_repair(entry, history=history)
        and current.revision != stalled.revision and current.repairs[entry.id] == entry.approach
    )


def _verified_closure(current: ReviewRound, *, history: History, entry: Recovery) -> bool:
    checks, reviewers = current.outstanding_results(history.assignment)
    if checks or reviewers or current.verdict not in ("pass", "fail") or not entry.investigator:
        return False
    return independent_investigator(name=entry.investigator, stalled=current)


def _repair_objection(*, defect: _Defect, key: str, current: ReviewRound, history: History) -> str | None:
    if defect.recovery:
        if not _reserved_repair_matches(defect=defect, current=current, history=history):
            return f"{key} requires the reserved approach in the next round on a changed revision"
        if key in current.closed and not _verified_closure(current, history=history, entry=defect.recovery):
            return f"{key} requires independent verification of the reserved repair"
    elif defect.action() != _Action.REPAIR:
        return f"{key} requires {defect.action().value} before further repairs"
    elif defect.accepted_approach and current.repairs[key] != defect.accepted_approach:
        return f"{key} requires the accepted repair approach"
    return None


def _review_repairs(*, defects: dict[str, _Defect], current: ReviewRound, history: History) -> list[str]:
    reasons = []
    for key in current.attempted:
        defect = defects.get(key)
        if defect is None or defect.closed:
            reasons.append(f"{key} requires an open defect before repair")
            continue
        objection = _repair_objection(defect=defect, key=key, current=current, history=history)
        if objection:
            reasons.append(objection)
            continue
        if current.verdict != "pending":
            defects[key] = defect.after_repair(key in current.closed)._replace(last_repair=current.repairs[key])
    return reasons


def _review_findings(defects: dict[str, _Defect], current: ReviewRound, *, round_number: int) -> None:
    for candidate in current.candidates:
        if is_blocker(candidate, round_number=round_number):
            defects[candidate.id] = defects.get(candidate.id, _Defect()).reopen()
    for challenge in current.challenges:
        if challenge.id in defects:
            defects[challenge.id] = defects[challenge.id].reassess(challenge)


def independent_investigator(*, name: str, stalled: ReviewRound) -> bool:
    identity = name.strip().casefold()
    return all(specialist.name.strip().casefold() != identity for specialist in stalled.specialists)


def _reuses_challenge(*, key: str, cause: str, approach: str, current: ReviewRound) -> bool:
    for challenge in current.challenges:
        if challenge.id != key:
            continue
        if cause.strip() in (challenge.prior_diagnosis.strip(), challenge.revised_diagnosis.strip()):
            return True
        if approach.strip() == challenge.revised_approach.strip():
            return True
    return False


def _new_evidence(*, key: str, cause: str, evidence: str, approach: str, rounds: tuple[ReviewRound, ...]) -> bool:
    for current in rounds:
        for candidate in current.candidates:
            if candidate.id == key and candidate.evidence.strip() == evidence.strip():
                return False
        if _reuses_challenge(key=key, cause=cause, approach=approach, current=current):
            return False
        if approach.strip() == current.repairs.get(key, "").strip():
            return False
    return True


def _confirmed_repair(entry: Recovery, *, history: History) -> bool:
    confirmation = entry.confirmation
    if not entry.authorized or not entry.investigator or not confirmation:
        return False
    if not entry.cause or not entry.causal_evidence or not entry.approach:
        return False
    investigator = entry.investigator.strip().casefold()
    stalled = history.rounds[entry.round - 1]
    return (
        independent_investigator(name=entry.investigator, stalled=stalled)
        and confirmation["name"].strip().casefold() != investigator
        and confirmation["revision"] == entry.revision
        and confirmation["cause"] == entry.cause
        and confirmation["evidence"] == entry.causal_evidence
        and entry.causal_evidence.strip() != entry.evidence.strip()
        and _new_evidence(key=entry.id, cause=entry.cause, evidence=entry.causal_evidence,
                          approach=entry.approach, rounds=history.rounds[:entry.round])
    )


def _legacy_defects(history: History) -> dict[str, _Defect]:
    defects = {key: _Defect() for key in history.unresolved_legacy_ids}
    for key, closures in history.legacy_closures.items():
        returns = closures - 1
        defect = _Defect(closed=True, stalls=returns, recurrences=returns)
        defects[key] = defect.reopen() if key in defects else defect
    return defects


def _check_outcomes(*, defects: dict[str, _Defect], current: ReviewRound) -> list[str]:
    reasons = []
    for recovery in current.recoveries:
        defect = defects.get(recovery.id)
        if defect is None or defect.closed:
            reasons.append(f"{recovery.id} requires an open defect for recovery")
            continue
        defects[recovery.id] = defect._replace(recovery=defect.recovery or recovery)
    open_ids = {key for key, defect in defects.items() if not defect.closed}
    if open_ids and current.verdict == "pass":
        reasons.append(f"Approval requires closing open defects {sorted(open_ids)}")
    for key in sorted(open_ids.symmetric_difference(current.remaining)):
        reasons.append(f"Round {current.index} remaining defects conflict with the evidence for {key}")
    for key in current.closed:
        if key not in current.attempted:
            reasons.append(f"Round {current.index} requires a repair before closing {key}")
    return reasons


def _replay(history: History) -> tuple[dict[str, _Defect], tuple[str, ...]]:
    reasons = []
    defects = _legacy_defects(history)
    legacy_count = len(history.legacy_attempts)
    for current in history.rounds[:max(0, round_limit(history) - legacy_count)]:
        reasons.extend(_review_repairs(defects=defects, current=current, history=history))
        if current.verdict == "pending":
            break
        _review_findings(defects, current, round_number=legacy_count + current.index)
        reasons.extend(_check_outcomes(defects=defects, current=current))
    return defects, tuple(reasons)


def round_limit(history: History) -> int:
    return 1 if history.assignment.mode == "single" else _MAX_ROUNDS


def _outcome(*, history: History, reasons: tuple[str, ...]) -> str:
    if history.rounds_spent > round_limit(history) or reasons:
        return "blocked"
    if not history.rounds:
        return "blocked" if history.rounds_spent == round_limit(history) else "pending"
    verdict = history.rounds[-1].verdict
    if history.rounds_spent == _MAX_ROUNDS and verdict == "fail":
        return "blocked"
    return verdict


def _pending_results(history: History) -> tuple[tuple[str, ...], tuple[str, ...]]:
    if not history.rounds:
        return history.assignment.checks, history.assignment.reviewers
    current = history.rounds[-1]
    checks, reviewers = current.outstanding_results(history.assignment)
    unfinished = tuple(item.id for item in current.candidates if not item.ruling)
    return checks, reviewers + unfinished


class _DefectSummary(NamedTuple):
    open_ids: tuple[str, ...]
    closed_ids: tuple[str, ...]
    stalls: Mapping[str, int]
    recurrences: Mapping[str, int]


def _summarize_defects(defects: Mapping[str, _Defect]) -> _DefectSummary:
    open_ids = tuple(key for key, defect in defects.items() if not defect.closed)
    closed_ids = tuple(key for key, defect in defects.items() if defect.closed)
    return _DefectSummary(
        open_ids=open_ids,
        closed_ids=closed_ids,
        stalls={key: defect.stalls for key, defect in defects.items()},
        recurrences={key: defect.recurrences for key, defect in defects.items()},
    )


def decide(history: History) -> Decision:
    defects, reasons = _replay(history)
    summary = _summarize_defects(defects)
    result = _outcome(history=history, reasons=reasons)
    pending_checks, confirmations = _pending_results(history)
    outstanding = pending_checks + confirmations
    if outstanding and result in ("pass", "fail"):
        result = "blocked"
        reasons += (f"Outstanding evidence for {outstanding}",)
    has_allowance = history.rounds_spent < round_limit(history)
    can_review = has_allowance and (not history.rounds or result == "fail")
    actions = {key: defects[key].action(history).value for key in summary.open_ids} if can_review else {}
    reasons += tuple(
        f"{key} requires {action} after {defects[key].stalls} stalls"
        for key, action in actions.items() if action != _Action.REPAIR
    )
    if history.rounds_spent > round_limit(history):
        reasons += (f"Review exceeds the {round_limit(history)} round allowance",)
    elif result == "blocked" and not has_allowance:
        reasons += ("The review allowance is exhausted",)
    return Decision(
        round=history.rounds_spent,
        result=result,
        open_ids=summary.open_ids,
        closed_ids=summary.closed_ids,
        stalls=summary.stalls,
        recurrences=summary.recurrences,
        actions=actions,
        reasons=reasons,
        pending_checks=pending_checks,
        pending_work=tuple(dict.fromkeys(summary.open_ids + outstanding)),
        can_review=can_review,
    )

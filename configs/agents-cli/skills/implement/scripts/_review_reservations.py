from copy import deepcopy
from enum import Enum
from typing import NamedTuple

from review.decisions import _Action, can_update, independent_investigator, proposed_decision, round_limit, saved_decision
from review.history import History, InvalidHistory, Recovery, require_continuity, same_json


class _TaskStatus(str, Enum):
    PENDING = "pending"
    IN_PROGRESS = "in_progress"


WORKER_RETURNED = "worker_returned"


class DispatchReceipt(NamedTuple):
    task: str
    id: str
    action: _Action


class ReviewSave(NamedTuple):
    receipt: DispatchReceipt | None


def require_valid_delivery(*, task_id: str, history: History, saved: History | None) -> None:
    if not history.rounds:
        return
    if history.rounds_spent > round_limit(history):
        raise InvalidHistory(f"Task {task_id} exceeds the review allowance")
    decision = proposed_decision(history, saved=saved)
    verdict = history.rounds[-1].verdict
    if verdict == decision.result:
        return
    if verdict == "fail" and decision.reasons == ("The review allowance is exhausted",):
        return
    raise InvalidHistory(f"Task {task_id} cannot record {verdict}: {', '.join(decision.reasons)}")


def unfinished_tasks(state: dict) -> set[str]:
    return {
        task["id"] for task in state["tasks"]
        if task["status"] != "done" or state["verdicts"][task["id"]].action not in ("retry", "pass")
    }


def require_dispatch_authority(*, task: dict, dispatch: dict, exhausted: bool, status: _TaskStatus = _TaskStatus.PENDING) -> None:
    if dispatch["phase"] != "tasks" or task["status"] != status:
        raise InvalidHistory(f"Task {task['id']} must be {status.value} in the task phase")
    if dispatch["verdicts"][task["id"]].action == "stuck" or exhausted:
        raise InvalidHistory(f"Task {task['id']} cannot dispatch recovery work")
    if unfinished_tasks(dispatch).intersection(task.get("depends_on") or []):
        raise InvalidHistory(f"Task {task['id']} has unfinished dependencies")


def return_worker(*, task: dict, update: dict, saved: History | None, dispatch: dict, exhausted: bool) -> ReviewSave:
    require_dispatch_authority(task=task, dispatch=dispatch, exhausted=exhausted, status=_TaskStatus.IN_PROGRESS)
    if update[WORKER_RETURNED] is not True or saved is None:
        raise InvalidHistory("Worker return requires explicit completion and a saved review")
    previous = task["review_history"]
    if not same_json(saved=previous, proposed=update["review_history"]):
        raise InvalidHistory("Worker return must preserve the saved review")
    if not same_json(saved=previous, proposed=update["previous"]):
        raise InvalidHistory("Worker return requires the current review")
    available = set(saved_decision(saved).actions.values())
    if available.isdisjoint((_Action.INVESTIGATE, _Action.RESERVE_REPAIR)):
        raise InvalidHistory("Worker return requires an eligible recovery")
    task["status"] = _TaskStatus.PENDING
    return ReviewSave(None)


def _recovery_receipt(*, task_id: str, saved: History, entry: Recovery) -> DispatchReceipt | None:
    action = saved_decision(saved).actions.get(entry.id)
    if action == _Action.INVESTIGATE and entry.investigator:
        if not independent_investigator(name=entry.investigator, stalled=saved.rounds[-1]):
            raise InvalidHistory(f"{entry.id} requires an investigator independent of verification")
        return DispatchReceipt(task_id, entry.id, _Action.INVESTIGATE)
    if action == _Action.RESERVE_REPAIR and entry.repair_reserved:
        return DispatchReceipt(task_id, entry.id, _Action.REPAIR)
    return None


def _recovery_changes(*, saved: History | None, proposed: History) -> list[Recovery]:
    if not proposed.rounds:
        return []
    prior = saved.rounds[-1].recoveries if saved and saved.rounds else ()
    return [
        item for item in proposed.rounds[-1].recoveries
        if item not in prior and item.has_progress()
    ]


def _require_only_claim(*, previous: dict, proposed: dict, saved: History, change: Recovery, action: _Action) -> None:
    expected = deepcopy(previous)
    index = next(i for i, item in enumerate(saved.rounds[-1].recoveries) if item.id == change.id)
    for current in expected["rounds"]:
        if current["index"] != change.round:
            continue
        entry = current["recoveries"][index]
        if action == _Action.INVESTIGATE:
            entry["investigator"] = change.investigator
        else:
            entry["repair_reserved"] = True
    if not same_json(saved=expected, proposed=proposed):
        raise InvalidHistory(f"{change.id} requires a separate save for its reservation")


def _require_saved_investigation(*, saved: History, entry: Recovery) -> None:
    claim = entry._replace(cause=None, causal_evidence=None, approach=None, confirmation=None,
                           authorized=None, repair_reserved=None)
    if not claim.investigator or claim not in saved.rounds[-1].recoveries:
        raise InvalidHistory(f"{entry.id} requires a separately claimed investigation")


def validate_recovery_change(*, task: dict, saved: History | None, proposed: History, record: dict) -> DispatchReceipt | None:
    changes = _recovery_changes(saved=saved, proposed=proposed)
    if not changes:
        return None
    if saved is None or len(changes) != 1 or saved.assignment != proposed.assignment:
        raise InvalidHistory("Recovery requires a single transition against the saved assignment")
    entry, = changes
    if entry.round != len(saved.rounds) or len(saved.rounds) != len(proposed.rounds):
        raise InvalidHistory(f"{entry.id} requires its original recovery round")
    receipt = _recovery_receipt(task_id=task["id"], saved=saved, entry=entry)
    if receipt:
        _require_only_claim(previous=task["review_history"], proposed=record, saved=saved, change=entry, action=receipt.action)
    elif proposed_decision(proposed, saved=saved).actions.get(entry.id) != _Action.RESERVE_REPAIR:
        raise InvalidHistory(f"{entry.id} requires a saved investigation and independent confirmation")
    else:
        _require_saved_investigation(saved=saved, entry=entry)
    return receipt


def validate_update(*, task: dict, saved: History | None, history: History, update: dict) -> ReviewSave | None:
    previous = task.get("review_history")
    proposed = update["review_history"]
    if same_json(saved=previous, proposed=proposed):
        return None
    require_valid_delivery(task_id=task["id"], history=history, saved=saved)
    if not same_json(saved=previous, proposed=update["previous"]):
        raise InvalidHistory(f"Review for task {task['id']} changed since the last read")
    if saved is not None:
        if not can_update(saved):
            raise InvalidHistory(f"Task {task['id']} has spent its review allowance")
        require_continuity(previous=task["review_history"], history=proposed, saved=saved, proposed=history)
    require_saved_reservations(saved=saved, proposed=history)
    receipt = validate_recovery_change(task=task, saved=saved, proposed=history, record=proposed)
    return ReviewSave(receipt)


def require_saved_reservations(*, saved: History | None, proposed: History) -> None:
    for current in proposed.rounds[:-1]:
        for entry in current.recoveries:
            if not entry.has_progress():
                continue
            if saved is None or current.index > len(saved.rounds):
                raise InvalidHistory(f"{entry.id} requires a prior recovery record")
            if entry not in saved.rounds[current.index - 1].recoveries:
                raise InvalidHistory(f"{entry.id} requires a separate reservation before verification")

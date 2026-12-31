#!/usr/bin/env python3
# watch_state.py - Keep one atomic state file per watched PR.
#
# Usage: watch_state.write_state(folder, "owner/repo#12", state)
#   watch_state.read_state(folder, "owner/repo#12")
#   watch_state.start_new_watch(earlier_state_or_None, start)
#   watch_state.start_watch(pr_keys, pr_exists=lookup)
#
# stdin: none
# stdout: none; a library module, not a command
# exit: not applicable; failures raise WatchStateError

import fcntl
import json
import os
import re
import sys
from copy import deepcopy
from pathlib import Path

sys.path.insert(0, str(next(
    folder for folder in Path(__file__).resolve().parents if folder.name == "scripts"
).parents[2] / "scripts"))
sys.path.insert(0, str(next(
    folder for folder in Path(__file__).resolve().parents if folder.name == "scripts"
).parents[2] / "lib"))

from quality_metrics.atomic_write import write_text_atomically
from review.decisions import can_update, proposed_decision, round_limit, saved_decision
from review.history import InvalidHistory, distinct_rounds, parse_json, validate_record

WATCH_KEY_PATTERN = re.compile(r"^[\w.-]+/[\w.-]+#[0-9]+$")

# What a new watch reuses from an earlier watch on the same PR.
REUSED_KEYS = ("open_fix_prs", "carried_layers", "assigned_reasons", "review_progress")

NOT_FOUND = "not found"
COMPLETED_RECORDS = "completed_records"
HELD_RECORDS = "held_records"


class WatchStateError(Exception):
    """A state file is unreadable or a watch key is bad."""


def get_state_path(folder, watch_key):
    if not WATCH_KEY_PATTERN.match(watch_key):
        raise WatchStateError(
            f"watch key must be <owner>/<repo>#<number>; got {watch_key!r}"
        )
    file_name = watch_key.replace("/", "__").replace("#", "-") + ".json"
    return Path(folder) / file_name


def write_state(folder, watch_key, state, *, previous=None):
    # A temp file plus a rename leaves the old file or the new
    # one after a crash, never half of one.
    state_path = get_state_path(folder, watch_key)
    state_path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(state, sort_keys=True)
    progress = _saved_progress(state)
    directory = os.open(state_path.parent, os.O_RDONLY)
    try:
        fcntl.flock(directory, fcntl.LOCK_EX)
        saved = read_state(folder, watch_key)
        if previous is not None:
            if saved == state:
                return False
            if saved != previous:
                raise WatchStateError(f"Reload the changed watch for {watch_key}")
        if saved and "review_progress" in saved:
            _check_watch_update(saved=saved, state=state)
            _check_review_update(saved=saved["review_progress"], progress=progress)
        elif progress:
            _check_initial_reviews(progress)
        write_text_atomically(state_path, text, "watch-state-")
        return True if previous is not None else None
    finally:
        os.close(directory)


def read_state(folder, watch_key):
    """Return the state, or None when the watch never started.

    An unreadable file raises, so the watch fails closed instead
    of restarting from empty caps.
    """
    state_path = get_state_path(folder, watch_key)
    try:
        state = parse_json(state_path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None
    except (OSError, ValueError) as error:
        raise WatchStateError(f"{state_path} is unreadable: {error}") from error
    _saved_progress(state)
    return state


def _check_reply(*, comment, reply):
    if not isinstance(reply, dict) or not comment.strip():
        raise WatchStateError(f"Expected a reply for comment {comment!r}")
    draft = reply.get("draft")
    if not isinstance(draft, str) or not draft.strip():
        raise WatchStateError(f"Missing draft for comment {comment}")
    delivery = reply.get("delivery")
    _check_retry_count(comment=comment, delivery=delivery, retries=reply.get("retries", 0))
    if "reply_id" not in reply:
        raise WatchStateError(f"Missing delivery history for comment {comment}")
    receipt = reply["reply_id"]
    if delivery == "posted":
        if not isinstance(receipt, str) or not receipt.strip():
            raise WatchStateError(f"Missing reply receipt for comment {comment}")
    elif delivery not in ("draft", "uncertain") or receipt is not None:
        raise WatchStateError(f"Conflicting delivery for comment {comment}")


def _check_retry_count(*, comment, delivery, retries):
    if type(retries) is not int or retries not in (0, 1):
        raise WatchStateError(f"Expected zero or one retry for comment {comment}")
    if delivery == "draft" and retries:
        raise WatchStateError(f"Cannot retry an unsent draft for comment {comment}")


def _review_progress(state):
    progress = state.get("review_progress")
    if not isinstance(progress, dict) or not isinstance(progress.get("replies"), dict):
        raise WatchStateError("Review progress requires a reply history")
    for comment, reply in progress["replies"].items():
        _check_reply(comment=comment, reply=reply)
    _check_review_history(progress)
    return progress


def _saved_history(record):
    try:
        assignment = record["assignment"]
        history = validate_record(record, expected_assignment=assignment, actual_revision=assignment["revision"])
        for current in history.rounds:
            if any(entry.has_progress() for entry in current.recoveries):
                raise WatchStateError("Watch cannot dispatch or verify a recovery reservation")
        return history
    except (KeyError, TypeError, InvalidHistory) as error:
        raise WatchStateError(f"Invalid saved review record: {error}") from error


def _check_new_record(record, *, saved=None):
    history = _saved_history(record)
    if history.rounds_spent > round_limit(history):
        raise WatchStateError(f"Review {history.assignment.review_id} exceeds its allowance")
    decision = proposed_decision(history, saved=saved)
    if decision.result == "blocked" and decision != saved_decision(history):
        raise WatchStateError(f"Review {history.assignment.review_id} requires current repair evidence")


def _check_initial_reviews(progress):
    _check_new_record(progress["record"])
    for field in (COMPLETED_RECORDS, HELD_RECORDS):
        for record in progress.get(field, []):
            _check_new_record(record)


def _check_review_history(progress):
    active = _saved_history(progress.get("record"))
    review_ids = {active.assignment.review_id}
    scopes = {(active.assignment.scope, active.assignment.revision)}
    for history in _archived_reviews(progress):
        assignment = history.assignment
        scope = (assignment.scope, assignment.revision)
        if assignment.review_id in review_ids or scope in scopes:
            raise WatchStateError(f"Repeated review assignment for {assignment.review_id}")
        review_ids.add(assignment.review_id)
        scopes.add(scope)


def _archived_reviews(progress):
    for field in (COMPLETED_RECORDS, HELD_RECORDS):
        records = progress.get(field, [])
        if not isinstance(records, list):
            raise WatchStateError(f"{field} must be an ordered list")
        for record in records:
            history = _saved_history(record)
            decision = saved_decision(history)
            if field == COMPLETED_RECORDS and decision.result != "pass":
                raise WatchStateError(f"Review {history.assignment.review_id} requires verified approval")
            if field == HELD_RECORDS and not _is_exhausted(history=history, decision=decision):
                raise WatchStateError(f"Review {history.assignment.review_id} must finish its last round with open defects")
            yield history


def _is_exhausted(*, history, decision):
    if not history.rounds:
        return False
    current = history.rounds[-1]
    checks, reviewers = current.outstanding_results(history.assignment)
    return (
        current.verdict == "fail"
        and not checks
        and all(check.outcome == "pass" for check in current.checks)
        and not reviewers
        and decision.result == "blocked"
        and decision.open_ids
        and decision.reasons == ("The review allowance is exhausted",)
    )


def _saved_progress(state):
    if "review_progress" in state:
        return _review_progress(state)
    return None


def review_decision(state, *, expected_assignment, actual_revision):
    progress = _review_progress(state)
    try:
        history = validate_record(
            progress["record"], expected_assignment=expected_assignment, actual_revision=actual_revision
        )
    except InvalidHistory as error:
        raise WatchStateError(f"Cannot resume review at {actual_revision}: {error}") from error
    return saved_decision(history)


def _check_watch_update(*, saved, state):
    start = saved.get("window_start", "")
    if state.get("window_start", "") < start:
        raise WatchStateError(f"A poll cannot restore a window before {start}")
    if state.get("window_start", "") > start:
        return
    for key in ("rounds_spent", "previous_poll_ended_at", "last_push"):
        if key in saved and (key not in state or state[key] < saved[key]):
            raise WatchStateError(f"A poll cannot reset {key} in the window starting at {start}")
    if "address_retries" in saved:
        _check_address_retries(saved=saved, state=state)


def _check_address_retries(*, saved, state):
    retries = state.get("address_retries")
    if type(retries) is not int:
        raise WatchStateError("A poll must retain the address_retries counter")
    if retries >= saved["address_retries"]:
        return
    is_later_poll = state.get("previous_poll_ended_at", "") > saved.get("previous_poll_ended_at", "")
    if retries != 0 or not is_later_poll:
        raise WatchStateError("Only a later successful poll can reset address_retries")


def _check_review_update(*, saved, progress):
    if progress is None:
        raise WatchStateError("A poll must preserve the saved review")
    _check_assignment_update(saved=saved, progress=progress)
    for comment, previous in saved["replies"].items():
        current = progress["replies"].get(comment)
        if current is None:
            raise WatchStateError(f"Missing reply history for comment {comment}")
        _check_reply_update(comment=comment, previous=previous, current=current)


def _check_reply_update(*, comment, previous, current):
    if previous["delivery"] == "posted" and current != previous:
        raise WatchStateError(f"Cannot replace a posted reply for comment {comment}")
    if current["delivery"] == "draft" and previous["delivery"] == "uncertain":
        raise WatchStateError(f"Reconcile the uncertain reply for comment {comment}")
    if current["delivery"] != "draft" and current["draft"] != previous["draft"]:
        raise WatchStateError(f"Preserve the saved reply for comment {comment}")
    spent = previous.get("retries", 0)
    retries = current.get("retries", 0)
    can_retry = previous["delivery"] == current["delivery"] == "uncertain"
    if retries < spent or (retries > spent and not can_retry):
        raise WatchStateError(f"Only an uncertain reply can spend its one retry for comment {comment}")


def _check_assignment_update(*, saved, progress):
    previous = saved.get(COMPLETED_RECORDS, [])
    completed = progress.get(COMPLETED_RECORDS, [])
    earlier_holds = saved.get(HELD_RECORDS, [])
    held = progress.get(HELD_RECORDS, [])
    record = progress["record"]
    if held != earlier_holds:
        if completed != previous or held != [*earlier_holds, saved["record"]]:
            raise WatchStateError("A hold must preserve every review in order")
        if record["assignment"]["revision"] != saved["record"]["assignment"]["revision"]:
            raise WatchStateError("A hold requires an independent assignment at the same revision")
    elif completed == previous:
        _check_record_update(saved=saved["record"], record=record)
        return
    elif completed != [*previous, saved["record"]]:
        raise WatchStateError("A new assignment must retain every approval in order")
    decision = proposed_decision(_saved_history(record))
    if decision.round != 1 or decision.result != "pending":
        raise WatchStateError("A new assignment must start with a pending first round")


def _check_record_update(*, saved, record):
    if record == saved:
        return
    previous_history = _saved_history(saved)
    if not can_update(previous_history):
        raise WatchStateError("The saved review has spent its allowance")
    _check_new_record(record, saved=previous_history)
    expected = dict(saved["assignment"], revision=record["assignment"]["revision"])
    if record["assignment"] != expected:
        raise WatchStateError(f"Cannot replace review {expected['review_id']}")
    if saved.get("legacy_attempts", []) != record.get("legacy_attempts", []):
        raise WatchStateError(f"Cannot replace earlier attempts for review {expected['review_id']}")
    earlier = list(distinct_rounds(saved))
    current = list(distinct_rounds(record))
    if len(current) < len(earlier):
        raise WatchStateError(f"Cannot discard rounds of review {expected['review_id']}")
    for previous, updated in zip(earlier, current):
        if previous == updated:
            continue
        if previous["verdict"] == "fail" and previous["index"] == earlier[-1]["index"]:
            _check_late_evidence(saved=saved, previous=previous, updated=updated)
        else:
            _check_pending_update(previous=previous, updated=updated)


def _check_late_evidence(*, saved, previous, updated):
    history = _saved_history(saved)
    expected = previous.copy()
    for field, action in (("challenges", "challenge"), ("recoveries", "recovery")):
        _check_receipts(history=history, previous=previous[field], updated=updated[field], action=action)
        expected[field] = updated[field]
    if expected != updated:
        raise WatchStateError(f"Conflicting results for round {previous['index']}")


def _check_receipts(*, history, previous, updated, action):
    if len(updated) < len(previous):
        raise WatchStateError(f"Cannot discard a {action} for {history.assignment.review_id}")
    decision = saved_decision(history)
    for index, receipt in enumerate(updated):
        if index < len(previous) and receipt == previous[index]:
            continue
        defect = history.canonical_ids.get(receipt["id"].strip().casefold())
        if decision.actions.get(defect) != action:
            raise WatchStateError(f"Round {decision.round} does not require {action} for {defect}")
        if index < len(previous):
            _check_resolution(previous=previous[index], receipt=receipt, action=action)


def _check_resolution(*, previous, receipt, action):
    if action == "recovery":
        expected = dict(previous, status="open")
    else:
        expected = dict(previous, decision=receipt["decision"], decision_reason=receipt["decision_reason"])
        if receipt["decision"] == "accepted":
            expected.update(
                revised_diagnosis=receipt["revised_diagnosis"],
                revised_approach=receipt["revised_approach"],
            )
    status = "status" if action == "recovery" else "decision"
    is_resolution = previous[status] == "pending" and receipt[status] != "pending"
    if not is_resolution or expected != receipt:
        raise WatchStateError(f"Preserve the saved {action} request for {previous['id']}")


def _preserves_candidate(*, previous, candidates):
    if previous.get("ruling") is not None:
        return previous in candidates
    ruling_fields = {"ruling", "ruling_id", "ruling_revision", "ruling_round", "reason"}
    for candidate in candidates:
        if candidate["id"] == previous["id"]:
            discovery = {key: value for key, value in candidate.items() if key not in ruling_fields}
            return discovery == {key: value for key, value in previous.items() if key not in ruling_fields}
    return False


def _check_pending_update(*, previous, updated):
    if previous["verdict"] != "pending":
        raise WatchStateError(f"Conflicting results for round {previous['index']}")
    for field in ("revision", "attempted", "repairs", "challenges", "recoveries"):
        if previous[field] != updated[field]:
            raise WatchStateError(f"Cannot replace {field} for round {previous['index']}")
    for candidate in previous["candidates"]:
        if not _preserves_candidate(previous=candidate, candidates=updated["candidates"]):
            raise WatchStateError(f"Missing candidates evidence for round {previous['index']}")
    _check_completed_results(previous=previous, updated=updated)


def _check_completed_results(*, previous, updated):
    for field in ("specialists", "checks", "closed"):
        for entry in previous[field]:
            if isinstance(entry, dict) and entry.get("outcome") in ("pending", "blocked"):
                continue
            if entry not in updated[field]:
                raise WatchStateError(f"Missing {field} evidence for round {previous['index']}")


def start_new_watch(earlier_state, window_start):
    """Return a state with fresh caps and a new window.

    Fix PRs, carried layers and assigned reasons from the
    earlier watch carry over, so its open work is reused.
    """
    earlier_state = earlier_state or {}
    fresh = {
        "window_start": window_start,
        "rounds_spent": 0,
        "reviewed_shas": [],
        "open_fix_prs": [],
        "carried_layers": {},
        "assigned_reasons": {},
    }
    for key in REUSED_KEYS:
        if key in earlier_state:
            fresh[key] = deepcopy(earlier_state[key])
    return fresh


def start_watch(pr_keys, *, pr_exists):
    """Return {"watching": [...], "refused": {pr_key:
    reason}}."""
    watching = []
    refused = {}
    for watch_key in pr_keys:
        if not pr_exists(watch_key):
            refused[watch_key] = NOT_FOUND
            continue
        watching.append(watch_key)
    return {"watching": watching, "refused": refused}


def next_carry_layer(state, fix_id):
    """Return the stack layer an open fix is carried to next."""
    return max(state["carried_layers"].get(fix_id, [1])) + 1

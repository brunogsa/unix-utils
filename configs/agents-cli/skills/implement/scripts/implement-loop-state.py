#!/usr/bin/env python3
# implement-loop-state.py - Pure verdict script for the
# /implement task loop.
#
# Usage:
#   implement-loop-state.py <state-file>
#   implement-loop-state.py --budget <state-file>
#
#   implement-loop-state.py --next-eligible <state-file>
#   implement-loop-state.py --eligible-set <state-file>.
#
# stdin: none.
# stdout: one JSON verdict/answer object (shape depends on the
# flag).
#
# exit: 0 on success, 1 on usage error, missing/invalid state
# file, or (no-flag mode) a phase this script has no verdict
# for.

from __future__ import annotations

import fcntl
import json
import re
import sys
from pathlib import Path
from typing import NamedTuple, NoReturn

AGENTS_DIR = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(AGENTS_DIR / "lib"))
sys.path.insert(0, str(AGENTS_DIR / "scripts"))
from quality_metrics.atomic_write import write_text_atomically
from review.decisions import Decision, _limit, decide
from review.history import History, InvalidHistory, ReviewRound, _deliveries, parse_json, validate_record

# Tunable constants.
MAX_ATTEMPTS = 3
STUCK_CONSECUTIVE = 3
BATCH_CAP_MULT = 4
GATE_FIX_ALLOWANCE = 2

USAGE = 'usage: implement-loop-state.py <state-file>\n       implement-loop-state.py --budget <state-file>\n       implement-loop-state.py --next-eligible <state-file>\n       implement-loop-state.py --eligible-set <state-file>\n\nWith no flag, reads a /implement run\'s JSON state file at phase "tasks" and\nprints one JSON verdict:\n  {"action": "retry|stuck|next-task|next-chunk|wait|gates|halted|halt-budget", "task": "...", "reason": "..."}\n\n--budget: is the batch\'s dispatch budget exhausted? Works at any phase.\n  {"exhausted": true|false, "non_pass_dispatches": N, "budget_threshold": N, "reason": "..."}\n\n--next-eligible: which pending task is DAG-eligible to dispatch next? Works\nat any phase, and does not depend on attempts[-1].result. Checks the same\nbatch dispatch budget --budget and --eligible-set check; once it\'s\nexhausted this answers "none" regardless of eligibility (reason names the\nbudget). Otherwise "none" with a non-zero in_progress means wait for a live\nsibling, not halt.\n  {"task": "<id or the literal string \\"none\\">", "in_progress": N, "reason": "..."}\n\n--eligible-set: every task dispatchable right now, for a parallel wave. Works\nat any phase. Empty tasks[] with in_progress > 0 means wait; empty with\nin_progress 0 means the wave drained. exhausted true forces tasks[] empty.\n  {"tasks": ["<id>", ...], "in_progress": N, "exhausted": true|false, "reason": "..."}\n\nExamples:\n  implement-loop-state.py /tmp/implement_abc123.json\n  implement-loop-state.py --budget /tmp/implement_abc123.json\n  implement-loop-state.py --next-eligible /tmp/implement_abc123.json\n  implement-loop-state.py --eligible-set /tmp/implement_abc123.json\n'


SAVE_REVIEW = "--save-review"
HELP_FLAGS = ("--help", "-h")


def print_save_review_help() -> None:
    print(f"""usage: implement-loop-state.py {SAVE_REVIEW} <state-file> <update-file>

Save a task's review in the run's JSON state file. Supply a JSON update file with
  task            Task ID
  previous        Review history last read from the state file, or null if absent
  review_history  Updated review history for the task""")


def normalize_signature(signature: str) -> str:
    # Two failures differing only by a line number or a tmp path
    # count as the same signature: lowercase, drop any
    # whitespace-delimited token containing "/" (path-like),
    # strip digits, then collapse whitespace.
    lowered = signature.lower()
    kept_tokens = [token for token in lowered.split() if "/" not in token]
    digits_stripped = re.sub(r"\d", "", " ".join(kept_tokens))
    return re.sub(r"\s+", " ", digits_stripped).strip()


def emit_verdict(action: str, task: str, reason: str) -> None:
    print(json.dumps({"action": action, "task": task, "reason": reason}, indent=2))


def emit_budget(exhausted: bool, total: int, threshold: int, reason: str) -> None:
    # Same key-plus-reason shape as emit_verdict, not a second
    # ad hoc convention.
    print(json.dumps({
        "exhausted": exhausted,
        "non_pass_dispatches": total,
        "budget_threshold": threshold,
        "reason": reason,
    }, indent=2))


def emit_next_eligible(task: str, running: int, reason: str) -> None:
    # Reuses emit_verdict's "task"/"reason" fields as one
    # family.
    print(json.dumps({"task": task, "in_progress": running, "reason": reason}, indent=2))


def emit_eligible_set(tasks: list, running: int, exhausted: bool, reason: str) -> None:
    # The whole dispatchable set, plus the two counts its caller
    # needs to tell "wait for a sibling" from "the wave
    # drained".
    print(json.dumps({
        "tasks": tasks,
        "in_progress": running,
        "exhausted": exhausted,
        "reason": reason,
    }, indent=2))


def fail(message: str) -> NoReturn:
    print(f"error: {message}", file=sys.stderr)
    sys.exit(1)


def in_progress_count(state: dict) -> int:
    # The script owns this count rather than leaving the caller
    # to compute it, so the orchestrator stays the recorder of
    # raw facts and never becomes a second judge.
    return sum(1 for task in state["tasks"] if task.get("status") == "in_progress")


class BudgetStatus:
    """task_count/non_pass_dispatches/budget_threshold/exhausted
    for one state file, computed once and shared by --budget,
    --eligible-set, --next-eligible, and the no-flag backstop
    below -- so the one comparison can't drift into four
    slightly different ones."""

    __slots__ = ("task_count", "non_pass_dispatches", "budget_threshold", "exhausted")

    def __init__(self, task_count: int, non_pass_dispatches: int, budget_threshold: int):
        self.task_count = task_count
        self.non_pass_dispatches = non_pass_dispatches
        self.budget_threshold = budget_threshold

        self.exhausted = non_pass_dispatches >= budget_threshold


def compute_budget_status(state: dict) -> BudgetStatus:
    task_count = len(state["tasks"])
    non_pass_attempts_n = state["ordinary_failures"]
    gate_n = state.get("gate_dispatches") or 0
    non_pass_dispatches = non_pass_attempts_n + gate_n
    budget_threshold = BATCH_CAP_MULT * task_count + GATE_FIX_ALLOWANCE
    return BudgetStatus(task_count, non_pass_dispatches, budget_threshold)


def budget_clause(status: BudgetStatus, *, verb: str) -> str:
    return (
        f"non-pass dispatches ({status.non_pass_dispatches}) {verb} the batch budget "
        f"({status.budget_threshold} = {BATCH_CAP_MULT}x{status.task_count} tasks "
        f"+ {GATE_FIX_ALLOWANCE} gate allowance)"
    )


def eligible_tasks(state: dict, exclude_id: str) -> list:
    # DAG-eligible, non-terminal tasks, lowest id first.
    # Shared by the "pass" branch below and --next-eligible, so
    # the eligibility rule is authored once.
    #
    # exclude_id: the "pass" branch's own current task, whose
    # tasks[].status may still read "pending" here -- status can
    # lag attempts[].
    # It needs an explicit exclusion on top of the status check.
    #
    # Pass "" for no exclusion.
    #
    # --next-eligible has no "current task": any task it should
    # exclude already carries a terminal status, set by its own
    # caller before asking what runs next -- the status check
    # alone covers it there.
    #
    # "in_progress" is excluded as a third non-terminal status
    # because it means already dispatched -- the only thing
    # stopping a parallel wave from dispatching one task into
    # two worktrees.
    unfinished = {
        task["id"] for task in state["tasks"]
        if task["status"] != "done" or state["verdicts"][task["id"]].action not in ("retry", "pass")
    }

    def is_eligible(task: dict) -> bool:
        if exclude_id and task["id"] == exclude_id:
            return False
        if task["status"] in ("done", "blocked", "in_progress"):
            return False
        if state["verdicts"][task["id"]].action not in ("retry", "pass"):
            return False
        deps = task.get("depends_on") or []

        # An absent dependency id belongs to an earlier PR that
        # pr-awareness.md's stop predicate already required to
        # be done before this unit could start, so treating
        # "absent" as "satisfied" is deliberate, not a gap.
        return unfinished.isdisjoint(deps)

    eligible = [task for task in state["tasks"] if is_eligible(task)]
    eligible.sort(key=lambda task: int(task["id"]))
    return eligible


def load_state(state_file: Path) -> dict:
    if not state_file.is_file():
        fail(f"state file not found: {state_file}")
    try:
        return parse_json(state_file.read_text())
    except (InvalidHistory, json.JSONDecodeError):
        fail(f"state file is not valid JSON: {state_file}")


def verdict_pass(state: dict, current_task: str) -> None:
    # /implement keeps a chunked task in_progress until its last
    # chunk lands, so a pass on a still-in_progress task means
    # more chunks follow - not a sibling to wait on, nor done.
    current_status = next(
        (task["status"] for task in state["tasks"] if task["id"] == current_task),
        None,
    )
    if current_status == "in_progress":
        emit_verdict("next-chunk", current_task,
            f"task {current_task} passed a chunk and is still in_progress; "
            f"dispatch its next chunk (if that was its last chunk, flip it "
            f"to done and re-run this verdict instead)")
        return

    remaining = [
        task for task in state["tasks"]
        if task["id"] != current_task and task["status"] not in ("done", "blocked")
    ]
    if remaining:
        # DAG-eligible: every declared depends_on id is either
        # "done" in this unit's own tasks[], or absent from it
        # (an earlier PR's task, already required done by the
        # time this unit started).
        eligible = eligible_tasks(state, current_task)
        if not eligible:
            # No pending task is DAG-eligible right now, but
            # that is not necessarily a dead end: a non-zero
            # in_progress means one or more dispatched siblings
            # just haven't reported yet.
            #
            # Dispatching more or halting the run would be
            # premature -- only a true zero in_progress means
            # this really is a dependency deadlock.
            running = in_progress_count(state)
            if running > 0:
                emit_verdict("wait", "",
                    f"task {current_task} passed and {len(remaining)} task(s) remain, "
                    f"but {running} sibling task(s) are still in_progress and haven't "
                    f"reported yet; dispatch nothing and wait for them before re-verdicting")
            else:
                emit_verdict("halted", "",
                    f"task {current_task} passed and {len(remaining)} task(s) remain, "
                    f"but none have every declared dependency satisfied (likely blocked "
                    f"upstream); halting here for the human instead of dispatching an "
                    f"ineligible task")
        else:
            next_task = eligible[0]["id"]
            emit_verdict("next-task", next_task,
                f"task {current_task} passed; dispatch next DAG-eligible pending task "
                f"{next_task} (lowest id among tasks whose dependencies are all done)")
        return

    # The gates phase is reachable only when every task in the
    # batch ended "done": once the current task passes and no
    # non-terminal task remains, a "blocked" task among tasks[]
    # means the batch verdicts "halted" instead of "gates".
    #
    # So a run with an unresolved blocked task stops for the
    # human rather than running gates over an incomplete batch.
    blocked_count = sum(1 for task in state["tasks"] if task["status"] == "blocked")
    if blocked_count > 0:
        emit_verdict("halted", "",
            f"task {current_task} passed but {blocked_count} task(s) ended blocked; "
            f"halting here for the human instead of reaching the gates")
    elif state["holds"]:
        emit_verdict("halted", "", state["holds"][0])
    else:
        emit_verdict("gates", "",
            f"task {current_task} passed and every task in the batch is done; "
            f"proceed to the test-presence gate")


class FailedReview(NamedTuple):
    head: str
    open_findings: set[str]
    resolved: set[str]

    def has_consistent_findings(self, previous: "FailedReview | None") -> bool:
        if previous is None:
            return not self.resolved
        if self.resolved and self.head == previous.head:
            return False
        return previous.open_findings - self.open_findings == self.resolved


def finding_keys(values: object) -> set[str] | None:
    if not isinstance(values, list):
        return None
    keys = {value.strip().casefold() for value in values if isinstance(value, str)}
    if "" in keys or len(keys) != len(values):
        return None
    return keys


def failed_review(attempt: dict) -> FailedReview | None:
    review = attempt.get("review")
    if attempt["result"] != "fail" or not isinstance(review, dict):
        return None
    head = review.get("head")
    if not isinstance(head, str) or not re.fullmatch(r"[0-9a-f]{40}", head):
        return None
    open_findings = finding_keys(review.get("open"))
    resolved = finding_keys(review.get("resolved"))
    if not open_findings or resolved is None:
        return None
    if open_findings & resolved:
        return None
    return FailedReview(head, open_findings, resolved)


class TaskVerdict(NamedTuple):
    action: str
    reason: str


def legacy_record(task_id: str, attempts: list[dict]) -> dict:
    assignment = {
        "review_id": f"task-{task_id}", "scope": f"task {task_id}",
        "criteria": ["Resolve recorded findings"], "reviewers": ["legacy"],
        "checks": ["legacy"], "mode": "automatic",
        "revision": attempts[-1]["review"]["head"], "base": attempts[0]["review"]["head"],
    }
    return {"assignment": assignment, "rounds": [], "legacy_attempts": attempts}


def validate_legacy_attempts(attempts: list[dict]) -> None:
    previous = None
    closed = set()
    for attempt in attempts:
        review = failed_review(attempt)
        if review is None or not review.has_consistent_findings(previous):
            raise InvalidHistory("Inconsistent legacy review evidence")
        if closed.intersection(review.open_findings):
            raise InvalidHistory("A resolved review finding returned without a verified identity")
        closed.update(review.resolved)
        previous = review


def task_history(task: dict, legacy: list[dict]) -> History:
    validate_legacy_attempts(legacy)
    if "review_history" not in task and "review_assignment" not in task and legacy:
        record = legacy_record(task["id"], legacy)
        return validate_record(record, expected_assignment=record["assignment"],
                               actual_revision=record["assignment"]["revision"])
    record = task.get("review_history")
    if not isinstance(record, dict):
        raise InvalidHistory("Missing review history")
    if record.get("legacy_attempts", legacy) != legacy:
        raise InvalidHistory("Review history differs from recorded legacy attempts")
    return validate_record(
        {**record, "legacy_attempts": legacy},
        expected_assignment=task.get("review_assignment"), actual_revision=task.get("head"),
    )


def review_verdict(decision: Decision, *, has_rounds: bool) -> TaskVerdict:
    reason = ", ".join(decision.reasons) or f"review round {decision.round} returned {decision.result}"
    if decision.result == "pending" and has_rounds:
        return TaskVerdict("pending", f"awaiting {', '.join(decision.pending_work)}")
    if decision.result == "pass":
        return TaskVerdict("pass", reason)
    if not decision.can_review:
        return TaskVerdict("stuck", reason)
    for action in ("recovery", "challenge"):
        if action in decision.actions.values():
            return TaskVerdict(action, reason)
    return TaskVerdict("retry", reason)


def unmatched_historical_deliveries(*, task: dict, legacy: list[dict], deliveries: list[dict]) -> list[dict]:
    if "review_history" not in task and legacy:
        task_history({"id": task["id"]}, legacy)
        return deliveries
    record = task.get("review_history")
    expected = task.get("review_assignment")
    if not isinstance(record, dict) or not isinstance(expected, dict):
        raise InvalidHistory("Missing review assignment or history")
    assignment = record.get("assignment")
    if not isinstance(assignment, dict) or not isinstance(expected.get("revision"), str):
        raise InvalidHistory("Missing review revision")
    revision = assignment.get("revision")
    historical = {**task, "head": revision, "review_assignment": {**expected, "revision": revision}}
    history = task_history(historical, legacy)
    unmatched, _ = delivery_verdict(history, deliveries)
    return unmatched


def review_spending(task: dict, attempts: list[dict]) -> tuple[list[dict], TaskVerdict]:
    legacy = []
    deliveries = []
    for attempt in attempts:
        if not deliveries and failed_review(attempt) is not None:
            legacy.append(attempt)
        else:
            deliveries.append(attempt)
    try:
        history = task_history(task, legacy)
    except InvalidHistory as error:
        hold = TaskVerdict("stuck", f"reconcile review evidence: {error}")
        try:
            unmatched = unmatched_historical_deliveries(task=task, legacy=legacy, deliveries=deliveries)
            return unmatched, hold
        except InvalidHistory:
            return attempts, hold

    return delivery_verdict(history, deliveries)


def delivery_verdict(history: History, deliveries: list[dict]) -> tuple[list[dict], TaskVerdict]:
    unmatched = []
    delivered = 0
    for attempt in deliveries:
        reference = attempt["review"]
        expected = {"review_id": history.assignment.review_id, "index": delivered + 1}
        matches = reference == expected and type(reference["index"]) is int
        if not matches or delivered >= len(history.rounds):
            unmatched.append(attempt)
            continue
        current = history.rounds[delivered]
        if attempt["result"] != current.verdict:
            unmatched.append(attempt)
            continue
        delivered += 1
    if unmatched or delivered != len(history.rounds):
        return unmatched, TaskVerdict("stuck", "reconcile review deliveries with the recorded rounds")
    return [], review_verdict(decide(history), has_rounds=bool(history.rounds))


def ordinary_stop(task_id: str, failures: list[dict]) -> str:
    if len(failures) >= STUCK_CONSECUTIVE:
        window = failures[-STUCK_CONSECUTIVE:]
        signatures = {normalize_signature(a.get("signature", "")) for a in window}
        if len(signatures) == 1:
            return f"task {task_id} repeated the same failure signature {STUCK_CONSECUTIVE} times in a row"
    if len(failures) > MAX_ATTEMPTS:
        return f"task {task_id} exceeded the {MAX_ATTEMPTS}-attempt cap without a consistent pass"
    return ""


def task_dispatch(task: dict, attempts: list[dict]) -> tuple[int, TaskVerdict]:
    reviews = [a for a in attempts if "review" in a]
    failures = [a for a in attempts if "review" not in a and a["result"] != "pass"]
    task_id = task["id"]
    has_review = bool(reviews) or "review_history" in task or "review_assignment" in task
    verdict = TaskVerdict("retry", f"task {task_id} failed attempt {len(failures)} of {MAX_ATTEMPTS + 1}; retry")
    if has_review:
        unmatched, review = review_spending(task, reviews)
        failures.extend(unmatched)
        if review.action != "pass" or attempts[-1]["result"] == "pass":
            verdict = TaskVerdict(review.action, f"task {task_id} review: {review.reason}")
    has_human_stop = task.get("status") == "blocked" or any(attempt["result"] == "blocked" for attempt in attempts)
    if has_human_stop:
        return len(failures), TaskVerdict("stuck", f"task {task_id} reported blocked; only the human can clear it, so no retry is issued")
    if verdict.action == "stuck":
        return len(failures), verdict
    stop = ordinary_stop(task_id, failures)
    if stop:
        verdict = TaskVerdict("stuck", stop)
    elif task["status"] == "done" and has_review and verdict.action == "retry":
        verdict = TaskVerdict("stuck", f"task {task_id} requires approval of the complete change")
    return len(failures), verdict


def dispatch_state(state: dict) -> dict:
    attempts_by_task = {}
    for attempt in state["attempts"]:
        attempts_by_task.setdefault(attempt["task"], []).append(attempt)
    verdicts = {}
    charges = 0
    for task in state["tasks"]:
        task_id = task["id"]
        count, verdict = task_dispatch(task, attempts_by_task.pop(task_id, []))
        charges += count
        verdicts[task_id] = verdict
    for attempts in attempts_by_task.values():
        charges += sum(attempt["result"] != "pass" for attempt in attempts)
    holds = [v.reason for v in verdicts.values() if v.action not in ("retry", "pass")]
    reviewed_tasks = {task["id"] for task in state["tasks"] if "review_history" in task}
    return {**state, "verdicts": verdicts, "ordinary_failures": charges, "holds": holds,
            "reviewed_tasks": reviewed_tasks}


def report_next_eligible(state: dict, status: BudgetStatus) -> None:
    running = in_progress_count(state)
    if status.exhausted:
        emit_next_eligible("none", running,
            budget_clause(status, verb="reached") +
            "; dispatch nothing further and let any live sibling finish")
        return
    eligible = eligible_tasks(state, "")
    if not eligible and state["holds"]:
        emit_next_eligible("none", running, state["holds"][0])
    elif not eligible:
        emit_next_eligible("none", running,
            "no pending task has every declared dependency satisfied "
            "(done, or absent from this unit's own tasks[]); a "
            "non-zero in_progress means wait for those siblings "
            "instead of halting")
    else:
        emit_next_eligible(eligible[0]["id"], running,
            "lowest-id pending task whose dependencies are all done "
            "(or absent from this unit's own tasks[])")


def report_eligible_set(state: dict, status: BudgetStatus) -> None:
    running = in_progress_count(state)
    if status.exhausted:
        emit_eligible_set([], running, True,
            budget_clause(status, verb="reached") +
            "; dispatch nothing further and let any live sibling finish")
        return
    eligible = eligible_tasks(state, "")
    if not eligible and state["holds"]:
        emit_eligible_set([], running, False, state["holds"][0])
        return
    emit_eligible_set([task["id"] for task in eligible], running, False,
        "every task whose declared dependencies are all done and "
        "which is not already dispatched, lowest id first")


def verdict_latest_attempt(state: dict, status: BudgetStatus) -> None:
    # Batch-wide budget backstop, checked before any per-task
    # logic.
    # Its caller halts the run and waits for the human -- it
    # does not proceed to the batch-end flow.
    if status.exhausted:
        emit_verdict("halt-budget", "",
            budget_clause(status, verb="reached") +
            "; halting the run here and waiting for the human")
        return

    # This no-flag mode only verdicts phase "tasks"
    # (retry/stuck/next-task/next-chunk/wait/gates/halted/
    # halt-budget).
    #
    # Any other phase is a caller misuse it fails loud on
    # rather than guess a verdict for.
    phase = state.get("phase")
    if phase != "tasks":
        fail(f"no verdict defined for phase '{phase}' (this script only verdicts phase 'tasks')")

    attempts = state["attempts"]
    if not attempts:
        fail("no attempts recorded yet; nothing to verdict for phase 'tasks'")

    # The "current task" is whichever task the LAST entry in
    # attempts[] belongs to -- not tasks[].status, which the
    # orchestrator may lag on.
    current_task = attempts[-1]["task"]
    last_result = attempts[-1]["result"]

    verdict = state["verdicts"].get(current_task)
    needs_repair = current_task in state["reviewed_tasks"] and verdict.action == "retry"
    if verdict and (needs_repair or verdict.action not in ("retry", "pass")):
        emit_verdict(verdict.action, current_task, verdict.reason)
    elif last_result == "pass":
        verdict_pass(state, current_task)
    elif last_result in ("fail", "timeout"):
        if verdict is None:
            fail(f"missing task {current_task}")
        emit_verdict(verdict.action, current_task, verdict.reason)
    else:
        fail(f"unknown attempt result '{last_result}' for task {current_task} "
             f"(expected pass, blocked, fail, or timeout)")


def retains_item(*, field: str, item, after: dict) -> bool:
    entries = after[field]
    if item in entries:
        return True
    if field == "candidates" and not item.get("ruling"):
        mutable = ("ruling", "reason")
    elif field in ("checks", "specialists") and item["outcome"] == "pending":
        mutable = ("outcome", "evidence")
    elif field == "challenges" and item["decision"] == "pending":
        mutable = ("decision", "decision_reason", "revised_diagnosis", "revised_approach")
    elif field == "recoveries" and item["status"] == "pending":
        mutable = ("status",)
    else:
        return False
    evidence = {key: value for key, value in item.items() if key not in mutable}
    return any(evidence.items() <= entry.items() for entry in entries)


def require_saved_evidence(*, before: dict, after: dict, prior_remaining: tuple[str, ...], current: ReviewRound) -> None:
    pending = before["verdict"] == "pending"
    additions = {"challenges", "recoveries"}
    if pending:
        additions.update(("candidates", "checks", "specialists", "remaining", "closed", "verdict"))
    for field, value in before.items():
        if field not in additions and after.get(field) != value:
            raise InvalidHistory(f"Round {before['index']} changed {field}")
    repaired = set(current.closed).intersection(current.attempted)
    if set(prior_remaining).difference(current.remaining, repaired):
        raise InvalidHistory(f"Round {before['index']} lost evidence in remaining")
    for field in additions - {"verdict", "remaining"}:
        for item in before[field]:
            if not retains_item(field=field, item=item, after=after):
                raise InvalidHistory(f"Round {before['index']} lost evidence in {field}")


def require_continuity(*, previous: dict, history: dict, saved: History, proposed: History) -> None:
    assignment = previous["assignment"]
    for field in ("review_id", "base", "mode"):
        if assignment[field] != history["assignment"][field]:
            raise InvalidHistory(f"Review assignment changed {field}")
    prior = list(_deliveries(previous))
    rounds = list(_deliveries(history))
    if len(rounds) < len(prior):
        raise InvalidHistory("Earlier rounds must match the saved review")
    if prior:
        last = len(prior) - 1
        if rounds[:last] != prior[:last]:
            raise InvalidHistory("Earlier rounds must match the saved review")
        require_saved_evidence(before=prior[last], after=rounds[last],
                               prior_remaining=saved.rounds[last].remaining, current=proposed.rounds[last])


def complete_delivery(*, attempts: list[dict], delivery: dict, verdict: str) -> None:
    delivery["result"] = verdict
    start = attempts.index(delivery)
    later = attempts[start:]
    siblings = [attempt for attempt in later if attempt["task"] != delivery["task"]]
    own = [attempt for attempt in later if attempt["task"] == delivery["task"]]
    attempts[start:] = siblings + own


def record_rounds(*, attempts: list[dict], task_id: str, history: History, deliveries: list[dict],
                  saved: History | None) -> None:
    for position, current in enumerate(history.rounds):
        reference = {"review_id": current.review_id, "index": current.index}
        if position < len(deliveries):
            delivery = deliveries[position]
            is_latest_round = position == len(history.rounds) - 1
            action_changed = is_latest_round and saved is not None and decide(saved).actions != decide(history).actions
            if delivery["result"] != current.verdict or action_changed:
                complete_delivery(attempts=attempts, delivery=delivery, verdict=current.verdict)
        else:
            attempt = {"task": task_id, "result": current.verdict, "review": reference}
            if current.verdict == "fail":
                attempt["signature"] = ", ".join(current.remaining)
            attempts.append(attempt)


def saved_deliveries(*, task: dict, legacy: list[dict], deliveries: list[dict]) -> History | None:
    previous = task.get("review_history")
    if previous is None:
        if deliveries:
            raise InvalidHistory(f"Missing review history for task {task['id']}")
        return None
    assignment = previous["assignment"]
    saved = validate_record({**previous, "legacy_attempts": legacy}, expected_assignment=assignment,
                            actual_revision=assignment["revision"])
    unmatched, _ = delivery_verdict(saved, deliveries)
    if unmatched or len(deliveries) != len(saved.rounds):
        raise InvalidHistory(f"Task {task['id']} requires matching review deliveries")
    return saved


def require_valid_delivery(*, task_id: str, history: History) -> None:
    if not history.rounds:
        return
    if history.rounds_spent > _limit(history):
        raise InvalidHistory(f"Task {task_id} exceeds the review allowance")
    decision = decide(history)
    verdict = history.rounds[-1].verdict
    if verdict == decision.result:
        return
    if verdict == "fail" and decision.reasons == ("The review allowance is exhausted",):
        return
    raise InvalidHistory(f"Task {task_id} cannot record {verdict}: {', '.join(decision.reasons)}")


def apply_review(*, state: dict, update: dict) -> bool:
    task_id = update["task"]
    task, = [item for item in state["tasks"] if item["id"] == task_id]
    previous = task.get("review_history")
    proposed = update["review_history"]
    reviews = [a for a in state["attempts"] if a["task"] == task_id and "review" in a]
    legacy = [a for a in reviews if isinstance(a["review"], dict) and "head" in a["review"]]
    history = task_history({**task, "review_history": proposed}, legacy)
    require_valid_delivery(task_id=task_id, history=history)
    deliveries = reviews[len(legacy):]
    saved = saved_deliveries(task=task, legacy=legacy, deliveries=deliveries)
    if previous == proposed:
        return False
    if update["previous"] != previous:
        raise InvalidHistory(f"Review for task {task_id} changed since the last read")
    if saved is not None:
        require_continuity(previous=previous, history=proposed, saved=saved, proposed=history)
    record_rounds(attempts=state["attempts"], task_id=task_id, history=history, deliveries=deliveries, saved=saved)
    task["review_history"] = proposed
    return True


def save_review(*, path: Path, update_path: Path) -> None:
    try:
        update = load_state(update_path)
        with path.with_name(path.name + ".lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            state = load_state(path)
            if apply_review(state=state, update=update):
                write_text_atomically(path, json.dumps(state, indent=2) + "\n", path.name + ".")
    except (OSError, ValueError, KeyError, TypeError) as error:
        fail(f"cannot save review for {path}: {error}")


def main(argv: list) -> int:
    if len(argv) == 2 and argv[0] == SAVE_REVIEW and argv[1] in HELP_FLAGS:
        print_save_review_help()
        return 0
    if len(argv) == 3 and argv[0] == SAVE_REVIEW:
        save_review(path=Path(argv[1]), update_path=Path(argv[2]))
        return 0
    if argv and argv[0] in HELP_FLAGS:
        sys.stdout.write(USAGE)
        return 0

    mode = "verdict"
    if argv and argv[0] in ("--budget", "--next-eligible", "--eligible-set"):
        mode = argv[0].lstrip("-")
        argv = argv[1:]

    if len(argv) != 1:
        sys.stderr.write(USAGE)
        return 1

    state_file = Path(argv[0])
    state = dispatch_state(load_state(state_file))
    status = compute_budget_status(state)

    if mode == "budget":
        emit_budget(status.exhausted, status.non_pass_dispatches, status.budget_threshold,
                    budget_clause(status, verb="vs."))
    elif mode == "next-eligible":
        report_next_eligible(state, status)
    elif mode == "eligible-set":
        report_eligible_set(state, status)
    else:
        verdict_latest_attempt(state, status)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

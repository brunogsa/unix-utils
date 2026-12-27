# Hand-written companion to the generated golden table in
# implement-loop-state.test.py.
#
# /implement records one attempt per chunk dispatch, so a big
# task split into many passing chunks must not read as a task
# that keeps failing.
#
# Kept in its own file because the golden file is regenerated
# wholesale by capture-script-behavior.py, which would drop any
# test added to it by hand.

import json
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parent.parent / "implement-loop-state.py"


def attempt(result: str, signature: str) -> dict:
    return {"task": "4", "result": result, "signature": signature}


def verdict_for(tmp_path: Path, attempts: list, *, single_task=False, gate_dispatches=0,
                history=None, flag="", siblings=()) -> dict:
    # Four tasks, not one: the batch dispatch budget is 4 per
    # task plus 2, so four tasks keep it far above any case's
    # failed attempts and halt-budget never preempts the
    # attempt cap under test.
    state = {
        "phase": "tasks",
        "tasks": [
            {"id": "1", "status": "done", "depends_on": []},
            {"id": "2", "status": "done", "depends_on": []},
            {"id": "3", "status": "done", "depends_on": []},
            {"id": "4", "status": "in_progress", "depends_on": []},
        ],
        "attempts": attempts,
        "gate_dispatches": gate_dispatches,
    }
    if single_task:
        state["tasks"] = state["tasks"][-1:]
    if history is not None:
        state["tasks"][-1].update(
            review_history=history, review_assignment=history["assignment"],
            head=history["assignment"]["revision"],
        )
    if flag:
        state["tasks"][-1]["status"] = "pending"
    state["tasks"].extend(siblings)
    state_path = tmp_path / "state.json"
    state_path.write_text(json.dumps(state))
    run = subprocess.run(
        [sys.executable, str(SCRIPT), *([flag] if flag else []), str(state_path)],
        capture_output=True, text=True, check=True,
    )
    return json.loads(run.stdout)


SIG_DB = "TypeError at core/src/orders/create-order.ts:41"
SIG_LINT = "eslint no-unused-vars at core/src/orders/mapper.ts:12"
SIG_TIMEOUT = "jest timed out after 600000 ms"
SIG_IMPORT = "Cannot find module '@integrator-lib/shared'"


def test_retries_a_task_whose_passing_chunks_outnumber_its_failures(tmp_path):
    verdict = verdict_for(tmp_path, [
        attempt("pass", "n/a"),
        attempt("fail", SIG_DB),
        attempt("pass", "n/a"),
        attempt("pass", "n/a"),
        attempt("pass", "n/a"),
        attempt("pass", "n/a"),
        attempt("fail", SIG_LINT),
    ])

    assert verdict == {
        "action": "retry",
        "task": "4",
        "reason": "task 4 failed attempt 2 of 4; retry",
    }


def test_still_stops_a_task_after_four_distinct_failures_interleaved_with_passing_chunks(tmp_path):
    verdict = verdict_for(tmp_path, [
        attempt("fail", SIG_DB),
        attempt("pass", "n/a"),
        attempt("fail", SIG_LINT),
        attempt("timeout", SIG_TIMEOUT),
        attempt("pass", "n/a"),
        attempt("fail", SIG_IMPORT),
    ])

    assert verdict == {
        "action": "stuck",
        "task": "4",
        "reason": "task 4 exceeded the 3-attempt cap without a consistent pass",
    }


def test_detects_a_repeating_failure_even_when_a_passing_chunk_sits_between_the_repeats(tmp_path):
    verdict = verdict_for(tmp_path, [
        attempt("fail", SIG_DB),
        attempt("pass", "n/a"),
        attempt("fail", SIG_DB),
        attempt("fail", SIG_DB),
    ])

    assert verdict == {
        "action": "stuck",
        "task": "4",
        "reason": "task 4 repeated the same failure signature 3 times in a row",
    }


def test_does_not_count_a_passing_chunk_as_a_repeat_of_unsigned_timeouts(tmp_path):
    verdict = verdict_for(tmp_path, [
        attempt("timeout", ""),
        attempt("pass", ""),
        attempt("timeout", ""),
    ])

    assert verdict == {
        "action": "retry",
        "task": "4",
        "reason": "task 4 failed attempt 2 of 4; retry",
    }


def failed_review(revision: str, *, findings: list, resolved: list) -> dict:
    return {
        **attempt("fail", ", ".join(findings)),
        "review": {"head": revision * 40, "open": findings, "resolved": resolved},
    }


@pytest.fixture
def reviews():
    return [
        failed_review("a", findings=["missing-import"], resolved=[]),
        failed_review("b", findings=["wrong-count"], resolved=["missing-import"]),
        failed_review("c", findings=["stale-state", "lost-update"], resolved=["wrong-count"]),
        failed_review("d", findings=["empty-input"], resolved=[" Lost-Update ", "STALE-STATE"]),
        failed_review("e", findings=["bad-order"], resolved=["empty-input"]),
        failed_review("f", findings=["missing-field"], resolved=["bad-order"]),
    ]


@pytest.mark.parametrize("count", [4, 5])
def test_retries_after_review_confirms_every_previous_finding_fixed_on_a_new_revision(
    tmp_path, reviews, count,
):
    verdict = verdict_for(tmp_path, reviews[:count], single_task=True)

    assert verdict["action"] == "retry"
    assert verdict["task"] == "4"


def test_compares_reviews_only_with_the_same_tasks_previous_failure(tmp_path, reviews):
    sibling = {**failed_review("d", findings=["empty-input"], resolved=[]), "task": "3"}
    attempts = [*reviews[:3], sibling, attempt("pass", "chunk complete"), reviews[3]]

    verdict = verdict_for(tmp_path, attempts)

    assert verdict["action"] == "retry"
    assert verdict["task"] == "4"


def test_verified_reviews_can_follow_ordinary_failures(tmp_path, reviews):
    attempts = [
        attempt("fail", SIG_DB),
        attempt("timeout", SIG_TIMEOUT),
        failed_review("c", findings=["stale-state", "lost-update"], resolved=[]),
        reviews[3],
    ]

    verdict = verdict_for(tmp_path, attempts, single_task=True)

    assert verdict["action"] == "retry"
    assert verdict["task"] == "4"


def test_stops_when_an_earlier_finding_disappears_without_a_confirmed_fix(tmp_path, reviews):
    first = failed_review("a", findings=["missing-import", "wrong-path"], resolved=[])

    verdict = verdict_for(tmp_path, [first, *reviews[1:4]], single_task=True)

    assert verdict["action"] == "stuck"


def test_stops_when_an_earlier_review_marks_a_finding_both_open_and_fixed(tmp_path, reviews):
    reviews[1]["review"]["open"].append(" Missing-Import ")
    reviews[2]["review"]["resolved"].append("missing-import")

    verdict = verdict_for(tmp_path, reviews[:4], single_task=True)

    assert verdict["action"] == "stuck"


def test_stops_when_an_earlier_review_claims_a_fix_on_the_same_revision(tmp_path, reviews):
    second = failed_review("a", findings=["wrong-count"], resolved=["missing-import"])

    verdict = verdict_for(tmp_path, [reviews[0], second, *reviews[2:4]], single_task=True)

    assert verdict["action"] == "stuck"


def test_retries_when_a_finding_stays_open_until_a_later_review_confirms_the_fix(tmp_path, reviews):
    first = failed_review("a", findings=["missing-import", " Wrong-Count "], resolved=[])

    verdict = verdict_for(tmp_path, [first, *reviews[1:4]], single_task=True)

    assert verdict["action"] == "retry"


@pytest.mark.parametrize(("resolved", "action"), [
    pytest.param([], "stuck", id="finding disappeared after timeout"),
    pytest.param(["missing-import"], "retry", id="fix confirmed after timeout"),
])
def test_a_timeout_preserves_open_findings_for_the_next_review(tmp_path, reviews, resolved, action):
    attempts = [
        reviews[0],
        attempt("timeout", SIG_TIMEOUT),
        failed_review("c", findings=["stale-state"], resolved=resolved),
        failed_review("d", findings=["empty-input"], resolved=["stale-state"]),
    ]

    verdict = verdict_for(tmp_path, attempts, single_task=True)

    assert verdict["action"] == action


@pytest.mark.parametrize("failure", [attempt("timeout", SIG_TIMEOUT), attempt("fail", SIG_DB)])
def test_resumes_older_attempts_without_dropping_earlier_failures_or_inferring_success(tmp_path, reviews, failure):
    attempts = [*reviews[:3], failure, reviews[3]]
    budget = verdict_for(tmp_path, attempts, single_task=True, flag="--budget")
    assert budget["non_pass_dispatches"] == 1
    assert verdict_for(tmp_path, attempts, single_task=True)["action"] == "retry"
    attempts.extend([attempt("fail", SIG_LINT), attempt("fail", SIG_IMPORT), attempt("timeout", SIG_TIMEOUT)])
    assert verdict_for(tmp_path, attempts, single_task=True)["action"] == "stuck"


@pytest.mark.parametrize(("count", "gates"), [(6, 0), (5, 1), (4, 2)])
def test_only_unrelated_gates_spend_the_batch_budget_during_review(tmp_path, reviews, count, gates):
    verdict = verdict_for(tmp_path, reviews[:count], single_task=True, gate_dispatches=gates)

    assert verdict["action"] == "retry"
    assert verdict["task"] == "4"
    assert verdict_for(tmp_path, reviews[:count], single_task=True, gate_dispatches=6)["action"] == "halt-budget"


@pytest.mark.parametrize(("index", "field", "value"), [
    pytest.param(3, "head", "c" * 40, id="unchanged revision"),
    pytest.param(3, "head", "abcdef", id="short revision"),
    pytest.param(3, "head", "A" * 40, id="uppercase revision"),
    pytest.param(3, "head", "z" * 40, id="non-hex revision"),
    pytest.param(2, "head", None, id="invalid previous revision"),
    pytest.param(2, "open", [], id="no previous findings"),
    pytest.param(2, "open", ["stale-state", "lost-update", " LOST-UPDATE "], id="duplicate prior key"),
    pytest.param(3, "open", [], id="no current findings"),
    pytest.param(3, "open", "empty-input", id="scalar findings"),
    pytest.param(3, "open", [" "], id="blank finding"),
    pytest.param(3, "open", [None], id="non-string finding"),
    pytest.param(3, "open", ["empty-input", " EMPTY-INPUT "], id="duplicate finding"),
    pytest.param(3, "open", ["empty-input", " LOST-UPDATE "], id="still open alongside new"),
    pytest.param(3, "open", [" Wrong-Count "], id="earlier finding returned"),
    pytest.param(3, "resolved", ["lost-update"], id="partial resolution"),
    pytest.param(3, "resolved", ["lost-update", "stale-state", "other"], id="extra resolution"),
    pytest.param(3, "resolved", ["lost-update", "stale-state", " LOST-UPDATE "], id="duplicate resolution"),
    pytest.param(3, "resolved", ["lost-update", "stale-state", " "], id="blank resolution"),
    pytest.param(3, "resolved", None, id="null resolutions"),
])
def test_stops_for_reconciliation_when_older_review_evidence_is_inconsistent(tmp_path, reviews, index, field, value):
    reviews[index]["review"][field] = value

    verdict = verdict_for(tmp_path, reviews[:4], single_task=True)

    assert verdict["action"] == "stuck"
    assert verdict["task"] == "4"
    assert "review" in verdict["reason"].lower()


@pytest.mark.parametrize("index", [2, 3], ids=["previous", "current"])
@pytest.mark.parametrize("review", [None, [], {}, {"head": "d" * 40, "open": ["new"]}])
def test_stops_when_either_review_is_missing_or_incomplete(tmp_path, reviews, index, review):
    reviews[index]["review"] = review

    verdict = verdict_for(tmp_path, reviews[:4], single_task=True)

    assert verdict["action"] == "stuck"


@pytest.mark.parametrize("index", [2, 3], ids=["previous", "current"])
def test_timeouts_cannot_establish_review_progress(tmp_path, reviews, index):
    reviews[index]["result"] = "timeout"

    verdict = verdict_for(tmp_path, reviews[:4], single_task=True)

    assert verdict["action"] == "stuck"


def test_a_human_block_stops_even_with_review_progress(tmp_path, reviews):
    reviews[3]["result"] = "blocked"

    verdict = verdict_for(tmp_path, reviews[:4], single_task=True)

    assert verdict == {
        "action": "stuck",
        "task": "4",
        "reason": "task 4 reported blocked; only the human can clear it, so no retry is issued",
    }


def test_repeated_review_signatures_do_not_override_verified_fixes(tmp_path, reviews):
    for number, review in enumerate(reviews[1:4], start=1):
        review["signature"] = f"Review failure at /tmp/task-{number} line {number}"

    verdict = verdict_for(tmp_path, reviews[:4], single_task=True)

    assert verdict["action"] == "retry"
    assert verdict["task"] == "4"


DEFECT = "lost-update"
REVISED_APPROACH = "Lock the state file before reading it"


def review_history(count, *, reassessment=None, mixed=False):
    assignment = {
        "review_id": "task-4", "scope": "orders.py", "criteria": ["Preserve concurrent updates"],
        "reviewers": ["harness-reviewer"], "checks": ["pytest"], "mode": "automatic",
        "base": "0" * 40, "revision": f"{count:040x}",
    }
    rounds = []
    for index in range(1, count + 1):
        revision = f"{index:040x}"
        stamp = {"round": index, "revision": revision}
        repairs = {}
        if index > 1:
            repairs[DEFECT] = REVISED_APPROACH if index == 4 else f"Retry the write {index} times"
        if mixed and index == 2:
            repairs["stale-state"] = "Reload state after writing"
        rounds.append({
            "review_id": assignment["review_id"], "index": index, "revision": revision,
            "scope": assignment["scope"], "criteria": assignment["criteria"],
            "prior_revision": rounds[-1]["revision"] if rounds else None,
            "previous_verdict": "fail" if rounds else None, "comparison": "full", "verdict": "fail",
            "attempted": list(repairs), "repairs": repairs,
            "remaining": [DEFECT, "stale-state"] if mixed and index == 1 else [DEFECT],
            "closed": ["stale-state"] if mixed and index == 2 else [],
            "candidates": [], "challenges": [], "recoveries": [],
            "specialists": [{**stamp, "name": "harness-reviewer", "outcome": "fail", "evidence": "Lost update"}],
            "checks": [{**stamp, "name": "pytest", "outcome": "pass", "evidence": "12 passed"}],
        })
    for key in rounds[0]["remaining"]:
        rounds[0]["candidates"].append({
            "id": key, "aliases": [], "category": "requirement", "evidence": f"orders.py reproduces {key}",
            "ruling": "confirmed", "reason": "Concurrent order writes race", "ruling_id": key,
            "ruling_revision": rounds[0]["revision"], "ruling_round": 1,
        })
    if reassessment:
        rounds[2]["challenges"].append({
            "id": DEFECT, "round": 3, "reason": "Two repairs stalled",
            "prior_diagnosis": "Slow write", "revised_diagnosis": "Concurrent reads of stale data",
            "revised_approach": REVISED_APPROACH, "decision": reassessment,
            "decision_reason": "Replayed the concurrent writes",
        })
    return {"assignment": assignment, "rounds": rounds}


def review_attempts(history):
    return [
        {**attempt("fail", DEFECT), "review": {"review_id": entry["review_id"], "index": entry["index"]}}
        for entry in history["rounds"]
    ]


def test_continues_after_mixed_review_progress_without_relaxing_the_limit_on_unrelated_failures(tmp_path):
    history = review_history(2, mixed=True)
    attempts = [attempt("fail", SIG_DB), attempt("timeout", SIG_TIMEOUT), *review_attempts(history)]
    assert verdict_for(tmp_path, attempts, history=history)["action"] == "retry"
    attempts.extend([attempt("fail", SIG_LINT), attempt("fail", SIG_IMPORT)])
    assert verdict_for(tmp_path, attempts, history=history)["action"] == "stuck"


def test_challenges_the_diagnosis_when_discovery_and_two_stalled_repairs_share_one_review_signature(tmp_path):
    history = review_history(3)
    verdict = verdict_for(tmp_path, review_attempts(history), history=history)
    assert verdict["action"] == "challenge"
    assert verdict["task"] == "4"
    assert DEFECT in verdict["reason"]


def test_refuses_a_premature_retry_and_allows_it_once_the_changed_diagnosis_and_approach_are_accepted(tmp_path):
    history = review_history(3, reassessment="pending")
    attempts = review_attempts(history)
    assert verdict_for(tmp_path, attempts, history=history)["action"] == "challenge"
    history["rounds"][2]["challenges"][0]["decision"] = "accepted"
    assert verdict_for(tmp_path, attempts, history=history)["action"] == "retry"


def test_routes_the_same_signature_to_recovery_after_a_revised_diagnosis_and_a_third_stalled_repair(tmp_path):
    history = review_history(4, reassessment="accepted")
    verdict = verdict_for(tmp_path, review_attempts(history), history=history)
    assert verdict["action"] == "recovery"
    assert verdict["task"] == "4"
    assert DEFECT in verdict["reason"]


def test_still_halts_repeated_identical_failures_outside_review(tmp_path):
    history = review_history(2)
    attempts = [attempt("fail", SIG_DB), *review_attempts(history), attempt("fail", SIG_DB), attempt("fail", SIG_DB)]
    verdict = verdict_for(tmp_path, attempts, history=history)
    assert verdict["action"] == "stuck"
    assert "same failure signature" in verdict["reason"]


@pytest.mark.parametrize("flag", ["--next-eligible", "--eligible-set"])
@pytest.mark.parametrize("count,decision", [(3, "pending"), (4, "accepted")])
def test_keeps_independent_tasks_eligible_while_a_disputed_task_awaits_recovery(tmp_path, flag, count, decision):
    history = review_history(count, reassessment=decision)
    siblings = [
        {"id": "5", "status": "pending", "depends_on": ["4"]},
        {"id": "6", "status": "pending", "depends_on": []},
    ]
    report = verdict_for(tmp_path, review_attempts(history), history=history, flag=flag, siblings=siblings)
    if flag == "--next-eligible":
        assert report["task"] == "6"
    else:
        assert report["tasks"] == ["6"]
        assert report["exhausted"] is False


@pytest.mark.parametrize("flag", ["", "--next-eligible", "--eligible-set"])
@pytest.mark.parametrize("failure", [
    "human", "missing repair", "other review", "missing round", "missing delivery", "wrong task", "wrong revision",
])
def test_holds_a_task_with_a_human_stop_or_unverified_review_evidence(tmp_path, flag, failure):
    history = review_history(2)
    attempts = review_attempts(history)
    if failure == "human":
        attempts.append(attempt("blocked", "Awaiting the user's decision"))
    elif failure == "missing repair":
        history["rounds"][1]["repairs"] = {}
    elif failure == "other review":
        attempts[-1]["review"]["review_id"] = "task-5"
    elif failure == "missing round":
        attempts[-1]["review"]["index"] = 3
    elif failure == "wrong task":
        attempts[0]["task"] = "3"
    elif failure == "wrong revision":
        history["rounds"][1]["specialists"][0]["revision"] = history["rounds"][0]["revision"]
    else:
        attempts.pop(0)
    report = verdict_for(tmp_path, attempts, history=history, flag=flag, single_task=True)
    if flag == "--next-eligible":
        assert report["task"] == "none"
    elif flag == "--eligible-set":
        assert report["tasks"] == []
    else:
        assert report["action"] == "stuck"


def test_counts_legacy_rounds_and_keeps_unverified_findings_open_when_resuming_structured_reviews(tmp_path):
    history = review_history(1)
    older = [failed_review(head, findings=[DEFECT], resolved=[]) for head in "abcdef0"]
    attempts = [*older, *review_attempts(history)]
    assert verdict_for(tmp_path, attempts, history=history)["action"] == "stuck"
    assert verdict_for(tmp_path, attempts[1:], history=history)["action"] == "retry"
    older[1]["review"]["open"].append("omitted-finding")
    assert verdict_for(tmp_path, attempts[1:], history=history)["action"] == "stuck"


@pytest.mark.parametrize("flag", ["", "--next-eligible", "--eligible-set"])
def test_an_accepted_reassessment_releases_only_the_verified_task_for_repair(tmp_path, flag):
    history = review_history(3, reassessment="accepted")
    report = verdict_for(tmp_path, review_attempts(history), history=history, single_task=True, flag=flag)
    if flag == "--next-eligible":
        assert report["task"] == "4"
    elif flag == "--eligible-set":
        assert report["tasks"] == ["4"]
    else:
        assert report["action"] == "retry"


def test_only_matching_recorded_review_attempts_are_free_of_ordinary_dispatch_charges(tmp_path):
    history = review_history(2)
    attempts = review_attempts(history)
    budget = verdict_for(tmp_path, attempts, history=history, single_task=True, flag="--budget")
    assert budget["non_pass_dispatches"] == 0
    attempts.append({**attempt("fail", SIG_DB), "review": {"review_id": "task-5", "index": 2}})
    budget = verdict_for(tmp_path, attempts, history=history, single_task=True, flag="--budget")
    assert budget["non_pass_dispatches"] == 1

from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
import json
import subprocess
import sys
from threading import Barrier
from pathlib import Path
from typing import NamedTuple

import pytest

SCRIPT = Path(__file__).resolve().parent.parent / "implement-loop-state.py"
sys.path.insert(0, str(SCRIPT.parents[3] / "lib"))
from review.decisions import decide
from review.history import validate_record


def attempt(result: str, signature: str) -> dict:
    return {"task": "4", "result": result, "signature": signature}


class DispatchScenario(NamedTuple):
    single_task: bool = False
    history: dict | None = None
    siblings: tuple[dict, ...] = ()


SINGLE_TASK = DispatchScenario(single_task=True)


def verdict_for(tmp_path: Path, attempts: list, *, scenario: DispatchScenario = DispatchScenario(),
                gate_dispatches=0, flag="") -> dict:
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
    if scenario.single_task:
        state["tasks"] = state["tasks"][-1:]
    history = scenario.history
    if history is not None:
        state["tasks"][-1].update(
            review_history=history, review_assignment=history["assignment"],
            head=history["assignment"]["revision"],
        )
    if flag:
        state["tasks"][-1]["status"] = "pending"
    state["tasks"].extend(scenario.siblings)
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


def test_retries_a_task_whose_recorded_passes_outnumber_its_failures(tmp_path):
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


def test_still_stops_a_task_after_four_distinct_failures_interleaved_with_passes(tmp_path):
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


def test_detects_a_repeating_failure_even_when_a_pass_sits_between_the_repeats(tmp_path):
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


def test_does_not_count_a_pass_as_a_repeat_of_unsigned_timeouts(tmp_path):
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


@pytest.mark.parametrize("count", [2, 3])
def test_retries_after_review_confirms_every_previous_finding_fixed_on_a_new_revision(
    tmp_path, reviews, count,
):
    verdict = verdict_for(tmp_path, reviews[:count], scenario=SINGLE_TASK)

    assert verdict["action"] == "retry"
    assert verdict["task"] == "4"


def test_compares_reviews_only_with_the_same_tasks_previous_failure(tmp_path, reviews):
    sibling = {**failed_review("d", findings=["empty-input"], resolved=[]), "task": "3"}
    attempts = [*reviews[:2], sibling, attempt("pass", "task complete"), reviews[2]]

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

    verdict = verdict_for(tmp_path, attempts, scenario=SINGLE_TASK)

    assert verdict["action"] == "retry"
    assert verdict["task"] == "4"


def test_stops_when_an_earlier_finding_disappears_without_a_confirmed_fix(tmp_path, reviews):
    first = failed_review("a", findings=["missing-import", "wrong-path"], resolved=[])

    verdict = verdict_for(tmp_path, [first, *reviews[1:3]], scenario=SINGLE_TASK)

    assert verdict["action"] == "stuck"


def test_stops_when_an_earlier_review_marks_a_finding_both_open_and_fixed(tmp_path, reviews):
    reviews[1]["review"]["open"].append(" Missing-Import ")
    reviews[2]["review"]["resolved"].append("missing-import")

    verdict = verdict_for(tmp_path, reviews[:4], scenario=SINGLE_TASK)

    assert verdict["action"] == "stuck"


def test_stops_when_an_earlier_review_claims_a_fix_on_the_same_revision(tmp_path, reviews):
    second = failed_review("a", findings=["wrong-count"], resolved=["missing-import"])

    verdict = verdict_for(tmp_path, [reviews[0], second, *reviews[2:4]], scenario=SINGLE_TASK)

    assert verdict["action"] == "stuck"


def test_retries_when_a_finding_stays_open_until_a_later_review_confirms_the_fix(tmp_path, reviews):
    first = failed_review("a", findings=["missing-import", " Wrong-Count "], resolved=[])

    verdict = verdict_for(tmp_path, [first, *reviews[1:3]], scenario=SINGLE_TASK)

    assert verdict["action"] == "retry"


def test_stops_after_four_legacy_review_failures_even_when_only_a_new_finding_remains(tmp_path, reviews):
    verdict = verdict_for(tmp_path, reviews[:4], scenario=SINGLE_TASK)

    assert verdict["action"] == "stuck"
    assert verdict["task"] == TASK_ID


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

    verdict = verdict_for(tmp_path, attempts, scenario=SINGLE_TASK)

    assert verdict["action"] == action


@pytest.mark.parametrize("failure", [attempt("timeout", SIG_TIMEOUT), attempt("fail", SIG_DB)])
def test_resumes_older_attempts_without_dropping_earlier_failures_or_inferring_success(tmp_path, reviews, failure):
    attempts = [*reviews[:2], failure, reviews[2]]
    budget = verdict_for(tmp_path, attempts, scenario=SINGLE_TASK, flag="--budget")
    assert budget["non_pass_dispatches"] == 1
    assert verdict_for(tmp_path, attempts, scenario=SINGLE_TASK)["action"] == "retry"
    attempts.extend([attempt("fail", SIG_LINT), attempt("fail", SIG_IMPORT), attempt("timeout", SIG_TIMEOUT)])
    assert verdict_for(tmp_path, attempts, scenario=SINGLE_TASK)["action"] == "stuck"


@pytest.mark.parametrize(("count", "gates"), [(3, 0), (2, 1), (1, 2)])
def test_only_unrelated_gates_spend_the_batch_budget_during_review(tmp_path, reviews, count, gates):
    verdict = verdict_for(tmp_path, reviews[:count], scenario=SINGLE_TASK, gate_dispatches=gates)

    assert verdict["action"] == "retry"
    assert verdict["task"] == "4"
    assert verdict_for(tmp_path, reviews[:count], scenario=SINGLE_TASK, gate_dispatches=6)["action"] == "halt-budget"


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

    verdict = verdict_for(tmp_path, reviews[:4], scenario=SINGLE_TASK)

    assert verdict["action"] == "stuck"
    assert verdict["task"] == "4"
    assert "review" in verdict["reason"].lower()


@pytest.mark.parametrize("index", [2, 3], ids=["previous", "current"])
@pytest.mark.parametrize("review", [None, [], {}, {"head": "d" * 40, "open": ["new"]}])
def test_stops_when_either_review_is_missing_or_incomplete(tmp_path, reviews, index, review):
    reviews[index]["review"] = review

    verdict = verdict_for(tmp_path, reviews[:4], scenario=SINGLE_TASK)

    assert verdict["action"] == "stuck"


@pytest.mark.parametrize("index", [2, 3], ids=["previous", "current"])
def test_timeouts_cannot_establish_review_progress(tmp_path, reviews, index):
    reviews[index]["result"] = "timeout"

    verdict = verdict_for(tmp_path, reviews[:4], scenario=SINGLE_TASK)

    assert verdict["action"] == "stuck"


def test_a_human_block_stops_even_with_review_progress(tmp_path, reviews):
    reviews[3]["result"] = "blocked"

    verdict = verdict_for(tmp_path, reviews[:4], scenario=SINGLE_TASK)

    assert verdict == {
        "action": "stuck",
        "task": "4",
        "reason": "task 4 reported blocked; only the human can clear it, so no retry is issued",
    }


def test_repeated_review_signatures_do_not_override_verified_fixes(tmp_path, reviews):
    for number, review in enumerate(reviews[1:3], start=1):
        review["signature"] = f"Review failure at /tmp/task-{number} line {number}"

    verdict = verdict_for(tmp_path, reviews[:3], scenario=SINGLE_TASK)

    assert verdict["action"] == "retry"
    assert verdict["task"] == "4"


DEFECT = "lost-update"
REVISED_APPROACH = "Lock the state file before reading it"


def stalled_review_round(assignment, *, index, previous):
    revision = f"{index:040x}"
    stamp = {"round": index, "revision": revision}
    repairs = {}
    if index > 1:
        repairs[DEFECT] = REVISED_APPROACH if index == 3 else f"Retry the write {index} times"
    return {
        "review_id": assignment["review_id"], "index": index, "revision": revision,
        "scope": assignment["scope"], "criteria": assignment["criteria"],
        "prior_revision": previous["revision"] if previous else None,
        "previous_verdict": "fail" if previous else None, "comparison": "full", "verdict": "fail",
        "attempted": list(repairs), "repairs": repairs,
        "remaining": [DEFECT], "closed": [],
        "candidates": [], "challenges": [], "recoveries": [],
        "specialists": [{**stamp, "name": "harness-reviewer", "outcome": "fail", "evidence": "Lost update"}],
        "checks": [{**stamp, "name": "pytest", "outcome": "pass", "evidence": "12 passed"}],
    }


def review_history(count, *, reassessment=None, mixed=False):
    assignment = {
        "review_id": "task-4", "scope": "orders.py", "criteria": ["Preserve concurrent updates"],
        "reviewers": ["harness-reviewer"], "checks": ["pytest"], "mode": "automatic",
        "base": "0" * 40, "revision": f"{count:040x}",
    }
    rounds = []
    for index in range(1, count + 1):
        previous = rounds[-1] if rounds else None
        rounds.append(stalled_review_round(assignment, index=index, previous=previous))
    if mixed:
        rounds[0]["remaining"].append("stale-state")
        if len(rounds) > 1:
            second = rounds[1]
            second["attempted"].append("stale-state")
            second["repairs"]["stale-state"] = "Reload state after writing"
            second["closed"].append("stale-state")
    for key in rounds[0]["remaining"]:
        rounds[0]["candidates"].append({
            "id": key, "aliases": [], "category": "requirement", "evidence": f"orders.py reproduces {key}",
            "ruling": "confirmed", "reason": "Concurrent order writes race", "ruling_id": key,
            "ruling_revision": rounds[0]["revision"], "ruling_round": 1,
        })
    if reassessment:
        rounds[1]["challenges"].append({
            "id": DEFECT, "round": 2, "reason": "The first repair stalled",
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
    scenario = DispatchScenario(history=history)
    assert verdict_for(tmp_path, attempts, scenario=scenario)["action"] == "challenge"
    attempts.extend([attempt("fail", SIG_LINT), attempt("fail", SIG_IMPORT)])
    assert verdict_for(tmp_path, attempts, scenario=scenario)["action"] == "stuck"


def test_challenges_the_diagnosis_when_discovery_and_one_stalled_repair_share_one_review_signature(tmp_path):
    history = review_history(2)
    scenario = DispatchScenario(history=history)
    verdict = verdict_for(tmp_path, review_attempts(history), scenario=scenario)
    assert verdict["action"] == "challenge"
    assert verdict["task"] == "4"
    assert DEFECT in verdict["reason"]


def test_refuses_a_premature_retry_and_allows_it_once_the_changed_diagnosis_and_approach_are_accepted(tmp_path):
    history = review_history(2, reassessment="pending")
    attempts = review_attempts(history)
    scenario = DispatchScenario(history=history)
    assert verdict_for(tmp_path, attempts, scenario=scenario)["action"] == "challenge"
    history["rounds"][1]["challenges"][0]["decision"] = "accepted"
    assert verdict_for(tmp_path, attempts, scenario=scenario)["action"] == "retry"


def test_routes_the_same_signature_to_recovery_after_a_revised_diagnosis_and_a_second_stalled_repair(tmp_path):
    history = review_history(3, reassessment="accepted")
    scenario = DispatchScenario(history=history)
    verdict = verdict_for(tmp_path, review_attempts(history), scenario=scenario)
    assert verdict["action"] == "recovery"
    assert verdict["task"] == "4"
    assert DEFECT in verdict["reason"]


def test_still_halts_repeated_identical_failures_outside_review(tmp_path):
    history = review_history(2)
    attempts = [attempt("fail", SIG_DB), *review_attempts(history), attempt("fail", SIG_DB), attempt("fail", SIG_DB)]
    scenario = DispatchScenario(history=history)
    verdict = verdict_for(tmp_path, attempts, scenario=scenario)
    assert verdict["action"] == "stuck"
    assert "same failure signature" in verdict["reason"]


@pytest.mark.parametrize("flag", ["--next-eligible", "--eligible-set"])
@pytest.mark.parametrize("count,decision", [(2, "pending"), (3, "accepted"), (4, "exhausted")])
def test_keeps_independent_tasks_eligible_while_a_disputed_task_awaits_recovery(tmp_path, flag, count, decision):
    history = reviews_without_repair(count) if decision == "exhausted" else review_history(count, reassessment=decision)
    siblings = (
        {"id": "5", "status": "pending", "depends_on": ["4"]},
        {"id": "6", "status": "pending", "depends_on": []},
    )
    scenario = DispatchScenario(history=history, siblings=siblings)
    report = verdict_for(tmp_path, review_attempts(history), scenario=scenario, flag=flag)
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
    scenario = DispatchScenario(history=history, single_task=True)
    report = verdict_for(tmp_path, attempts, scenario=scenario, flag=flag)
    if flag == "--next-eligible":
        assert report["task"] == "none"
    elif flag == "--eligible-set":
        assert report["tasks"] == []
    else:
        assert report["action"] == "stuck"


def test_counts_legacy_rounds_and_keeps_unverified_findings_open_when_resuming_structured_reviews(tmp_path):
    history = review_history(1)
    older = [failed_review(head, findings=[DEFECT], resolved=[]) for head in "abc"]
    attempts = [*older, *review_attempts(history)]
    scenario = DispatchScenario(history=history)
    assert verdict_for(tmp_path, attempts, scenario=scenario)["action"] == "stuck"
    assert verdict_for(tmp_path, attempts[1:], scenario=scenario)["action"] == "retry"
    older[1]["review"]["open"].append("omitted-finding")
    assert verdict_for(tmp_path, attempts[1:], scenario=scenario)["action"] == "stuck"


@pytest.mark.parametrize("flag", ["", "--next-eligible", "--eligible-set"])
def test_an_accepted_reassessment_releases_only_the_verified_task_for_repair(tmp_path, flag):
    history = review_history(2, reassessment="accepted")
    scenario = DispatchScenario(history=history, single_task=True)
    report = verdict_for(tmp_path, review_attempts(history), scenario=scenario, flag=flag)
    if flag == "--next-eligible":
        assert report["task"] == "4"
    elif flag == "--eligible-set":
        assert report["tasks"] == ["4"]
    else:
        assert report["action"] == "retry"


def test_only_matching_recorded_review_attempts_are_free_of_ordinary_dispatch_charges(tmp_path):
    history = review_history(2)
    attempts = review_attempts(history)
    scenario = DispatchScenario(history=history, single_task=True)
    budget = verdict_for(tmp_path, attempts, scenario=scenario, flag="--budget")
    assert budget["non_pass_dispatches"] == 0
    attempts.append({**attempt("fail", SIG_DB), "review": {"review_id": "task-5", "index": 2}})
    budget = verdict_for(tmp_path, attempts, scenario=scenario, flag="--budget")
    assert budget["non_pass_dispatches"] == 1


def test_a_timeout_with_matching_review_references_costs_one_dispatch_and_stops_the_task(tmp_path):
    history = review_history(2)
    attempts = review_attempts(history)
    attempts[-1]["result"] = "timeout"
    scenario = DispatchScenario(history=history, single_task=True)
    budget = verdict_for(tmp_path, attempts, scenario=scenario, flag="--budget")
    assert budget["non_pass_dispatches"] == 1
    assert verdict_for(tmp_path, attempts, scenario=scenario)["action"] == "stuck"


def saved_run(tmp_path, history, *, previous=None, status="pending"):
    task = {
        "id": "4", "status": status, "depends_on": [],
        "head": history["assignment"]["revision"], "review_assignment": history["assignment"],
    }
    attempts = [attempt("pass", "")]
    if previous:
        task["review_history"] = previous
        for reference, entry in zip(review_attempts(previous), previous["rounds"]):
            attempts.append({**reference, "result": entry["verdict"]})
    path = tmp_path / "run.json"
    path.write_text(json.dumps({"phase": "tasks", "tasks": [task], "attempts": attempts, "gate_dispatches": 0}))
    return path


def test_save_review_help_shows_paths_and_update_fields_without_requiring_or_creating_files(tmp_path):
    result = subprocess.run(
        [sys.executable, SCRIPT, "--save-review", "--help"],
        cwd=tmp_path, capture_output=True, text=True,
    )

    assert result.returncode == 0, result.stderr
    assert result.stderr == ""
    assert "--save-review <state-file> <update-file>" in result.stdout
    for field in ("task", "previous", "review_history"):
        assert field in result.stdout
    assert list(tmp_path.iterdir()) == []


def test_save_review_reports_malformed_update_json_and_preserves_saved_state(tmp_path):
    path = saved_run(tmp_path, review_history(1))
    before = path.read_bytes()
    update = tmp_path / "update.json"
    update.write_text('{"task": "4",')

    result = subprocess.run(
        [sys.executable, SCRIPT, "--save-review", path, update], capture_output=True, text=True, timeout=15,
    )

    assert result.returncode == 1
    assert result.stdout == ""
    assert str(update) in result.stderr
    assert "JSON" in result.stderr
    assert path.read_bytes() == before


class ReviewDelivery(NamedTuple):
    name: str = "update"
    barrier: Barrier | None = None


MISSING_SIGNAL = object()


def save_review(path, previous, history, *, delivery=ReviewDelivery(), worker_returned=MISSING_SIGNAL):
    update = path.with_name(f"{delivery.name}.json")
    record = {"task": "4", "previous": previous, "review_history": history}
    if worker_returned is not MISSING_SIGNAL:
        record["worker_returned"] = worker_returned
    update.write_text(json.dumps(record))
    if delivery.barrier:
        delivery.barrier.wait(timeout=10)
    return subprocess.run(
        [sys.executable, SCRIPT, "--save-review", path, update], capture_output=True, text=True,
    )


def report(path, *flags):
    result = subprocess.run([sys.executable, SCRIPT, *flags, path], text=True, capture_output=True)
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout)


def pending_discovery():
    history = review_history(1)
    current = history["rounds"][0]
    current.update(verdict="pending", specialists=[], remaining=[])
    current["candidates"] = [{
        "id": DEFECT, "aliases": [], "category": "requirement", "evidence": f"orders.py reproduces {DEFECT}",
    }]
    return history


def test_resumes_the_unfinished_ruling_and_specialist_on_one_round_without_retrying_the_task(tmp_path):
    pending = pending_discovery()
    path = saved_run(tmp_path, pending)
    result = save_review(path, None, pending)
    assert result.returncode == 0, result.stderr
    state = json.loads(path.read_text())
    assert state["tasks"][0].get("review_history") == pending
    assert [entry["result"] for entry in state["attempts"]] == ["pass", "pending"]
    assert report(path)["action"] == "pending"
    assert DEFECT in report(path)["reason"]
    assert report(path, "--eligible-set")["tasks"] == []
    assert report(path, "--budget")["non_pass_dispatches"] == 0
    assert save_review(path, None, review_history(1)).returncode == 1
    assert json.loads(path.read_text()) == state
    ruled = review_history(1)
    ruled["rounds"][0].update(verdict="pending", specialists=[])
    result = save_review(path, pending, ruled)
    assert result.returncode == 0, result.stderr
    assert "harness-reviewer" in report(path)["reason"]
    completed = review_history(1)
    result = save_review(path, ruled, completed)
    assert result.returncode == 0, result.stderr
    assert report(path)["action"] == "retry"
    assert report(path, "--eligible-set")["tasks"] == ["4"]
    assert [entry["result"] for entry in json.loads(path.read_text())["attempts"]] == ["pass", "fail"]


def test_saves_only_one_of_two_competing_results_for_the_same_prior_implementation_record(tmp_path):
    pending = pending_discovery()
    path = saved_run(tmp_path, pending, previous=pending)
    records = [review_history(1), review_history(1)]
    records[1]["rounds"][0]["specialists"][0]["evidence"] = "Reproduced simultaneous order writes"
    barrier = Barrier(2)
    with path.open() as prior, ThreadPoolExecutor(max_workers=2) as pool:
        writes = [
            pool.submit(save_review, path, pending, record, delivery=ReviewDelivery(f"result-{index}", barrier))
            for index, record in enumerate(records)
        ]
        results = [write.result() for write in writes]
        original = json.load(prior)
    codes = [result.returncode for result in results]
    assert sorted(codes) == [0, 1], [result.stderr for result in results]
    assert original["tasks"][0]["review_history"] == pending
    winner = records[codes.index(0)]
    saved = json.loads(path.read_text())
    assert saved["tasks"][0]["review_history"] == winner
    assert [entry["result"] for entry in saved["attempts"]] == ["pass", "fail"]
    assert report(path)["action"] == "retry"
    assert save_review(path, pending, winner).returncode == 0
    assert json.loads(path.read_text()) == saved
    assert save_review(path, pending, records[codes.index(1)]).returncode == 1
    assert json.loads(path.read_text()) == saved


def test_keeps_a_defect_in_recovery_after_restart_and_blocks_another_repair_or_approval(tmp_path):
    history = review_history(3, reassessment="accepted")
    history["rounds"][-1]["recoveries"] = [{
        "id": DEFECT, "round": 3, "status": "open", "attempts": 2,
        "evidence": "Two orders still overwrite each other", "reason": "Investigate file locking",
    }]
    path = saved_run(tmp_path, history, previous=review_history(2, reassessment="accepted"))
    before = json.loads(path.read_text())
    result = save_review(path, before["tasks"][0]["review_history"], history)
    assert result.returncode == 0, result.stderr
    saved = json.loads(path.read_text())
    assert saved["tasks"][0]["review_history"] == history
    assert report(path)["action"] == "recovery"
    assert DEFECT in report(path)["reason"]
    assert report(path, "--next-eligible")["task"] == "none"
    assert report(path, "--eligible-set")["tasks"] == []
    assert report(path, "--budget")["non_pass_dispatches"] == 0
    replacement = deepcopy(history)
    replacement["rounds"][-1]["recoveries"].clear()
    assert save_review(path, history, replacement).returncode == 1
    approval = review_history(4, reassessment="accepted")
    approval["rounds"][:3] = history["rounds"]
    final = approval["rounds"][-1]
    final.update(verdict="pass", remaining=[], closed=[DEFECT])
    final["specialists"][0].update(outcome="pass", evidence="Both orders saved")
    saved["tasks"][0].update(head=final["revision"], review_assignment=approval["assignment"])
    path.write_text(json.dumps(saved))
    assert save_review(path, history, approval).returncode == 1
    assert json.loads(path.read_text()) == saved


def approved_history():
    history = review_history(2)
    final = history["rounds"][-1]
    final.update(verdict="pass", remaining=[], closed=[DEFECT])
    final["specialists"][0].update(outcome="pass", evidence="Both concurrent writes survived")
    return history


def test_holds_a_resumed_task_when_specialist_approval_covers_only_the_previous_revision(tmp_path):
    history = approved_history()
    current = history["rounds"][-1]
    current["specialists"][0]["revision"] = current["prior_revision"]
    previous = review_history(1)
    path = saved_run(tmp_path, history, previous=previous, status="done")
    before = path.read_bytes()
    result = save_review(path, previous, history)
    assert result.returncode == 1
    assert "revision" in result.stderr.lower()
    assert path.read_bytes() == before
    assert report(path)["action"] == "stuck"
    current["specialists"][0]["revision"] = current["revision"]
    result = save_review(path, previous, history)
    assert result.returncode == 0, result.stderr
    assert report(path)["action"] == "gates"
    assert json.loads(path.read_text())["tasks"][0]["review_history"] == history


@pytest.mark.parametrize("change", ["identity", "evidence", "head"])
def test_refuses_to_replace_prior_evidence_or_accept_the_wrong_assignment_or_revision(tmp_path, change):
    previous = review_history(1)
    history = approved_history()
    path = saved_run(tmp_path, history, previous=previous)
    if change == "identity":
        history["assignment"]["review_id"] = "task-9"
        for entry in history["rounds"]:
            entry["review_id"] = "task-9"
    elif change == "evidence":
        history["rounds"][0]["checks"][0]["evidence"] = "Edited the original run"
    else:
        state = json.loads(path.read_text())
        state["tasks"][0]["head"] = "f" * 40
        path.write_text(json.dumps(state))
    before = path.read_bytes()
    assert save_review(path, previous, history).returncode == 1
    assert path.read_bytes() == before


def test_preserves_a_human_stop_when_a_delayed_approval_arrives(tmp_path):
    history = approved_history()
    previous = review_history(1)
    path = saved_run(tmp_path, history, previous=previous)
    state = json.loads(path.read_text())
    stop = attempt("blocked", "Awaiting permission to update orders")
    state["attempts"].append(stop)
    path.write_text(json.dumps(state))
    result = save_review(path, previous, history)
    assert result.returncode == 0, result.stderr
    saved = json.loads(path.read_text())
    assert saved["tasks"][0]["review_history"] == history
    assert stop in saved["attempts"]
    assert report(path)["action"] == "stuck"
    assert report(path, "--eligible-set")["tasks"] == []
    assert report(path, "--next-eligible")["task"] == "none"


@pytest.fixture
def completed_legacy_task(tmp_path):
    path = tmp_path / "run.json"
    state = {
        "phase": "tasks",
        "tasks": [
            {"id": "4", "status": "done", "depends_on": []},
            {"id": "5", "status": "pending", "depends_on": ["4"]},
            {"id": "6", "status": "pending", "depends_on": []},
        ],
        "attempts": [
            attempt("fail", SIG_DB),
            failed_review("a", findings=["unlocked-read"], resolved=[]),
            failed_review("b", findings=[DEFECT], resolved=["unlocked-read"]),
            attempt("pass", "Task completed"),
        ],
        "gate_dispatches": 0,
    }
    path.write_text(json.dumps(state))
    return path


@pytest.mark.parametrize("flags,key,expected", [
    ((), "action", "stuck"),
    (("--next-eligible",), "task", "6"),
    (("--eligible-set",), "tasks", ["6"]),
])
def test_open_legacy_findings_hold_a_completed_task_after_a_pass_and_restart(
    completed_legacy_task, flags, key, expected,
):
    path = completed_legacy_task
    before = path.read_bytes()
    for _ in range(2):
        assert report(path, "--budget")["non_pass_dispatches"] == 1
        assert report(path, *flags)[key] == expected
    assert path.read_bytes() == before


def test_verified_closure_releases_dependents_and_preserves_legacy_attempts_without_charging_twice(completed_legacy_task):
    path = completed_legacy_task
    state = json.loads(path.read_text())
    approval = review_history(1)
    final = approval["rounds"][0]
    final.update(
        verdict="pass", candidates=[], attempted=[DEFECT], repairs={DEFECT: REVISED_APPROACH},
        remaining=[], closed=[DEFECT],
    )
    final["specialists"][0].update(outcome="pass", evidence="Both concurrent writes survived")
    state["tasks"][0].update(head=final["revision"], review_assignment=approval["assignment"])
    path.write_text(json.dumps(state))

    result = save_review(path, None, approval)
    assert result.returncode == 0, result.stderr
    saved = json.loads(path.read_text())
    assert saved["attempts"][:-1] == state["attempts"]
    assert saved["tasks"][0]["review_history"] == approval
    assert report(path)["action"] == "next-task"
    assert report(path, "--next-eligible")["task"] == "5"
    assert report(path, "--eligible-set")["tasks"] == ["5", "6"]
    assert report(path, "--budget")["non_pass_dispatches"] == 1


def finish_round(path, previous, completed):
    result = save_review(path, previous, completed)
    assert result.returncode == 0, result.stderr
    state = json.loads(path.read_text())
    assert state["tasks"][0]["review_history"] == completed
    assert state["attempts"][0] == attempt("pass", "")
    assert [(item["review"], item["result"]) for item in state["attempts"][1:]] == [
        ({"review_id": entry["review_id"], "index": entry["index"]}, entry["verdict"])
        for entry in completed["rounds"]
    ]


@pytest.mark.parametrize("pending", ["checks", "specialists", "remaining"])
def test_final_approval_closes_the_attempted_repair_in_the_same_pending_round(tmp_path, pending):
    approved = approved_history()
    previous = deepcopy(approved)
    current = previous["rounds"][-1]
    current.update(verdict="pending", closed=[])
    if pending == "remaining":
        current["remaining"] = [DEFECT]
        current["checks"] = []
        current["specialists"] = []
    else:
        current[pending][0]["outcome"] = "pending"
        current[pending][0]["evidence"] = "Awaiting the concurrent write replay"
    path = saved_run(tmp_path, approved, previous=previous, status="done")
    assert report(path)["action"] == "pending"

    finish_round(path, previous, approved)
    assert report(path)["action"] == "gates"
    assert report(path, "--budget")["non_pass_dispatches"] == 0


def test_accepting_a_pending_challenge_releases_the_revised_approach_on_the_same_round(tmp_path):
    previous = review_history(2, reassessment="pending")
    path = saved_run(tmp_path, previous, previous=previous)
    assert report(path)["action"] == "challenge"
    accepted = review_history(2, reassessment="accepted")

    finish_round(path, previous, accepted)
    assert report(path)["action"] == "retry"
    assert report(path, "--eligible-set")["tasks"] == ["4"]


def recovery_history(count, status="open"):
    history = review_history(count, reassessment="accepted")
    history["rounds"][2]["recoveries"] = [{
        "id": DEFECT, "round": 3, "status": status, "attempts": 2,
        "evidence": "Two orders still overwrite each other", "reason": "Investigate file locking",
    }]
    return history


TASK_ID = "4"
ALIAS = "missing-order"
TRACE_READER = "trace-reader"
REPAIR_PLAN = "Keep the lock through the atomic rename"
INVESTIGATE = "investigate"
REPAIR = "repair"


class RecoveryStages(NamedTuple):
    opened: dict
    claimed: dict
    confirmed: dict
    reserved: dict


def handoff(history):
    return history["rounds"][2]["recoveries"][0]


def recovery_stages():
    opened = recovery_history(3)
    opened["rounds"][0]["candidates"][0]["aliases"] = [ALIAS]
    handoff(opened)["revision"] = opened["assignment"]["revision"]
    claimed = deepcopy(opened)
    handoff(claimed)["investigator"] = TRACE_READER
    confirmed = deepcopy(claimed)
    cause = "A replacement inode bypasses the existing lock"
    trace = "The second writer locks the replacement before the first writer exits"
    handoff(confirmed).update(
        cause=cause, causal_evidence=trace, approach=REPAIR_PLAN, authorized=True, repair_reserved=False,
        confirmation=dict(name="lock-reviewer", revision=handoff(opened)["revision"], cause=cause, evidence=trace),
    )
    reserved = deepcopy(confirmed)
    handoff(reserved)["repair_reserved"] = True
    return RecoveryStages(opened, claimed, confirmed, reserved)


def verified_history(reserved):
    proposed = review_history(4)
    proposed["rounds"][:3] = deepcopy(reserved["rounds"])
    final = proposed["rounds"][-1]
    final.update(verdict="pass", remaining=[], closed=[DEFECT], repairs={DEFECT: REPAIR_PLAN})
    final["specialists"][0].update(outcome="pass", evidence="Both orders survived concurrent updates")
    return proposed


def assert_no_claim(path, *, previous, proposed):
    before = path.read_bytes()
    result = save_review(path, previous, proposed)
    assert (result.returncode, result.stdout) == (1, "")
    assert path.read_bytes() == before


def recovery_transition(action):
    stages = recovery_stages()
    if action == INVESTIGATE:
        return stages.opened, stages.claimed
    return stages.confirmed, stages.reserved


@pytest.mark.parametrize(("field", "replacement"), [("attempts", 2.0), ("authorized", 1), ("repair_reserved", 0)])
def test_requires_the_exact_json_types_of_the_previous_recovery_before_emitting_a_receipt(tmp_path, field, replacement):
    previous, proposed = recovery_transition(INVESTIGATE if field == "attempts" else REPAIR)
    path = saved_run(tmp_path, previous, previous=previous)
    handoff(previous)[field] = replacement
    assert_no_claim(path, previous=previous, proposed=proposed)


@pytest.mark.parametrize("action", [INVESTIGATE, REPAIR])
@pytest.mark.parametrize("upstream", ["pending", "blocked", "unapproved", "done", "external"])
def test_applies_local_dependencies_to_each_recovery_claim_and_keeps_siblings_eligible(tmp_path, action, upstream):
    previous, proposed = recovery_transition(action)
    path = saved_run(tmp_path, previous, previous=previous)
    state = json.loads(path.read_text())
    state["tasks"][0]["depends_on"] = ["7"]
    state["tasks"].append({"id": "6", "status": "pending", "depends_on": []})
    if upstream != "external":
        dependency = {"id": "7", "status": upstream, "depends_on": []}
        if upstream == "unapproved":
            dependency.update(status="done", review_assignment=previous["assignment"], head=previous["assignment"]["revision"])
        state["tasks"].append(dependency)
    path.write_text(json.dumps(state))
    before = path.read_bytes()
    result = save_review(path, previous, proposed)
    assert "6" in report(path, "--eligible-set")["tasks"]
    if upstream in ("done", "external"):
        assert result.returncode == 0 and result.stdout, result.stderr
        assert json.loads(result.stdout) == {"task": TASK_ID, "id": DEFECT, "action": action}
        assert json.loads(path.read_text())["tasks"][0]["review_history"] == proposed
    else:
        assert (result.returncode, result.stdout) == (1, "")
        assert path.read_bytes() == before


@pytest.mark.parametrize("action", [INVESTIGATE, REPAIR])
def test_returns_the_completed_worker_to_pending_before_a_separate_recovery_claim(tmp_path, action):
    previous, proposed = recovery_transition(action)
    path = saved_run(tmp_path, previous, previous=previous, status="in_progress")
    assert_no_claim(path, previous=previous, proposed=proposed)
    expected = json.loads(path.read_text())
    expected["tasks"][0]["status"] = "pending"
    returned = save_review(path, previous, previous, worker_returned=True)
    assert (returned.returncode, returned.stdout) == (0, ""), returned.stderr
    assert json.loads(path.read_text()) == expected
    receipt = save_review(path, previous, proposed)
    assert receipt.returncode == 0 and receipt.stdout, receipt.stderr
    assert json.loads(receipt.stdout) == {"task": TASK_ID, "id": DEFECT, "action": action}
    expected["tasks"][0]["review_history"] = proposed
    assert json.loads(path.read_text()) == expected


@pytest.mark.parametrize("problem", [
    "mixed", "stale", "pending", "ordinary", "human-stop", "spent", "changed-head", "missing-delivery",
])
def test_worker_return_requires_a_separate_unchanged_eligible_stall(tmp_path, problem):
    opened, claimed, _, reserved = recovery_stages()
    saved = {"ordinary": review_history(1), "spent": reserved}.get(problem, opened)
    path = saved_run(tmp_path, saved, previous=saved, status="pending" if problem == "pending" else "in_progress")
    state = json.loads(path.read_text())
    if problem == "changed-head":
        state["tasks"][0]["head"] = "f" * 40
    elif problem == "missing-delivery":
        state["attempts"].pop()
    elif problem == "human-stop":
        state["attempts"].append(attempt("blocked", "Awaiting approval"))
    path.write_text(json.dumps(state))
    before = path.read_bytes()
    result = save_review(path, claimed if problem == "stale" else saved, claimed if problem == "mixed" else saved,
                         worker_returned=True)
    assert (result.returncode, result.stdout) == (1, "")
    assert path.read_bytes() == before


@pytest.mark.parametrize("signal", [False, None, 1, "true", "unknown"])
def test_an_uncertain_worker_return_keeps_the_live_task_and_both_allowances_untouched(tmp_path, signal):
    opened, claimed, _, _ = recovery_stages()
    path = saved_run(tmp_path, opened, previous=opened, status="in_progress")
    before = path.read_bytes()
    result = save_review(path, opened, opened, worker_returned=signal)
    assert (result.returncode, result.stdout) == (1, "")
    assert path.read_bytes() == before
    assert_no_claim(path, previous=opened, proposed=claimed)


@pytest.mark.parametrize("prior", ["absent", "pending", "unbound"])
def test_confirmation_requires_a_separately_claimed_revision_bound_investigation(tmp_path, prior):
    opened, _, confirmed, _ = recovery_stages()
    if prior == "absent":
        opened["rounds"][-1]["recoveries"] = []
    elif prior == "pending":
        handoff(opened)["status"] = "pending"
    else:
        del handoff(opened)["revision"]
    path = saved_run(tmp_path, opened, previous=opened)
    assert_no_claim(path, previous=opened, proposed=confirmed)


@pytest.mark.parametrize("name", ["harness-reviewer", "  HARNESS-REVIEWER  "])
@pytest.mark.parametrize("action", [INVESTIGATE, REPAIR])
def test_a_required_specialist_cannot_spend_the_investigation_or_the_repair(tmp_path, name, action):
    opened, claimed, confirmed, reserved = recovery_stages()
    for stage in (claimed, confirmed, reserved):
        handoff(stage)["investigator"] = name
    previous, proposed = (opened, claimed) if action == INVESTIGATE else (confirmed, reserved)
    path = saved_run(tmp_path, previous, previous=previous)
    assert_no_claim(path, previous=previous, proposed=proposed)


@pytest.mark.parametrize("field", ["causal_evidence", "cause", "approach"])
def test_cannot_spend_a_repair_on_evidence_recycled_under_an_alias(tmp_path, field):
    _, _, confirmed, reserved = recovery_stages()
    rounds = confirmed["rounds"]
    original = {
        "causal_evidence": rounds[0]["candidates"][0]["evidence"],
        "cause": rounds[1]["challenges"][0]["revised_diagnosis"],
        "approach": rounds[1]["repairs"][DEFECT],
    }
    for history in (confirmed, reserved):
        entry = handoff(history)
        entry["id"] = ALIAS
        entry[field] = original[field]
        entry["confirmation"].update(cause=entry["cause"], evidence=entry["causal_evidence"])
    path = saved_run(tmp_path, confirmed, previous=confirmed)
    assert_no_claim(path, previous=confirmed, proposed=reserved)


@pytest.mark.parametrize("action", [INVESTIGATE, REPAIR])
def test_updates_every_identical_copy_of_one_round_with_one_receipt(tmp_path, action):
    previous, proposed = recovery_transition(action)
    path = saved_run(tmp_path, previous, previous=previous)
    for history in (previous, proposed):
        history["rounds"].append(deepcopy(history["rounds"][-1]))
    state = json.loads(path.read_text())
    state["tasks"][0]["review_history"] = previous
    path.write_text(json.dumps(state))
    conflicting = deepcopy(proposed)
    conflicting["rounds"][-1] = deepcopy(previous["rounds"][-1])
    assert_no_claim(path, previous=previous, proposed=conflicting)
    result = save_review(path, previous, proposed)
    assert result.returncode == 0 and result.stdout, result.stderr
    assert json.loads(result.stdout) == {"task": TASK_ID, "id": DEFECT, "action": action}
    state["tasks"][0]["review_history"] = proposed
    assert json.loads(path.read_text()) == state
    before = path.read_bytes()
    assert save_review(path, previous, proposed).stdout == ""
    assert path.read_bytes() == before


@pytest.mark.parametrize("action", [INVESTIGATE, REPAIR])
def test_admits_one_competing_repair_while_withholding_approval_until_independent_closure(tmp_path, action):
    stages = recovery_stages()
    previous, proposed = stages.confirmed, stages.reserved
    if action == INVESTIGATE:
        previous, proposed = stages.opened, stages.claimed
        handoff(previous)["id"] = handoff(proposed)["id"] = ALIAS
    path = saved_run(tmp_path, previous, previous=previous)
    original = json.loads(path.read_text())
    barrier = Barrier(2)
    with ThreadPoolExecutor(max_workers=2) as pool:
        saves = [pool.submit(save_review, path, previous, proposed, delivery=ReviewDelivery(name, barrier))
                 for name in ("first", "second")]
        results = [save.result(timeout=25) for save in saves]
    receipts = [json.loads(result.stdout) for result in results if result.stdout.strip()]
    assert receipts == [{"task": TASK_ID, "id": DEFECT, "action": action}]
    assert all(result.returncode == 0 for result in results if result.stdout)
    original["tasks"][0]["review_history"] = proposed
    assert json.loads(path.read_text()) == original
    assert_review_dispatch(path, "recovery", [])
    before = path.read_bytes()
    assert save_review(path, previous, proposed).stdout == ""
    assert save_review(path, proposed, proposed).stdout == ""
    assert path.read_bytes() == before


def test_keeps_independent_work_eligible_through_recovery_without_resetting_other_limits(tmp_path):
    opened, claimed, confirmed, reserved = recovery_stages()
    path = saved_run(tmp_path, opened, previous=opened)
    state = json.loads(path.read_text())
    state["tasks"].extend([
        {"id": "5", "status": "pending", "depends_on": [TASK_ID]},
        {"id": "6", "status": "pending", "depends_on": []},
    ])
    state["attempts"].append(attempt("timeout", SIG_TIMEOUT))
    state["gate_dispatches"] = 1
    path.write_text(json.dumps(state))
    claim = save_review(path, opened, claimed)
    assert report(path, "--eligible-set")["tasks"] == ["6"]
    assert report(path, "--next-eligible")["task"] == "6"
    assert report(path, "--budget")["non_pass_dispatches"] == 2
    assert claim.stdout and json.loads(claim.stdout) == {"task": TASK_ID, "id": DEFECT, "action": INVESTIGATE}
    evidence = save_review(path, claimed, confirmed)
    assert (evidence.returncode, evidence.stdout) == (0, "")
    saved = json.loads(path.read_text())
    assert saved["attempts"] == state["attempts"]
    saved["attempts"].extend([attempt("fail", signature) for signature in (SIG_DB, SIG_LINT, SIG_IMPORT)])
    path.write_text(json.dumps(saved))
    assert report(path, "--budget")["non_pass_dispatches"] == 5
    assert report(path, "--eligible-set")["tasks"] == ["6"]
    assert_no_claim(path, previous=confirmed, proposed=reserved)


@pytest.mark.parametrize("stop", [
    "blocked", "done", "in_progress", "head", "assignment", "budget", "review-limit", "human-stop", "missing-delivery",
])
def test_cannot_claim_a_repair_after_the_saved_authority_revision_or_allowance_changes(tmp_path, stop):
    _, _, confirmed, reserved = recovery_stages()
    path = saved_run(tmp_path, confirmed, previous=confirmed)
    state = json.loads(path.read_text())
    task = state["tasks"][0]
    if stop == "head":
        task["head"] = "f" * 40
    elif stop == "assignment":
        task["review_assignment"]["scope"] = "inventory.py"
    elif stop == "budget":
        state["gate_dispatches"] = report(path, "--budget")["budget_threshold"]
    elif stop == "review-limit":
        state["attempts"].insert(0, failed_review("a", findings=[DEFECT], resolved=[]))
    elif stop == "human-stop":
        state["attempts"].append(attempt("blocked", "Awaiting permission"))
    elif stop == "missing-delivery":
        state["attempts"].pop()
    else:
        task["status"] = stop
    path.write_text(json.dumps(state))
    assert_no_claim(path, previous=confirmed, proposed=reserved)


@pytest.mark.parametrize("problem", [
    "missing", "self-confirmed", "stale", "different-evidence", "malformed", "unauthorized",
])
def test_blocks_repair_and_approval_after_restart_without_independent_confirmation(tmp_path, problem):
    _, claimed, confirmed, _ = recovery_stages()
    entry = handoff(confirmed)
    if problem == "missing":
        del entry["confirmation"]
    elif problem == "unauthorized":
        entry["authorized"] = False
    else:
        changes = {"self-confirmed": {"name": TRACE_READER}, "stale": {"revision": claimed["rounds"][1]["revision"]},
                   "different-evidence": {"evidence": "An unrelated trace"}, "malformed": {"name": " "}}
        entry["confirmation"].update(changes[problem])
    path = saved_run(tmp_path, claimed, previous=claimed)
    saved = save_review(path, claimed, confirmed)
    assert saved.stdout == ""
    previous = json.loads(path.read_text())["tasks"][0]["review_history"]
    assert previous in (claimed, confirmed)
    assert_review_dispatch(path, "recovery", [])
    approved = verified_history(previous)
    path = saved_run(tmp_path, approved, previous=previous)
    assert_no_claim(path, previous=previous, proposed=approved)
    path = saved_run(tmp_path, previous, previous=previous)
    proposed = deepcopy(previous)
    handoff(proposed)["repair_reserved"] = True
    assert_no_claim(path, previous=previous, proposed=proposed)


@pytest.mark.parametrize("jump", [
    "first-save", "skip-claim", "skip-confirmation", "rewrite", "alias", "stale-read", "wrong-id", "combined-claim",
])
def test_refuses_a_reservation_that_skips_a_transition_or_changes_the_saved_handoff(tmp_path, jump):
    opened, claimed, confirmed, reserved = recovery_stages()
    previous = {"first-save": None, "skip-claim": opened, "skip-confirmation": claimed}.get(jump, confirmed)
    if jump == "rewrite":
        handoff(reserved)["evidence"] = "Replaced the original failing trace"
    elif jump == "alias":
        handoff(reserved)["id"] = ALIAS
    elif jump == "wrong-id":
        handoff(reserved)["id"] = "another-lock"
    elif jump == "combined-claim":
        previous, reserved = opened, confirmed
    path = saved_run(tmp_path, reserved, previous=previous)
    assert_no_claim(path, previous=claimed if jump == "stale-read" else previous, proposed=reserved)


def test_preserves_unresolved_defects_when_verification_times_out_or_evidence_changes(tmp_path):
    _, _, confirmed, reserved = recovery_stages()
    approved = verified_history(reserved)
    pending = deepcopy(approved)
    pending["rounds"][-1].update(verdict="pending", remaining=[DEFECT], closed=[], specialists=[])
    path = saved_run(tmp_path, pending, previous=reserved)
    finish_round(path, reserved, pending)
    state = json.loads(path.read_text())
    state["attempts"].append(attempt("timeout", SIG_TIMEOUT))
    path.write_text(json.dumps(state))
    assert report(path, "--budget")["non_pass_dispatches"] == 1
    assert report(path, "--eligible-set")["tasks"] == []
    assert report(path)["action"] in ("stuck", "pending")
    changed = deepcopy(approved)
    handoff(changed)["causal_evidence"] = "Another trace after the timeout"
    assert_no_claim(path, previous=pending, proposed=changed)
    assert_no_claim(path, previous=pending, proposed=reserved)
    assert save_review(path, confirmed, reserved).stdout == ""
    assert json.loads(path.read_text()) == state
    path = saved_run(tmp_path, pending, previous=confirmed)
    assert_no_claim(path, previous=confirmed, proposed=pending)


def test_verifies_a_final_repair_on_the_current_revision_before_closing_recovery(tmp_path):
    _, _, confirmed, reserved = recovery_stages()
    path = saved_run(tmp_path, reserved, previous=confirmed)
    receipt = save_review(path, confirmed, reserved)
    assert receipt.returncode == 0, receipt.stderr
    assert receipt.stdout and json.loads(receipt.stdout) == {"task": TASK_ID, "id": DEFECT, "action": REPAIR}
    approved = verified_history(reserved)
    state = json.loads(path.read_text())
    state["tasks"][0].update(head=approved["assignment"]["revision"], review_assignment=approved["assignment"])
    state["attempts"].insert(0, attempt("pass", "Rebuilt the order index"))
    path.write_text(json.dumps(state))
    for field in ("specialists", "checks"):
        stale = deepcopy(approved)
        stale["rounds"][-1][field][0]["revision"] = reserved["assignment"]["revision"]
        assert_no_claim(path, previous=reserved, proposed=stale)
    result = save_review(path, reserved, approved)
    assert (result.returncode, result.stdout) == (0, "")
    saved = json.loads(path.read_text())
    assert saved["tasks"][0]["review_history"] == approved
    assert saved["attempts"][:-1] == state["attempts"]
    assert saved["attempts"][-1]["review"]["index"] == 4
    assert report(path)["action"] == "gates"
    assert report(path, "--budget")["non_pass_dispatches"] == 0
    path = saved_run(tmp_path, approved, previous=confirmed)
    assert_no_claim(path, previous=confirmed, proposed=approved)


def test_a_recurrence_under_an_alias_cannot_reopen_the_original_reservation_after_restart(tmp_path):
    _, _, confirmed, reserved = recovery_stages()
    path = saved_run(tmp_path, reserved, previous=confirmed)
    result = save_review(path, confirmed, reserved)
    partial = verified_history(reserved)
    current = partial["rounds"][-1]
    discover_order_defect(current, INDEPENDENT, "A retry duplicates an order")
    current["verdict"] = "fail"
    current["specialists"][0]["outcome"] = "fail"
    resumed = review_history(5)
    resumed["rounds"][:4] = partial["rounds"]
    returned = resumed["rounds"][-1]
    returned.update(attempted=[INDEPENDENT], closed=[INDEPENDENT], repairs={INDEPENDENT: "Deduplicate"}, remaining=[])
    discover_order_defect(returned, ALIAS, "Two concurrent writes again lose one order")
    returned["candidates"][0]["category"] = "regression"
    path = saved_run(tmp_path, resumed, previous=partial)
    assert_no_claim(path, previous=partial, proposed=resumed)
    assert_review_dispatch(path, "stuck", [])
    assert save_review(path, confirmed, reserved).stdout == ""
    assert result.stdout and json.loads(result.stdout)["id"] == DEFECT


def test_opening_a_pending_recovery_keeps_the_repair_on_hold_after_restart(tmp_path):
    previous = recovery_history(3, status="pending")
    path = saved_run(tmp_path, previous, previous=previous)
    assert report(path)["action"] == "recovery"

    finish_round(path, previous, recovery_history(3))
    assert report(path)["action"] == "recovery"
    assert report(path, "--eligible-set")["tasks"] == []


INDEPENDENT = "duplicate-order"


def discover_order_defect(entry, key, evidence):
    entry["remaining"].append(key)
    entry["candidates"].append({
        "id": key, "aliases": [], "category": "requirement", "evidence": evidence,
        "ruling": "confirmed", "reason": "Reproduced in orders.py", "ruling_id": key,
        "ruling_revision": entry["revision"], "ruling_round": entry["index"],
    })


def mixed_recovery(count=3):
    history = recovery_history(count)
    discover_order_defect(history["rounds"][2], INDEPENDENT, "Retry creates a duplicate order")
    for entry in history["rounds"][3:]:
        entry.update(attempted=[], repairs={}, remaining=[DEFECT, INDEPENDENT])
    return history


@pytest.mark.parametrize("handoff", ["missing", "pending"])
def test_only_an_open_handoff_releases_the_independent_repair_after_restart(tmp_path, handoff):
    opened = mixed_recovery()
    previous = deepcopy(opened)
    recoveries = previous["rounds"][-1]["recoveries"]
    if handoff == "missing":
        recoveries.clear()
    else:
        recoveries[0]["status"] = "pending"
    path = saved_run(tmp_path, previous, previous=previous)
    state = json.loads(path.read_text())
    state["tasks"].append({"id": "5", "status": "pending", "depends_on": ["4"]})
    state["attempts"].append(attempt("timeout", SIG_TIMEOUT))
    path.write_text(json.dumps(state))
    assert report(path)["action"] == "recovery"
    assert report(path, "--next-eligible")["task"] == "none"
    assert report(path, "--eligible-set")["tasks"] == []

    result = save_review(path, previous, opened)
    assert result.returncode == 0, result.stderr
    before = path.read_bytes()
    assert report(path)["action"] == "retry"
    assert report(path, "--next-eligible")["task"] == "4"
    assert report(path, "--eligible-set")["tasks"] == ["4"]
    assert report(path, "--budget")["non_pass_dispatches"] == 1
    assert path.read_bytes() == before


def assert_review_dispatch(path, action, eligible):
    before = path.read_bytes()
    verdict = report(path)
    next_task = report(path, "--next-eligible")["task"]
    tasks = report(path, "--eligible-set")["tasks"]
    assert path.read_bytes() == before
    assert (verdict["task"], verdict["action"], next_task, tasks) == (
        "4", action, eligible[0] if eligible else "none", eligible,
    )


def test_a_new_pending_handoff_supersedes_the_open_one_and_reopening_cannot_extend_the_allowance(tmp_path):
    previous = mixed_recovery()
    proposed = mixed_recovery(4)
    path = saved_run(tmp_path, proposed, previous=previous)
    finish_round(path, previous, proposed)
    assert_review_dispatch(path, "stuck", [])

    pending = deepcopy(proposed)
    handoff = pending["rounds"][2]["recoveries"][0]
    pending["rounds"][-1]["recoveries"] = [
        dict(handoff, round=4, status="pending", reason="Investigate a stale lock after restart"),
    ]
    assert_no_claim(path, previous=proposed, proposed=pending)
    before = path.read_bytes()
    assert save_review(path, proposed, pending).returncode == 1
    assert path.read_bytes() == before
    assert_review_dispatch(path, "stuck", [])

    reopened = deepcopy(pending)
    reopened["rounds"][-1]["recoveries"][0]["status"] = "open"
    assert_no_claim(path, previous=proposed, proposed=reopened)
    assert_review_dispatch(path, "stuck", [])


def test_opening_recovery_after_a_sibling_finishes_resumes_repair_once_and_replay_preserves_newer_work(tmp_path):
    opened = mixed_recovery()
    pending = deepcopy(opened)
    pending["rounds"][-1]["recoveries"][0]["status"] = "pending"
    path = saved_run(tmp_path, pending, previous=pending, status="in_progress")
    state = json.loads(path.read_text())
    state["tasks"].append({"id": "5", "status": "done", "depends_on": []})
    sibling = {"task": "5", "result": "pass", "signature": "Orders exported"}
    state["attempts"].append(sibling)
    path.write_text(json.dumps(state))
    assert report(path)["action"] == "wait"

    result = save_review(path, pending, opened)
    assert result.returncode == 0, result.stderr
    verdict = report(path)
    assert (verdict["task"], verdict["action"]) == ("4", "retry")
    saved = json.loads(path.read_text())
    assert saved["attempts"] == [*state["attempts"][:-2], sibling, state["attempts"][-2]]
    assert saved["tasks"][0]["review_history"] == opened
    saved["tasks"].append({"id": "6", "status": "in_progress", "depends_on": []})
    saved["attempts"].append({"task": "6", "result": "pass", "signature": "Stock counted"})
    path.write_text(json.dumps(saved))
    before = path.read_bytes()
    assert save_review(path, pending, opened).returncode == 0
    assert path.read_bytes() == before
    assert report(path)["task"] == "6"
    assert report(path, "--budget")["non_pass_dispatches"] == 0


def test_closing_the_independent_repair_keeps_recovery_open_and_dependents_waiting(tmp_path):
    previous = mixed_recovery()
    completed = mixed_recovery(4)
    completed["rounds"][-1].update(
        attempted=[INDEPENDENT], repairs={INDEPENDENT: "Enforce unique order IDs"},
        closed=[INDEPENDENT], remaining=[DEFECT],
    )
    path = saved_run(tmp_path, completed, previous=previous)
    state = json.loads(path.read_text())
    state["tasks"].append({"id": "5", "status": "pending", "depends_on": ["4"]})
    path.write_text(json.dumps(state))
    finish_round(path, previous, completed)
    assert report(path)["action"] == "stuck"
    assert json.loads(path.read_text())["tasks"][0]["review_history"]["rounds"][-1]["remaining"] == [DEFECT]
    assert report(path, "--next-eligible")["task"] == "none"
    assert report(path, "--eligible-set")["tasks"] == []


@pytest.mark.parametrize("verdict", ["fail", "pass"])
def test_the_independent_repair_cannot_authorize_repair_of_the_held_defect_or_approval(tmp_path, verdict):
    previous = mixed_recovery()
    proposed = mixed_recovery(4)
    final = proposed["rounds"][-1]
    final.update(attempted=[INDEPENDENT, DEFECT], repairs={INDEPENDENT: "Enforce unique order IDs", DEFECT: "Retry"})
    if verdict == "pass":
        final.update(verdict="pass", closed=[INDEPENDENT, DEFECT], remaining=[])
        final["specialists"][0].update(outcome="pass", evidence="Both orders saved once")
    path = saved_run(tmp_path, proposed, previous=previous)
    before = path.read_bytes()
    assert save_review(path, previous, proposed).returncode == 1
    assert path.read_bytes() == before


@pytest.mark.parametrize("status", ["blocked", "done", "in_progress"])
def test_an_independent_repair_cannot_dispatch_a_stopped_completed_or_running_task(tmp_path, status):
    history = mixed_recovery()
    path = saved_run(tmp_path, history, previous=history, status=status)
    assert report(path, "--next-eligible")["task"] == "none"
    assert report(path, "--eligible-set")["tasks"] == []


def stalled_order_repairs(count):
    history = mixed_recovery(count)
    for entry in history["rounds"][3:]:
        entry.update(attempted=[INDEPENDENT], repairs={INDEPENDENT: f"Retry order creation {entry['index']} times"})
    return history


def test_an_open_handoff_cannot_release_a_second_defect_awaiting_a_challenge(tmp_path):
    history = stalled_order_repairs(4)
    path = saved_run(tmp_path, history, previous=history)
    assert report(path)["action"] == "stuck"
    assert report(path, "--next-eligible")["task"] == "none"
    assert report(path, "--eligible-set")["tasks"] == []


@pytest.mark.parametrize("decision,action,eligible", [
    (None, "challenge", []),
    ("pending", "challenge", []),
    ("rejected", "retry", ["4"]),
])
def test_only_a_completed_reassessment_allows_an_independent_repair_while_the_challenge_stays_held(
    tmp_path, decision, action, eligible,
):
    history = review_history(2, reassessment=decision)
    discover_order_defect(history["rounds"][-1], INDEPENDENT, "Retry creates a duplicate order")
    path = saved_run(tmp_path, history, previous=history)

    assert_review_dispatch(path, action, eligible)
    assert DEFECT in report(path)["reason"]


def test_a_rejected_reassessment_alone_keeps_the_challenged_repair_on_hold(tmp_path):
    history = review_history(2, reassessment="rejected")
    path = saved_run(tmp_path, history, previous=history)
    assert_review_dispatch(path, "challenge", [])


def test_rejecting_a_challenge_resumes_independent_work_once_after_a_sibling_finishes(tmp_path):
    pending = review_history(2, reassessment="pending")
    discover_order_defect(pending["rounds"][-1], INDEPENDENT, "Retry creates a duplicate order")
    path = saved_run(tmp_path, pending, previous=pending, status="in_progress")
    state = json.loads(path.read_text())
    state["tasks"].append({"id": "5", "status": "done", "depends_on": []})
    sibling = {"task": "5", "result": "pass", "signature": "Orders exported"}
    state["attempts"].append(sibling)
    path.write_text(json.dumps(state))
    assert report(path)["action"] == "wait"

    rejected = deepcopy(pending)
    rejected["rounds"][-1]["challenges"][0]["decision"] = "rejected"
    result = save_review(path, pending, rejected)
    assert result.returncode == 0, result.stderr
    saved = json.loads(path.read_text())
    assert saved["attempts"] == [*state["attempts"][:-2], sibling, state["attempts"][-2]]
    verdict = report(path)
    assert (verdict["task"], verdict["action"]) == ("4", "retry")

    saved["tasks"].append({"id": "6", "status": "in_progress", "depends_on": []})
    saved["attempts"].append({"task": "6", "result": "pass", "signature": "Stock counted"})
    path.write_text(json.dumps(saved))
    before = path.read_bytes()
    assert save_review(path, pending, rejected).returncode == 0
    assert path.read_bytes() == before
    assert report(path)["task"] == "6"
    assert report(path, "--budget")["non_pass_dispatches"] == 0


@pytest.mark.parametrize("repair", [DEFECT, INDEPENDENT])
def test_a_rejected_reassessment_only_allows_the_independent_repair_to_be_saved(tmp_path, repair):
    previous = review_history(2, reassessment="rejected")
    proposed = review_history(3, reassessment="rejected")
    for history in (previous, proposed):
        discover_order_defect(history["rounds"][1], INDEPENDENT, "Retry creates a duplicate order")
    proposed["rounds"][-1].update(
        attempted=[repair], repairs={repair: "Enforce unique order IDs"}, remaining=[DEFECT, INDEPENDENT],
    )
    path = saved_run(tmp_path, proposed, previous=previous)
    before = path.read_bytes()
    if repair == DEFECT:
        assert save_review(path, previous, proposed).returncode == 1
        assert path.read_bytes() == before
    else:
        finish_round(path, previous, proposed)
        assert_review_dispatch(path, "challenge", [])


def test_rejecting_a_challenge_cannot_release_a_new_repair_after_exhaustion(tmp_path):
    history = stalled_order_repairs(4)
    final = history["rounds"][-1]
    discover_order_defect(final, "wrong-total", "Shipping charged twice")
    final["challenges"] = [{
        "id": INDEPENDENT, "round": 4, "decision": "rejected", "decision_reason": "Order IDs already unique",
        "prior_diagnosis": "Lost response", "revised_diagnosis": "Repeated order ID",
        "revised_approach": "Enforce unique order IDs", "reason": "The first repair stalled",
    }]
    path = saved_run(tmp_path, history, previous=history)
    assert_review_dispatch(path, "stuck", [])
    assert report(path, "--eligible-set")["tasks"] == []


@pytest.mark.parametrize("hold", ["unchanged diagnosis", "missing evidence", "human stop"])
def test_an_independent_repair_respects_unfinished_reassessment_evidence_and_saved_stops(tmp_path, hold):
    history = review_history(2, reassessment="rejected")
    final = history["rounds"][-1]
    discover_order_defect(final, INDEPENDENT, "Retry creates a duplicate order")
    if hold == "unchanged diagnosis":
        challenge = final["challenges"][0]
        challenge.update(decision="accepted", revised_diagnosis=challenge["prior_diagnosis"])
    if hold == "missing evidence":
        final["checks"].clear()
    path = saved_run(tmp_path, history, previous=history)
    if hold == "human stop":
        state = json.loads(path.read_text())
        state["attempts"].append(attempt("blocked", "Awaiting permission to write orders"))
        path.write_text(json.dumps(state))

    assert_review_dispatch(path, "challenge" if hold == "unchanged diagnosis" else "stuck", [])


def test_every_held_defect_needs_its_own_open_handoff_before_a_new_repair_can_start(tmp_path):
    opened = recovery_history(3)
    first, second, final = opened["rounds"]
    discover_order_defect(first, INDEPENDENT, "Retry creates a duplicate order")
    for current in (second, final):
        current["remaining"].append(INDEPENDENT)
        current["attempted"].append(INDEPENDENT)
    second["repairs"][INDEPENDENT] = "Retry order creation once"
    second["challenges"].append({
        "id": INDEPENDENT, "round": 2, "decision": "accepted", "decision_reason": "Verified duplicate requests",
        "prior_diagnosis": "Lost response", "revised_diagnosis": "Repeated order ID",
        "revised_approach": "Enforce unique order IDs", "reason": "The first repair stalled",
    })
    final["repairs"][INDEPENDENT] = "Enforce unique order IDs"
    discover_order_defect(final, "wrong-total", "Shipping charged twice")
    final["recoveries"].append({
        "id": INDEPENDENT, "round": 3, "status": "open", "attempts": 2,
        "evidence": "Duplicate order persisted", "reason": "Investigate replayed requests",
    })
    pending = deepcopy(opened)
    pending["rounds"][-1]["recoveries"][-1]["status"] = "pending"
    path = saved_run(tmp_path, pending, previous=pending)
    assert report(path)["action"] == "recovery"
    assert report(path, "--next-eligible")["task"] == "none"
    assert report(path, "--eligible-set")["tasks"] == []

    finish_round(path, pending, opened)
    assert report(path)["action"] == "retry"
    assert report(path, "--next-eligible")["task"] == "4"
    assert report(path, "--eligible-set")["tasks"] == ["4"]


def test_the_fourth_failure_stops_independent_repair_even_with_an_open_handoff(tmp_path):
    history = mixed_recovery(4)
    path = saved_run(tmp_path, history, previous=history)
    assert report(path)["action"] == "stuck"
    assert report(path, "--next-eligible")["task"] == "none"
    assert report(path, "--eligible-set")["tasks"] == []


@pytest.mark.parametrize("field", ["challenges", "recoveries"])
def test_finishing_a_pending_handoff_cannot_rewrite_its_original_evidence(tmp_path, field):
    if field == "challenges":
        previous = review_history(2, reassessment="pending")
        proposed = review_history(2, reassessment="accepted")
        proposed["rounds"][-1][field][0]["prior_diagnosis"] = "Delayed write"
    else:
        previous = recovery_history(3, status="pending")
        proposed = recovery_history(3)
        proposed["rounds"][-1][field][0]["attempts"] = 1
    path = saved_run(tmp_path, previous, previous=previous)
    before = path.read_bytes()

    assert save_review(path, previous, proposed).returncode == 1
    assert path.read_bytes() == before


@pytest.mark.parametrize("field", ["checks", "specialists"])
@pytest.mark.parametrize("change", ["rename pending", "remove completed", "rewrite completed"])
def test_rejects_replacing_a_pending_recipient_or_losing_a_finished_result_during_discovery(tmp_path, field, change):
    previous = pending_discovery()
    entries = previous["rounds"][0][field]
    if field == "specialists":
        entries.extend(review_history(1)["rounds"][0][field])
    if change == "rename pending":
        previous["assignment"]["checks" if field == "checks" else "reviewers"].append("orders-audit")
        entries[0]["outcome"] = "pending"
    path = saved_run(tmp_path, previous, previous=previous)
    proposed = deepcopy(previous)
    results = proposed["rounds"][0][field]
    if change == "rename pending":
        results[0].update(name="orders-audit", outcome="pass")
    elif change == "remove completed":
        results.clear()
    else:
        results[0]["evidence"] = "Replacement run"
    before = path.read_bytes()

    assert save_review(path, previous, proposed).returncode == 1
    assert path.read_bytes() == before
    assert report(path)["action"] == "pending"


def pending_third_repair(*, reassessment=None):
    proposed = review_history(3, reassessment=reassessment)
    proposed["rounds"][-1].update(verdict="pending", specialists=[], checks=[])
    return proposed


def test_rejects_pending_repair_before_reassessment_without_changing_history(tmp_path):
    previous = review_history(2)
    proposed = pending_third_repair()
    path = saved_run(tmp_path, proposed, previous=previous)
    before = path.read_bytes()

    result = save_review(path, previous, proposed)
    assert result.returncode == 1, result.stdout
    assert path.read_bytes() == before


def test_an_accepted_repair_stays_open_without_another_stall_until_the_verdict(tmp_path):
    previous = review_history(2, reassessment="accepted")
    proposed = pending_third_repair(reassessment="accepted")
    path = saved_run(tmp_path, proposed, previous=previous)

    finish_round(path, previous, proposed)
    task = json.loads(path.read_text())["tasks"][0]
    history = validate_record(
        task["review_history"], expected_assignment=task["review_assignment"], actual_revision=task["head"],
    )
    decision = decide(history)
    assert decision.result == "pending"
    assert decision.open_ids == (DEFECT,)
    assert decision.closed_ids == ()
    assert decision.stalls == {DEFECT: 1}

    finish_round(path, proposed, review_history(3, reassessment="accepted"))
    assert report(path)["action"] == "recovery"


def reviews_without_repair(count):
    history = review_history(count)
    for entry in history["rounds"][1:]:
        entry.update(attempted=[], repairs={})
    return history


@pytest.mark.parametrize("hold", ["challenge", "recovery", "single", "fifth round"])
def test_refuses_even_a_failed_review_after_an_unauthorized_repair_and_preserves_the_last_delivery(tmp_path, hold):
    if hold == "challenge":
        previous = review_history(2)
        proposed = review_history(3)
    elif hold == "recovery":
        previous = recovery_history(3)
        proposed = recovery_history(4)
    elif hold == "single":
        previous = review_history(1)
        proposed = review_history(2)
        previous["assignment"]["mode"] = proposed["assignment"]["mode"] = "single"
    else:
        previous = reviews_without_repair(4)
        proposed = reviews_without_repair(5)
    path = saved_run(tmp_path, proposed, previous=previous)
    before = path.read_bytes()

    for _ in range(2):
        result = save_review(path, previous, proposed)
        assert result.returncode == 1, result.stdout
        assert path.read_bytes() == before


def test_persists_a_fourth_failed_review_even_though_it_exhausts_the_allowance(tmp_path):
    history = reviews_without_repair(4)
    previous = reviews_without_repair(3)
    path = saved_run(tmp_path, history, previous=previous)
    state = json.loads(path.read_text())
    state["tasks"].extend([
        {"id": "5", "status": "pending", "depends_on": [TASK_ID]},
        {"id": "6", "status": "pending", "depends_on": []},
    ])
    path.write_text(json.dumps(state))
    finish_round(path, previous, history)
    assert report(path, "--eligible-set")["tasks"] == ["6"]
    assert report(path, "--next-eligible")["task"] == "6"
    assert report(path, "--budget")["non_pass_dispatches"] == 0


def delayed_approval(index):
    approved = reviews_without_repair(index)
    final = approved["rounds"][-1]
    final.update(verdict="pass", attempted=[DEFECT], repairs={DEFECT: REVISED_APPROACH}, remaining=[], closed=[DEFECT])
    final["specialists"][0].update(outcome="pass", evidence="Both concurrent writes survived")
    return approved


@pytest.mark.parametrize("index", [5, 6, 7, 8])
def test_a_saved_verified_approval_releases_dependents_after_restart(tmp_path, index):
    approved = delayed_approval(index)
    path = saved_run(tmp_path, approved, previous=approved, status="done")
    state = json.loads(path.read_text())
    state["tasks"].append({"id": "5", "status": "pending", "depends_on": [TASK_ID]})
    path.write_text(json.dumps(state))
    assert report(path, "--eligible-set")["tasks"] == ["5"]
    assert report(path)["action"] == "next-task"


@pytest.mark.parametrize("spent", [4, 5, 7])
def test_saving_an_approval_cannot_extend_a_failed_review_after_restart(tmp_path, spent):
    previous = reviews_without_repair(spent)
    proposed = delayed_approval(spent + 1)
    path = saved_run(tmp_path, proposed, previous=previous)
    assert_no_claim(path, previous=previous, proposed=proposed)


def approval_after_two_ordinary_repairs():
    approved = review_history(3)
    current = approved["rounds"][-1]
    current.update(verdict="pass", remaining=[], closed=[DEFECT])
    current["specialists"][0].update(outcome="pass", evidence="Both concurrent writes survived")
    return approved


def test_a_saved_approval_after_two_ordinary_repairs_stays_verified(tmp_path):
    approved = approval_after_two_ordinary_repairs()
    saved = saved_run(tmp_path, approved, previous=approved, status="done")
    assert report(saved)["action"] == "gates"



def test_a_new_approval_after_two_ordinary_repairs_needs_reassessment(tmp_path):
    approved = approval_after_two_ordinary_repairs()
    previous = review_history(2)
    path = saved_run(tmp_path, approved, previous=previous)
    assert_no_claim(path, previous=previous, proposed=approved)


def saved_write_fix_with_duplicate_order():
    history = approval_after_two_ordinary_repairs()
    third = history["rounds"][-1]
    discover_order_defect(third, INDEPENDENT, "Retry creates a duplicate order")
    third["verdict"] = "fail"
    third["specialists"][0].update(outcome="fail", evidence="Both writes survived but retry duplicated the order")
    return history


def test_a_saved_write_fix_allows_the_final_review_to_close_the_duplicate_order_after_restart(tmp_path):
    previous = saved_write_fix_with_duplicate_order()
    approved = review_history(4)
    approved["rounds"][:3] = previous["rounds"]
    final = approved["rounds"][-1]
    final.update(
        verdict="pass", attempted=[INDEPENDENT], repairs={INDEPENDENT: "Enforce unique order IDs"},
        closed=[INDEPENDENT], remaining=[],
    )
    final["specialists"][0].update(outcome="pass", evidence="Both writes survived and retry preserved a single order")
    path = saved_run(tmp_path, approved, previous=previous, status="in_progress")
    finish_round(path, previous, approved)
    assert report(path)["action"] == "reconcile-task"


def test_a_new_write_fix_that_leaves_duplicate_orders_open_needs_reassessment(tmp_path):
    proposed = saved_write_fix_with_duplicate_order()
    previous = review_history(2)
    path = saved_run(tmp_path, proposed, previous=previous)
    assert_no_claim(path, previous=previous, proposed=proposed)


def test_a_verified_approval_after_the_former_recovery_sequence_survives_restart(tmp_path):
    reserved = recovery_stages().reserved
    approved = delayed_approval(5)
    first, second, third, fourth, final = approved["rounds"]
    first["candidates"][0]["aliases"] = [ALIAS]
    second.update(attempted=[DEFECT], repairs={DEFECT: "Retry the write 2 times"})
    third["repairs"][DEFECT] = "Retry the write 3 times"
    third["attempted"] = [DEFECT]
    third["challenges"] = [dict(reserved["rounds"][1]["challenges"][0], round=3)]
    fourth["attempted"] = [DEFECT]
    fourth["repairs"][DEFECT] = REVISED_APPROACH
    investigation = deepcopy(handoff(reserved))
    investigation.update(round=4, attempts=3, revision=fourth["revision"])
    investigation["confirmation"]["revision"] = fourth["revision"]
    fourth["recoveries"] = [investigation]
    final["repairs"][DEFECT] = REPAIR_PLAN
    path = saved_run(tmp_path, approved, previous=approved, status="done")
    assert report(path)["action"] == "gates"


def test_legacy_failures_consume_the_allowance_before_the_first_structured_approval(tmp_path):
    approved = review_history(1)
    current = approved["rounds"][0]
    current.update(candidates=[], attempted=[DEFECT], repairs={DEFECT: REVISED_APPROACH})
    current.update(verdict="pass", remaining=[], closed=[DEFECT])
    current["specialists"][0].update(outcome="pass", evidence="Both concurrent writes survived")
    path = saved_run(tmp_path, approved)
    state = json.loads(path.read_text())
    state["attempts"][:0] = [failed_review(head, findings=[DEFECT], resolved=[]) for head in "abcd"]
    path.write_text(json.dumps(state))
    assert_no_claim(path, previous=None, proposed=approved)


@pytest.mark.parametrize("approval", ["pending", "stale", "missing delivery"])
def test_the_last_parallel_success_halts_when_a_completed_sibling_lacks_verified_approval(tmp_path, approval):
    history = approved_history()
    if approval == "pending":
        history["rounds"][-1].update(verdict="pending", specialists=[])
    path = saved_run(tmp_path, history, previous=history, status="done")
    state = json.loads(path.read_text())
    if approval == "stale":
        state["tasks"][0]["head"] = "a" * 40
    if approval == "missing delivery":
        state["attempts"].pop()
    state["tasks"].append({"id": "5", "status": "done", "depends_on": []})
    state["attempts"].append({"task": "5", "result": "pass", "signature": ""})
    path.write_text(json.dumps(state))

    assert report(path)["action"] == "halted"
    assert report(path, "--next-eligible")["task"] == "none"
    assert report(path, "--eligible-set")["tasks"] == []


def test_retries_a_timeout_after_approval_of_an_earlier_attempt(tmp_path):
    history = approved_history()
    path = saved_run(tmp_path, history, previous=history, status="in_progress")
    state = json.loads(path.read_text())
    state["attempts"].append(attempt("timeout", SIG_TIMEOUT))
    path.write_text(json.dumps(state))

    assert report(path)["action"] == "retry"
    assert report(path, "--budget")["non_pass_dispatches"] == 1


@pytest.mark.parametrize("status,late_result", [
    ("pending", "pass"),
    ("in_progress", "pass"),
    ("done", "pass"),
    ("pending", "timeout"),
])
def test_a_delayed_result_cannot_restart_work_after_a_human_stop(tmp_path, status, late_result):
    path = tmp_path / "run.json"
    state = {
        "phase": "tasks",
        "tasks": [{"id": "4", "status": status, "depends_on": []}],
        "attempts": [
            attempt("blocked", "Awaiting permission to update orders"),
            attempt(late_result, "Delayed task report"),
        ],
        "gate_dispatches": 0,
    }
    path.write_text(json.dumps(state))

    assert report(path)["action"] == "stuck"
    assert report(path, "--next-eligible")["task"] == "none"
    assert report(path, "--eligible-set")["tasks"] == []


@pytest.mark.parametrize("status,late_result,charges", [
    ("pending", "pass", 1),
    ("pending", "fail", 2),
    ("in_progress", "pass", 1),
    ("done", "pass", 1),
])
def test_a_delayed_result_and_approval_preserve_the_human_stop_and_only_allow_independent_work(
    tmp_path, status, late_result, charges,
):
    approved = approved_history()
    previous = review_history(1)
    path = saved_run(tmp_path, approved, previous=previous, status=status)
    state = json.loads(path.read_text())
    state["tasks"].extend([
        {"id": "5", "status": "pending", "depends_on": ["4"]},
        {"id": "6", "status": "pending", "depends_on": []},
    ])
    state["attempts"].extend([
        attempt("blocked", "Awaiting permission to update orders"),
        attempt(late_result, "Delayed task report"),
    ])
    path.write_text(json.dumps(state))

    result = save_review(path, previous, approved)
    assert result.returncode == 0, result.stderr
    saved = json.loads(path.read_text())
    assert saved["attempts"][:-1] == state["attempts"]
    assert saved["tasks"][0] == {**state["tasks"][0], "review_history": approved}
    assert report(path)["action"] == "stuck"
    assert report(path, "--budget")["non_pass_dispatches"] == charges
    assert report(path, "--next-eligible")["task"] == "6"
    assert report(path, "--eligible-set")["tasks"] == ["6"]


@pytest.mark.parametrize("late_result,charges", [("fail", 1), ("pass", 0)])
def test_a_saved_human_block_without_the_original_report_prevents_retry_and_approval(tmp_path, late_result, charges):
    approved = approved_history()
    previous = review_history(1)
    path = saved_run(tmp_path, approved, previous=previous, status="blocked")
    state = json.loads(path.read_text())
    state["attempts"].append(attempt(late_result, "Delayed task report"))
    path.write_text(json.dumps(state))

    result = save_review(path, previous, approved)
    assert result.returncode == 0, result.stderr
    assert report(path)["action"] == "stuck"
    assert report(path, "--budget")["non_pass_dispatches"] == charges
    assert report(path, "--next-eligible")["task"] == "none"
    assert report(path, "--eligible-set")["tasks"] == []


@pytest.mark.parametrize("late_result", ["fail", "pass"])
def test_blocked_status_alone_holds_an_ordinary_task_after_its_report_arrives(tmp_path, late_result):
    path = tmp_path / "run.json"
    state = {
        "phase": "tasks",
        "tasks": [{"id": "4", "status": "blocked", "depends_on": []}],
        "attempts": [attempt(late_result, "Delayed task report")],
        "gate_dispatches": 0,
    }
    path.write_text(json.dumps(state))

    assert report(path)["action"] == "stuck"


def test_a_final_sibling_pass_cannot_open_gates_after_a_delayed_result_masks_a_human_stop(tmp_path):
    path = tmp_path / "run.json"
    state = {
        "phase": "tasks",
        "tasks": [
            {"id": "4", "status": "done", "depends_on": []},
            {"id": "5", "status": "done", "depends_on": []},
        ],
        "attempts": [
            attempt("blocked", "Awaiting permission to update orders"),
            attempt("pass", "Delayed task report"),
            {"task": "5", "result": "pass", "signature": ""},
        ],
        "gate_dispatches": 0,
    }
    path.write_text(json.dumps(state))
    before = path.read_bytes()

    assert report(path)["action"] == "halted"
    assert path.read_bytes() == before


def test_a_new_run_after_human_clearance_can_finish_the_previously_blocked_task(tmp_path):
    approved = approved_history()
    previous = review_history(1)
    archived = saved_run(tmp_path, approved, previous=previous, status="blocked")
    archived = archived.rename(tmp_path / "archived.json")
    before = archived.read_bytes()
    path = saved_run(tmp_path, approved, previous=previous, status="done")

    finish_round(path, previous, approved)
    assert report(path)["action"] == "gates"
    assert archived.read_bytes() == before


@pytest.mark.parametrize("repair_id,aliases", [("t5-01", []), ("write-race", ["write-race"])])
def test_approval_closes_a_pending_defect_by_case_or_registered_alias_and_keeps_original_evidence(
    tmp_path, repair_id, aliases,
):
    approved = approved_history()
    initial, final = approved["rounds"]
    initial["candidates"][0].update(id="T5-01", ruling_id="T5-01", aliases=aliases)
    initial["remaining"] = ["T5-01"]
    final.update(attempted=[repair_id], repairs={repair_id: REVISED_APPROACH}, closed=["T5-01"])
    previous = deepcopy(approved)
    previous["rounds"][-1].update(verdict="pending", remaining=["T5-01"], closed=[], checks=[], specialists=[])
    path = saved_run(tmp_path, approved, previous=previous, status="done")

    finish_round(path, previous, approved)
    assert report(path)["action"] == "gates"
    assert report(path, "--budget")["non_pass_dispatches"] == 0


@pytest.mark.parametrize("change", ["omitted closure", "unverified repair", "rebound ruling"])
def test_an_alias_cannot_justify_missing_closure_evidence_or_a_changed_ruling(tmp_path, change):
    approved = approved_history()
    initial, final = approved["rounds"]
    initial["candidates"][0]["aliases"] = ["write-race"]
    final.update(attempted=["write-race"], repairs={"write-race": REVISED_APPROACH})
    previous = deepcopy(approved)
    previous["rounds"][-1].update(verdict="pending", remaining=[DEFECT], closed=[], checks=[], specialists=[])
    path = saved_run(tmp_path, approved, previous=previous, status="done")
    before = path.read_bytes()
    if change == "omitted closure":
        final["closed"] = []
    elif change == "unverified repair":
        final["specialists"] = []
    else:
        initial["candidates"][0]["ruling_id"] = "write-race"

    assert save_review(path, previous, approved).returncode == 1
    assert path.read_bytes() == before


@pytest.mark.parametrize("change", ["head", "assignment", "both"])
def test_stale_reviews_hold_only_the_reviewed_task_and_charge_only_ordinary_work(tmp_path, change):
    history = reviews_without_repair(3)
    path = saved_run(tmp_path, history, previous=history)
    state = json.loads(path.read_text())
    task = state["tasks"][0]
    if change in ("head", "both"):
        task["head"] = "f" * 40
    if change in ("assignment", "both"):
        task["review_assignment"]["revision"] = "f" * 40
    state["tasks"].append({"id": "5", "status": "pending", "depends_on": []})
    state["attempts"].extend([attempt("fail", SIG_DB), attempt("timeout", SIG_TIMEOUT)])
    state["gate_dispatches"] = 1
    path.write_text(json.dumps(state))

    assert report(path)["action"] == "stuck"
    assert report(path, "--next-eligible")["task"] == "5"
    assert report(path, "--eligible-set")["tasks"] == ["5"]
    assert report(path, "--budget")["non_pass_dispatches"] == 3


@pytest.mark.parametrize("damage", ["invalid evidence", "wrong receipt"])
def test_changing_revision_preserves_charges_for_unverified_review_work(tmp_path, damage):
    history = review_history(2)
    path = saved_run(tmp_path, history, previous=history)
    state = json.loads(path.read_text())
    task = state["tasks"][0]
    task["head"] = "f" * 40
    if damage == "invalid evidence":
        task["review_history"]["rounds"][0]["checks"][0]["revision"] = task["head"]
        charges = 2
    else:
        state["attempts"][-1]["review"]["index"] = 3
        charges = 1
    path.write_text(json.dumps(state))

    assert report(path, "--budget")["non_pass_dispatches"] == charges
    assert report(path)["action"] == "stuck"


@pytest.mark.parametrize("outcome,action", [("fail", "challenge"), ("pass", "reconcile-task"), ("blocked", "stuck")])
def test_completing_a_pending_review_after_a_sibling_finishes_returns_the_reviewed_tasks_action(
    tmp_path, outcome, action,
):
    completed = approved_history() if outcome == "pass" else review_history(2)
    pending = deepcopy(completed)
    pending["rounds"][-1].update(verdict="pending", closed=[], remaining=[DEFECT], specialists=[])
    path = saved_run(tmp_path, completed, previous=pending, status="in_progress")
    state = json.loads(path.read_text())
    state["tasks"].append({"id": "5", "status": "done", "depends_on": []})
    if outcome == "blocked":
        state["attempts"].append(attempt("blocked", "Awaiting permission to write orders"))
    sibling = {"task": "5", "result": "pass", "signature": ""}
    state["attempts"].append(sibling)
    path.write_text(json.dumps(state))
    assert report(path)["action"] == "wait"

    result = save_review(path, pending, completed)
    assert result.returncode == 0, result.stderr
    verdict = report(path)
    assert (verdict["task"], verdict["action"]) == ("4", action)
    saved = json.loads(path.read_text())
    own = [entry for entry in saved["attempts"] if entry["task"] == "4"]
    expected = [entry for entry in state["attempts"] if entry["task"] == "4"]
    expected[2]["result"] = completed["rounds"][-1]["verdict"]
    assert own == expected
    assert saved["attempts"].count(sibling) == 1
    assert report(path, "--budget")["non_pass_dispatches"] == int(outcome == "blocked")


def test_replaying_a_completed_review_keeps_the_newer_sibling_result_current(tmp_path):
    pending = pending_discovery()
    completed = review_history(1)
    path = saved_run(tmp_path, completed, previous=completed)
    state = json.loads(path.read_text())
    state["tasks"].append({"id": "5", "status": "in_progress", "depends_on": []})
    state["attempts"].append({"task": "5", "result": "pass", "signature": ""})
    path.write_text(json.dumps(state))
    before = path.read_bytes()

    assert save_review(path, pending, completed).returncode == 0
    assert path.read_bytes() == before
    assert report(path)["task"] == "5"
    assert report(path, "--budget")["non_pass_dispatches"] == 0


@pytest.mark.parametrize("ordinary", [0, 3])
def test_pinning_before_the_first_save_holds_the_task_and_preserves_legacy_review_spending(tmp_path, reviews, ordinary):
    path = saved_run(tmp_path, review_history(1))
    state = json.loads(path.read_text())
    state["attempts"] = [attempt("fail", signature) for signature in (SIG_DB, SIG_LINT, SIG_IMPORT)[:ordinary]]
    state["attempts"].extend(reviews)
    state["attempts"].append(attempt("pass", "Task completed"))
    path.write_text(json.dumps(state))
    before = path.read_bytes()

    budget = report(path, "--budget")
    assert budget["non_pass_dispatches"] == ordinary
    assert budget["exhausted"] is False
    assert report(path)["action"] == "stuck"
    assert report(path, "--next-eligible")["task"] == "none"
    assert report(path, "--eligible-set")["tasks"] == []
    assert path.read_bytes() == before


@pytest.mark.parametrize("delivery", [None, {"head": "bad"}, {"review_id": "task-4", "index": 1}])
def test_only_independent_work_can_run_before_the_first_save_and_unverified_deliveries_still_cost_a_dispatch(
    tmp_path, reviews, delivery,
):
    path = saved_run(tmp_path, review_history(1))
    state = json.loads(path.read_text())
    state["tasks"].extend([
        {"id": "5", "status": "pending", "depends_on": ["4"]},
        {"id": "6", "status": "pending", "depends_on": []},
    ])
    state["attempts"].extend([attempt("fail", SIG_DB), *reviews[:2]])
    if delivery is not None:
        state["attempts"].append({**attempt("fail", "Unverified delivery"), "review": delivery})
    state["gate_dispatches"] = 2
    path.write_text(json.dumps(state))
    before = path.read_bytes()

    assert report(path)["action"] == "stuck"
    assert report(path, "--next-eligible")["task"] == "6"
    assert report(path, "--eligible-set")["tasks"] == ["6"]
    assert report(path, "--budget")["non_pass_dispatches"] == (3 if delivery is None else 4)
    assert path.read_bytes() == before


def test_the_first_save_keeps_legacy_evidence_and_consumes_the_remaining_review_allowance(tmp_path, reviews):
    history = review_history(1)
    path = saved_run(tmp_path, history)
    state = json.loads(path.read_text())
    state["attempts"].extend(reviews[:1])
    state["attempts"].append(failed_review("b", findings=[DEFECT], resolved=["missing-import"]))
    state["attempts"].append(failed_review("c", findings=[DEFECT], resolved=[]))
    history["rounds"][0].update(candidates=[], attempted=[DEFECT], repairs={DEFECT: REVISED_APPROACH})
    path.write_text(json.dumps(state))

    result = save_review(path, None, history)
    assert result.returncode == 0, result.stderr
    saved = json.loads(path.read_text())
    assert saved["attempts"][:-1] == state["attempts"]
    assert saved["tasks"][0]["review_history"] == history
    assert report(path)["action"] == "stuck"
    assert report(path, "--next-eligible")["task"] == "none"
    assert report(path, "--eligible-set")["tasks"] == []
    assert report(path, "--budget")["non_pass_dispatches"] == 0


def sibling_after_challenge(tmp_path):
    stalled = review_history(2)
    path = saved_run(tmp_path, stalled, previous=stalled, status="in_progress")
    pending = review_history(2, reassessment="pending")
    result = save_review(path, stalled, pending)
    assert result.returncode == 0, result.stderr
    assert report(path)["action"] == "challenge"
    state = json.loads(path.read_text())
    state["tasks"].append({"id": "8", "status": "done", "depends_on": []})
    state["attempts"].append({"task": "8", "result": "pass", "signature": "Orders exported"})
    path.write_text(json.dumps(state))
    assert report(path)["action"] == "wait"
    return path, pending


@pytest.mark.parametrize("human_stop,action", [(False, "retry"), (True, "stuck")])
def test_accepting_a_challenge_after_a_sibling_finishes_resumes_the_same_round_and_respects_human_stops(
    tmp_path, human_stop, action,
):
    path, pending = sibling_after_challenge(tmp_path)
    state = json.loads(path.read_text())
    sibling = state["attempts"][-1]
    if human_stop:
        state["attempts"].append(attempt("blocked", "Awaiting permission to write orders"))
        path.write_text(json.dumps(state))
    accepted = review_history(2, reassessment="accepted")

    result = save_review(path, pending, accepted)
    assert result.returncode == 0, result.stderr
    saved = json.loads(path.read_text())
    assert saved["tasks"][0]["review_history"] == accepted
    original = [entry for entry in state["attempts"] if entry["task"] == "4"]
    assert [entry for entry in saved["attempts"] if entry["task"] == "4"] == original
    assert saved["attempts"].count(sibling) == 1
    assert report(path, "--budget")["non_pass_dispatches"] == int(human_stop)
    assert report(path, "--eligible-set")["tasks"] == []
    assert report(path, "--next-eligible")["task"] == "none"
    verdict = report(path)
    assert (verdict["task"], verdict["action"]) == ("4", action)


def test_replaying_the_same_challenge_decision_preserves_a_newer_sibling_result(tmp_path):
    path, pending = sibling_after_challenge(tmp_path)
    accepted = review_history(2, reassessment="accepted")
    assert save_review(path, pending, accepted).returncode == 0
    state = json.loads(path.read_text())
    state["tasks"].append({"id": "9", "status": "in_progress", "depends_on": []})
    state["attempts"].append({"task": "9", "result": "pass", "signature": "Inventory loaded"})
    path.write_text(json.dumps(state))
    before = path.read_bytes()

    assert save_review(path, pending, accepted).returncode == 0
    assert path.read_bytes() == before
    assert report(path)["task"] == "9"
    assert report(path, "--budget")["non_pass_dispatches"] == 0


def test_identical_first_round_deliveries_allow_a_second_round_and_its_completion_at_no_extra_cost(tmp_path):
    previous = review_history(1)
    completed = approved_history()
    for record in (previous, completed):
        record["rounds"].insert(1, deepcopy(record["rounds"][0]))
    pending = deepcopy(completed)
    pending["rounds"][-1].update(verdict="pending", closed=[], specialists=[])
    path = save_first_round_and_advance(tmp_path, previous=previous, proposed=pending)

    result = save_review(path, previous, pending)
    assert result.returncode == 0, result.stderr
    assert report(path)["action"] == "pending"
    result = save_review(path, pending, completed)
    assert result.returncode == 0, result.stderr
    attempts = json.loads(path.read_text())["attempts"]
    assert attempts == [
        attempt("pass", ""), *review_attempts(review_history(1)),
        {"task": "4", "result": "pass", "review": {"review_id": "task-4", "index": 2}},
    ]
    assert report(path)["action"] == "gates"
    assert report(path, "--budget")["non_pass_dispatches"] == 0


def save_first_round_and_advance(tmp_path, *, previous, proposed):
    path = saved_run(tmp_path, previous, status="done")
    result = save_review(path, None, previous)
    assert result.returncode == 0, result.stderr
    state = json.loads(path.read_text())
    state["tasks"][0].update(head=proposed["assignment"]["revision"], review_assignment=proposed["assignment"])
    path.write_text(json.dumps(state))
    return path


@pytest.mark.parametrize("change", ["conflicting duplicate", "rewritten evidence"])
def test_rejects_changed_evidence_when_extending_a_repeated_round(tmp_path, change):
    previous = review_history(1)
    proposed = review_history(2)
    for record in (previous, proposed):
        record["rounds"].insert(1, deepcopy(record["rounds"][0]))
    path = save_first_round_and_advance(tmp_path, previous=previous, proposed=proposed)
    before = path.read_bytes()
    proposed["rounds"][1]["checks"][0]["evidence"] = "Different test run"
    if change == "rewritten evidence":
        proposed["rounds"][0]["checks"][0]["evidence"] = "Different test run"

    result = save_review(path, previous, proposed)
    assert result.returncode == 1, result.stdout
    assert "Traceback" not in result.stderr
    assert path.read_bytes() == before


@pytest.mark.parametrize("mode,limit", [("single", 1), ("automatic", 4)])
def test_rejects_a_blocked_verdict_beyond_the_review_allowance_without_changing_saved_state(tmp_path, mode, limit):
    previous = reviews_without_repair(limit)
    proposed = reviews_without_repair(limit + 1)
    previous["assignment"]["mode"] = proposed["assignment"]["mode"] = mode
    proposed["rounds"][-1]["verdict"] = "blocked"
    path = saved_run(tmp_path, proposed, previous=previous)
    before = path.read_bytes()

    result = save_review(path, previous, proposed)
    assert result.returncode == 1, result.stdout
    assert "Traceback" not in result.stderr
    assert path.read_bytes() == before


@pytest.mark.parametrize("mode,limit", [("single", 1), ("automatic", 4)])
def test_completing_the_last_permitted_review_records_exhaustion_without_another_dispatch(tmp_path, mode, limit):
    completed = reviews_without_repair(limit)
    completed["assignment"]["mode"] = mode
    previous = deepcopy(completed)
    previous["rounds"][-1].update(verdict="pending", specialists=[])
    path = saved_run(tmp_path, completed, previous=previous)

    finish_round(path, previous, completed)
    assert report(path)["action"] == "stuck"
    assert report(path, "--budget")["non_pass_dispatches"] == 0

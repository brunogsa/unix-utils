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


def verdict_for(tmp_path: Path, attempts: list, *, single_task=False, gate_dispatches=0) -> dict:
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
    state_path = tmp_path / "state.json"
    state_path.write_text(json.dumps(state))
    run = subprocess.run(
        [sys.executable, str(SCRIPT), str(state_path)],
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


def test_stops_when_the_attempt_immediately_before_the_latest_review_timed_out(tmp_path, reviews):
    attempts = [*reviews[:3], attempt("timeout", SIG_TIMEOUT), reviews[3]]

    verdict = verdict_for(tmp_path, attempts, single_task=True)

    assert verdict["action"] == "stuck"


def test_stops_when_an_ordinary_failure_interrupts_review_progress(tmp_path, reviews):
    attempts = [*reviews[:3], attempt("fail", SIG_DB), reviews[3]]

    verdict = verdict_for(tmp_path, attempts, single_task=True)

    assert verdict["action"] == "stuck"


@pytest.mark.parametrize(("count", "gates"), [(6, 0), (5, 1), (4, 2)])
def test_verified_fixes_still_stop_at_the_shared_batch_budget(tmp_path, reviews, count, gates):
    verdict = verdict_for(tmp_path, reviews[:count], single_task=True, gate_dispatches=gates)

    assert verdict["action"] == "halt-budget"
    assert verdict["task"] == ""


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
def test_stops_at_the_task_cap_without_verified_progress(tmp_path, reviews, index, field, value):
    reviews[index]["review"][field] = value

    verdict = verdict_for(tmp_path, reviews[:4], single_task=True)

    assert verdict == {
        "action": "stuck",
        "task": "4",
        "reason": "task 4 exceeded the 3-attempt cap without a consistent pass",
    }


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


def test_repeated_failure_signatures_override_verified_fixes(tmp_path, reviews):
    for number, review in enumerate(reviews[1:4], start=1):
        review["signature"] = f"Review failure at /tmp/task-{number} line {number}"

    verdict = verdict_for(tmp_path, reviews[:4], single_task=True)

    assert verdict == {
        "action": "stuck",
        "task": "4",
        "reason": "task 4 repeated the same failure signature 3 times in a row",
    }

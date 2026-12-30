import json
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[4] / "lib"))
from review.tests.test_decisions import PACKAGES, review
from review.tests.test_history import assignment


SCRIPT = Path(__file__).resolve().parent.parent / "implement-loop-state.py"


@pytest.mark.parametrize("passes", [pytest.param(1, id="single pass"), pytest.param(2, id="legacy repeated passes")])
def test_resuming_a_pass_reconciles_the_same_task_and_keeps_its_dependent_waiting(tmp_path, passes):
    state = {
        "phase": "tasks",
        "tasks": [
            {"id": "3", "status": "done", "depends_on": []},
            {"id": "4", "status": "done", "depends_on": ["3"]},
            {"id": "5", "status": "in_progress", "depends_on": ["4"]},
            {"id": "6", "status": "pending", "depends_on": ["5"]},
        ],
        "attempts": [
            {"task": "3", "result": "pass", "signature": ""},
            {"task": "4", "result": "pass", "signature": ""},
        ],
        "gate_dispatches": 0,
    }
    state["attempts"].extend({"task": "5", "result": "pass", "signature": ""} for _ in range(passes))
    path = tmp_path / "state.json"
    path.write_text(json.dumps(state))
    before = path.read_bytes()

    verdict = report(path)
    assert report(path) == verdict
    assert report(path, "--eligible-set")["tasks"] == []
    assert report(path, "--next-eligible")["task"] == "none"
    assert path.read_bytes() == before
    assert_reconciliation(verdict, task="5")


def assert_reconciliation(verdict, *, task):
    assert (verdict["action"], verdict["task"]) == ("reconcile-task", task)
    reason = verdict["reason"].lower()
    assert "evidence" in reason and "accept" in reason
    assert "review" in reason and "complete task" in reason
    assert "supervision" in reason
    assert "done" in reason
    assert ("re-run" in reason or "rerun" in reason) and "verdict" in reason
    assert "dispatch nothing" in reason or "do not dispatch" in reason


@pytest.fixture
def parallel_run(tmp_path):
    state = {
        "phase": "tasks",
        "tasks": [
            {"id": "4", "status": "in_progress", "depends_on": []},
            {"id": "5", "status": "done", "depends_on": []},
            {"id": "6", "status": "pending", "depends_on": ["4"]},
        ],
        "attempts": [{"task": "5", "result": "pass", "signature": ""}],
        "gate_dispatches": 0,
    }
    return tmp_path / "run.json", state


def record_review(state, *, result):
    if result == "fail":
        current = review(1, discovered=(PACKAGES,), remaining=(PACKAGES,))
        current["candidates"][0].update(ruling_id=PACKAGES, ruling_revision=current["revision"], ruling_round=1)
    else:
        current = review(1)
    if result == "pending":
        current.update(verdict="pending", specialists=[])
    original = assignment(current["revision"])
    current.update(scope=original["scope"], criteria=original["criteria"])
    state["tasks"][0].update(
        head=current["revision"], review_assignment=original,
        review_history={"assignment": original, "rounds": [current]},
    )
    state["attempts"].insert(-1, {
        "task": "4", "result": result, "review": {"review_id": original["review_id"], "index": 1},
    })


@pytest.mark.parametrize("has_approval", [pytest.param(False, id="ordinary"), pytest.param(True, id="approved")])
def test_reconciles_an_earlier_pass_before_waiting_when_a_parallel_task_finishes_last(parallel_run, has_approval):
    path, state = parallel_run
    state["attempts"].insert(0, {"task": "4", "result": "pass", "signature": ""})
    if has_approval:
        record_review(state, result="pass")
    path.write_text(json.dumps(state))
    before = path.read_bytes()

    verdict = report(path)
    assert report(path) == verdict
    assert report(path, "--eligible-set")["tasks"] == []
    assert report(path, "--next-eligible")["task"] == "none"
    assert path.read_bytes() == before
    assert_reconciliation(verdict, task="4")


def test_waits_for_a_parallel_task_that_has_never_reported(parallel_run):
    path, state = parallel_run
    path.write_text(json.dumps(state))
    assert report(path)["action"] == "wait"


@pytest.mark.parametrize("result", ["fail", "timeout", "blocked"])
def test_a_later_failure_timeout_or_human_stop_overrides_an_earlier_parallel_pass(parallel_run, result):
    path, state = parallel_run
    state["attempts"][:0] = [
        {"task": "4", "result": "pass", "signature": ""},
        {"task": "4", "result": result, "signature": "Installation interrupted"},
    ]
    if result == "blocked":
        state["attempts"].insert(-1, {"task": "4", "result": "pass", "signature": "Delayed report"})
    path.write_text(json.dumps(state))
    assert report(path)["action"] != "reconcile-task"


@pytest.mark.parametrize("result,action", [("fail", "retry"), ("pending", "pending")])
def test_a_failed_or_pending_review_prevents_reconciling_a_parallel_pass(parallel_run, result, action):
    path, state = parallel_run
    record_review(state, result=result)
    sibling = state["attempts"].pop()
    state["tasks"][1]["status"] = "in_progress"
    state["attempts"].append({"task": "4", "result": "pass", "signature": ""})
    path.write_text(json.dumps(state))
    held = report(path)
    assert (held["task"], held["action"]) == ("4", action)

    state["tasks"][1]["status"] = "done"
    state["attempts"].append(sibling)
    path.write_text(json.dumps(state))
    assert report(path)["action"] != "reconcile-task"


def test_an_exhausted_budget_stops_the_batch_before_reconciling_a_parallel_pass(parallel_run):
    path, state = parallel_run
    state["attempts"].insert(0, {"task": "4", "result": "pass", "signature": ""})
    path.write_text(json.dumps(state))
    state["gate_dispatches"] = report(path, "--budget")["budget_threshold"]
    path.write_text(json.dumps(state))
    assert report(path)["action"] == "halt-budget"


def test_one_approval_covers_all_installation_criteria_and_waits_for_task_completion(tmp_path):
    approved = review(1)
    original = assignment(approved["revision"])
    original["scope"] = "install.sh and tests/install.test.py"
    original["criteria"] = [
        "Install required packages in batch mode",
        "Preserve existing packages on a second run",
        "Report a missing package by name",
        "Stop before updating links when installation fails",
    ]
    approved.update(scope=original["scope"], criteria=original["criteria"])
    task = {
        "id": "4", "status": "in_progress", "depends_on": [], "head": approved["revision"],
        "review_assignment": original,
    }
    state = {
        "phase": "tasks", "gate_dispatches": 0,
        "tasks": [task, {"id": "5", "status": "pending", "depends_on": ["4"]}],
        "attempts": [{"task": "4", "result": "pass", "signature": ""}],
    }
    path = tmp_path / "run.json"
    path.write_text(json.dumps(state))
    history = {"assignment": original, "rounds": [approved]}
    update = tmp_path / "approval.json"
    update.write_text(json.dumps({"task": "4", "previous": None, "review_history": history}))

    result = subprocess.run([sys.executable, SCRIPT, "--save-review", path, update], text=True, capture_output=True)
    assert result.returncode == 0, result.stderr
    saved = json.loads(path.read_text())
    assert saved["tasks"][0]["review_history"] == history
    assert saved["attempts"] == [
        *state["attempts"],
        {"task": "4", "result": "pass", "review": {"review_id": original["review_id"], "index": 1}},
    ]
    verdict = report(path)
    assert (verdict["action"], verdict["task"]) == ("reconcile-task", "4")
    assert report(path, "--eligible-set")["tasks"] == []
    assert json.loads(path.read_text()) == saved

    saved["tasks"][0]["status"] = "done"
    path.write_text(json.dumps(saved))
    verdict = report(path)
    assert (verdict["action"], verdict["task"]) == ("next-task", "5")


def report(path, *flags):
    run = subprocess.run([sys.executable, SCRIPT, *flags, path], text=True, capture_output=True)
    assert run.returncode == 0, run.stderr
    return json.loads(run.stdout)


def test_keeps_the_same_review_history_across_retries_and_requires_approval_of_the_complete_final_change(tmp_path):
    first = review(1, discovered=(PACKAGES,), remaining=(PACKAGES,))
    final = review(2, attempted=(PACKAGES,), closed=(PACKAGES,))
    original = assignment(first["revision"])
    for entry in (first, final):
        entry.update(scope=original["scope"], criteria=original["criteria"])
    first["candidates"][0].update(ruling_id=PACKAGES, ruling_revision=first["revision"], ruling_round=1)
    history = {"assignment": original, "rounds": [first]}
    task = {
        "id": "4", "status": "in_progress", "depends_on": [], "head": first["revision"],
        "review_history": history, "review_assignment": original,
    }
    state = {
        "phase": "tasks", "tasks": [task], "gate_dispatches": 0,
        "attempts": [
            {"task": "4", "result": "pass", "signature": ""},
            {"task": "4", "result": "fail", "signature": PACKAGES,
             "review": {"review_id": original["review_id"], "index": 1}},
            {"task": "4", "result": "pass", "signature": ""},
        ],
    }
    path = tmp_path / "run.json"
    path.write_text(json.dumps(state))
    assert report(path)["action"] == "retry"
    assert report(path, "--budget")["non_pass_dispatches"] == 0
    task.update(status="done", head=final["revision"], review_assignment=assignment(final["revision"]))
    state["attempts"].append({"task": "4", "result": "pass", "signature": ""})
    path.write_text(json.dumps(state))
    assert report(path)["action"] == "stuck"
    update = tmp_path / "final.json"
    approved = {"assignment": task["review_assignment"], "rounds": [first, final]}
    update.write_text(json.dumps({"task": "4", "previous": history, "review_history": approved}))
    result = subprocess.run([sys.executable, SCRIPT, "--save-review", path, update], text=True, capture_output=True)
    assert result.returncode == 0, result.stderr
    assert report(path)["action"] == "gates"
    saved = json.loads(path.read_text())
    assert saved["tasks"][0]["review_history"] == approved
    assert [item["review"] for item in saved["attempts"] if "review" in item] == [
        {"review_id": original["review_id"], "index": 1},
        {"review_id": original["review_id"], "index": 2},
    ]
    assert report(path, "--budget")["non_pass_dispatches"] == 0
    assert report(path)["action"] == "gates"


def test_a_completed_task_with_an_outdated_approval_holds_only_its_dependents_on_resume(tmp_path):
    approved = review(1)
    original = assignment(approved["revision"])
    approved.update(scope=original["scope"], criteria=original["criteria"])
    task = {
        "id": "4", "status": "done", "depends_on": [], "head": "e" * 40,
        "review_assignment": original, "review_history": {"assignment": original, "rounds": [approved]},
    }
    state = {
        "phase": "tasks", "gate_dispatches": 0,
        "tasks": [
            task, {"id": "5", "status": "pending", "depends_on": ["4"]},
            {"id": "6", "status": "pending", "depends_on": []},
        ],
        "attempts": [{
            "task": "4", "result": "pass", "signature": "",
            "review": {"review_id": original["review_id"], "index": 1},
        }],
    }
    path = tmp_path / "run.json"
    path.write_text(json.dumps(state))
    assert report(path)["action"] == "stuck"
    assert report(path, "--next-eligible")["task"] == "6"
    assert report(path, "--eligible-set")["tasks"] == ["6"]
    task["head"] = approved["revision"]
    path.write_text(json.dumps(state))
    assert report(path)["action"] == "next-task"
    assert report(path, "--eligible-set")["tasks"] == ["5", "6"]

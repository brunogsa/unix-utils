# Hand-written companion to the generated golden table in
# implement-loop-state.test.py.
#
# /implement keeps a chunked task in_progress until its last
# chunk lands, so a passing chunk of that task must ask for
# its next chunk, never wait on the task itself.
#
# Kept in its own file because the golden file is regenerated
# wholesale by capture-script-behavior.py, which would drop any
# test added to it by hand.

import json
import subprocess
import sys
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "implement-loop-state.py"
sys.path.insert(0, str(SCRIPT.parents[3] / "lib"))
from review.tests.test_decisions import PACKAGES, review
from review.tests.test_history import assignment


def test_asks_for_the_next_chunk_when_a_chunked_task_passes_a_chunk(tmp_path):
    # Mirrors a live run: tasks 3-4 done, task 5 mid-way through
    # its chunks, task 6 waiting on task 5.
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
            {"task": "5", "result": "pass", "signature": ""},
            {"task": "5", "result": "pass", "signature": ""},
        ],
        "gate_dispatches": 0,
    }
    state_path = tmp_path / "state.json"
    state_path.write_text(json.dumps(state))

    run = subprocess.run(
        [sys.executable, str(SCRIPT), str(state_path)],
        capture_output=True, text=True, check=True,
    )

    assert json.loads(run.stdout) == {
        "action": "next-chunk",
        "task": "5",
        "reason": "task 5 passed a chunk and is still in_progress; "
                  "dispatch its next chunk (if that was its last chunk, "
                  "flip it to done and re-run this verdict instead)",
    }


def chunk_report(path, *flags):
    run = subprocess.run([sys.executable, SCRIPT, *flags, path], text=True, capture_output=True)
    assert run.returncode == 0, run.stderr
    return json.loads(run.stdout)


def test_keeps_the_same_review_history_across_chunks_and_requires_approval_of_the_complete_final_change(tmp_path):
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
    assert chunk_report(path)["action"] == "retry"
    assert chunk_report(path, "--budget")["non_pass_dispatches"] == 0
    task.update(status="done", head=final["revision"], review_assignment=assignment(final["revision"]))
    state["attempts"].append({"task": "4", "result": "pass", "signature": ""})
    path.write_text(json.dumps(state))
    assert chunk_report(path)["action"] == "stuck"
    update = tmp_path / "final.json"
    approved = {"assignment": task["review_assignment"], "rounds": [first, final]}
    update.write_text(json.dumps({"task": "4", "previous": history, "review_history": approved}))
    result = subprocess.run([sys.executable, SCRIPT, "--save-review", path, update], text=True, capture_output=True)
    assert result.returncode == 0, result.stderr
    assert chunk_report(path)["action"] == "gates"
    saved = json.loads(path.read_text())
    assert saved["tasks"][0]["review_history"] == approved
    assert [item["review"] for item in saved["attempts"] if "review" in item] == [
        {"review_id": original["review_id"], "index": 1},
        {"review_id": original["review_id"], "index": 2},
    ]
    assert chunk_report(path, "--budget")["non_pass_dispatches"] == 0
    assert chunk_report(path)["action"] == "gates"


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
    assert chunk_report(path)["action"] == "stuck"
    assert chunk_report(path, "--next-eligible")["task"] == "6"
    assert chunk_report(path, "--eligible-set")["tasks"] == ["6"]
    task["head"] = approved["revision"]
    path.write_text(json.dumps(state))
    assert chunk_report(path)["action"] == "next-task"
    assert chunk_report(path, "--eligible-set")["tasks"] == ["5", "6"]

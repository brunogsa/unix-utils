# Hand-written companion to the generated golden table in
# implement-loop-state.test.py.
#
# /implement records one attempt per chunk dispatch, so a big
# task split into many passing chunks must not exhaust the
# batch dispatch budget that exists to stop a runaway loop.
#
# Kept in its own file because the golden file is regenerated
# wholesale by capture-script-behavior.py, which would drop any
# test added to it by hand.

import importlib.util
import json
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parent.parent / "implement-loop-state.py"

SIG_DB = "TypeError at core/src/orders/create-order.ts:41"
SIG_LINT = "eslint no-unused-vars at core/src/orders/mapper.ts:12"


def passing_chunk() -> dict:
    return {"task": "1", "result": "pass", "signature": "n/a"}


def failing_chunk(signature: str) -> dict:
    return {"task": "1", "result": "fail", "signature": signature}


@pytest.fixture
def loop_state():
    spec = importlib.util.spec_from_file_location("implement-loop-state", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def run_script(tmp_path, capsys, loop_state):
    def run(attempts: list, *, gate_dispatches: int = 0, flag: str = "", status: str = "in_progress",
            review_gate_dispatches: int = 0) -> dict:
        state = {
            "phase": "tasks",
            "tasks": [{"id": "1", "status": status, "depends_on": []}],
            "attempts": attempts,
            "gate_dispatches": gate_dispatches,
            "review_gate_dispatches": review_gate_dispatches,
        }
        state_path = tmp_path / "state.json"
        state_path.write_text(json.dumps(state))
        argv = [flag, str(state_path)] if flag else [str(state_path)]
        assert loop_state.main(argv) == 0
        output = capsys.readouterr()
        assert output.err == ""
        return json.loads(output.out)

    return run


@pytest.mark.parametrize("flag", ["--help", "-h"])
def test_help_prints_usage_on_stdout_and_succeeds(loop_state, capsys, flag):
    assert loop_state.main([flag]) == 0
    captured = capsys.readouterr()
    assert captured.out == loop_state.USAGE
    assert captured.err == ""


def test_no_arguments_prints_usage_on_stderr_and_returns_usage_error(loop_state, capsys):
    assert loop_state.main([]) == 1
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err == loop_state.USAGE


def test_budget_report_explains_threshold_for_one_task_without_dispatches(run_script):
    budget = run_script([], flag="--budget")
    assert budget["budget_threshold"] == 6
    assert budget["reason"] == "non-pass dispatches (0) vs. the batch budget (6 = 4x1 tasks + 2 gate allowance)"


def test_reaches_the_gates_after_eight_passing_chunks_of_a_one_task_batch(run_script):
    # The orchestrator flips a task to done after its last
    # chunk lands.
    verdict = run_script([passing_chunk() for _ in range(8)], status="done")

    assert verdict == {
        "action": "gates",
        "task": "",
        "reason": "task 1 passed and every task in the batch is done; "
                  "proceed to the test-presence gate",
    }


def test_reports_the_budget_unexhausted_after_eight_passing_chunks(run_script):
    budget = run_script([passing_chunk() for _ in range(8)], flag="--budget")

    assert budget["exhausted"] is False
    assert budget["non_pass_dispatches"] == 0


def test_still_halts_once_failed_chunks_plus_gate_fixing_dispatches_reach_the_budget(run_script):
    verdict = run_script(
        [failing_chunk(SIG_DB), passing_chunk(), failing_chunk(SIG_LINT)],
        gate_dispatches=4,
    )

    assert verdict["action"] == "halt-budget"
    assert "(6 = 4x1 tasks + 2 gate allowance)" in verdict["reason"]


@pytest.mark.parametrize("gate_dispatches", [5, 6])
def test_dispatch_reports_share_the_budget_boundary(run_script, gate_dispatches):
    next_eligible = run_script(
        [], gate_dispatches=gate_dispatches, flag="--next-eligible", status="pending",
    )
    eligible_set = run_script(
        [], gate_dispatches=gate_dispatches, flag="--eligible-set", status="pending",
    )

    if gate_dispatches == 5:
        assert next_eligible == {
            "task": "1",
            "in_progress": 0,
            "reason": "lowest-id pending task whose dependencies are all done "
                      "(or absent from this unit's own tasks[])",
        }
        assert eligible_set == {
            "tasks": ["1"],
            "in_progress": 0,
            "exhausted": False,
            "reason": "every task whose declared dependencies are all done and "
                      "which is not already dispatched, lowest id first",
        }
    else:
        reason = "non-pass dispatches (6) reached the batch budget (6 = 4x1 tasks + 2 gate allowance)" \
                 "; dispatch nothing further and let any live sibling finish"
        assert next_eligible == {"task": "none", "in_progress": 0, "reason": reason}
        assert eligible_set == {"tasks": [], "in_progress": 0, "exhausted": True, "reason": reason}


def test_admits_eight_review_rounds_without_spending_the_batch_allowance_for_unrelated_failures_and_gates(run_script):
    attempts = [failing_chunk(SIG_DB), failing_chunk(SIG_LINT)]
    for index in range(1, 9):
        finding = f"missing-package-{index}"
        attempts.append({
            **failing_chunk(finding),
            "review": {
                "head": f"{index:040x}", "open": [finding],
                "resolved": [f"missing-package-{index - 1}"] if index > 1 else [],
            },
        })
    dispatches = {"gate_dispatches": 3, "review_gate_dispatches": 8}
    assert run_script(attempts[:-1], **dispatches)["action"] == "retry"
    assert run_script(attempts, **dispatches)["action"] == "stuck"
    budget = run_script(attempts, **dispatches, flag="--budget")
    assert budget["non_pass_dispatches"] == 5
    assert budget["exhausted"] is False
    dispatches["gate_dispatches"] = 4
    assert run_script(attempts, **dispatches)["action"] == "halt-budget"
    budget = run_script(attempts, **dispatches, flag="--budget")
    assert budget["non_pass_dispatches"] == 6
    assert budget["exhausted"] is True


@pytest.mark.parametrize("flag", ["--next-eligible", "--eligible-set"])
def test_no_ninth_review_is_dispatchable_even_with_batch_capacity(run_script, flag):
    attempts = [
        {**failing_chunk("lost-update"), "review": {"head": f"{index:040x}", "open": ["lost-update"], "resolved": []}}
        for index in range(1, 9)
    ]
    report = run_script(attempts, flag=flag, status="pending", review_gate_dispatches=8)
    if flag == "--next-eligible":
        assert report["task"] == "none"
        assert "review" in report["reason"].lower()
    else:
        assert report["tasks"] == []
        assert report["exhausted"] is False


@pytest.mark.parametrize("reference", [{"review_id": "task-2", "index": 1}, {"review_id": "task-1", "index": 99}])
def test_an_unbacked_review_label_cannot_hide_ordinary_spending(run_script, reference):
    attempts = [{**failing_chunk(SIG_DB), "review": reference}]
    report = run_script(attempts, gate_dispatches=5, flag="--budget")
    assert report["non_pass_dispatches"] == 6
    assert report["exhausted"] is True

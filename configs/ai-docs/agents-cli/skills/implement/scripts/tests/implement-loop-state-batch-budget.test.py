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


def run_script(
    tmp_path: Path, capsys, attempts: list, *,
    gate_dispatches: int = 0, flag: str = "", status: str = "in_progress",
) -> dict:
    # One task, so the batch budget is 4x1 + 2 = 6 dispatches.
    state = {
        "phase": "tasks",
        "tasks": [{"id": "1", "status": status, "depends_on": []}],
        "attempts": attempts,
        "gate_dispatches": gate_dispatches,
    }
    state_path = tmp_path / "state.json"
    state_path.write_text(json.dumps(state))
    argv = [flag, str(state_path)] if flag else [str(state_path)]
    spec = importlib.util.spec_from_file_location("implement-loop-state", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    assert module.main(argv) == 0
    output = capsys.readouterr()
    assert output.err == ""
    return json.loads(output.out)


def test_reaches_the_gates_after_eight_passing_chunks_of_a_one_task_batch(tmp_path, capsys):
    # The orchestrator flips a task to done after its last
    # chunk lands.
    verdict = run_script(tmp_path, capsys, [passing_chunk() for _ in range(8)], status="done")

    assert verdict == {
        "action": "gates",
        "task": "",
        "reason": "task 1 passed and every task in the batch is done; "
                  "proceed to the test-presence gate",
    }


def test_reports_the_budget_unexhausted_after_eight_passing_chunks(tmp_path, capsys):
    budget = run_script(tmp_path, capsys, [passing_chunk() for _ in range(8)], flag="--budget")

    assert budget["exhausted"] is False
    assert budget["non_pass_dispatches"] == 0


def test_still_halts_once_failed_chunks_plus_gate_fixing_dispatches_reach_the_budget(tmp_path, capsys):
    verdict = run_script(
        tmp_path, capsys,
        [failing_chunk(SIG_DB), passing_chunk(), failing_chunk(SIG_LINT)],
        gate_dispatches=4,
    )

    assert verdict["action"] == "halt-budget"
    assert "(6 = 4x1 tasks + 2 gate allowance)" in verdict["reason"]


@pytest.mark.parametrize("gate_dispatches", [5, 6])
def test_dispatch_reports_share_the_budget_boundary(tmp_path, capsys, gate_dispatches):
    next_eligible = run_script(
        tmp_path, capsys, [], gate_dispatches=gate_dispatches, flag="--next-eligible", status="pending",
    )
    eligible_set = run_script(
        tmp_path, capsys, [], gate_dispatches=gate_dispatches, flag="--eligible-set", status="pending",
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

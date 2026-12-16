import subprocess
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parents[1]
PLAN_READER = SCRIPTS.parents[2] / "scripts" / "read-plan-tasks.py"


@pytest.mark.parametrize("task_kind", ["clarify", "gate"])
def test_should_pass_every_plan_gate_and_the_projection_check_for_a_human_task(task_kind):
    fixture = Path(__file__).parent / "fixtures" / f"{task_kind}-task"
    plan = fixture / f"plan_{task_kind}.md"
    spec = fixture / "spec_widget.md"
    gates = subprocess.run(
        [str(SCRIPTS / "check-deterministic-gates.py"), str(plan), str(spec)],
        capture_output=True, text=True,
    )
    assert gates.returncode == 0, gates.stdout
    projection = subprocess.run(
        [str(PLAN_READER), "validate-projection", str(plan)],
        capture_output=True, text=True,
    )
    assert projection.returncode == 0, projection.stderr

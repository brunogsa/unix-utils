import subprocess
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1]
PLAN = SCRIPTS.parents[2] / "scripts/tests/fixtures/plan_widget.md"


def test_should_order_tasks_from_the_task_breakdown_of_a_plan_with_an_appendix():
    ordered = subprocess.run(
        [str(SCRIPTS / "resolve-task-order.sh"), str(PLAN), "1,2"],
        capture_output=True, text=True,
    )
    assert ordered.returncode == 0, ordered.stderr
    assert ordered.stdout.strip() == "1, 2"


def test_should_accept_the_parentless_pr_in_a_plan_with_an_appendix(tmp_path):
    ready = subprocess.run(
        [str(SCRIPTS / "check-pr-dependencies-ready.sh"), str(PLAN), "PR-1", str(tmp_path)],
        capture_output=True, text=True,
    )
    assert ready.returncode == 0, ready.stderr

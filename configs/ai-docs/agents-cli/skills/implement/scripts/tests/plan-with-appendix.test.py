import os
import subprocess
import sys
from pathlib import Path

from child_process_env import with_coverage_collector_variables

SCRIPTS = Path(__file__).resolve().parents[1]
PLAN = SCRIPTS.parents[2] / "scripts/tests/fixtures/plan_widget.md"


def _isolated_environment(home):
    return with_coverage_collector_variables({
        "PATH": os.pathsep.join((str(Path(sys.executable).parent), os.defpath)),
        "LC_ALL": "C",
        "HOME": str(home),
    })


def test_should_order_tasks_from_the_task_breakdown_of_a_plan_with_an_appendix(tmp_path):
    ordered = subprocess.run(
        [str(SCRIPTS / "resolve-task-order.py"), str(PLAN), "1,2"],
        capture_output=True, text=True, stdin=subprocess.DEVNULL,
        env=_isolated_environment(tmp_path), timeout=60,
    )
    assert ordered.returncode == 0, ordered.stderr
    assert ordered.stdout.strip() == "1, 2"


def test_should_accept_the_parentless_pr_in_a_plan_with_an_appendix(tmp_path):
    ready = subprocess.run(
        [str(SCRIPTS / "check-pr-dependencies-ready.py"), str(PLAN), "PR-1", str(tmp_path)],
        capture_output=True, text=True, stdin=subprocess.DEVNULL,
        env=_isolated_environment(tmp_path), timeout=60,
    )
    assert ready.returncode == 0, ready.stderr

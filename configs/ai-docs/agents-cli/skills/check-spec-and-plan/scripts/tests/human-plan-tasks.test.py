import importlib
import os
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

import pytest

SCRIPTS = Path(__file__).resolve().parents[1]
SHARED_TESTS = SCRIPTS.parents[2] / "scripts" / "tests"


@pytest.mark.parametrize("task_kind", ["clarify", "gate"])
def test_should_pass_every_plan_gate_and_the_projection_check_for_a_human_task(task_kind, monkeypatch):
    monkeypatch.syspath_prepend(str(SHARED_TESTS))
    run_python_cli = importlib.import_module("python_cli").run_python_cli

    run_subprocess = subprocess.run

    def run_local_gate_or_subprocess(argv, **kwargs):
        script = Path(argv[0])
        if (
            script.parent != SCRIPTS
            or script.suffix != ".py"
            or not os.access(script, os.X_OK)
            or kwargs != {"stdout": subprocess.PIPE, "stderr": subprocess.STDOUT, "check": False}
        ):
            return run_subprocess(argv, **kwargs)
        with patch.dict(sys.modules):
            for name in ("criterion_grammar", "document_checks", "plan_criteria", "pr_criteria"):
                sys.modules.pop(name, None)
            result = run_python_cli(script, *argv[1:], merge_stderr=True)
        return subprocess.CompletedProcess(argv, result.returncode, result.stdout.encode("utf-8"))

    monkeypatch.setattr(subprocess, "run", run_local_gate_or_subprocess)
    fixture = Path(__file__).parent / "fixtures" / f"{task_kind}-task"
    plan = fixture / f"plan_{task_kind}.md"
    spec = fixture / "spec_widget.md"
    entrypoint = SCRIPTS / "check-deterministic-gates.py"
    assert os.access(entrypoint, os.X_OK), entrypoint
    gates = run_python_cli(entrypoint, plan, spec)
    assert gates.returncode == 0, gates.stdout
    assert "PASS exit=0 check-pr-task-projection.py (plan)" in gates.stdout.splitlines(), gates.stdout

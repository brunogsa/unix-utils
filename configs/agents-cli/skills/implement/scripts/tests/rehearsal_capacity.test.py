import json
import os
import subprocess
from pathlib import Path
from unittest.mock import patch

import pytest


@pytest.fixture
def capacity(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1]))
    import rehearsal_capacity
    from rehearsal_fixture import isolate

    with patch.dict(os.environ):
        isolate(tmp_path)
        yield rehearsal_capacity


def test_detects_a_lost_hold_despite_a_matching_diagnostic(tmp_path, capacity, monkeypatch):
    from rehearsal_fixture import SCHEDULER

    run = subprocess.run
    diagnostics = []

    def lose_held_task(argv, **kwargs):
        response = run(argv, **kwargs)
        if argv[1:] == [SCHEDULER, "tick"] and json.loads(kwargs["input"])["attempts"] == 20:
            report = json.loads(response.stdout)
            entry, = report["held"]
            assert entry.pop("task") == 3
            diagnostics.append(entry["reason"])
            response.stdout = json.dumps(report)
        return response

    monkeypatch.setattr(subprocess, "run", lose_held_task)
    with pytest.raises(ValueError):
        capacity.persistent_shortage(tmp_path / "shortage")
    assert len(diagnostics) == 1
    assert "task 3" in diagnostics[0]


def test_reports_pending_tasks_from_the_saved_plan(tmp_path, capacity, monkeypatch):
    write_text = Path.write_text

    def extend_plan(path, content, *args, **kwargs):
        if path.name == "plan_payments.md":
            extra_task = "### 4. Update feature 4\n\n**Depends on**: none\n\n"
            content = content.replace("## PR Breakdown", extra_task + "## PR Breakdown")
            content = content.replace("Tasks: 3.", "Tasks: 3, 4.")
        return write_text(path, content, *args, **kwargs)

    monkeypatch.setattr(Path, "write_text", extend_plan)
    shortage = capacity.persistent_shortage(tmp_path / "shortage")
    assert shortage["before"]["queued"] == shortage["after"]["queued"] == [3, 4]
    assert shortage["held"] == [3, 4]
    assert shortage["after"]["assigned"] == [1]
    assert set(shortage["after"]["completed"]) == {2}


def test_extends_the_deadline_for_all_shortage_checks_and_waits_within_the_rehearsal_limit(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1]))
    from rehearsal_capacity import persistent_shortage
    from rehearsal_fixture import SCHEDULER, isolate

    with patch.dict(os.environ), patch.object(subprocess, "run", wraps=subprocess.run) as run:
        isolate(tmp_path)
        shortage = persistent_shortage(tmp_path / "shortage")

    ticks = [
        (json.loads(call.kwargs["input"]), call.kwargs.get("timeout"))
        for call in run.call_args_list if call.args[0][1:] == [SCHEDULER, "tick"]
    ]
    checks = shortage["attempts"]
    assert checks == 20
    (single, single_deadline), = [(request, timeout) for request, timeout in ticks if request["attempts"] == 1]
    (batch, deadline), = [(request, timeout) for request, timeout in ticks if request["attempts"] == checks]
    probe_seconds = checks * batch["timeout_seconds"]
    wait_seconds = (checks - 1) * batch["retry_seconds"]
    single_attempt_limit_seconds = 30
    rehearsal_limit_seconds = 300
    assert single_deadline is not None
    assert single["timeout_seconds"] < single_deadline <= single_attempt_limit_seconds
    assert deadline is not None
    assert deadline > probe_seconds + wait_seconds
    assert single_deadline < deadline < rehearsal_limit_seconds

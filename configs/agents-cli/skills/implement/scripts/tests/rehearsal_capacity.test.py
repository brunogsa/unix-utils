import json
import os
import subprocess
from pathlib import Path
from unittest.mock import patch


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

import importlib.util
import io
import json
import sys
from pathlib import Path

import pytest


@pytest.fixture
def hook():
    path = Path(__file__).resolve().parents[1] / "check-tdd-coder-commit-evidence.py"
    spec = importlib.util.spec_from_file_location("check-tdd-coder-commit-evidence", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize("agent_type", ["tdd-coder", "tdd-red-verifier"])
def test_a_check_failure_produces_a_denial_with_the_error(hook, monkeypatch, capsys, agent_type):
    def fail(*_):
        raise OSError("evidence file unreadable")

    payload = {"agent_type": agent_type, "tool_name": "Bash", "tool_input": {"command": "git commit"}}
    monkeypatch.setattr(hook, "get_commit_problem", fail)
    monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps(payload)))

    assert hook.main() == 0
    output = json.loads(capsys.readouterr().out)["hookSpecificOutput"]
    assert output["permissionDecision"] == "deny"
    assert "OSError: evidence file unreadable" in output["permissionDecisionReason"]


def test_gated_calls_ignore_payloads_without_a_command(hook, monkeypatch, capsys):
    payload = {"agent_type": "tdd-coder", "tool_name": "Bash", "tool_input": {"command": 7}}
    monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps(payload)))

    assert hook.main() == 0
    assert capsys.readouterr().out == ""

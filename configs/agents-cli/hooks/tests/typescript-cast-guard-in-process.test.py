import importlib.util
import io
import json
import subprocess
import sys
from pathlib import Path
from unittest import mock

import pytest

HOOK = Path(__file__).resolve().parents[1] / "check-new-typescript-casts.py"
ESLINT_OVERRIDE_VARIABLE = "TYPE_CAST_GUARD_ESLINT"


@pytest.fixture
def hook(monkeypatch):
    monkeypatch.syspath_prepend(str(HOOK.parent))
    spec = importlib.util.spec_from_file_location("check-new-typescript-casts", HOOK)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def write_typescript(hook, monkeypatch, capsys):
    def write(path, source):
        payload = {
            "tool_name": "Write",
            "tool_input": {"file_path": str(path), "content": source},
        }
        monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps(payload)))
        assert hook.main() in (None, 0)
        output = capsys.readouterr()
        return json.loads(output.out)["hookSpecificOutput"] if output.out else None

    return write


def test_a_fatal_eslint_diagnostic_falls_back_to_the_text_scan(hook, write_typescript, tmp_path, monkeypatch):
    messages = [{"ruleId": None, "fatal": True, "message": "Parsing error"}]
    monkeypatch.setattr(hook, "eslint_messages", mock.Mock(return_value=messages))

    decision = write_typescript(tmp_path / "broken.ts", "export const a = b as string;\nfunction (\n")

    assert decision is not None
    assert decision["hookEventName"] == "PreToolUse"
    assert decision["permissionDecision"] == "deny"
    assert "text scan" in decision["permissionDecisionReason"]
    assert "ESLint could not parse the code (Parsing error)" in decision["permissionDecisionReason"]


def test_should_deny_a_cast_when_the_eslint_binary_is_missing(write_typescript, tmp_path, monkeypatch):
    monkeypatch.setenv(ESLINT_OVERRIDE_VARIABLE, str(tmp_path / "no-such-eslint"))
    decision = write_typescript(tmp_path / "invoice.ts", "export const total = (input as Invoice).total;\n")

    assert decision is not None
    assert decision["hookEventName"] == "PreToolUse"
    assert decision["permissionDecision"] == "deny"
    assert "text scan" in decision["permissionDecisionReason"]


def test_should_allow_a_generic_call_when_the_eslint_binary_is_missing(write_typescript, tmp_path, monkeypatch):
    monkeypatch.setenv(ESLINT_OVERRIDE_VARIABLE, str(tmp_path / "no-such-eslint"))
    source = (
        "import { fetchAll as loadAll } from './api';\n"
        "export const orders = loadAll<Order>('/orders');\n"
        "export const STATUSES = ['open'] as const;\n"
    )

    assert write_typescript(tmp_path / "orders.ts", source) is None


def test_only_counts_diagnostics_from_the_cast_rule(hook, tmp_path, monkeypatch):
    messages = [
        {"ruleId": "@typescript-eslint/consistent-type-assertions", "line": 2},
        {"ruleId": "no-unused-vars", "line": 3},
    ]
    monkeypatch.setattr(hook, "eslint_messages", mock.Mock(return_value=messages))

    assert hook.eslint_cast_lines("export const invoice = input as Invoice;", tmp_path / "invoice.ts") == [2]


def test_eslint_runs_the_cast_rule_with_inline_configuration_disabled(hook, tmp_path, monkeypatch):
    node_tools = tmp_path / "node-tools"
    config_path = tmp_path / "eslint.config.mjs"
    source_path = tmp_path / "invoice.ts"
    source = "export const invoice = input as Invoice;\n"
    rule = "@typescript-eslint/consistent-type-assertions"
    message = {"ruleId": rule, "line": 1}
    response = subprocess.CompletedProcess([], 1, json.dumps([{"messages": [message]}]))
    monkeypatch.delenv(ESLINT_OVERRIDE_VARIABLE, raising=False)
    monkeypatch.setattr(hook, "installed_node_tools", lambda: node_tools)

    config = mock.MagicMock()
    config.return_value.__enter__.return_value = config_path
    monkeypatch.setattr(hook, "eslint_flat_config", config)
    run = mock.Mock(return_value=response)
    monkeypatch.setattr(hook.subprocess, "run", run)

    assert hook.eslint_messages(source, source_path) == [message]
    config.assert_called_once_with(rule=rule, node_tools=node_tools)
    command = [
        str(node_tools / "node_modules" / ".bin" / "eslint"),
        "-c", str(config_path), "--no-inline-config", "-f", "json",
        "--stdin", "--stdin-filename", str(source_path),
    ]
    run.assert_called_once_with(
        command, input=source, capture_output=True, text=True, cwd="/", timeout=20,
    )

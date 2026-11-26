"""Unit tests for lib/hook_vendor_adapter.py.

The module is loaded by path through importlib, the same way
the guards will load it from their own file location.

Usage:
  ./run-tests.py <this file>
"""

import importlib.util
import io
import json
from pathlib import Path

import pytest

LIB_PATH = Path(__file__).parent.parent / "hook_vendor_adapter.py"

CLAUDE_STDIN = json.dumps(
    {"session_id": "0e0a735b", "tool_name": "Bash", "tool_input": {"command": "rm -rf /"}}
)
CODEX_STDIN = json.dumps(
    {
        "session_id": "0e0a735b",
        "turn_id": "turn-7f3a",
        "tool_name": "Bash",
        "tool_input": {"command": "rm -rf /"},
    }
)


def _load_module():
    spec = importlib.util.spec_from_file_location("hook_vendor_adapter", LIB_PATH)
    if spec is None or spec.loader is None:
        raise ImportError(f"cannot build an import spec for {LIB_PATH}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


adapter = _load_module()


def _deny_shape(reason):
    return {
        "hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "deny",
            "permissionDecisionReason": reason,
        }
    }


def test_answers_codex_call_in_codex_deny_format_when_stdin_carries_a_turn_id():
    call = adapter.read_hook_call(io.StringIO(CODEX_STDIN))

    response = call.answer(decision="deny", reason="rm -rf is blocked")

    assert call.vendor == "codex"
    assert response == _deny_shape("rm -rf is blocked")


def test_answers_claude_call_in_claude_deny_format_when_stdin_has_no_turn_id():
    call = adapter.read_hook_call(io.StringIO(CLAUDE_STDIN))

    response = call.answer(decision="deny", reason="rm -rf is blocked")

    assert call.vendor == "claude"
    assert response == _deny_shape("rm -rf is blocked")


def test_keeps_the_parsed_stdin_payload_for_the_guard_to_read():
    call = adapter.read_hook_call(io.StringIO(CLAUDE_STDIN))

    assert call.payload["tool_input"]["command"] == "rm -rf /"


def test_turns_an_ask_into_a_codex_deny_that_names_what_the_user_must_approve():
    call = adapter.read_hook_call(io.StringIO(CODEX_STDIN))

    response = call.answer(decision="ask", reason="git push --force origin main")

    output = response["hookSpecificOutput"]
    assert output["permissionDecision"] == "deny"
    assert "git push --force origin main" in output["permissionDecisionReason"]
    assert "approv" in output["permissionDecisionReason"]


def test_keeps_an_ask_as_an_ask_for_a_claude_call():
    call = adapter.read_hook_call(io.StringIO(CLAUDE_STDIN))

    response = call.answer(decision="ask", reason="git push --force origin main")

    output = response["hookSpecificOutput"]
    assert output["permissionDecision"] == "ask"
    assert output["permissionDecisionReason"] == "git push --force origin main"


@pytest.mark.parametrize(
    "stdin_text",
    [
        pytest.param("not json at all", id="plain text"),
        pytest.param("", id="empty stdin"),
        pytest.param('{"tool_name": "Bash"', id="truncated JSON"),
        pytest.param('["Bash"]', id="JSON that is not an object"),
    ],
)
def test_blocks_loudly_with_exit_2_and_a_stderr_reason_when_stdin_is_not_a_json_object(
    stdin_text, capsys
):
    with pytest.raises(SystemExit) as exit_info:
        adapter.read_hook_call(io.StringIO(stdin_text))

    captured = capsys.readouterr()
    assert exit_info.value.code == 2
    assert captured.out == ""
    assert "not a JSON object" in captured.err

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


def _codex_patch_call(command):
    return adapter.HookCall(
        vendor="codex",
        payload={"turn_id": "t", "tool_name": "apply_patch", "tool_input": {"command": command}},
    )


def test_normalizes_an_apply_patch_into_claude_shaped_write_and_edit_calls():
    patch = (
        "*** Begin Patch\n"
        "*** Add File: /w/new.md\n+first\n+second\n"
        "*** Update File: /w/a.md\n*** Move to: /w/b.md\n@@ header\n keep\n-old\n+new\n"
        "*** Delete File: /w/gone.md\n"
        "*** End Patch"
    )

    calls = _codex_patch_call(patch).edit_calls()

    edit_a = {"file_path": "/w/a.md", "old_string": "keep\nold", "new_string": "keep\nnew"}
    assert calls == [
        ("Write", {"file_path": "/w/new.md", "content": "first\nsecond"}),
        ("Edit", edit_a),
        ("Edit", {**edit_a, "file_path": "/w/b.md"}),
        ("Edit", {"file_path": "/w/gone.md", "old_string": "", "new_string": ""}),
    ]


def _touched_paths(patch):
    return [tool_input["file_path"] for _, tool_input in _codex_patch_call(patch).edit_calls()]


def test_reports_a_deleted_file_as_touched():
    patch = "*** Begin Patch\n*** Delete File: /w/scratchpad/notes.md\n*** End Patch"

    assert _touched_paths(patch) == ["/w/scratchpad/notes.md"]


def test_reports_both_the_source_and_the_target_of_a_moved_file_as_touched():
    patch = "*** Begin Patch\n*** Update File: /w/a.md\n*** Move to: /w/b.md\n@@\n-x\n+y\n*** End Patch"

    assert _touched_paths(patch) == ["/w/a.md", "/w/b.md"]


@pytest.mark.parametrize(
    "header",
    [
        pytest.param("  *** Add File: /w/x.md", id="leading spaces"),
        pytest.param("\t*** Add File: /w/x.md", id="leading tab"),
        pytest.param("*** Add File: /w/x.md \t", id="trailing whitespace"),
        pytest.param("*** Add File: /w/x.md\r", id="trailing carriage return"),
    ],
)
def test_matches_a_header_line_despite_surrounding_whitespace(header):
    patch = f"*** Begin Patch\n{header}\n+text\n*** End Patch"

    assert _touched_paths(patch) == ["/w/x.md"]


@pytest.mark.parametrize(
    "context_line",
    [
        pytest.param(" *** End Patch", id="a context line spelling the end marker"),
        pytest.param(" *** Update File: /w/b.md", id="a context line spelling an update header"),
        pytest.param(" *** Org heading", id="a context line spelling no known marker"),
    ],
)
def test_reads_an_update_hunk_context_line_starting_with_stars_as_context_not_a_marker(context_line):
    patch = f"*** Begin Patch\n*** Update File: /w/a.md\n@@\n{context_line}\n+added\n*** End Patch"

    calls = _codex_patch_call(patch).edit_calls()

    assert calls == [
        (
            "Edit",
            {
                "file_path": "/w/a.md",
                "old_string": context_line[1:],
                "new_string": f"{context_line[1:]}\nadded",
            },
        )
    ]


def test_rejects_a_patch_holding_a_marker_it_does_not_know_naming_that_marker():
    patch = "*** Begin Patch\n*** Rename File: /w/a.md\n*** End Patch"

    with pytest.raises(adapter.UnknownPatchMarker, match="Rename File"):
        _codex_patch_call(patch).edit_calls()


@pytest.mark.parametrize(
    "marker",
    [
        "*** End of File",
        "*** Begin Patch",
        "*** End Patch",
    ],
)
def test_accepts_every_marker_the_apply_patch_grammar_defines(marker):
    patch = f"*** Begin Patch\n*** Update File: /w/a.md\n@@\n-x\n+y\n{marker}\n*** End Patch"

    assert _touched_paths(patch) == ["/w/a.md"]


def test_passes_a_claude_call_through_as_its_own_tool_name_and_input():
    call = adapter.read_hook_call(io.StringIO(CLAUDE_STDIN))

    assert call.edit_calls() == [("Bash", {"command": "rm -rf /"})]

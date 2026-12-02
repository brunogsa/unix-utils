"""Blackbox tests for the post-nested-session-vendor-question.py hook.

Each test runs the real hook as a subprocess with a SessionStart
JSON payload on stdin and a child env scrubbed of agent markers,
so results do not depend on which tool runs the suite.

Usage:
  ./run-tests.py configs/ai-docs/agents-cli/hooks/tests/\
post-nested-session-vendor-question.test.py
"""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

HOOK = Path(__file__).resolve().parent.parent / "post-nested-session-vendor-question.py"


def scrubbed_env(**markers):
    env = {
        name: value
        for name, value in os.environ.items()
        if not name.startswith(("CODEX_", "CLAUDE"))
    }
    env.update(markers)
    return env


def run_hook(payload, **markers):
    return subprocess.run(
        [sys.executable, str(HOOK)],
        input=payload if isinstance(payload, str) else json.dumps(payload),
        env=scrubbed_env(**markers),
        capture_output=True,
        text=True,
    )


def test_asks_the_model_to_record_the_vendor_in_the_session_file_when_both_markers_are_set(
    tmp_path,
):
    result = run_hook(
        {"session_id": "sess-42", "hook_event_name": "SessionStart"},
        CODEX_THREAD_ID="t-1",
        CLAUDE_CODE_ENTRYPOINT="cli",
        AGENT_CLI_NESTED_DIR=str(tmp_path),
    )

    assert result.returncode == 0
    output = json.loads(result.stdout)["hookSpecificOutput"]
    assert output["hookEventName"] == "SessionStart"
    context = output["additionalContext"]
    assert "ask the user which tool" in context.lower()
    assert str(tmp_path / "sess-42" / "vendor.json") in context
    assert '{"vendor"' in context


def test_names_the_file_by_the_outer_codex_session_id_that_the_vendor_script_reads(
    tmp_path,
):
    result = run_hook(
        {"session_id": "claude-sess-7"},
        CODEX_SESSION_ID="codex-sess-9",
        CLAUDE_CODE_ENTRYPOINT="cli",
        AGENT_CLI_NESTED_DIR=str(tmp_path),
    )

    context = json.loads(result.stdout)["hookSpecificOutput"]["additionalContext"]
    assert str(tmp_path / "codex-sess-9" / "vendor.json") in context
    assert "claude-sess-7" not in context


@pytest.mark.parametrize(
    "markers",
    [{"CODEX_THREAD_ID": "t-1"}, {"CLAUDE_CODE_ENTRYPOINT": "cli"}, {}],
    ids=["only a Codex marker", "only the Claude Code marker", "no marker"],
)
def test_injects_nothing_when_at_most_one_marker_is_set(markers):
    result = run_hook({"session_id": "sess-42"}, **markers)

    assert result.returncode == 0
    assert result.stdout == ""


BOTH_MARKERS = {"CODEX_THREAD_ID": "t-1", "CLAUDE_CODE_ENTRYPOINT": "cli"}


@pytest.mark.parametrize(
    "stdin",
    ["not json at all", "", '["a", "list"]'],
    ids=["text", "empty", "JSON that is not an object"],
)
def test_exits_0_when_stdin_is_not_json(stdin):
    result = run_hook(stdin, **BOTH_MARKERS)

    assert result.returncode == 0
    assert result.stdout == ""


def test_warns_on_stderr_when_stdin_is_not_json():
    result = run_hook("not json at all", **BOTH_MARKERS)

    assert "not a json object" in result.stderr.lower()


def test_exits_0_when_stdin_has_no_session_id():
    result = run_hook({"hook_event_name": "SessionStart"}, **BOTH_MARKERS)

    assert result.returncode == 0
    assert result.stdout == ""


def test_warns_on_stderr_when_stdin_has_no_session_id():
    result = run_hook({"hook_event_name": "SessionStart"}, **BOTH_MARKERS)

    assert "no session_id" in result.stderr

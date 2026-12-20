"""Blackbox CLI tests for get-agent-vendor.py.

Usage, from the repo root:
  ./run-tests.py \
    configs/ai-docs/agents-cli/scripts/tests/\
get-agent-vendor.test.py
"""

import importlib
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
run_python_cli = importlib.import_module("python_cli").run_python_cli

SCRIPT = Path(__file__).parent.parent / "get-agent-vendor.py"


def scrubbed_env(**markers):
    env = {
        name: value
        for name, value in os.environ.items()
        if not name.startswith(("CODEX_", "CLAUDE"))
    }
    env.update(markers)
    return env


def run_vendor(*args, **markers):
    return run_python_cli(SCRIPT, *args, env=scrubbed_env(**markers))


def run_vendor_cli(*args, **markers):
    return subprocess.run(
        [sys.executable, str(SCRIPT), *args],
        env=scrubbed_env(**markers),
        capture_output=True,
        text=True,
    )


@pytest.mark.parametrize(
    "marker", ["CODEX_THREAD_ID", "CODEX_SESSION_ID", "CODEX_VERSION"]
)
def test_reports_codex_when_only_a_codex_marker_is_set(marker):
    result = run_vendor(**{marker: "0.46.0"})

    assert result.stdout.strip() == "codex"
    assert result.returncode == 0


def test_reports_claude_when_only_the_claude_code_marker_is_set():
    result = run_vendor(CLAUDE_CODE_ENTRYPOINT="cli")

    assert result.stdout.strip() == "claude"
    assert result.returncode == 0


def test_reports_claude_from_a_plain_shell_with_no_marker():
    result = run_vendor_cli()

    assert result.stdout.strip() == "claude"
    assert result.returncode == 0


def write_nested_vendor(nested_dir, session_id, vendor):
    session_dir = nested_dir / session_id
    session_dir.mkdir(parents=True)
    (session_dir / "vendor.json").write_text(json.dumps({"vendor": vendor}))


@pytest.mark.parametrize("vendor", ["codex", "claude"])
def test_reports_the_tool_named_in_the_nested_vendor_file_when_both_markers_are_set(
    tmp_path, vendor
):
    write_nested_vendor(tmp_path, "sess-1", vendor)

    result = run_vendor(
        "--session-id",
        "sess-1",
        CODEX_THREAD_ID="t-1",
        CLAUDE_CODE_ENTRYPOINT="cli",
        AGENT_CLI_NESTED_DIR=str(tmp_path),
    )

    assert result.stdout.strip() == vendor
    assert result.returncode == 0


def test_takes_the_session_id_from_codex_session_id_when_the_flag_is_not_given(
    tmp_path,
):
    write_nested_vendor(tmp_path, "codex-sess-7", "claude")

    result = run_vendor_cli(
        CODEX_SESSION_ID="codex-sess-7",
        CLAUDE_CODE_ENTRYPOINT="cli",
        AGENT_CLI_NESTED_DIR=str(tmp_path),
    )

    assert result.stdout.strip() == "claude"
    assert result.returncode == 0


def test_fails_naming_both_id_sources_when_both_markers_are_set_and_no_id_is_given(
    tmp_path,
):
    result = run_vendor(
        CODEX_THREAD_ID="t-1",
        CLAUDE_CODE_ENTRYPOINT="cli",
        AGENT_CLI_NESTED_DIR=str(tmp_path),
    )

    assert result.returncode != 0
    assert "--session-id" in result.stderr
    assert "CODEX_SESSION_ID" in result.stderr
    assert result.stdout == ""


def test_fails_naming_the_missing_vendor_file_when_the_session_has_none(tmp_path):
    result = run_vendor(
        "--session-id",
        "sess-absent",
        CODEX_THREAD_ID="t-1",
        CLAUDE_CODE_ENTRYPOINT="cli",
        AGENT_CLI_NESTED_DIR=str(tmp_path),
    )

    assert result.returncode != 0
    assert str(tmp_path / "sess-absent" / "vendor.json") in result.stderr
    assert "Traceback" not in result.stderr
    assert result.stdout == ""


def test_looks_for_the_vendor_file_under_the_default_nested_directory():
    result = run_vendor_cli(
        "--session-id",
        "sess-absent-default-dir",
        CODEX_THREAD_ID="t-1",
        CLAUDE_CODE_ENTRYPOINT="cli",
    )

    assert result.returncode != 0
    assert "/tmp/agent-cli/nested/sess-absent-default-dir/vendor.json" in result.stderr
    assert "Traceback" not in result.stderr


@pytest.mark.parametrize(
    "content",
    [
        json.dumps({"vendor": "gemini"}),
        "{not valid json",
        json.dumps({"tool": "codex"}),
    ],
    ids=["unknown tool name", "invalid JSON", "vendor key missing"],
)
def test_fails_naming_the_file_when_it_names_neither_codex_nor_claude(
    tmp_path, content
):
    session_dir = tmp_path / "sess-bad"
    session_dir.mkdir()
    vendor_file = session_dir / "vendor.json"
    vendor_file.write_text(content)

    result = run_vendor(
        "--session-id",
        "sess-bad",
        CODEX_THREAD_ID="t-1",
        CLAUDE_CODE_ENTRYPOINT="cli",
        AGENT_CLI_NESTED_DIR=str(tmp_path),
    )

    assert result.returncode != 0
    assert str(vendor_file) in result.stderr
    assert "Traceback" not in result.stderr
    assert result.stdout == ""


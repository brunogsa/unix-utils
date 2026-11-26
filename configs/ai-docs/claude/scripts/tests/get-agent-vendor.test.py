"""Blackbox CLI tests for get-agent-vendor.py.

Each test builds the child env from a scrubbed copy of
os.environ, so results do not depend on whether the suite
runs inside Claude Code or Codex.

Usage:
  ./run-tests.py \
configs/ai-docs/claude/scripts/tests/get-agent-vendor.test.py
"""

import os
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).parent.parent / "get-agent-vendor.py"


def scrubbed_env(**markers):
    env = {
        name: value
        for name, value in os.environ.items()
        if not name.startswith(("CODEX_", "CLAUDE"))
    }
    env.update(markers)
    return env


def run_vendor(**markers):
    return subprocess.run(
        [sys.executable, str(SCRIPT)],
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
    result = run_vendor()

    assert result.stdout.strip() == "claude"
    assert result.returncode == 0


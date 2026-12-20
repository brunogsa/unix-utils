"""Tests for claude_cli.call_claude: the shared `claude -p`
runner. The real `claude` binary is never run: subprocess.run is
replaced with a fake.

Usage:
  ./run-tests.py <this file>
"""

import importlib
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
claude_cli = importlib.import_module("claude_cli")


def test_should_raise_naming_the_exit_code_and_stderr_when_claude_exits_non_zero(
        monkeypatch):
    monkeypatch.setattr(subprocess, "run", lambda cmd, **kwargs: SimpleNamespace(
        returncode=2, stdout="", stderr="rate limited"))

    with pytest.raises(RuntimeError, match="exited 2\nstderr: rate limited"):
        claude_cli.call_claude("prompt", None, 30)

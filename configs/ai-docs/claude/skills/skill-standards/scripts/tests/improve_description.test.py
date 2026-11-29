"""Pin test for how improve_description.py calls `claude -p`.

The real `claude` binary is never run: subprocess.run is
replaced with a fake that records its call.

Usage:
  ./run-tests.py <this file>
"""

import importlib
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

SKILL_DIR = Path(__file__).resolve().parents[2]


def _load_improve_description():
    # improve_description imports `scripts.utils`, which
    # resolves against the skill directory.
    sys.path.insert(0, str(SKILL_DIR))
    return importlib.import_module("scripts.improve_description")


def test_should_call_claude_with_the_prompt_on_stdin_and_claudecode_stripped_before_and_after_the_move_into_call_claude(
    monkeypatch,
):
    calls = []

    def fake_run(cmd, **kwargs):
        calls.append((cmd, kwargs))
        return SimpleNamespace(returncode=0, stdout="improved", stderr="")

    monkeypatch.setattr(subprocess, "run", fake_run)
    monkeypatch.setenv("CLAUDECODE", "1")
    monkeypatch.setenv("KEEP_ME", "yes")
    module = _load_improve_description()

    module.improve_description(
        skill_name="demo",
        skill_content="# Demo skill body",
        current_description="old description",
        eval_results={"results": [], "summary": {"passed": 0, "failed": 0, "total": 0}},
        history=[],
        model="some-model",
    )

    cmd, kwargs = calls[0]
    assert cmd[:4] == ["claude", "-p", "--output-format", "text"]
    assert cmd[-2:] == ["--model", "some-model"]
    assert "Demo skill body" in kwargs["input"]
    assert "CLAUDECODE" not in kwargs["env"]
    assert kwargs["env"]["KEEP_ME"] == "yes"
    assert kwargs.get("cwd") is None

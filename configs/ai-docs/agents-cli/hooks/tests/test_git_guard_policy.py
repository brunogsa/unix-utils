import importlib.util
import io
import json
import shlex
import sys
from importlib import import_module
from pathlib import Path
from subprocess import CompletedProcess
from unittest.mock import Mock, call

import pytest


@pytest.fixture
def guard():
    path = Path(__file__).resolve().parents[1] / "check-git-commands.py"
    spec = importlib.util.spec_from_file_location("check-git-commands", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize("subcommand", ["diff", "stash show"])
def test_inspection_blocks_options_that_write_files(guard, monkeypatch, capsys, tmp_path, subcommand):
    payload = {
        "tool_input": {"command": f"git {subcommand} --output=patch.txt"},
        "cwd": str(tmp_path),
    }
    monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps(payload)))

    assert guard.main() == 2
    assert "option --output is not allowed" in capsys.readouterr().err


@pytest.mark.parametrize("command", ["git status --short", "git stash list", "git-hunk list"])
def test_allows_standalone_read_commands(guard, monkeypatch, capsys, tmp_path, command):
    payload = {"tool_input": {"command": command}, "cwd": str(tmp_path)}
    monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps(payload)))

    assert guard.main() == 0
    assert capsys.readouterr().err == ""


def test_standalone_commit_checks_attribution_for_the_calling_vendor(guard, monkeypatch, tmp_path):
    command = shlex.join([
        "git", "commit", "-m", "test: Verify Git attribution",
        "-m", "Co-Authored-By: Codex <noreply@openai.com>",
    ])
    validate = Mock(side_effect=[CompletedProcess([], 0, "attributed\n"), CompletedProcess([], 0, "")])
    monkeypatch.setattr(guard, "run_lib", validate)

    guard.check(command, str(tmp_path), "codex")

    assert validate.call_args_list == [
        call(["--attributed", command], str(tmp_path), "codex"),
        call([command], str(tmp_path), "codex"),
    ]


def test_isolated_inspection_delegates_to_review_policy(guard, monkeypatch, tmp_path):
    def review_violation(**request):
        assert request == {"subcommand": "show", "args": ["--stat"], "git_dir": str(tmp_path)}
        return "isolated review denied", None

    monkeypatch.setattr(guard.review_policy, "get_review_git_violation", review_violation)
    segment = [*guard.shell.ISOLATED_GIT_ENV, "git", "-C", str(tmp_path), "show", "--stat"]

    with pytest.raises(guard.Blocked, match="isolated review denied"):
        guard.check_standalone(segment=segment, base_dir=str(tmp_path), vendor="claude")


@pytest.mark.parametrize(
    ("command", "expected"),
    [
        ("git status && git log --oneline", [["git", "status"], ["git", "log", "--oneline"]]),
        ('git log --grep "two words"', [["git", "log", "--grep", "two words"]]),
        ('git log --grep "$SEARCH_TERM"', [["git", "log", "--grep", None]]),
        ("git log -- *.py", [["git", "log", "--", None]]),
        ('git log -- "*.py"', [["git", "log", "--", "*.py"]]),
        ("git status && printf done", None),
        ("git status | git diff", None),
        ("git status; git diff", None),
        ("LANG=C git status", None),
    ],
)
def test_git_chain_requires_only_literal_git_steps(monkeypatch, command, expected):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1]))
    shell = import_module("lib.git_guard_shell")
    statements = shell.get_statements(command)

    assert statements is not None
    assert shell.chain_words(statements, command.encode()) == expected

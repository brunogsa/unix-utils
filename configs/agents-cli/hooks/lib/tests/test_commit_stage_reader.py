import importlib.util
from pathlib import Path

import pytest


@pytest.fixture
def reader():
    path = Path(__file__).resolve().parents[1] / "commit-stage-reader.py"
    spec = importlib.util.spec_from_file_location("commit-stage-reader", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def lexer():
    path = Path(__file__).resolve().parents[1] / "shell-stage-lexer.py"
    spec = importlib.util.spec_from_file_location("shell-stage-lexer", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_reads_a_literal_commit_message_after_repository_options(reader, lexer, tmp_path):
    command = 'git -C checkout commit -m "Fix report" --trailer "Review: accepted" -- "$TARGET"'
    stage = lexer.StageLexer(command, {}).lex()

    assert reader.read_commit(stage, {}, reader.ShellState(str(tmp_path), True)) == (
        "Fix report\n", ["Review: accepted"],
    )


@pytest.mark.parametrize("command", ['git commit -m "$MESSAGE"', 'git status -m "no commit"', "git commit -m"])
def test_leaves_commit_messages_unknown_when_the_stage_cannot_prove_them(reader, lexer, tmp_path, command):
    stage = lexer.StageLexer(command, {}).lex()

    assert reader.read_commit(stage, {}, reader.ShellState(str(tmp_path), True)) is None

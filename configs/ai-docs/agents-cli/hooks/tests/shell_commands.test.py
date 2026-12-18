from importlib import import_module
from pathlib import Path

import pytest


@pytest.fixture
def shell_commands(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1]))
    return import_module("lib.shell_commands")


@pytest.mark.parametrize("source, part_type, value, expected", [
    pytest.param(b"report.txt", "Lit", "report.txt", "report.txt", id="ordinary-word"),
    pytest.param(b"'price$usd'", "SglQuoted", "price$usd", "price$usd", id="single-quoted-dollar"),
    pytest.param(b"'chapter`notes'", "SglQuoted", "chapter`notes", "chapter`notes", id="single-quoted-backtick"),
    pytest.param(rb"price\$usd", "Lit", r"price\$usd", None, id="reject-dollar-outside-single-quotes"),
    pytest.param(rb"chapter\`notes", "Lit", r"chapter\`notes", None, id="reject-backtick-outside-single-quotes"),
])
def test_strict_literal_preserves_only_safe_parser_words(shell_commands, source, part_type, value, expected):
    part = {"Type": part_type, "Value": value, "Pos": {"Offset": 0}, "End": {"Offset": len(source)}}

    assert shell_commands.literal({"Parts": [part]}, source, strict=True) == expected


@pytest.mark.parametrize("tree, expected", [
    pytest.param({"Type": "CmdSubst"}, True, id="root-node"),
    pytest.param({"Stmts": [{"Parts": [{"Type": "CmdSubst"}]}]}, True, id="nested-in-statements"),
    pytest.param({"Stmts": [{"Parts": [{"Type": "Lit", "Value": "CmdSubst"}]}]}, False, id="literal-text"),
    pytest.param([None, "text", {"Type": "CallExpr", "Args": []}], False, id="static-command"),
])
def test_detects_command_substitution_nodes_in_parser_output(shell_commands, tree, expected):
    assert shell_commands.has_command_substitution(tree) is expected

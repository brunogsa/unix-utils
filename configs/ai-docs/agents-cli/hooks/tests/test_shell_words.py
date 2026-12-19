from importlib import import_module
from pathlib import Path

import pytest


@pytest.fixture
def shell_words(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1]))
    return import_module("lib.tdd_commit_evidence.shell_words")


@pytest.mark.parametrize(("command", "expected"), [
    ("# comment", ""),
    ("echo keep # trailing", "echo keep "),
    ("echo keep #trailing", "echo keep "),
    ("echo keep # first\necho next # second\necho last", "echo keep \necho next \necho last"),
    ("echo a#b '# literal' \"# quoted\"", "echo a#b '# literal' \"# quoted\""),
    ("echo;# comment\necho again", "echo;\necho again"),
    ("echo $(printf hello)", "echo $(printf hello)"),
])
def test_removes_only_shell_comments(shell_words, command, expected):
    assert shell_words.remove_comments(command) == expected


def test_tokenization_preserves_literal_words_and_command_boundaries(shell_words):
    command = "echo Xray a:b\t'file name.py'\ngit status"
    assert shell_words.get_shell_words(command) == [
        "echo", "Xray", "a:b", "file name.py", "\n", "git", "status",
    ]


@pytest.mark.parametrize(("words", "expected"), [
    (["ALPHA=1", "printf"], True),
    (["echo", ";", "ALPHA=1", "printf"], True),
    (["LANG=C", "ALPHA=1", "printf"], True),
    (["ALPHA=1", "LANG=C", "printf"], True),
    (["LANG=C", "printf"], False),
    (["echo", "ALPHA=1", "word"], False),
    (["ALPHA=1", ";", "printf"], False),
    (["ALPHA=1"], False),
    (["printf"], False),
])
def test_detects_only_assignments_exported_to_commands(shell_words, words, expected):
    assert shell_words.has_prefix_assignment(words) is expected


@pytest.mark.parametrize(("word", "expected"), [
    ("", False),
    ("&&", True),
    ("();<>|&\n", True),
    ("a&", False),
])
def test_separator_requires_a_nonempty_shell_operator(shell_words, word, expected):
    assert shell_words.is_separator(word) is expected


@pytest.mark.parametrize(("command", "expected"), [
    ("$(abc)", ["abc"]),
    ("echo pre$(printf hello)post", ["printf hello"]),
    ("echo \"$(printf hello)\"", ["printf hello"]),
    ("echo `abc`suffix", ["abc"]),
    ("echo `abc`$(def)", ["abc", "def"]),
    ("echo $(abc)$(def)", ["abc", "def"]),
    ('echo "a"$(def)', ["def"]),
    (r"echo `printf \$`", ["printf $"]),
    (r"echo `printf \`inner\``", ["printf `inner`"]),
    ("echo '$(literal)'", []),
    ("echo '\\'$(abc)", ["abc"]),
    ("echo ''$(abc)", ["abc"]),
    ("echo $''$(abc)", ["abc"]),
    ("echo $'ab\\'c'$(abc)", ["abc"]),
    ("echo \\a$(abc)", ["abc"]),
    ("echo $$$(abc)", ["abc"]),
    ("echo $((2 + 3))$(abc)", ["(2 + 3)", "abc"]),
    ("echo $(a(b)c)", ["a(b)c"]),
    ("echo $(outer $(inner))", ["outer $(inner)"]),
    ("echo $(printf abc) ${value}", ["printf abc"]),
    ("echo `$`", ["$"]),
    ("echo `$(printf hi)`", ["$(printf hi)"]),
])
def test_extracts_only_executed_substitutions(shell_words, command, expected):
    assert shell_words.get_substitution_bodies(command) == expected


@pytest.mark.parametrize("command", [
    "echo $(abc",
    "echo `abc",
    "echo \"abc",
    "echo \"$(abc",
    "echo 'abc",
    "echo $'abc",
    "echo \\a#tail",
    "echo $$'abc'",
    ")# ambiguous",
    "echo )# ambiguous",
    "echo $(abc # hidden\n)",
    "echo `abc # hidden`",
    "echo `# hidden`",
    "echo `'unclosed`",
    "echo $(printf ${value})",
    "echo $(case value)",
    "echo $(cat <<EOF)",
    "echo ${value # ambiguous}",
])
def test_refuses_ambiguous_or_unfinished_shell_constructs(shell_words, command):
    assert shell_words.get_substitution_bodies(command) is None


def test_does_not_confuse_word_internal_hash_with_comment(shell_words):
    assert shell_words.get_substitution_bodies("echo a#b$(printf hi)") == ["printf hi"]


def test_ansi_quote_reader_stops_at_the_unescaped_closing_quote(shell_words):
    assert shell_words.skip_single_quoted("ab\\''", 0, True) == 5


@pytest.mark.parametrize(("text", "index", "expected"), [
    (r"\a", 0, 2),
    ("x$$z", 1, 3),
])
def test_escape_reader_consumes_two_characters(shell_words, text, index, expected):
    assert shell_words.read_substitution_or_escape(text, index, []) == expected


def test_substitution_reader_returns_the_cursor_after_the_closing_parenthesis(shell_words):
    bodies = []
    assert shell_words.read_command_substitution_body("$(abc)tail", 2, bodies) == 6
    assert bodies == ["abc"]


@pytest.mark.parametrize(("text", "index", "depth", "expected"), [
    ("x${value}", 1, 0, 1),
    ("{", 0, 1, 2),
    ("{", 0, 0, 0),
    ("x", 0, 1, 1),
    ("}", 0, 2, 1),
    ("}", 0, 1, 0),
    ("}", 0, 0, 0),
    ("${value", 2, 1, 1),
])
def test_braces_nest_only_within_shell_parameter_expansions(shell_words, text, index, depth, expected):
    assert shell_words.get_parameter_expansion_depth(text, index, depth) == expected


def test_adds_substitution_commands_to_the_words_the_hook_screens(shell_words):
    assert shell_words.get_command_words('outer "$(inner)"') == ["outer", "$(inner)", "\n", "inner"]


@pytest.mark.parametrize("command", [
    "outer 'unfinished",
    "outer \"$(echo $'a\\'b')\"",
    "outer $'a\\'b'$(abc)",
])
def test_refuses_commands_that_cannot_be_tokenized(shell_words, command):
    assert shell_words.get_command_words(command) is None


@pytest.mark.parametrize(("command", "expected"), [
    ("cd /work/repo && git status", "/work/repo"),
    ("cd /work/../repo && git status", None),
    ("cd /work/repo && cd /other", None),
    ("cd relative && git status", None),
])
def test_literal_directory_change_requires_one_absolute_path(shell_words, command, expected):
    words = shell_words.get_shell_words(command)
    assert shell_words.get_literal_cd_target(command, words) == expected

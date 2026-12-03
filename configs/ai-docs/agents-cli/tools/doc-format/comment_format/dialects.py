import re

from .lexing import (
    JS_SPACE_CLASS,
    JS_WHITESPACE,
    Dialect,
    HeredocQueue,
    fixed_block,
    index_at_line_end,
    skip_quoted,
)


C_BLOCK = fixed_block("/*", "*/")
HASH_LINE = ("#",)
SLASH_LINE = ("//",)
QUOTE_MARKERS = frozenset(("'", '"'))
PAREN_DEPTH = {"(": 1, ")": -1}
YAML_BLOCK_SCALAR = re.compile(
    rf"^({JS_SPACE_CLASS}*(?:-[ \t]+)*)[^#]*?[|>](?:[-+]?[0-9]?|[0-9][-+]?)[ \t]*$"
)
YAML_QUOTE_OPENERS = frozenset(" \t\n:-[{,")
AWK_REGEX_PRECEDERS = frozenset("\n~(,{;&|!=")


def skip_shell_body(text: str, start: int, closer: str) -> int:
    index = start
    depth = 0
    while index < len(text):
        char = text[index]
        if char == closer and depth == 0:
            return index + 1
        if closer == ")":
            depth += PAREN_DEPTH.get(char, 0)
        index = skip_shell_body_item(text, index)
    return len(text)


def skip_shell_body_item(text: str, index: int) -> int:
    char = text[index]
    if char == "\\":
        return index + 2
    if char == "'":
        return skip_quoted(text, index + 1, "'", False)
    if char == '"':
        return skip_shell_double_quote(text, index + 1)
    return index + 1


def skip_shell_double_quote(text: str, start: int) -> int:
    index = start
    while index < len(text):
        char = text[index]
        if char == "\\":
            index += 2
        elif char == '"':
            return index + 1
        elif text.startswith("$(", index):
            index = skip_shell_body(text, index + 2, ")")
        elif char == "`":
            index = skip_shell_body(text, index + 1, "`")
        else:
            index += 1
    return len(text)


def shell_dialect() -> Dialect:
    heredocs = HeredocQueue("\t")

    def skip_non_code(text: str, index: int) -> int | None:
        char = text[index]
        if char in QUOTE_MARKERS or char == "\\":
            return skip_shell_body_item(text, index)
        if text.startswith("$'", index):
            return skip_quoted(text, index + 2, "'", True)
        if text.startswith("<<<", index):
            return index + 3
        if text.startswith("<<", index):
            return heredocs.queue(text, index + 2)
        return None

    return Dialect(
        line_openers=HASH_LINE,
        skip_non_code=skip_non_code,
        after_newline=heredocs.drain,
        needs_word_boundary=True,
    )


def skip_double_quote(text: str, index: int) -> int | None:
    if text[index] == '"':
        return skip_quoted(text, index + 1, '"', True)
    return None


def skip_go_literal(text: str, index: int) -> int | None:
    char = text[index]
    if char in QUOTE_MARKERS or char == "`":
        return skip_quoted(text, index + 1, char, char != "`")
    return None


def skip_yaml_scalar_body(text: str, start: int, key_indent: int) -> int:
    index = start
    while index < len(text):
        end = index_at_line_end(text, index)
        line = text[index:end]
        trimmed = line.lstrip(JS_WHITESPACE)
        if trimmed and len(line) - len(trimmed) <= key_indent:
            return index
        index = end + 1
    return len(text)


def skip_yaml_quoted(text: str, index: int) -> int | None:
    if text[index] not in QUOTE_MARKERS:
        return None
    if index and text[index - 1] not in YAML_QUOTE_OPENERS:
        return None
    return skip_quoted(text, index + 1, text[index], text[index] == '"')


def skip_yaml_block_scalar(text: str, start: int) -> int:
    previous_line_start = text.rfind("\n", 0, start - 1) + 1
    opener = YAML_BLOCK_SCALAR.fullmatch(text[previous_line_start:start - 1])
    if opener is None:
        return start
    return skip_yaml_scalar_body(text, start, len(opener[1]))


def skip_awk_regex(text: str, index: int) -> int | None:
    start = index + 1
    while start < len(text) and text[start] != "\n":
        if text[start] == "\\":
            start += 2
        elif text[start] == "/":
            return start + 1
        else:
            start += 1
    return None


def skip_awk_literal(text: str, index: int) -> int | None:
    if text[index] == '"':
        return skip_double_quote(text, index)
    if text[index] != "/":
        return None
    previous = index - 1
    while previous >= 0 and text[previous] in " \t":
        previous -= 1
    if previous < 0 or text[previous] in AWK_REGEX_PRECEDERS:
        return skip_awk_regex(text, index)
    return None


def terraform_dialect() -> Dialect:
    heredocs = HeredocQueue(JS_WHITESPACE)

    def skip_non_code(text: str, index: int) -> int | None:
        if text.startswith("<<", index):
            return heredocs.queue(text, index + 2)
        return skip_double_quote(text, index)

    return Dialect(
        line_openers=("#", "//"),
        block_openers=(C_BLOCK,),
        skip_non_code=skip_non_code,
        after_newline=heredocs.drain,
    )


JSONC = Dialect(SLASH_LINE, (C_BLOCK,), skip_double_quote)
GO = Dialect(SLASH_LINE, (C_BLOCK,), skip_go_literal)
YAML = Dialect(
    line_openers=HASH_LINE,
    skip_non_code=skip_yaml_quoted,
    after_newline=skip_yaml_block_scalar,
    needs_word_boundary=True,
)
AWK = Dialect(line_openers=HASH_LINE, skip_non_code=skip_awk_literal)

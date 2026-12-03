import re

from .dialects import C_BLOCK, QUOTE_MARKERS
from .lexing import JS_SPACE_CLASS, Dialect, fixed_block, skip_block, skip_quoted


LUA_BRACKET_OPEN = re.compile(r"\[(=*)\[")
CSS_URL_OPEN = re.compile(rf"url\({JS_SPACE_CLASS}*", re.IGNORECASE)
CSS_IDENTIFIER = re.compile(r"[a-zA-Z0-9_-]")


def match_lua_bracket(text: str, index: int) -> tuple[int, str] | None:
    opener = LUA_BRACKET_OPEN.match(text, index)
    if opener is None:
        return None
    return opener.end() - index, f"]{opener[1]}]"


def match_lua_block_comment(text: str, index: int) -> tuple[int, str] | None:
    if not text.startswith("--", index):
        return None
    bracket = match_lua_bracket(text, index + 2)
    if bracket is None:
        return None
    length, closer = bracket
    return length + 2, closer


def skip_lua_literal(text: str, index: int) -> int | None:
    if text[index] in QUOTE_MARKERS:
        return skip_quoted(text, index + 1, text[index], True)
    bracket = match_lua_bracket(text, index)
    if bracket is None:
        return None
    length, closer = bracket
    return skip_block(text, index + length, closer)


def skip_css_url(text: str, index: int) -> int | None:
    if index and CSS_IDENTIFIER.fullmatch(text[index - 1]):
        return None
    opener = CSS_URL_OPEN.match(text, index, index + 64)
    if opener is None:
        return None
    start = opener.end()
    if text[start:start + 1] in QUOTE_MARKERS:
        return None
    while start < len(text) and text[start] not in ")\n":
        start += 2 if text[start] == "\\" else 1
    return start + text.startswith(")", start)


def skip_css_literal(text: str, index: int) -> int | None:
    if text[index] in QUOTE_MARKERS:
        return skip_quoted(text, index + 1, text[index], True)
    return skip_css_url(text, index)


LUA = Dialect(("--",), (match_lua_block_comment,), skip_lua_literal)
CSS = Dialect(block_openers=(C_BLOCK,), skip_non_code=skip_css_literal)
HTML = Dialect(block_openers=(fixed_block("<!--", "-->"),))

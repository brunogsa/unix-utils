import re
from dataclasses import dataclass, field

from .lexing import (
    JS_WHITESPACE,
    CommentRange,
    Dialect,
    index_at_line_end,
    skip_quoted,
    utf16_length,
)


QUOTES = frozenset(("'", '"'))
DOCSTRING_OPENING = re.compile(r"([ \t]*)([rRuU]?)(\"\"\"|''')")

# Prose lines that start a structure (bullet, doctest, field,
# rst directive, table, fence, commented-out code): a docstring
# paragraph holding one is never re-wrapped, and a wrap never
# starts a line with one.
DOCSTRING_STRUCTURE = re.compile(
    r"(?:[-*+](?:\s|$)|\d+[.)](?:\s|$)|>>>|\.\.\.|:|\.\.(?:\s|$)|\||`{3}|~{3}|#)"
)
IDENTIFIER = re.compile(r"\w*", re.ASCII)
DOCSTRING_OWNER = re.compile(r"(?:async[ \t]+def|def|class)\b", re.ASCII)
DOCSTRING_PREFIXES = frozenset(("", "r", "R", "u", "U"))
BRACKET_DEPTH_STEP = {"(": 1, "[": 1, "{": 1, ")": -1, "]": -1, "}": -1}


def read_python_string(text: str, index: int) -> int:
    quote = text[index]
    triple = quote * 3
    closer = triple if text.startswith(triple, index) else quote
    return skip_quoted(text, index + len(closer), closer, True)


def skip_python_string(text: str, index: int) -> int | None:
    if text[index] in QUOTES:
        return read_python_string(text, index)
    return None


PYTHON = Dialect(line_openers=("#",), skip_non_code=skip_python_string)


@dataclass
class DocstringScan:
    text: str
    ranges: list[CommentRange] = field(default_factory=list)
    index: int = 0
    depth: int = 0
    at_statement_start: bool = True
    is_docstring_slot: bool = True
    is_owner_header: bool = False

    def step(self) -> None:
        char = self.text[self.index]
        if char == "#":
            self.index = index_at_line_end(self.text, self.index)
        elif char == "\\":
            self.index += 2
        elif char in JS_WHITESPACE:
            self.track_whitespace(char)
        elif self.at_statement_start:
            self.open_statement()
        elif char in QUOTES:
            self.index = read_python_string(self.text, self.index)
        else:
            self.track_code_char(char)

    def track_whitespace(self, char: str) -> None:
        if char == "\n" and self.depth == 0:
            self.at_statement_start = True
            self.is_owner_header = False
        self.index += 1

    def open_statement(self) -> None:
        start = self.index
        token = IDENTIFIER.match(self.text, start)
        word_end = token.end() if token else start
        quote_ahead = self.text[word_end:word_end + 1] in QUOTES
        self.is_owner_header = not quote_ahead and bool(DOCSTRING_OWNER.match(self.text, start))
        if quote_ahead:
            end = read_python_string(self.text, word_end)
            if self.is_docstring_slot and self.text[start:word_end] in DOCSTRING_PREFIXES:
                self.ranges.append((start, end))
            self.index = end
        self.is_docstring_slot = False
        self.at_statement_start = False

    def track_code_char(self, char: str) -> None:
        self.depth = max(0, self.depth + BRACKET_DEPTH_STEP.get(char, 0))
        self.index += 1
        if self.depth > 0:
            return
        if char == ";":
            self.at_statement_start = True
        if char == ":" and self.is_owner_header:
            self.is_owner_header = False
            self.is_docstring_slot = True
            self.at_statement_start = True


def scan_python_docstrings(text: str) -> list[CommentRange]:
    scan = DocstringScan(text)
    while scan.index < len(text):
        scan.step()
    return scan.ranges


def _prose_content(index: int, text: str, indent: str) -> str | None:
    # Content of a line that is plain prose at the body indent,
    # or None for a blank, deeper, tabbed, double-spaced, or
    # structural line. The first line starts after the opening
    # quotes.
    if index == 0:
        content = text
    elif text.startswith(indent):
        content = text[len(indent):]
    else:
        return None
    if not content or content[0].isspace() or "\t" in content or "  " in content:
        return None
    if content.endswith((" ", "\\")) or DOCSTRING_STRUCTURE.match(content):
        return None
    return content


def _body_indent(body: list[str], fallback: str) -> str:
    indents = [
        text[:len(text) - len(text.lstrip(" "))]
        for text in body[1:]
        if text.strip()
    ]
    return min(indents, key=len) if indents else fallback


def _fill(words: list[str], first_prefix: str, rest_prefix: str, max_chars: int) -> list[str]:
    filled = []
    current = first_prefix
    has_words = False
    for word in words:
        if not has_words:
            current += word
            has_words = True
            continue
        candidate = current + " " + word

        # A structural word never starts a line, so it stays on
        # the line before even when that line runs past the cap.
        if utf16_length(candidate) <= max_chars or DOCSTRING_STRUCTURE.match(word + " "):
            current = candidate
        else:
            filled.append(current)
            current = rest_prefix + word
    filled.append(current)
    return filled


def _paragraph_end(*, body: list[str], start: int, indent: str) -> int:
    end = start + 1
    while end < len(body) and _prose_content(end, body[end], indent) is not None:
        end += 1
    return end


def _paragraph_words(*, body: list[str], paragraph: range, indent: str) -> list[str]:
    words: list[str] = []
    for index in paragraph:
        content = body[index] if index == 0 else body[index][len(indent):]
        words.extend(content.split(" "))
    return words


def wrap_docstring(lines: list[str], over: set[int], max_chars: int) -> list[str] | None:
    """Re-wrap the over-cap prose of a Python docstring.

    `lines` are the source lines the docstring spans and
    `over` holds the 0-based indexes into `lines` that exceed
    the cap. Only the line breaks of paragraphs that hold an
    over-cap line change. Returns None when nothing changes or
    the docstring is not a shape this rewraps; the word
    sequence is checked before a result is returned.
    """
    head = DOCSTRING_OPENING.match(lines[0])
    if head is None:
        return None
    indent, prefix, quote = head.group(1), head.group(2), head.group(3)
    opening = indent + prefix + quote
    body = [lines[0][len(opening):], *lines[1:]]
    if not body[-1].endswith(quote):
        return None
    body[-1] = body[-1][:-len(quote)]
    body_indent = _body_indent(body, indent)

    result: list[str] = []
    index = 0
    while index < len(lines):
        if _prose_content(index, body[index], body_indent) is None:
            result.append(lines[index])
            index += 1
            continue
        end = _paragraph_end(body=body, start=index, indent=body_indent)
        paragraph = range(index, end)
        has_over_cap_line = any(line_index in over for line_index in paragraph)
        if not has_over_cap_line:
            result.extend(lines[index:end])
            index = end
            continue
        words = _paragraph_words(body=body, paragraph=paragraph, indent=body_indent)
        if end == len(lines):
            words[-1] += quote
        first_prefix = opening if index == 0 else body_indent
        result.extend(_fill(words, first_prefix, body_indent, max_chars))
        index = end

    if result == lines or "\n".join(result).split() != "\n".join(lines).split():
        return None
    return result

import re
from dataclasses import dataclass, field

from .lexing import (
    JS_WHITESPACE,
    CommentRange,
    Dialect,
    index_at_line_end,
    skip_quoted,
)


QUOTES = frozenset(("'", '"'))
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

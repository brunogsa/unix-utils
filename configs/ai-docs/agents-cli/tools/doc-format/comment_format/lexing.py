import re
from bisect import bisect_right
from collections import deque
from collections.abc import Callable, Sequence
from dataclasses import dataclass


CommentRange = tuple[int, int]
SkipNonCode = Callable[[str, int], int | None]
BlockOpener = Callable[[str, int], tuple[int, str] | None]
WORD_SEPARATORS = frozenset(" \t;&|()<>")
JS_WHITESPACE = (
    "\t\n\v\f\r \u00a0\u1680\u2000\u2001\u2002\u2003\u2004\u2005"
    "\u2006\u2007\u2008\u2009\u200a\u2028\u2029\u202f\u205f\u3000\ufeff"
)
JS_SPACE_CLASS = f"[{re.escape(JS_WHITESPACE)}]"
HEREDOC_BARE_DELIMITER = re.compile(r"[a-zA-Z0-9_.-]+")


def line_start_offsets(text: str) -> list[int]:
    """Return zero-based code-point offsets after LF, plus zero."""
    return [0, *(index + 1 for index, char in enumerate(text) if char == "\n")]


def line_index_of(offset: int, line_starts: Sequence[int]) -> int:
    return max(0, bisect_right(line_starts, offset) - 1)


def utf16_length(text: str) -> int:
    """Count the code units used by JavaScript comment width rules."""
    if text.isascii():
        return len(text)
    return len(text.encode("utf-16-le", errors="surrogatepass")) // 2


def index_at_line_end(text: str, start: int) -> int:
    newline = text.find("\n", start)
    return len(text) if newline < 0 else newline


def skip_quoted(text: str, start: int, closer: str, honor_escapes: bool) -> int:
    index = start
    while index < len(text):
        if honor_escapes and text[index] == "\\":
            index += 2
        elif text.startswith(closer, index):
            return index + len(closer)
        else:
            index += 1
    return len(text)


def skip_block(text: str, start: int, closer: str) -> int:
    close_at = text.find(closer, start)
    return len(text) if close_at < 0 else close_at + len(closer)


def fixed_block(opener: str, closer: str) -> BlockOpener:
    def match(text: str, index: int) -> tuple[int, str] | None:
        return (len(opener), closer) if text.startswith(opener, index) else None

    return match


def no_literal(_text: str, _index: int) -> None:
    return None


def next_line(_text: str, start: int) -> int:
    return start


@dataclass(frozen=True)
class Dialect:
    line_openers: tuple[str, ...] = ()
    block_openers: tuple[BlockOpener, ...] = ()
    skip_non_code: SkipNonCode = no_literal
    after_newline: Callable[[str, int], int] = next_line
    needs_word_boundary: bool = False

    def block_end(self, text: str, index: int) -> int | None:
        for match in self.block_openers:
            block = match(text, index)
            if block is not None:
                length, closer = block
                return skip_block(text, index + length, closer)
        return None

    def line_end(self, text: str, index: int, at_word_start: bool) -> int | None:
        if self.needs_word_boundary and not at_word_start:
            return None
        if text.startswith(self.line_openers, index):
            return index_at_line_end(text, index)
        return None


def scan_comment_ranges(text: str, dialect: Dialect) -> list[CommentRange]:
    ranges = []
    index = 0
    at_word_start = True
    while index < len(text):
        skipped = dialect.skip_non_code(text, index)
        if skipped is not None:
            index, at_word_start = skipped, False
            continue
        block = dialect.block_end(text, index)
        if block is not None:
            ranges.append((index, block))
            index, at_word_start = block, False
            continue
        line = dialect.line_end(text, index, at_word_start)
        if line is not None:
            ranges.append((index, line))
            index = line
            continue
        char = text[index]
        if char == "\n":
            index, at_word_start = dialect.after_newline(text, index + 1), True
        else:
            index, at_word_start = index + 1, char in WORD_SEPARATORS
    return ranges


def read_heredoc_delimiter(text: str, start: int) -> tuple[str, int]:
    char = text[start:start + 1]
    if char in ("'", '"'):
        end = text.find(char, start + 1)
        if end < 0:
            return text[start + 1:], len(text)
        return text[start + 1:end], end + 1
    bare = HEREDOC_BARE_DELIMITER.match(text, start)
    if bare:
        return bare.group(), bare.end()
    return "", start


class HeredocQueue:
    def __init__(self, indentation: str):
        self.indentation = indentation
        self.pending: deque[tuple[str, bool]] = deque()

    def queue(self, text: str, start: int) -> int:
        strip_indent = text.startswith("-", start)
        index = start + strip_indent
        while index < len(text) and text[index] in " \t":
            index += 1
        delimiter, end = read_heredoc_delimiter(text, index)
        if delimiter:
            self.pending.append((delimiter, strip_indent))
        return end

    def find_end(self, text: str, start: int, delimiter: str, strip_indent: bool) -> int | None:
        index = start
        while index < len(text):
            end = index_at_line_end(text, index)
            line = text[index:end]
            if strip_indent:
                line = line.lstrip(self.indentation)
            if line == delimiter:
                return min(len(text), end + 1)
            index = end + 1
        return None

    def drain(self, text: str, start: int) -> int:
        index = start
        while self.pending:
            delimiter, strip_indent = self.pending.popleft()
            end = self.find_end(text, index, delimiter, strip_indent)
            if end is None:
                self.pending.clear()
                break
            index = end
        return index

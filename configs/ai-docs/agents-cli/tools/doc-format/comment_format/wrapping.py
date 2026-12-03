import re
from collections.abc import Iterator
from dataclasses import dataclass

from .languages import Language
from .lexing import JS_SPACE_CLASS, JS_WHITESPACE, utf16_length
from .rules import BARE_URL, BULLET, SENTENCE_END, LineKind, classify_line, leading_whitespace


BACKTICK_SPAN = re.compile(r"\x60[^\x60]*\x60")
WORD_GAP = re.compile(rf"{JS_SPACE_CLASS}+")
SENTENCE_START = re.compile(r"""[A-Z(\x60"']""")


@dataclass(frozen=True)
class CommentParts:
    indent: str
    marker: str
    prose: str


@dataclass(frozen=True)
class FlowUnit:
    head: CommentParts
    prose_indent: str
    is_bullet: bool
    end: int
    text: str


def split_comment_line(line: str, language: Language) -> CommentParts | None:
    trimmed = line.strip(JS_WHITESPACE)
    prefix = language.prefix_re.match(trimmed)
    if prefix is None:
        return None
    return CommentParts(
        indent=leading_whitespace(line),
        marker=prefix[0].rstrip(JS_WHITESPACE),
        prose=trimmed[prefix.end():],
    )


def render_comment_line(indent: str, marker: str, prose: str) -> str:
    gap = " " if marker and prose else ""
    return indent + marker + gap + prose


def _flow_continuation(line: str, head: CommentParts, language: Language) -> str | None:
    parts = split_comment_line(line, language)
    if parts is None or parts.indent != head.indent or parts.marker != head.marker:
        return None
    text = parts.prose.lstrip(JS_WHITESPACE)
    if text != parts.prose or BULLET.match(text) or BARE_URL.fullmatch(text):
        return None
    return text


def flow_unit(
    lines: list[str], start: int, language: Language, full_comment_lines: set[int]
) -> FlowUnit | None:
    head = split_comment_line(lines[start], language)
    if head is None:
        return None
    prose_indent = leading_whitespace(head.prose)
    is_bullet = bool(BULLET.match(head.prose))
    if prose_indent and not is_bullet:
        return None
    texts = [head.prose.strip(JS_WHITESPACE)]
    end = start
    for index in range(start + 1, len(lines)):
        if SENTENCE_END.search(texts[-1]):
            break
        if classify_line(index, full_comment_lines, lines, language) is not LineKind.CONTENT:
            break
        text = _flow_continuation(lines[index], head, language)
        if text is None:
            break
        texts.append(text)
        end = index
    return FlowUnit(head, prose_indent, is_bullet, end, " ".join(texts))


def _wrap_words(
    words: list[str], budget: int, first_pad: str, continuation_pad: str
) -> Iterator[str]:
    pad = first_pad
    current = []
    for index, word in enumerate(words):
        tentative = " ".join([*current, word])
        if current and utf16_length(pad + tentative) > budget:
            yield pad + " ".join(current)
            pad = continuation_pad
            current = []
        current.append(word)
        if index + 1 < len(words) and SENTENCE_END.search(word) and SENTENCE_START.match(words[index + 1]):
            yield pad + " ".join(current)
            pad = continuation_pad
            current = []
    if current:
        yield pad + " ".join(current)


def wrap_unit(unit: FlowUnit, max_chars: int) -> list[str] | None:
    spans = []

    def protect_span(match: re.Match[str]) -> str:
        spans.append(match[0])
        return f"__BACKTICK_{len(spans) - 1}__"

    protected = BACKTICK_SPAN.sub(protect_span, unit.text)
    words = [word for word in WORD_GAP.split(protected) if word]
    if len(words) < 2:
        return None
    head = unit.head
    budget = max_chars - utf16_length(head.indent + head.marker + " ")
    continuation_pad = unit.prose_indent + ("  " if unit.is_bullet else "")
    wrapped = []
    for row in _wrap_words(words, budget, unit.prose_indent, continuation_pad):
        for index, span in enumerate(spans):
            row = row.replace(f"__BACKTICK_{index}__", span, 1)
        prose = row[len(unit.prose_indent):]
        wrapped.append(render_comment_line(head.indent, head.marker, prose))
    return wrapped

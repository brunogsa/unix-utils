import re
from collections.abc import Iterator, Set
from dataclasses import dataclass, field, replace
from enum import Enum, auto

from .languages import Language
from .lexing import (
    JS_SPACE_CLASS,
    JS_WHITESPACE,
    CommentRange,
    line_index_of,
    line_start_offsets,
    utf16_length,
)


SENTENCE_END = re.compile(r"""(?<!\.)[.;][)"'\]\x60]*\Z""")
COLON_END = re.compile(r""":[)"'\]\x60]*\Z""")
BARE_URL = re.compile(rf"https?://[^{re.escape(JS_WHITESPACE)}]+\Z")
BULLET = re.compile(rf"^({JS_SPACE_CLASS}*)-{JS_SPACE_CLASS}")


class LineKind(Enum):
    OTHER = auto()
    DELIMITER = auto()
    BLANK = auto()
    CONTENT = auto()


@dataclass(frozen=True)
class WidthViolation:
    line: int
    chars: int


@dataclass(frozen=True)
class ParagraphViolation:
    start_line: int
    end_line: int
    length: int


@dataclass(frozen=True)
class CommentReport:
    language: Language
    lines: list[str]
    full_comment_lines: set[int]
    width: list[WidthViolation]
    paragraphs: list[ParagraphViolation]
    code_gaps: list[int]
    sentence_breaks: list[int]
    bullet_spacing: list[int]
    bullet_blanks: list[int]

    # 0-based (first, last) line indexes of each width-only
    # docstring.
    docstrings: list[tuple[int, int]] = field(default_factory=list)


def _comment_lines(
    ranges: list[CommentRange], lines: list[str], line_starts: list[int]
) -> tuple[set[int], set[int]]:
    touched = set()
    full = set()
    for start, end in ranges:
        first = line_index_of(start, line_starts)
        last = line_index_of(max(start, end - 1), line_starts)
        for index in range(first, last + 1):
            touched.add(index)
            start_column = start - line_starts[index] if index == first else 0
            end_column = end - line_starts[index] if index == last else len(lines[index])
            outside = lines[index][:start_column] + lines[index][end_column:]
            if not outside.strip(JS_WHITESPACE):
                full.add(index)
    return touched, full


def comment_text(line: str, language: Language) -> str:
    return language.prefix_re.sub("", line.strip(JS_WHITESPACE), count=1)


def leading_whitespace(text: str) -> str:
    return text[:len(text) - len(text.lstrip(JS_WHITESPACE))]


def classify_line(index: int, full_lines: set[int], lines: list[str], language: Language) -> LineKind:
    if index not in full_lines:
        return LineKind.OTHER
    trimmed = lines[index].strip(JS_WHITESPACE)
    if index == 0 and language.shebang_re and trimmed.startswith("#!"):
        return LineKind.OTHER
    if language.delimiter_re and language.delimiter_re.search(trimmed):
        return LineKind.DELIMITER
    if language.blank_re.search(trimmed):
        return LineKind.BLANK
    return LineKind.CONTENT


def _width_violations(
    lines: list[str], touched: set[int], url_exempt: set[int], language: Language, max_chars: int
) -> list[WidthViolation]:
    violations = []
    for index in sorted(touched):
        line = lines[index]
        chars = utf16_length(line)
        if chars <= max_chars:
            continue
        if index in url_exempt and BARE_URL.fullmatch(comment_text(line, language).strip(JS_WHITESPACE)):
            continue
        violations.append(WidthViolation(index + 1, chars))
    return violations


def _code_gaps(lines: list[str], full_lines: set[int], language: Language) -> list[int]:
    gaps = []
    for index in sorted(full_lines):
        if not index or index - 1 in full_lines:
            continue
        previous = lines[index - 1].strip(JS_WHITESPACE)
        if not previous or previous.startswith("#!"):
            continue
        if not any(opener.search(previous) for opener in language.scope_openers):
            gaps.append(index + 1)
    return gaps


def _prose_runs(
    lines: list[str], full_lines: set[int], language: Language
) -> Iterator[tuple[list[int], LineKind]]:
    run = []
    for index in range(len(lines)):
        kind = classify_line(index, full_lines, lines, language)
        if kind is LineKind.CONTENT:
            run.append(index)
        elif kind is not LineKind.DELIMITER and run:
            yield run, kind
            run = []
    if run:
        yield run, LineKind.OTHER


def ends_sentence(text: str, next_is_bullet: bool) -> bool:
    return bool(SENTENCE_END.search(text) or (next_is_bullet and COLON_END.search(text)))


def _sentence_break(lines: list[str], run: list[int], language: Language, has_bullets: bool) -> int | None:
    last = run[0] + len(run) - 1
    text = comment_text(lines[last], language)
    if BARE_URL.fullmatch(text.strip(JS_WHITESPACE)):
        return None
    next_is_bullet = last + 2 < len(lines) and bool(BULLET.match(comment_text(lines[last + 2], language)))
    if ends_sentence(text, next_is_bullet):
        return None
    min_indent = min(len(leading_whitespace(comment_text(lines[index], language))) for index in run)
    if not has_bullets and len(leading_whitespace(text)) > min_indent:
        return None
    return last + 1


def _bullet_violations(
    lines: list[str], run: list[int], language: Language, ended_by_blank: bool
) -> tuple[list[int], list[int], bool]:
    spacing = []
    blanks = []
    base_indent = None
    item_start = 0
    for position, index in enumerate(run):
        bullet = BULLET.match(comment_text(lines[index], language))
        if bullet is None:
            continue
        if base_indent is not None and position - item_start >= 2:
            blanks.append(run[item_start] + position - item_start)
        indent = len(bullet[1])
        if base_indent is None or indent <= base_indent:
            base_indent = indent
            if indent:
                spacing.append(index + 1)
        item_start = position
    if base_indent is not None and not ended_by_blank and len(run) - item_start >= 2:
        blanks.append(run[item_start] + len(run) - item_start)
    return spacing, blanks, base_indent is not None


@dataclass
class _ProseViolations:
    paragraphs: list[ParagraphViolation]
    sentence_breaks: list[int]
    bullet_spacing: list[int]
    bullet_blanks: list[int]


def _prose_violations(
    lines: list[str], full_lines: set[int], language: Language, max_lines: float
) -> _ProseViolations:
    findings = _ProseViolations([], [], [], [])
    for run, end_kind in _prose_runs(lines, full_lines, language):
        if len(run) > max_lines:
            findings.paragraphs.append(ParagraphViolation(run[0] + 1, run[0] + len(run), len(run)))
        ended_by_blank = end_kind is LineKind.BLANK
        spacing, blanks, has_bullets = _bullet_violations(lines, run, language, ended_by_blank)
        findings.bullet_spacing.extend(spacing)
        findings.bullet_blanks.extend(blanks)
        if not ended_by_blank:
            continue
        sentence_break = _sentence_break(lines, run, language, has_bullets)
        if sentence_break is not None:
            findings.sentence_breaks.append(sentence_break)
    return findings


def check_comments(text: str, file: str, language: Language, max_chars: int, max_lines: float) -> CommentReport:
    lines = text.split("\n")
    line_starts = line_start_offsets(text)
    comment_touched, full = _comment_lines(language.scan(text, file), lines, line_starts)
    width_only = language.scan_width_only(text) if language.scan_width_only else []
    width_touched, width_full = _comment_lines(width_only, lines, line_starts)
    prose = _prose_violations(lines, full, language, max_lines)
    return CommentReport(
        language=language,
        lines=lines,
        full_comment_lines=full,
        width=_width_violations(lines, comment_touched | width_touched, full | width_full, language, max_chars),
        paragraphs=prose.paragraphs,
        code_gaps=_code_gaps(lines, full, language),
        sentence_breaks=prose.sentence_breaks,
        bullet_spacing=prose.bullet_spacing,
        bullet_blanks=prose.bullet_blanks,
        docstrings=[
            (line_index_of(start, line_starts), line_index_of(max(start, end - 1), line_starts))
            for start, end in width_only
        ],
    )


def filter_changed_lines(report: CommentReport, changed_lines: Set[int], *, fix: bool = False) -> CommentReport:
    overlaps = all if fix else any
    paragraphs = []
    for item in report.paragraphs:
        if overlaps(line in changed_lines for line in range(item.start_line, item.end_line + 1)):
            paragraphs.append(item)
    return replace(
        report,
        width=[item for item in report.width if item.line in changed_lines],
        paragraphs=paragraphs,
        code_gaps=[line for line in report.code_gaps if line in changed_lines],
        sentence_breaks=[line for line in report.sentence_breaks if line in changed_lines],
        bullet_spacing=[line for line in report.bullet_spacing if line in changed_lines],
        bullet_blanks=[line for line in report.bullet_blanks if line in changed_lines],
    )

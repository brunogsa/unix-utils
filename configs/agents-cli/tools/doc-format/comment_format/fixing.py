from collections.abc import Callable, Iterator

from .lexing import JS_WHITESPACE
from .python import wrap_docstring
from .rules import BULLET, CommentReport, ParagraphViolation, comment_text, ends_sentence
from .wrapping import flow_unit, render_comment_line, split_comment_line, wrap_unit


MAX_FIX_ITERATIONS = 10
Repair = Callable[[CommentReport], bool]
ReadText = Callable[[], str]
WriteText = Callable[[str], None]
CheckComments = Callable[[], CommentReport]


def _paragraph_offsets(limit: int, max_lines: float) -> Iterator[int]:
    # JavaScript arrays have no entries at fractional offsets.
    preferred = min(max_lines, limit)
    if preferred % 1 == 0:
        yield from range(int(preferred), 0, -1)
    if max_lines % 1 == 0:
        yield from range(int(max_lines) + 1, limit + 1)


def _paragraph_break_index(item: ParagraphViolation, report: CommentReport, max_lines: float) -> int | None:
    start = item.start_line - 1
    for offset in _paragraph_offsets(item.length - 1, max_lines):
        index = start + offset
        text = comment_text(report.lines[index - 1], report.language)
        following = comment_text(report.lines[index], report.language)
        if ends_sentence(text, bool(BULLET.match(following))):
            return index
    return None


def _insert_blank_comment(report: CommentReport, index: int) -> bool:
    parts = split_comment_line(report.lines[index - 1], report.language)
    if parts is None:
        return False
    report.lines.insert(index, render_comment_line(parts.indent, parts.marker, ""))
    return True


def _repair_bullet_spacing(report: CommentReport) -> bool:
    changed = False
    for line in sorted(report.bullet_spacing, reverse=True):
        index = line - 1
        parts = split_comment_line(report.lines[index], report.language)
        if parts is None:
            continue
        prose = parts.prose.lstrip(JS_WHITESPACE)
        report.lines[index] = render_comment_line(parts.indent, parts.marker, prose)
        changed = True
    return changed


def _repair_code_gaps(report: CommentReport) -> bool:
    for line in sorted(report.code_gaps, reverse=True):
        report.lines.insert(line - 1, "")
    return bool(report.code_gaps)


def _width_repairs(report: CommentReport, max_chars: int) -> Iterator[tuple[int, int, list[str]]]:
    lines = report.lines
    absorbed = -1
    for violation in report.width:
        start = violation.line - 1
        if start <= absorbed or start not in report.full_comment_lines:
            continue
        unit = flow_unit(lines, start, report.language, report.full_comment_lines)
        if unit is None:
            continue
        absorbed = unit.end
        wrapped = wrap_unit(unit, max_chars)
        stop = unit.end + 1
        if wrapped is not None and wrapped != lines[start:stop]:
            yield start, stop, wrapped


def _repair_width(report: CommentReport, max_chars: int) -> bool:
    repairs = list(_width_repairs(report, max_chars))
    for start, stop, wrapped in reversed(repairs):
        report.lines[start:stop] = wrapped
    return bool(repairs)


def _repair_docstring_width(report: CommentReport, max_chars: int) -> bool:
    changed = False

    # Bottom-up, so a rewrap never shifts a docstring still to
    # come.
    for first, last in sorted(report.docstrings, reverse=True):
        over = {item.line - 1 - first for item in report.width if first <= item.line - 1 <= last}
        if not over:
            continue
        wrapped = wrap_docstring(report.lines[first:last + 1], over, max_chars)
        if wrapped is not None:
            report.lines[first:last + 1] = wrapped
            changed = True
    return changed


def _repair_bullet_blanks(report: CommentReport) -> bool:
    changed = False
    for line in sorted(report.bullet_blanks, reverse=True):
        changed = _insert_blank_comment(report, line) or changed
    return changed


def _repair_paragraphs(report: CommentReport, max_lines: float) -> bool:
    changed = False
    for item in reversed(report.paragraphs):
        index = _paragraph_break_index(item, report, max_lines)
        if index is not None:
            changed = _insert_blank_comment(report, index) or changed
    return changed


def _repair_round(check: CheckComments, write_text: WriteText, passes: tuple[Repair, ...]) -> None:
    for repair in passes:
        report = check()
        if repair(report):
            write_text("\n".join(report.lines))


def fix_comments(
    read_text: ReadText, write_text: WriteText, check: CheckComments, max_chars: int, max_lines: float
) -> bool:
    passes = (
        _repair_bullet_spacing,
        _repair_code_gaps,
        lambda report: _repair_width(report, max_chars),
        lambda report: _repair_docstring_width(report, max_chars),
        _repair_bullet_blanks,
        lambda report: _repair_paragraphs(report, max_lines),
    )
    previous = read_text()
    for _ in range(MAX_FIX_ITERATIONS):
        _repair_round(check, write_text, passes)
        current = read_text()
        if current == previous:
            return True
        previous = current
    return False

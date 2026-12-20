import sys
from functools import cache

from .checking import changed_lines, check_file, lost_comment_words, read_utf8
from .cli_args import PROGRAM, CommandError, Options, parse_options, print_help
from .fixing import MAX_FIX_ITERATIONS, fix_comments
from .languages import is_markdown, list_extensions, try_resolve_language
from .rules import CommentReport
from .typescript import TypeScriptScannerError


def _target_files(options: Options) -> list[str]:
    source_by_file = {file: read_utf8(file) for file in options.files}
    if not options.skip_unknown:
        return options.files
    return [
        file for file in options.files
        if try_resolve_language(file, source_by_file[file], options.language) is not None
    ]


def _report_rows(report: CommentReport) -> list[str]:
    return [
        *(f"WIDTH {item.line}:{item.chars}" for item in report.width),
        *(
            f"PARAGRAPH {item.start_line}-{item.end_line}:{item.length}"
            for item in report.paragraphs
        ),
        *(f"SENTENCE-BREAK {line}" for line in report.sentence_breaks),
        *(f"BULLET-SPACING {line}" for line in report.bullet_spacing),
        *(f"BULLET-BLANK {line}" for line in report.bullet_blanks),
        *(f"CODE-GAP {line}" for line in report.code_gaps),
    ]


def _repair_file(file: str, options: Options) -> None:
    @cache
    def current_report() -> CommentReport:
        return check_file(file, options)

    def write_utf8(text: str) -> None:
        current_report.cache_clear()
        try:
            with open(file, "w", encoding="utf-8", newline="") as destination:
                destination.write(text)
        except OSError as error:
            reason = error.strerror or error
            raise CommandError(f"{PROGRAM}: cannot write {file}: {reason}") from error

    converged = fix_comments(
        lambda: read_utf8(file),
        write_utf8,
        current_report,
        options.max_chars,
        options.max_lines,
    )
    if not converged:
        print(
            f"{PROGRAM}: did not converge on {file} after {MAX_FIX_ITERATIONS} rounds",
            file=sys.stderr,
        )


def _file_rows(file: str, options: Options, preflight_lines: set[int] | None) -> list[str]:
    if options.content_loss:
        return [f"CONTENT-LOSS {word}" for word in lost_comment_words(file, options.language)]
    if options.fix:
        _repair_file(file, options)
        preflight_lines = None
    return _report_rows(check_file(file, options, preflight_lines))


def _drop_markdown(options: Options) -> None:
    markdown = [file for file in options.files if is_markdown(file)]
    if markdown and not options.skip_unknown:
        raise CommandError(f"{PROGRAM}: Markdown is not source code: {markdown[0]}")
    options.files = [file for file in options.files if not is_markdown(file)]


def _check_targets(options: Options) -> int:
    _drop_markdown(options)
    targets = _target_files(options)
    scoped_targets = [
        (file, changed_lines(file) if options.changed_only else None)
        for file in targets
    ]

    has_findings = False
    for file, preflight_lines in scoped_targets:
        rows = _file_rows(file, options, preflight_lines)
        if rows:
            print(f"== {file}")
            print("\n".join(rows))
            has_findings = True
    return int(has_findings)


def _run(argv: list[str]) -> int:
    if argv == ["--help"]:
        print_help()
        return 0
    if "--list-extensions" in argv:
        if len(argv) != 1:
            raise CommandError(f"{PROGRAM}: --list-extensions takes no other argument")
        print("\n".join(list_extensions()))
        return 0
    return _check_targets(parse_options(argv))


def main(argv: list[str]) -> int:
    try:
        return _run(argv)
    except TypeScriptScannerError as error:
        print(f"{PROGRAM}: {error}", file=sys.stderr)
    except CommandError as error:
        print(error, file=sys.stderr)
    return 2

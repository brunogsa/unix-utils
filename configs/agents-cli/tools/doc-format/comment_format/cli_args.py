import math
import re
import sys
from collections.abc import Iterator
from dataclasses import dataclass, field

from .languages import LANGUAGES
from .lexing import JS_WHITESPACE


PROGRAM = "check-comment-format.py"
DECIMAL = re.compile(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?|[+-]?Infinity")
BASE_PREFIXED_INTEGER = re.compile(r"0(?:[xX][a-fA-F0-9]+|[bB][01]+|[oO][0-7]+)")


class CommandError(Exception):
    pass


@dataclass
class Options:
    files: list[str] = field(default_factory=list)
    max_chars: int = 64
    max_lines: float = 4
    language: str | None = None
    fix: bool = False
    changed_only: bool = False
    content_loss: bool = False
    skip_unknown: bool = False


def usage() -> str:
    languages = "|".join(LANGUAGES)
    return (
        f"usage: {PROGRAM} --list-extensions | "
        "[--fix] [--changed-only] [--content-loss] "
        "[--max-chars N] [--max-lines N] [--skip-unknown] "
        f"[--lang {languages}] <file>..."
    )


def print_help() -> None:
    print(f"""{PROGRAM} - check code comment formatting

{usage()}

--fix           Reflow standalone comments and repair gaps.
--changed-only  Check only lines changed in Git.
--content-loss  Report comment terms removed since HEAD.
stdout: File headers and one row per finding.
exit: 0 clean, 1 findings, 2 invalid input or failed check.""")


def _line_limit(raw: str | None) -> float:
    # JavaScript Number accepts radix prefixes. NaN and
    # positive infinity act as no limit on a line count.
    if raw is None:
        return sys.maxsize
    value = raw.strip(JS_WHITESPACE)
    if not value:
        return 0
    if BASE_PREFIXED_INTEGER.fullmatch(value):
        return int(value, 0)
    if DECIMAL.fullmatch(value) is None:
        return sys.maxsize
    limit = float(value)
    if limit == -math.inf:
        return -sys.maxsize
    return limit if math.isfinite(limit) else sys.maxsize


def _language_name(raw: str | None) -> str:
    if raw is None or raw not in LANGUAGES:
        name = "undefined" if raw is None else raw
        raise CommandError(f"{PROGRAM}: unknown --lang: {name}\n{usage()}")
    return raw


def _read_option(options: Options, option: str, values: Iterator[str]) -> None:
    if option == "--fix":
        options.fix = True
    elif option == "--changed-only":
        options.changed_only = True
    elif option == "--content-loss":
        options.content_loss = True
    elif option == "--skip-unknown":
        options.skip_unknown = True
    elif option == "--max-chars":
        options.max_chars = math.floor(_line_limit(next(values, None)))
    elif option == "--max-lines":
        options.max_lines = max(0, _line_limit(next(values, None)))
    elif option == "--lang":
        options.language = _language_name(next(values, None))
    else:
        raise CommandError(f"{PROGRAM}: unknown opt: {option}")


def parse_options(argv: list[str]) -> Options:
    options = Options()
    values = iter(argv)
    for value in values:
        if value.startswith("-"):
            _read_option(options, value, values)
        else:
            options.files.append(value)
    if not options.files:
        raise CommandError(usage())
    if options.content_loss and options.fix:
        raise CommandError(
            f"{PROGRAM}: --content-loss reports only; it cannot be combined with --fix"
        )
    return options

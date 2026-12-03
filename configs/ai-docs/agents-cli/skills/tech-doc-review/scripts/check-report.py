#!/usr/bin/env -S PYTHONCOERCECLOCALE=0 python3
import os.path
import re
import subprocess
import sys
from collections.abc import Iterator
from ctypes import CDLL


MAX_WORDS = 2400
MAX_RESOLVED_WORDS = 29
HEADING_PREFIX = '## '
SUMMARY_HEADING = '## Resumo executivo'
TIER_ORDER = {'## Bloqueia': 0, '## Gera dúvida': 1, '## Boa prática': 2}
RESOLVED_PREFIX = '**Resolvidos desde o último relatório:**'
RESOLVED_LINE_PREFIXES = (RESOLVED_PREFIX, f'- {RESOLVED_PREFIX}', f'* {RESOLVED_PREFIX}')
BACKTICK_FENCE = re.compile(r' {0,3}(`{3,})([^`]*)')

# POSIX whitespace depends on the host libc and locale.
is_locale_space = CDLL(None).iswspace


def main(arguments: list[str]) -> int:
    report_name = arguments[0] if arguments else ''
    if not os.path.isfile(report_name):
        return print_usage_error(report_name)
    try:
        with open(report_name, 'rb') as report:
            content = report.read()
    except OSError:
        return print_usage_error(report_name)

    words = count_words(content)
    print(f'words={words}')
    if not has_valid_shape(content.decode('utf-8', errors='surrogateescape')):
        return 2
    return int(words > MAX_WORDS)


def print_usage_error(report_name: str) -> int:
    print(
        'usage: check-report.py <report-file> (argument missing, or the path is '
        f"missing, not a regular file, or unreadable: '{report_name}')",
        file=sys.stderr,
    )
    return 3


def count_words(content: bytes) -> int:
    # Use host wc because BSD and GNU split Unicode differently.
    return int(subprocess.check_output(['wc', '-w'], input=content))


def has_valid_shape(report: str) -> bool:
    has_summary = False
    previous_tier = -1
    for line in lines_outside_fences(report):
        if line == SUMMARY_HEADING:
            if has_summary or previous_tier >= 0:
                return False
            has_summary = True
            continue
        if line.startswith(HEADING_PREFIX):
            tier = TIER_ORDER.get(line, -1)
            if tier <= previous_tier:
                return False
            previous_tier = tier
        if has_overlong_resolved_line(line):
            return False
    return has_summary


def has_overlong_resolved_line(line: str) -> bool:
    if not line.startswith(RESOLVED_LINE_PREFIXES):
        return False
    return count_words(line.encode('utf-8', errors='surrogateescape')) > MAX_RESOLVED_WORDS


def lines_outside_fences(report: str) -> Iterator[str]:
    opening_length = 0
    for raw_line in report.split('\n'):
        line = raw_line.removesuffix('\r')
        delimiter = BACKTICK_FENCE.fullmatch(line)
        if delimiter:
            opening_length = next_fence_length(delimiter, opening_length)
        elif not opening_length:
            yield strip_trailing_whitespace(line)


def strip_trailing_whitespace(line: str) -> str:
    end = len(line)
    while end and is_locale_space(ord(line[end - 1])):
        end -= 1
    return line[:end]


def next_fence_length(delimiter: re.Match[str], opening_length: int) -> int:
    backticks, suffix = delimiter.groups()
    delimiter_length = len(backticks)
    if not opening_length:
        return delimiter_length
    if delimiter_length >= opening_length and not suffix.strip(' \t'):
        return 0
    return opening_length


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))

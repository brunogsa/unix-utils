#!/usr/bin/env -S PYTHONCOERCECLOCALE=0 python3
import ctypes
import locale
import os
import re
import sys
from collections import Counter
from collections.abc import Iterable


FENCE_LINE = re.compile(rb"^ {0,3}(`{3,}|~{3,})(.*)")
HEADING_PREFIX = re.compile(rb"^#{1,6}(?!#)")

# POSIX space and blank classes use the active C locale.
libc = ctypes.CDLL(None)
is_locale_space = libc.iswspace
is_locale_blank = libc.iswblank
for classifier in (is_locale_space, is_locale_blank):
    classifier.argtypes = (ctypes.c_uint,)
    classifier.restype = ctypes.c_int


def print_help() -> None:
    print("""check-pr-template-headings - Check that a PR body holds every
heading of the repo's PR template, in the template's order.

Usage:
  check-pr-template-headings.py <body-file> <template-file>

  <body-file>      final PR body, e.g.
                   pr_<slug>_pr<N>.final.md.
  <template-file>  the repo's template, e.g.
                   .github/PULL_REQUEST_TEMPLATE.md.

A heading is a line starting with 1-6 `#` and a space,
compared whole (level and text). Lines inside fenced code
blocks are ignored in both files. The body may carry extra
headings between the template's.

stdout: one verdict line.
stderr: one line per missing heading, and the first heading
        found out of order.

exit:   0 every template heading present, in order.
        1 a heading is missing or out of order (stderr).
        2 bad usage / file missing or unreadable (stderr).""")


def closes_fence(
    marker: bytes, tail: bytes, opening_fence: bytes, *, encoding: str
) -> bool:
    return (
        marker[:1] == opening_fence[:1]
        and len(marker) >= len(opening_fence)
        and all(
            is_locale_blank(ord(character))
            for character in tail.decode(encoding, errors="surrogateescape")
        )
    )


def heading_without_trailing_space(line: bytes, encoding: str) -> bytes | None:
    prefix = HEADING_PREFIX.match(line)
    if not prefix:
        return None
    text = line.decode(encoding, errors="surrogateescape")
    if len(text) == prefix.end() or not is_locale_space(ord(text[prefix.end()])):
        return None

    end = len(text)
    while is_locale_space(ord(text[end - 1])):
        end -= 1
    trailing_space = text[end:].encode(encoding)
    return line.removesuffix(trailing_space)


def extract_headings(lines: Iterable[bytes]) -> list[bytes]:
    headings = []
    opening_fence = b""
    encoding = locale.nl_langinfo(locale.CODESET)
    for raw_line in lines:
        line = raw_line.replace(b"\0", b"").removesuffix(b"\n").removesuffix(b"\r")
        fence = FENCE_LINE.match(line)
        if fence:
            marker, tail = fence.groups()
            if not opening_fence:
                opening_fence = marker
            elif closes_fence(marker, tail, opening_fence, encoding=encoding):
                opening_fence = b""
        elif not opening_fence:
            heading = heading_without_trailing_space(line, encoding)
            if heading is not None:
                headings.append(heading)
    return headings


def heading_problems(body: list[bytes], template: list[bytes]) -> list[bytes]:
    available_copies = Counter(body)
    required_copies = Counter()
    problems = []
    reported_order = False
    previous_heading = b""
    next_index = 0
    for heading in template:
        required_copies[heading] += 1
        try:
            next_index = body.index(heading, next_index) + 1
        except ValueError:
            if available_copies[heading] < required_copies[heading]:
                problems.append(b'missing: "%s"\n' % heading)
            elif not reported_order:
                problems.append(
                    b'out of order: "%s" must come after "%s", as in the template\n'
                    % (heading, previous_heading)
                )
                reported_order = True
        else:
            previous_heading = heading
    return problems


def main(args: list[str]) -> int:
    if args and args[0] in {"-h", "--help"}:
        print_help()
        return 0
    if len(args) != 2:
        print(
            f"error: expected <body-file> <template-file>, got {len(args)} argument(s)",
            file=sys.stderr,
        )
        return 2

    inputs = []
    for filename in args:
        try:
            if not os.path.isfile(filename):
                raise OSError
            with open(filename, "rb") as source:
                inputs.append(extract_headings(source))
        except OSError:
            print(f"error: file not found or unreadable: {filename}", file=sys.stderr)
            return 2

    body, template = inputs
    problems = heading_problems(body, template)
    if problems:
        sys.stderr.buffer.writelines(problems)
        print(f"FAIL: the body does not hold the {len(template)} template headings in order")
        return 1
    print(f"PASS: all {len(template)} template headings present, in template order")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

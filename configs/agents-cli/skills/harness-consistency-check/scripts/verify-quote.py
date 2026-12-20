#!/usr/bin/env -S PYTHONCOERCECLOCALE=0 python3 -X utf8
import codecs
import ctypes
from functools import partial
import locale
import os
import stat
import sys


# Python's whitespace class ignores the caller locale.
libc = ctypes.CDLL(None)
is_locale_space = libc.iswspace
is_locale_space.argtypes = (ctypes.c_uint,)
read_locale_character = libc.mbtowc
read_locale_character.argtypes = (
    ctypes.POINTER(ctypes.c_wchar), ctypes.c_void_p, ctypes.c_size_t,
)


def print_help():
    print(r"""verify-quote.py - Verify a claimed quote against a file

Reads the quote from stdin and the file fresh on each invocation.
Matches a literal fragment across contiguous lines, ignoring trailing
whitespace on each line. A claimed blank line must appear in the file.

Usage:
  verify-quote.py <file>
  <quote text piped in via stdin>

Examples:
  printf 'exact line from the file' | verify-quote.py notes.md
  printf 'line one\nline two' | verify-quote.py notes.md

Exit codes:
  0 - quote found verbatim, as a contiguous block
  1 - quote not found, empty quote, or invalid input
      (diagnostic printed to stderr)""")


def normalize_lines(content):
    try:
        encoding = codecs.lookup(locale.nl_langinfo(locale.CODESET)).name
        trim_trailing_space = partial(without_trailing_space, encoding=encoding)
    except LookupError:
        trim_trailing_space = without_native_trailing_space
    lines = content.removesuffix(b"\n").split(b"\n")
    return b"\n".join(trim_trailing_space(line) for line in lines)


def without_trailing_space(line, *, encoding):
    text = line.decode(encoding, errors="surrogateescape")
    end = len(text)
    while end and is_locale_space(ord(text[end - 1])):
        end -= 1
    trailing_space = text[end:].encode(encoding)
    return line.removesuffix(trailing_space)


def without_native_trailing_space(line):
    source = ctypes.create_string_buffer(line)
    character = ctypes.c_wchar()
    character_pointer = ctypes.byref(character)
    read_locale_character(None, None, 0)
    offset = text_end = 0
    while offset < len(line):
        size = read_locale_character(
            character_pointer, ctypes.byref(source, offset), len(line) - offset,
        )
        if size < 0:
            read_locale_character(None, None, 0)
            offset += 1
            text_end = offset
            continue
        offset += max(size, 1)
        if not is_locale_space(ord(character.value)):
            text_end = offset
    return line[:text_end]


def open_without_waiting(path, flags):
    return os.open(path, flags | os.O_NONBLOCK)


def read_regular_file(path):
    try:
        with open(path, "rb", opener=open_without_waiting) as source:
            if stat.S_ISREG(os.fstat(source.fileno()).st_mode):
                return source.read()
    except (FileNotFoundError, NotADirectoryError, IsADirectoryError):
        return None
    return None


def matches_quote(quote, content):
    source_with_final_line_break = normalize_lines(content) + b"\n"
    if quote.endswith(b"\n"):
        quote += b"\n"
    return quote in source_with_final_line_break


def fail(message):
    print(f"ERROR: {message}", file=sys.stderr)
    return 1


def main(args):
    if args and args[0] in ("--help", "-h"):
        print_help()
        return 0
    if len(args) != 1:
        return fail("usage: verify-quote.py <file> (quote piped via stdin)")

    target = args[0]
    if not os.path.isfile(target):
        return fail(f"target file not found: {target}")

    quoted_bytes = sys.stdin.buffer.read()
    try:
        content = read_regular_file(target)
    except OSError as error:
        return fail(f"cannot read target file: {target}: {error.strerror}")
    if content is None:
        return fail(f"target file not found: {target}")

    quote = normalize_lines(quoted_bytes)
    if not quote.strip(b"\n"):
        return fail("empty quote given on stdin")
    if matches_quote(quote, content):
        return 0
    return fail(f"quote not found verbatim (as a contiguous block) in {target}")


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

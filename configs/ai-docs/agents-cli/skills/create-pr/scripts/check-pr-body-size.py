#!/usr/bin/env python3
import os
import re
import stat
import sys


HARD_LIMIT = 65536
DEFAULT_WARN_MARGIN = 3500

USAGE = f"""check-pr-body-size - Check a Markdown file against GitHub's
body size limit.

GitHub rejects a pull-request (or issue) body longer than
{HARD_LIMIT} characters - a hard API limit.

Run this BEFORE pushing pr_<slug>_pr<N>.final.md so the
`gh api PATCH .../pulls/<n>` write never bounces on an
oversized body.

Usage:
  check-pr-body-size.py <file> [warn-margin]

  <file>        Markdown file to measure (e.g.
                pr_<slug>_pr<N>.final.md).

  warn-margin   Optional. Chars of headroom below the hard
                limit that still trigger a "close" warning.

                Default: {DEFAULT_WARN_MARGIN} - covers the small drift
                between local counting and GitHub's own
                counting of multibyte content (accents, em
                dashes, arrows).

Output: one human-readable line on stdout.
Exit codes:
  0  under the warn threshold (safe to push).
  1  bad usage / file not found (message on stderr).
  2  within the warn margin (close - trim soon).
  3  over the hard limit (GitHub will reject).

Examples:
  check-pr-body-size.py pr_<slug>_pr<N>.final.md
  check-pr-body-size.py pr_<slug>_pr<N>.final.md 5000

Over the limit? Trim embedded docs to selected sections with
the sibling extract-md-sections.py, then re-run this check.
"""


def print_verdict(chars: int, bytes_count: int, warn_margin: int) -> int:
    count = f"{chars} chars ({bytes_count} bytes)"
    if chars > HARD_LIMIT:
        excess = chars - HARD_LIMIT
        print(f"OVER LIMIT: {count} - GitHub caps bodies at {HARD_LIMIT}. Trim {excess} chars.")
        return 3
    if chars > HARD_LIMIT - warn_margin:
        print(f"CLOSE: {count} - within {warn_margin} of the {HARD_LIMIT} cap. Consider trimming.")
        return 2
    spare = HARD_LIMIT - chars
    print(f"OK: {count} - under the {HARD_LIMIT} cap ({spare} to spare).")
    return 0


def read_body(filename: str) -> bytes:
    if not stat.S_ISREG(os.stat(filename).st_mode):
        raise FileNotFoundError(filename)
    with open(filename, "rb") as body_file:
        return body_file.read()


def parse_warn_margin(value: str) -> int:
    if not value:
        return DEFAULT_WARN_MARGIN
    if not re.fullmatch(r"[+-]?[0-9]+", value):
        raise ValueError(value)
    return int(value)


def main(args: list[str]) -> int:
    if args and args[0] in ("-h", "--help"):
        print(USAGE, end="")
        return 0
    if not args or not args[0]:
        print("error: missing <file> argument", file=sys.stderr)
        print(USAGE, end="", file=sys.stderr)
        return 1

    filename = args[0]
    margin_arg = args[1] if len(args) > 1 else ""
    try:
        warn_margin = parse_warn_margin(margin_arg)
    except ValueError:
        print(f"error: warn-margin must be a decimal integer: {margin_arg!r}", file=sys.stderr)
        return 1

    try:
        body = read_body(filename)
        chars = len(body.decode("utf-8"))
    except (FileNotFoundError, NotADirectoryError):
        print(f"error: file not found: {filename}", file=sys.stderr)
        return 1
    except UnicodeDecodeError:
        print(f"error: file is not valid UTF-8: {filename}", file=sys.stderr)
        return 1
    except OSError as error:
        print(f"error: cannot read file: {filename}: {error.strerror}", file=sys.stderr)
        return 1

    return print_verdict(chars, len(body), warn_margin)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

#!/usr/bin/env python3
import fileinput
import re
import sys
from collections.abc import Iterable, Iterator


PRIVATE_HEADINGS = {
    b"## Interview brief",
    b"## Original solution brief",
    b"## Original problem brief",
}
EXPOSED_BRIEF = re.compile(
    rb"\s*#+\s*(?:interview\s+brief(?:\s+for\b.*)?|original\s+(?:solution|problem)\s+brief)\s*#*",
    re.IGNORECASE,
)


def public_lines(lines: Iterable[bytes]) -> Iterator[bytes]:
    for number, line in enumerate(lines, start=1):
        heading = line.rstrip()
        if heading in PRIVATE_HEADINGS:
            return
        if EXPOSED_BRIEF.fullmatch(heading.removeprefix(b"\xef\xbb\xbf")):
            raise ValueError(f"Invalid private interview boundary on line {number}.")
        yield line


def print_help() -> None:
    print("""Usage: extract-public-document.py [file]

Read Markdown from a file or stdin and write the public portion to stdout.
Stop before the first of these reserved lines, even inside a code fence.
Trailing whitespace is ignored when matching.
Malformed interview headings and raw interview titles stop the export.
""")
    for heading in sorted(PRIVATE_HEADINGS):
        print(heading.decode("ascii"))


def main(args: list[str]) -> int:
    if args in (["-h"], ["--help"]):
        print_help()
        return 0
    if len(args) > 1:
        print("Expected at most one document. See --help.", file=sys.stderr)
        return 1
    try:
        with fileinput.input(files=args or ("-",), mode="rb") as source:
            sys.stdout.buffer.write(b"".join(public_lines(source)))
    except (OSError, ValueError) as error:
        print(error, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

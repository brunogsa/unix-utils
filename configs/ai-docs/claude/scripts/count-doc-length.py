#!/usr/bin/env python3
# count-doc-length.py - Length of a doc body in collapsed words.
#
# Usage:
#   count-doc-length.py <doc.md>
#
# stdin: unused
# stdout: `words: <n>`, `lines: <n>` and `pages: <n.n>`
# exit: 0 on success, 1 on a usage error

import re
import sys
from pathlib import Path

WORDS_PER_PAGE = 500
EXIT_OK = 0
EXIT_USAGE = 1

DETAILS_OPEN = re.compile(r"^\s*<details\b")
DETAILS_CLOSE = re.compile(r"^\s*</details>")
SUMMARY = re.compile(r"<summary>(.*?)</summary>")


def rendered_lines(text):
    """Nonblank lines a reader sees: a collapsed block shows
    only its summary text."""
    shown = []
    summary = None
    is_inside_block = False
    for line in text.splitlines():
        if DETAILS_OPEN.match(line):
            is_inside_block = True
            summary = ""
        elif is_inside_block and DETAILS_CLOSE.match(line):
            is_inside_block = False
            shown.append(summary)
        elif is_inside_block:
            found = SUMMARY.search(line)
            if found:
                summary = found.group(1)
        elif line.strip():
            shown.append(line)
    return [line for line in shown if line.strip()]


def main(argv):
    if len(argv) != 2:
        print("usage: count-doc-length.py <doc.md>", file=sys.stderr)
        return EXIT_USAGE
    text = Path(argv[1]).read_text(encoding="utf-8")
    shown = rendered_lines(text)
    words = sum(len(line.split()) for line in shown)
    print(f"words: {words}")
    print(f"lines: {len(shown)}")
    print(f"pages: {words / WORDS_PER_PAGE:.1f}")
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main(sys.argv))

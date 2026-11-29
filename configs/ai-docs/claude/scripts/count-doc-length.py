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

DETAILS_OPEN = re.compile(r"^\s*<details\b([^>]*)>")
DETAILS_CLOSE = re.compile(r"^\s*</details>")
OPEN_ATTRIBUTE = re.compile(r"\sopen(?=\s|=|$)")
SUMMARY = re.compile(r"<summary>(.*?)</summary>")


class DetailsWalker:
    """Tracks the outermost details block, which decides
    for every block nested in it."""

    def __init__(self):
        self.depth = 0
        self.is_open_block = False
        self.summary = ""

    def shown_lines(self, line):
        """The lines this input line shows a reader."""
        opening = DETAILS_OPEN.match(line)
        if opening:
            self._enter(opening.group(1))
            return []
        if self.depth == 0:
            return [line]
        if DETAILS_CLOSE.match(line):
            return self._leave()
        return self._inside(line)

    def _enter(self, attributes):
        if self.depth == 0:
            self.is_open_block = bool(OPEN_ATTRIBUTE.search(attributes))
            self.summary = ""
        self.depth += 1

    def _leave(self):
        self.depth -= 1
        is_collapsed_end = self.depth == 0 and not self.is_open_block
        return [self.summary] if is_collapsed_end else []

    def _inside(self, line):
        found = SUMMARY.search(line)
        if self.is_open_block:
            return [found.group(1) if found else line]
        if found and self.depth == 1:
            self.summary = found.group(1)
        return []


def rendered_lines(text):
    """Nonblank lines a reader sees: a collapsed block
    shows only its summary text, an opened block shows
    summary and body."""
    walker = DetailsWalker()
    shown = []
    for line in text.splitlines():
        shown.extend(walker.shown_lines(line))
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

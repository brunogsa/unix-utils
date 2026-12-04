#!/usr/bin/env python3
"""Run one doc-format checker read-only.

Usage: check-doc-format.py <rule> [options] <files...>

The checker replaces this process, so its stdout, stderr and
exit status reach the caller unchanged.
"""

import os
import sys

CHECKERS = {
    "density": "check-density.py",
    "hard-wrap": "check-hard-wrap.py",
    "bullet-gap": "check-bullet-gap.py",
    "bullet-structure": "check-bullet-structure.py",
    "comments": "check-comment-format.py",
    "rule-citations": "check-rule-citations.py",
}
USAGE = (
    "usage: check-doc-format <density|hard-wrap|bullet-gap|bullet-structure|"
    "comments|rule-citations> [options] <files...>\n"
)
TOOL_DIR = os.path.join(os.path.dirname(os.path.realpath(__file__)), "..", "tools", "doc-format")


def main(argv):
    rule = argv[0] if argv else ""
    if rule not in CHECKERS:
        sys.stderr.write(USAGE)
        return 2
    options = argv[1:]
    if "--fix" in options:
        sys.stderr.write("check-doc-format accepts read-only checks\n")
        return 2
    checker = os.path.normpath(os.path.join(TOOL_DIR, CHECKERS[rule]))
    try:
        os.execv(checker, [checker, *options])
    except OSError as error:
        sys.stderr.write(f"check-doc-format: cannot run {checker}: {error}\n")
        return 126
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

#!/usr/bin/env python3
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
    "usage: check-doc-format.py <density|hard-wrap|bullet-gap|bullet-structure|"
    "comments|rule-citations> [options] <files...>\n"
)
TOOL_DIR = os.path.join(os.path.dirname(os.path.realpath(__file__)), "..", "tools", "doc-format")


def print_help():
    sys.stdout.write(f"""check-doc-format.py - run one read-only doc-format checker

{USAGE}
Runs tools/doc-format/<checker> on the files with the given
options; `<rule> --help` prints that checker's own options.

exit: the checker's own status; 2 on bad input or --fix
""")


def main(argv):
    if argv in (["--help"], ["-h"]):
        print_help()
        return 0
    rule = argv[0] if argv else ""
    if rule not in CHECKERS:
        sys.stderr.write(USAGE)
        return 2
    options = argv[1:]
    if "--fix" in options:
        sys.stderr.write("check-doc-format.py accepts read-only checks\n")
        return 2
    checker = os.path.normpath(os.path.join(TOOL_DIR, CHECKERS[rule]))
    try:
        os.execv(checker, [checker, *options])
    except OSError as error:
        sys.stderr.write(f"check-doc-format.py: cannot run {checker}: {error}\n")
        return 126


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

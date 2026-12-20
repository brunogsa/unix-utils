#!/usr/bin/env python3
import sys
from pathlib import Path

TAXONOMY = Path(__file__).resolve().parent.parent / "tools" / "test-coverage" / "coverage-taxonomy.md"


def print_help():
    print("""read-coverage-taxonomy.py - print the test-standards coverage taxonomy

Prints the corner-case and failure-mode checklists from
tools/test-coverage/coverage-taxonomy.md, resolved from this script's
physical location so the installed ~/.claude/scripts link reads the
checkout's copy.

Usage:
  read-coverage-taxonomy.py

Exit codes:
  exit: 0 - the taxonomy was printed.
  exit: 1 - the taxonomy file could not be read.
  exit: 2 - any argument other than --help was given.
""", end="")


def main(args):
    if args == ["--help"]:
        print_help()
        return 0
    if args:
        print("usage: read-coverage-taxonomy.py", file=sys.stderr)
        return 2
    try:
        content = TAXONOMY.read_bytes()
    except OSError as error:
        print(f"error: cannot read coverage taxonomy: {TAXONOMY}: {error.strerror}", file=sys.stderr)
        return 1
    sys.stdout.buffer.write(content)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

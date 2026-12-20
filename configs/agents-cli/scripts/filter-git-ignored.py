#!/usr/bin/env python3
# filter-git-ignored.py - drop the paths git ignores.
#
# Usage:
#   find "$dir" -type f | filter-git-ignored.py
#   filter-git-ignored.py --help
#
# stdin: one path per line
# stdout: the paths git does not ignore, in input order
# exit: 0 when the filter ran

import sys
from pathlib import Path

USAGE = "usage: filter-git-ignored.py < paths"


def main(arguments):
    if arguments in (["--help"], ["-h"]):
        print(USAGE)
        return 0
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from git_ignored import drop_ignored

    paths = [line for line in sys.stdin.read().splitlines() if line]
    for path in drop_ignored(paths):
        print(path)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

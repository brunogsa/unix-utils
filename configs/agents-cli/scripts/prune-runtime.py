#!/usr/bin/env python3
# prune-runtime.py - delete runtime files past retention.
#
# Usage:
#   prune-runtime.py <folder> [<folder>...]
#   prune-runtime.py --help
#
# stdin: none
# stdout: none (--help prints the usage line)
# stderr: a line per missing folder or undeletable file
# exit: 0 when the run finished, 1 when no folder is given

import sys
from pathlib import Path

USAGE = "usage: prune-runtime.py <folder> [<folder>...]"


def main(arguments):
    if arguments in (["--help"], ["-h"]):
        print(USAGE)
        return 0
    if not arguments:
        print(USAGE, file=sys.stderr)
        return 1
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from retention import prune_older_than

    for folder in arguments:
        if not Path(folder).is_dir():
            print(f"prune-runtime.py: no such folder: {folder}", file=sys.stderr)
            continue
        for path, error in prune_older_than(folder):
            print(f"prune-runtime.py: could not delete {path}: {error}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

#!/usr/bin/env python3
import sys
from pathlib import Path


def run():
    # Isolated Python omits the script directory from sys.path.
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from comment_format.cli import main

    return main(sys.argv[1:])


if __name__ == "__main__":
    sys.exit(run())

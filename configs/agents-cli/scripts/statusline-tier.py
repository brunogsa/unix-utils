#!/usr/bin/env python3
import os
import sys
import time
from pathlib import Path

from statusline_tier import cli


def main(arguments):
    invocation = cli.Invocation(
        env=os.environ, read_stdin=sys.stdin.buffer.read, out=sys.stdout.buffer, err=sys.stderr.buffer,
        now=time.time, scripts_dir=Path(__file__).parent,
    )
    return cli.main(arguments, invocation)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

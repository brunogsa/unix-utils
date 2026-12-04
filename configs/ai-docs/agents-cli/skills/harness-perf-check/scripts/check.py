#!/usr/bin/env python3
"""check.py - Audit CLAUDE.md and skills against budgets.

Usage:
  check.py [path]

No arg: audits ~/.claude/CLAUDE.md and ~/.claude/skills/
Path:   audits <path>/CLAUDE.md; skills dir tried as
        <path>/.claude/skills/, then <path>/skills/

Exit codes:
  0 - all budgets met
  1 - one or more overages, or a hard failure (e.g.
      missing skills directory)
"""

import os
import sys

from perf_check.report import run_report
from perf_check.targets import TargetError, resolve_targets


def main(arguments):
    if arguments[:1] in (["--help"], ["-h"]):
        print(__doc__.rstrip())
        return 0
    sys.stdout.reconfigure(errors="surrogateescape")
    home = os.environ.get("HOME", "")
    try:
        targets = resolve_targets(arguments[0] if arguments else "", home)
    except TargetError as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 1
    return run_report(targets)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

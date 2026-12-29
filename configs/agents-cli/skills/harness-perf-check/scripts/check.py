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
from pathlib import Path

from perf_check import hook_runtime, report, runtime
from perf_check.file_listing import SKILL_DIR
from perf_check.targets import TargetError, resolve_targets


def main(arguments):
    if arguments[:1] in (["--help"], ["-h"]):
        print(__doc__.rstrip())
        return 0
    sys.stdout.reconfigure(errors="surrogateescape")
    home = os.environ.get("HOME", "")
    agents_cli = SKILL_DIR.parents[1]
    repo = agents_cli.parents[1]
    path_argument = arguments[0] if arguments else ""
    own_repo = Path(path_argument).resolve() in (repo, agents_cli) if path_argument else False
    if own_repo:
        path_argument = str(agents_cli)
    try:
        targets = resolve_targets(path_argument, home)
    except TargetError as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 1
    instruction_status = report.run_report(targets)
    if own_repo or not arguments:
        hook_status = hook_runtime.check_hooks(agents_cli)
        suite_status = runtime.check_runtime(agents_cli, SKILL_DIR / "suite-baselines.json")
        if hook_status or suite_status:
            return 1
    if instruction_status:
        return 1
    print("All budgets met ✓")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

#!/usr/bin/env -S PYTHONCOERCECLOCALE=0 python3
import re
import runpy
import sys
from pathlib import Path


SCRIPT_DIR = Path(__file__).resolve().parent
PR_BREAKDOWN = runpy.run_path(str(SCRIPT_DIR / "parse-pr-breakdown.py"))
DAG_CHECK = runpy.run_path(str(SCRIPT_DIR / "dag-check-helper.py"))
PlanSectionError = PR_BREAKDOWN["PlanSectionError"]
WRITE_ERROR = PR_BREAKDOWN["PLAN_SECTION"]["write_error"]

USAGE = "usage: check-pr-dag.py <plan-file>"
# The escape a repo with no PR workflow writes: "N/A - <reason>".
NOT_APPLICABLE = re.compile(r"N/A([^a-zA-Z]|$)", re.IGNORECASE)


def main(args):
    if args in (["-h"], ["--help"]):
        print_help()
        return 0
    if len(args) != 1:
        print(USAGE, file=sys.stderr)
        return 2

    try:
        breakdown = PR_BREAKDOWN["read_pr_breakdown"](args[0])
    except PlanSectionError as error:
        if error.message:
            WRITE_ERROR(error.message)
        return error.status

    if not breakdown.significant_lines:
        print("OK: PR Breakdown has nothing to validate (section absent).")
        return 0
    if breakdown.is_trivial:
        print("OK: PR Breakdown has nothing to validate (reads 'Single PR.').")
        return 0
    if not breakdown.entries:
        return report_entryless_section(breakdown)

    edges = [(entry.label, entry.deps) for entry in breakdown.entries]
    return DAG_CHECK["check_dag"](edges, kind="PR")


def report_entryless_section(breakdown):
    if any(NOT_APPLICABLE.match(line) for line in breakdown.significant_lines):
        print("OK: PR Breakdown has nothing to validate (reads 'N/A - ...').")
        return 0
    WRITE_ERROR(PR_BREAKDOWN["NO_ENTRIES_ERROR"])
    return 2


def print_help():
    print("""check-pr-dag.py - check a plan's PR Breakdown dependency graph

Usage:
  read-plan-tasks validate-prs <plan-file>
  check-pr-dag.py <plan-file>

Reports duplicate PR-N labels, a "Depends on" naming an absent PR,
and dependency cycles. An absent section, "Single PR.", or an
"N/A - <reason>" escape has nothing to validate.

stdin: unused
stdout: the OK summary
stderr: every failure found
exit: 0 valid or nothing to validate, 1 a check failed, 2 usage error,
  unreadable plan, unclosed code fence, or no PR-N entry to read""")


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

#!/usr/bin/env python3
import os
import re
import subprocess
import sys
from pathlib import Path

from lib.hook_vendor_adapter import read_payload_or_empty
from lib.stop_hook_contract import is_reentered_stop, print_block

TEST_DESIGN_HEADING = re.compile(r"^##[ \t\r\f\v].*test design", re.IGNORECASE | re.MULTILINE)
ACCEPTANCE_CRITERION = re.compile(r"^### UTAC-[0-9]+", re.MULTILINE)
DRIFT_EXIT_CODE = 1
ALLOWED = 0
RECONCILE_RULES = (
    "How to reconcile (Test Design is the source of truth for test titles):\n"
    "- Twin - a FAIL line that is a clear rename/typo/whitespace variant of a real title on the "
    "other side: align the CITATION (a per-task Tests-planned entry or an AC citation) to the "
    "Test Design title. Only if Test Design is itself the lone dissenter is the typo there.\n"
    "- Genuine gap - a cited/planned test that exists nowhere, a missing AC header, a designed "
    "test in no task: INTERVIEW the user before editing; it needs the plan author's intent.\n"
    "- NEVER delete a planned test, invent a Test Design line, or fabricate an AC header/citation "
    "to force the gates green. Residual drift is fine - one honest pass, no looping (this handoff "
    "won't re-block).\n"
    "\n"
    "Re-run to confirm: ~/unix-utils/configs/ai-docs/agents-cli/scripts/check-spec-and-plan coverage <plan> [<spec>]."
)


def read_text(path):
    return path.read_text(encoding="utf-8", errors="replace")


def get_plan_and_optional_spec_names(plan):
    spec = plan.with_name(f"spec_{plan.name[len('plan_'):]}")
    if spec.is_file() and ACCEPTANCE_CRITERION.search(read_text(spec)):
        return [plan.name, spec.name]
    return [plan.name]


def get_coverage_drift_or_none(checker, plan):
    try:
        result = subprocess.run(
            [str(checker), "coverage", *get_plan_and_optional_spec_names(plan)],
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, check=False,
        )
    except OSError:
        return None
    if result.returncode != DRIFT_EXIT_CODE:
        return None
    return f"- {plan.name}:\n" + result.stdout.decode("utf-8", "replace")


def get_formal_plans():
    plans = sorted(Path().glob("plan_*.md"))
    return [plan for plan in plans if plan.is_file() and TEST_DESIGN_HEADING.search(read_text(plan))]


def get_drift_block_reason_for_main_session(drift):
    return (
        "Spec-driven coverage drift in CWD spec/plan docs - reconcile it, then re-run the gates to confirm:\n\n"
        f"{drift}\n\n{RECONCILE_RULES}"
    )


def main(args, stdin=sys.stdin.buffer):
    if is_reentered_stop(read_payload_or_empty(stdin)):
        return ALLOWED
    checker = Path(__file__).resolve().parent.parent / "scripts" / "check-spec-and-plan"
    if not os.access(checker, os.X_OK):
        return ALLOWED
    drifts = [get_coverage_drift_or_none(checker, plan) for plan in get_formal_plans()]
    drift_lines = "\n".join(drift for drift in drifts if drift is not None).split("\n")
    drift = "\n".join(line for line in drift_lines if line)
    if drift:
        print_block(get_drift_block_reason_for_main_session(drift))
    return ALLOWED


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

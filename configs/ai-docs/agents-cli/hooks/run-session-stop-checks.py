#!/usr/bin/env python3
import subprocess
import sys
from pathlib import Path

from lib.hook_vendor_adapter import json_object_or_none
from lib.stop_hook_contract import count_waking_background_tasks

HOOKS_DIR = Path(__file__).resolve().parent
STOP_GATES = (
    "check-agent-contracts-before-stop.py",
    "check-unfinished-implement-units.py",
    "check-spec-and-plan-coverage.py",
    "check-script-references-before-stop.py",
)
IMPLEMENT_GATE = "check-unfinished-implement-units.py"
NOTIFY = "post-tmux-attention-notification.py"
WATCH_PR_SCHEDULED_MESSAGE = "(_')> Next watch-pr poll scheduled."
WATCH_PR_RESUME_PROMPT = "/watch-pr --resume"
ALLOWED = 0


def run_sibling_hook_or_none(name, stdin_bytes, args=(), stdout: int | None = subprocess.PIPE):
    child = HOOKS_DIR / name
    if not child.is_file():
        return None
    try:
        return subprocess.run(
            [sys.executable, str(child), *args], input=stdin_bytes,
            stdout=stdout, stderr=subprocess.DEVNULL, check=False,
        )
    except OSError:
        return None


def get_first_gate_block_or_none(stdin_bytes):
    for name in STOP_GATES:
        result = run_sibling_hook_or_none(name, stdin_bytes)
        output = result.stdout.decode("utf-8", "replace") if result else ""
        if '"decision"' in output:
            return output.rstrip("\n") + "\n"
    return None


def is_implement_mid_flight(stdin_bytes):
    result = run_sibling_hook_or_none(IMPLEMENT_GATE, stdin_bytes, ["--check"])
    return result is not None and result.returncode == 0


def has_scheduled_watch_pr_resume(payload):
    crons = payload.get("session_crons")
    is_scheduled_stop = (
        payload.get("hook_event_name") == "Stop"
        and payload.get("last_assistant_message") == WATCH_PR_SCHEDULED_MESSAGE
    )
    if not is_scheduled_stop or not isinstance(crons, list):
        return False
    if any(cron is not None and not isinstance(cron, dict) for cron in crons):
        return False
    return any(
        cron and cron.get("recurring") is False and cron.get("prompt") == WATCH_PR_RESUME_PROMPT for cron in crons
    )


def will_session_wake_again(stdin_bytes):
    payload = json_object_or_none(stdin_bytes.decode("utf-8", "replace")) or {}
    return (
        is_implement_mid_flight(stdin_bytes)
        or count_waking_background_tasks(payload) > 0
        or has_scheduled_watch_pr_resume(payload)
    )


def main(args, stdin=sys.stdin.buffer):
    stdin_bytes = stdin.read()
    block = get_first_gate_block_or_none(stdin_bytes)
    if block is not None:
        sys.stdout.write(block)
        return ALLOWED
    if not will_session_wake_again(stdin_bytes):
        run_sibling_hook_or_none(NOTIFY, stdin_bytes, ["done"], stdout=None)
    return ALLOWED


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

#!/usr/bin/env python3
# classify-checks.py - Classify a watched PR's head checks.
#
# Usage: classify_checks.classify_pr(head, check_runs, statuses,
#     poll_at, earlier_heads_had_checks)
#   classify_checks.stop_rule_met(pr_results)
#
# stdin: none
# stdout: none; a library module, not a command
# exit: not applicable

from datetime import datetime, timedelta

# A head with no check run or status counts as "no checks" only
# once it has been pushed at least this long before the poll.
NO_CHECKS_MIN_AGE = timedelta(minutes=45)

PASSING_CONCLUSIONS = {"success", "neutral", "skipped"}
PENDING_STATUS_STATES = {"pending"}

GREEN = "green"
PENDING = "pending"
RED = "red"

REASON_NO_CHECKS_ON_HEAD = "no checks on head"
REASON_NEEDS_HUMAN_ACTION = "needs human action"


def parse_time(iso_time):
    return datetime.fromisoformat(iso_time.replace("Z", "+00:00"))


def get_latest_check_runs(check_runs):
    """Keep the run with the highest id per (app id, workflow
    path, check name); a re-run replaces the run it repeats."""
    latest_by_key = {}
    for run in check_runs:
        key = (run["app"]["id"], run["workflow_path"], run["name"])
        kept = latest_by_key.get(key)
        if kept is None or run["id"] > kept["id"]:
            latest_by_key[key] = run
    return list(latest_by_key.values())


def get_check_outcomes(check_runs, statuses):
    """One outcome per check: its conclusion once completed, or
    PENDING while it is still running."""
    outcomes = []
    for run in get_latest_check_runs(check_runs):
        is_completed = run["status"] == "completed"
        outcomes.append(run["conclusion"] if is_completed else PENDING)
    for status in statuses:
        is_pending = status["state"] in PENDING_STATUS_STATES
        outcomes.append(PENDING if is_pending else status["state"])
    return outcomes


def build_result(state, label, reason=None, fix=True):
    return {"state": state, "label": label, "reason": reason, "fix": fix}


def classify_head_without_checks(head, poll_at, earlier_heads_had_checks):
    head_age = parse_time(poll_at) - parse_time(head["pushed_at"])
    if head_age < NO_CHECKS_MIN_AGE:
        return build_result(PENDING, PENDING)
    if earlier_heads_had_checks:
        return build_result(
            RED, REASON_NO_CHECKS_ON_HEAD, REASON_NO_CHECKS_ON_HEAD, fix=False
        )
    return build_result(GREEN, "no checks")


def classify_pr(head, check_runs, statuses, poll_at, earlier_heads_had_checks=False):
    outcomes = get_check_outcomes(check_runs, statuses)
    if not outcomes:
        return classify_head_without_checks(head, poll_at, earlier_heads_had_checks)
    if PENDING in outcomes:
        return build_result(PENDING, PENDING)
    if all(outcome in PASSING_CONCLUSIONS for outcome in outcomes):
        return build_result(GREEN, GREEN)
    return build_result(
        RED, REASON_NEEDS_HUMAN_ACTION, REASON_NEEDS_HUMAN_ACTION, fix=False
    )


def stop_rule_met(pr_results):
    return all(result["state"] != PENDING for result in pr_results)

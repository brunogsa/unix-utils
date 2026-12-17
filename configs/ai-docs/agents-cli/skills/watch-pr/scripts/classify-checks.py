#!/usr/bin/env python3
# classify-checks.py - Classify a watched PR's head checks.
#
# Usage: classify_checks.classify_pr(head, check_runs, statuses,
#     poll_at, history=None).
#
#   classify_checks.is_poll_due(push_times=...,
#     requested_at=..., previous_poll_ended_at=None).
#
#   classify_checks.stop_rule_met(pr_results).
#   classify_checks.classify_mergeability(
#     mergeable, merge_state).
#
#   classify_checks.classify_watch_result(
#     branch=..., threads=..., ci=...).
#
# stdin: none
# stdout: none; a library module, not a command
# exit: not applicable

import sys
from datetime import datetime, timedelta
from pathlib import Path

# The skill loads this module by path, which does not expose
# sibling modules.
sys.path.insert(0, str(Path(__file__).resolve().parent))

from watch_timing import POLL_MIN_AGE

# A head with no check run or status counts as "no checks" only
# once it has been pushed at least this long before the poll.
NO_CHECKS_MIN_AGE = timedelta(minutes=45)

PASSING_CONCLUSIONS = {"success", "neutral", "skipped"}
PENDING_STATUS_STATES = {"pending"}
CANCELLED = "cancelled"
FAILURE = "failure"
TIMED_OUT = "timed_out"
SKIPPED = "skipped"
NEEDS_HUMAN_ACTION_CONCLUSIONS = {"action_required", "stale"}

# A check run ends "failure"; a commit status, "failure" or
# "error".
FAILED_OUTCOMES = {FAILURE, "error"}

GREEN = "green"
PENDING = "pending"
RED = "red"

# Settled like green, but neither green nor red.
ALL_SKIPPED = "all skipped"
NO_CHECKS = "no checks"
NO_SUCCESSFUL_CHECKS = "no successful checks"

LABEL_ALL_CHECKS_SKIPPED = "all checks skipped"
REASON_NO_CHECKS_ON_HEAD = "no checks on head"
REASON_NEEDS_HUMAN_ACTION = "needs human action"
REASON_CANCELLED = "cancelled"
REASON_CHECK_TIMED_OUT = "check timed out"
REASON_UNATTRIBUTED_FAILURE = "unattributed failure"
REASON_OUTSTANDING_REVIEW_THREADS = "review threads outstanding"

# Green, but a re-run check passed on its second run.
LABEL_FLAKY = "flaky"


def parse_time(iso_time):
    return datetime.fromisoformat(iso_time.replace("Z", "+00:00"))


def get_run_key(run):
    return (run["app"]["id"], run["workflow_path"], run["name"])


def get_latest_check_runs(check_runs):
    """Keep the run with the highest id per (app id, workflow
    path, check name); a re-run replaces the run it repeats."""
    latest_by_key = {}
    for run in check_runs:
        key = get_run_key(run)
        kept = latest_by_key.get(key)
        if kept is None or run["id"] > kept["id"]:
            latest_by_key[key] = run
    return list(latest_by_key.values())


def get_keys_with_conclusion(*, latest_runs, conclusion):
    return [
        get_run_key(run)
        for run in latest_runs
        if run["status"] == "completed" and run["conclusion"] == conclusion
    ]


def get_unknown_cause_failed_keys(latest_runs, known_cause_keys):
    failed_keys = get_keys_with_conclusion(latest_runs=latest_runs, conclusion=FAILURE)
    return [key for key in failed_keys if key not in known_cause_keys]


def get_passed_rerun_keys(latest_runs, history):
    """Checks re-run once whose latest run now passed."""
    rerun_keys = history.get("rerun_keys", ())
    return [
        get_run_key(run)
        for run in latest_runs
        if get_run_key(run) in rerun_keys
        and run["status"] == "completed"
        and run["conclusion"] == "success"
    ]


def get_keys_to_rerun(latest_runs, history):
    """Cancelled, timed out, and failed-of-unknown-cause checks,
    each re-run once; a key in rerun_keys is not re-run."""
    rerun_keys = history.get("rerun_keys", ())
    known_cause_keys = history.get("known_cause_keys", ())
    candidate_keys = (
        get_keys_with_conclusion(latest_runs=latest_runs, conclusion=CANCELLED)
        + get_keys_with_conclusion(latest_runs=latest_runs, conclusion=TIMED_OUT)
        + get_unknown_cause_failed_keys(latest_runs, known_cause_keys)
    )
    return [key for key in candidate_keys if key not in rerun_keys]


def get_latest_statuses(statuses):
    """Keep the status with the highest id per context; a later
    status replaces the one it repeats."""
    latest_by_context = {}
    for status in statuses:
        kept = latest_by_context.get(status["context"])
        if kept is None or status["id"] > kept["id"]:
            latest_by_context[status["context"]] = status
    return list(latest_by_context.values())


def get_check_outcomes(latest_runs, statuses):
    """One outcome per check: its conclusion once completed, or
    PENDING while it is still running."""
    outcomes = []
    for run in latest_runs:
        is_completed = run["status"] == "completed"
        outcomes.append(run["conclusion"] if is_completed else PENDING)
    for status in get_latest_statuses(statuses):
        is_pending = status["state"] in PENDING_STATUS_STATES
        outcomes.append(PENDING if is_pending else status["state"])
    return outcomes


def build_result(*, state, label, reason=None, fix=True, rerun=None):
    """rerun lists the checks the caller must re-run;
    unexplained_red is the flag the caller's unexplained-red
    count reads, true only for a red PR."""
    return {
        "state": state,
        "label": label,
        "reason": reason,
        "fix": fix,
        "rerun": rerun or [],
        "unexplained_red": state == RED,
    }


def build_red_result(reason):
    """A red PR that gets no CI fix; its label is its reason."""
    return build_result(state=RED, label=reason, reason=reason, fix=False)


def classify_head_without_checks(head, poll_at, earlier_heads_had_checks):
    head_age = parse_time(poll_at) - parse_time(head["pushed_at"])
    if head_age < NO_CHECKS_MIN_AGE:
        return build_result(state=PENDING, label=PENDING)
    if earlier_heads_had_checks:
        return build_red_result(REASON_NO_CHECKS_ON_HEAD)
    return build_result(state=NO_CHECKS, label=NO_CHECKS, fix=False)


def normalize_history(history):
    """The saved state is JSON, which reads a key tuple back
    as a list; the checks compare tuples."""
    history = history or {}
    return {
        **history,
        "rerun_keys": {tuple(key) for key in history.get("rerun_keys", ())},
        "known_cause_keys": {
            tuple(key) for key in history.get("known_cause_keys", ())
        },
    }


def classify_pr(head, check_runs, statuses, poll_at, history=None):
    """history carries what the watch knows from earlier polls.

    - earlier_heads_had_checks: an earlier head had checks.
    - rerun_keys: checks already re-run once. A cancelled check
      not in it is re-run; one in it makes the PR red.
    - known_cause_keys: failed checks whose cause the watch has
      established. A failed check not in it is re-run once.
    """
    history = normalize_history(history)
    known_cause_keys = history["known_cause_keys"]
    earlier_heads_had_checks = history.get("earlier_heads_had_checks", False)
    head_runs = [run for run in check_runs if run["head_sha"] == head["sha"]]
    latest_runs = get_latest_check_runs(head_runs)
    outcomes = get_check_outcomes(latest_runs, statuses)
    if not outcomes:
        return classify_head_without_checks(head, poll_at, earlier_heads_had_checks)
    keys_to_rerun = get_keys_to_rerun(latest_runs, history)
    if keys_to_rerun:
        return build_result(
            state=PENDING, label=PENDING, fix=False, rerun=keys_to_rerun
        )
    if PENDING in outcomes:
        return build_result(state=PENDING, label=PENDING)
    if NEEDS_HUMAN_ACTION_CONCLUSIONS.intersection(outcomes):
        return build_red_result(REASON_NEEDS_HUMAN_ACTION)
    if get_keys_with_conclusion(latest_runs=latest_runs, conclusion=TIMED_OUT):
        return build_red_result(REASON_CHECK_TIMED_OUT)
    if get_keys_with_conclusion(latest_runs=latest_runs, conclusion=CANCELLED):
        return build_red_result(REASON_CANCELLED)
    if get_unknown_cause_failed_keys(latest_runs, known_cause_keys):
        return build_red_result(REASON_UNATTRIBUTED_FAILURE)

    # A failure with an established cause goes to fix routing.
    if FAILED_OUTCOMES.intersection(outcomes):
        return build_result(state=RED, label=FAILURE, fix=True)
    if all(outcome == SKIPPED for outcome in outcomes):
        return build_result(
            state=ALL_SKIPPED, label=LABEL_ALL_CHECKS_SKIPPED, fix=False
        )
    if all(outcome in PASSING_CONCLUSIONS for outcome in outcomes):
        if "success" not in outcomes:
            return build_result(
                state=NO_SUCCESSFUL_CHECKS, label=NO_SUCCESSFUL_CHECKS, fix=False
            )
        if get_passed_rerun_keys(latest_runs, history):
            return build_result(state=GREEN, label=LABEL_FLAKY)
        return build_result(state=GREEN, label=GREEN)

    # Unknown conclusion: fail closed, as needs human action.
    return build_red_result(REASON_NEEDS_HUMAN_ACTION)


def classify_mergeability(mergeable, merge_state):
    if mergeable == "CONFLICTING" or merge_state == "DIRTY":
        return "update"
    if mergeable != "MERGEABLE":
        return PENDING
    if merge_state == "BEHIND":
        return "update"
    if merge_state in {"BLOCKED", "CLEAN", "DRAFT", "HAS_HOOKS", "UNSTABLE"}:
        return "ready"
    return PENDING


def classify_watch_result(*, branch, threads, ci=None):
    if branch != "ready":
        return build_result(state=PENDING, label=PENDING, fix=False)
    if threads == "blocked":
        return build_red_result(REASON_OUTSTANDING_REVIEW_THREADS)
    if threads not in {"complete", "opted out"} or ci is None:
        return build_result(state=PENDING, label=PENDING, fix=False)
    return ci


def is_poll_due(*, push_times, requested_at, previous_poll_ended_at=None):
    """Check whether the minimum poll interval has passed since
    the later event."""
    last_event = max(parse_time(push_time) for push_time in push_times)
    if previous_poll_ended_at is not None:
        last_event = max(last_event, parse_time(previous_poll_ended_at))
    return parse_time(requested_at) - last_event >= POLL_MIN_AGE


def stop_rule_met(pr_results):
    return all(result["state"] != PENDING for result in pr_results)

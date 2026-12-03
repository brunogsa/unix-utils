"""Tests for scripts/classify-checks.py, the pure classifier
that turns the check runs and commit statuses on a watched
PR's head commit into green, pending or red.

Usage:
  ./run-tests.py <this file>
"""

import importlib.util
import json
from pathlib import Path
from typing import Optional

import pytest

SCRIPT = Path(__file__).resolve().parent.parent / "classify-checks.py"
spec = importlib.util.spec_from_file_location("classify_checks", SCRIPT)
if spec is None or spec.loader is None:
    raise ImportError(f"cannot load {SCRIPT}")
classify_checks = importlib.util.module_from_spec(spec)
spec.loader.exec_module(classify_checks)

POLL_AT = "2026-11-28T12:00:00Z"
PUSHED_1H_BEFORE = "2026-11-28T11:00:00Z"
PUSHED_10_MIN_BEFORE = "2026-11-28T11:50:00Z"
PUSHED_45_MIN_BEFORE = "2026-11-28T11:15:00Z"
PUSHED_2H_BEFORE = "2026-11-28T10:00:00Z"
CURRENT_HEAD_SHA = "5be1d09a7c33"
EARLIER_HEAD_SHA = "a1f3e5d7b9c2"
GITHUB_ACTIONS_APP_ID = 15368
CI_WORKFLOW_PATH = ".github/workflows/ci.yml"


def build_head(pushed_at):
    return {"sha": CURRENT_HEAD_SHA, "pushed_at": pushed_at}


def build_check_run(
    name,
    status="completed",
    conclusion: Optional[str] = "success",
    run_id=9001,
    head_sha=CURRENT_HEAD_SHA,
):
    return {
        "id": run_id,
        "head_sha": head_sha,
        "name": name,
        "app": {"id": GITHUB_ACTIONS_APP_ID},
        "workflow_path": CI_WORKFLOW_PATH,
        "status": status,
        "conclusion": conclusion,
    }


def build_check_key(name):
    return (GITHUB_ACTIONS_APP_ID, CI_WORKFLOW_PATH, name)


def classify(
    check_runs,
    pushed_at=PUSHED_1H_BEFORE,
    statuses=(),
    **history,
):
    """history: earlier_heads_had_checks, rerun_keys and
    known_cause_keys, each optional."""
    return classify_checks.classify_pr(
        build_head(pushed_at),
        check_runs,
        list(statuses),
        POLL_AT,
        history,
    )


def test_should_not_count_that_pr_green_while_a_watched_pr_has_a_check_still_running_so_the_watch_waits_for_the_next_check():
    green_pr = classify([build_check_run("unit tests")])
    running_pr = classify(
        [
            build_check_run("unit tests", run_id=9101),
            build_check_run("lint", status="in_progress", conclusion=None, run_id=9102),
        ]
    )

    assert running_pr["state"] == "pending"
    assert classify_checks.stop_rule_met([green_pr, running_pr]) is False


def test_reports_no_checks_without_passing_ci_when_no_checks_have_run():
    result = classify([], pushed_at=PUSHED_1H_BEFORE, earlier_heads_had_checks=False)

    assert result["state"] == "no checks"
    assert result["label"] == "no checks"

def test_reports_no_successful_checks_when_only_neutral_and_skipped_checks_ran():
    result = classify([
        build_check_run("coverage note", conclusion="neutral", run_id=9251),
        build_check_run("deploy preview", conclusion="skipped", run_id=9252),
    ])

    assert result["state"] == "no successful checks"
    assert result["fix"] is False

@pytest.mark.parametrize("mergeable,merge_state,expected", [
    ("MERGEABLE", "CLEAN", "ready"),
    ("MERGEABLE", "BLOCKED", "ready"),
    ("CONFLICTING", "DIRTY", "update"),
    ("MERGEABLE", "BEHIND", "update"),
    ("UNKNOWN", "UNKNOWN", "pending"),
    ("MERGEABLE", "UNKNOWN", "pending"),
])
def test_updates_only_branches_with_conflicts_or_a_required_base_update(
    mergeable, merge_state, expected,
):
    assert classify_checks.classify_mergeability(mergeable, merge_state) == expected

def test_waits_for_unanswered_threads_even_when_ci_has_passed():
    passing_ci = classify([build_check_run("unit tests")])

    result = classify_checks.classify_watch_result(
        branch="ready", threads="pending", ci=passing_ci,
    )

    assert result["state"] == "pending"
    assert result["fix"] is False
    assert classify_checks.stop_rule_met([result]) is False

def test_allows_a_green_stop_after_review_threads_are_answered():
    passing_ci = classify([build_check_run("unit tests")])

    result = classify_checks.classify_watch_result(
        branch="ready", threads="complete", ci=passing_ci,
    )

    assert result["state"] == "green"

def test_reports_blocked_review_threads_separately_from_ci_failure():
    passing_ci = classify([build_check_run("unit tests")])

    result = classify_checks.classify_watch_result(
        branch="ready", threads="blocked", ci=passing_ci,
    )

    assert result["reason"] == "review threads outstanding"
    assert result["fix"] is False


def test_should_count_a_head_pushed_10_min_before_the_poll_with_no_check_yet_as_pending_not_no_checks():
    result = classify([], pushed_at=PUSHED_10_MIN_BEFORE)

    assert result["state"] == "pending"


def test_should_report_no_checks_on_head_as_red_with_no_fix_when_an_earlier_head_had_checks_and_the_head_pushed_1h_before_the_poll_has_none():
    result = classify([], pushed_at=PUSHED_1H_BEFORE, earlier_heads_had_checks=True)

    assert result["state"] == "red"
    assert result["reason"] == "no checks on head"
    assert result["fix"] is False


def test_should_count_that_pr_green_when_a_watched_pr_checks_all_ended_passed_skipped_or_neutral_and_not_all_skipped():
    result = classify(
        [
            build_check_run("unit tests", conclusion="success", run_id=9201),
            build_check_run("deploy preview", conclusion="skipped", run_id=9202),
            build_check_run("coverage note", conclusion="neutral", run_id=9203),
        ]
    )

    assert result["state"] == "green"
    assert result["label"] == "green"


def test_should_judge_only_the_latest_run_of_a_check_so_a_passing_re_run_replaces_the_failed_run_it_repeats():
    result = classify(
        [
            build_check_run("unit tests", conclusion="failure", run_id=9301),
            build_check_run("unit tests", conclusion="success", run_id=9302),
        ]
    )

    assert result["state"] == "green"


def test_should_re_run_a_cancelled_check_on_a_watched_pr_current_head_commit_once_spending_no_fix_round():
    result = classify(
        [
            build_check_run("unit tests", conclusion="cancelled", run_id=9401),
            build_check_run("lint", conclusion="success", run_id=9402),
        ]
    )

    assert result["state"] == "pending"
    assert result["rerun"] == [build_check_key("unit tests")]
    assert result["fix"] is False


def test_should_report_the_pr_red_with_reason_cancelled_when_the_re_run_of_a_cancelled_check_is_cancelled_too():
    result = classify(
        [
            build_check_run("unit tests", conclusion="cancelled", run_id=9501),
            build_check_run("unit tests", conclusion="cancelled", run_id=9502),
        ],
        rerun_keys=[build_check_key("unit tests")],
    )

    assert result["state"] == "red"
    assert result["reason"] == "cancelled"
    assert result["fix"] is False
    assert result["rerun"] == []


def test_should_judge_only_the_checks_on_each_pr_current_head_commit_so_a_cancelled_check_on_an_earlier_head_is_never_re_run():
    result = classify(
        [
            build_check_run(
                "unit tests",
                conclusion="cancelled",
                run_id=9601,
                head_sha=EARLIER_HEAD_SHA,
            ),
            build_check_run("unit tests", conclusion="success", run_id=9602),
        ]
    )

    assert result["state"] == "green"
    assert result["rerun"] == []


def test_should_not_run_a_poll_requested_less_than_45_min_after_the_last_push_made_by_the_caller_or_by_the_watch():
    caller_push = PUSHED_2H_BEFORE
    watch_fix_push = PUSHED_10_MIN_BEFORE

    assert (
        classify_checks.is_poll_due(
            push_times=[caller_push, watch_fix_push], requested_at=POLL_AT
        )
        is False
    )


def test_should_run_a_poll_at_once_when_the_last_push_was_at_least_45_min_before_the_request():
    assert (
        classify_checks.is_poll_due(push_times=[PUSHED_2H_BEFORE], requested_at=POLL_AT)
        is True
    )
    assert (
        classify_checks.is_poll_due(
            push_times=[PUSHED_45_MIN_BEFORE], requested_at=POLL_AT
        )
        is True
    )


def test_should_make_no_fix_and_report_the_pr_red_with_reason_needs_human_action_if_a_watched_pr_check_ends_action_required_or_stale():
    action_required_pr = classify(
        [
            build_check_run("unit tests", conclusion="success", run_id=9701),
            build_check_run("deploy approval", conclusion="action_required", run_id=9702),
        ]
    )
    stale_pr = classify(
        [build_check_run("unit tests", conclusion="stale", run_id=9703)]
    )

    for result in (action_required_pr, stale_pr):
        assert result["state"] == "red"
        assert result["reason"] == "needs human action"
        assert result["fix"] is False
        assert result["rerun"] == []


def test_should_report_it_all_checks_skipped_not_green_and_not_red_and_leave_it_out_of_the_unexplained_red_count_when_every_check_on_the_head_ended_skipped():
    all_skipped_pr = classify(
        [
            build_check_run("unit tests", conclusion="skipped", run_id=9801),
            build_check_run("lint", conclusion="skipped", run_id=9802),
            build_check_run("deploy preview", conclusion="skipped", run_id=9803),
            build_check_run("coverage note", conclusion="skipped", run_id=9804),
        ],
        earlier_heads_had_checks=True,
    )
    passed_pr = classify([build_check_run("unit tests", run_id=9805)])

    assert all_skipped_pr["state"] not in ("green", "red", "pending")
    assert all_skipped_pr["label"] == "all checks skipped"
    assert all_skipped_pr["reason"] is None
    assert all_skipped_pr["fix"] is False
    assert all_skipped_pr["unexplained_red"] is False
    assert classify_checks.stop_rule_met([all_skipped_pr, passed_pr]) is True


def test_should_re_run_a_red_check_whose_cause_the_watch_cannot_establish_once_spending_no_fix_round():
    result = classify(
        [
            build_check_run("unit tests", conclusion="failure", run_id=9901),
            build_check_run("lint", conclusion="success", run_id=9902),
        ]
    )

    assert result["state"] == "pending"
    assert result["rerun"] == [build_check_key("unit tests")]
    assert result["fix"] is False


def test_should_report_a_red_check_of_unknown_cause_flaky_when_its_re_run_passes():
    result = classify(
        [
            build_check_run("unit tests", conclusion="failure", run_id=10001),
            build_check_run("unit tests", conclusion="success", run_id=10002),
            build_check_run("lint", conclusion="success", run_id=10003),
        ],
        rerun_keys=[build_check_key("unit tests")],
    )

    assert result["state"] == "green"
    assert result["label"] == "flaky"
    assert result["reason"] is None
    assert result["rerun"] == []
    assert result["unexplained_red"] is False


def test_should_report_a_red_check_of_unknown_cause_red_unattributed_failure_with_no_fix_when_its_re_run_fails_again():
    result = classify(
        [
            build_check_run("unit tests", conclusion="failure", run_id=10101),
            build_check_run("unit tests", conclusion="failure", run_id=10102),
        ],
        rerun_keys=[build_check_key("unit tests")],
    )

    assert result["state"] == "red"
    assert result["reason"] == "unattributed failure"
    assert result["fix"] is False
    assert result["rerun"] == []


def test_should_re_run_a_watched_pr_check_that_ends_timed_out_once_spending_no_round():
    result = classify(
        [
            build_check_run("unit tests", conclusion="timed_out", run_id=10201),
            build_check_run("lint", conclusion="success", run_id=10202),
        ]
    )

    assert result["state"] == "pending"
    assert result["rerun"] == [build_check_key("unit tests")]
    assert result["fix"] is False


def test_should_report_the_pr_red_with_reason_check_timed_out_and_no_fix_when_the_re_run_of_a_timed_out_check_times_out_again():
    result = classify(
        [
            build_check_run("unit tests", conclusion="timed_out", run_id=10301),
            build_check_run("unit tests", conclusion="timed_out", run_id=10302),
        ],
        rerun_keys=[build_check_key("unit tests")],
    )

    assert result["state"] == "red"
    assert result["reason"] == "check timed out"
    assert result["fix"] is False
    assert result["rerun"] == []


def test_should_still_judge_the_pr_by_its_check_runs_on_the_head_commit_where_a_repo_required_checks_list_is_empty_or_unreadable():
    failed_run = [build_check_run("unit tests", conclusion="failure", run_id=10401)]
    unreadable_list = None
    empty_list = []

    for required_checks in (unreadable_list, empty_list):
        result = classify_checks.classify_pr(
            build_head(PUSHED_1H_BEFORE),
            failed_run,
            [],
            POLL_AT,
            {"required_checks": required_checks},
        )

        assert result["state"] != "green"
        assert result["rerun"] == [build_check_key("unit tests")]


def test_should_not_run_a_poll_requested_less_than_45_min_after_the_previous_poll_ended_even_when_the_last_push_is_older():
    previous_poll_ended = PUSHED_10_MIN_BEFORE

    assert (
        classify_checks.is_poll_due(
            push_times=[PUSHED_2H_BEFORE],
            requested_at=POLL_AT,
            previous_poll_ended_at=previous_poll_ended,
        )
        is False
    )


def test_should_run_a_poll_when_both_the_last_push_and_the_previous_poll_end_are_at_least_45_min_before_the_request():
    assert (
        classify_checks.is_poll_due(
            push_times=[PUSHED_2H_BEFORE],
            requested_at=POLL_AT,
            previous_poll_ended_at=PUSHED_45_MIN_BEFORE,
        )
        is True
    )


def test_should_refuse_a_poll_check_that_passes_the_request_time_and_the_previous_poll_end_by_position_so_swapping_them_cannot_pass_silently():
    with pytest.raises(TypeError):
        classify_checks.is_poll_due([PUSHED_2H_BEFORE], POLL_AT, PUSHED_45_MIN_BEFORE)


def test_should_re_run_a_failed_check_only_once_when_the_watch_resumed_from_its_saved_state_file():
    saved_history = json.loads(
        json.dumps({"rerun_keys": [build_check_key("unit tests")]})
    )

    result = classify_checks.classify_pr(
        build_head(PUSHED_1H_BEFORE),
        [
            build_check_run("unit tests", conclusion="failure", run_id=10501),
            build_check_run("unit tests", conclusion="failure", run_id=10502),
        ],
        [],
        POLL_AT,
        saved_history,
    )

    assert result["state"] == "red"
    assert result["reason"] == "unattributed failure"
    assert result["rerun"] == []


def build_commit_status(context, state, status_id):
    return {"id": status_id, "context": context, "state": state}


def test_should_send_a_commit_status_that_ends_error_through_failure_attribution_with_a_fix_instead_of_needs_human_action():
    result = classify([], statuses=[build_commit_status("ci/jenkins", "error", 301)])

    assert result["state"] == "red"
    assert result["reason"] is None
    assert result["fix"] is True


def test_should_send_a_failed_check_whose_cause_the_watch_established_through_failure_attribution_with_a_fix():
    result = classify(
        [build_check_run("unit tests", conclusion="failure", run_id=10601)],
        known_cause_keys=[build_check_key("unit tests")],
    )

    assert result["state"] == "red"
    assert result["reason"] is None
    assert result["fix"] is True


def test_should_judge_a_commit_status_context_by_its_latest_status_so_a_success_replaces_the_pending_it_repeats():
    result = classify(
        [],
        statuses=[
            build_commit_status("ci/jenkins", "success", 402),
            build_commit_status("ci/jenkins", "pending", 401),
        ],
    )

    assert result["state"] == "green"


def test_should_report_check_timed_out_before_cancelled_when_the_re_runs_of_a_cancelled_check_and_a_timed_out_check_both_failed():
    result = classify(
        [
            build_check_run("unit tests", conclusion="cancelled", run_id=10701),
            build_check_run("lint", conclusion="timed_out", run_id=10702),
        ],
        rerun_keys=[build_check_key("unit tests"), build_check_key("lint")],
    )

    assert result["state"] == "red"
    assert result["reason"] == "check timed out"


def test_should_hold_the_pr_pending_while_a_commit_status_is_still_pending():
    result = classify([], statuses=[build_commit_status("ci/jenkins", "pending", 501)])

    assert result["state"] == "pending"


def test_should_count_the_pr_green_when_its_only_commit_status_succeeded():
    result = classify([], statuses=[build_commit_status("ci/jenkins", "success", 502)])

    assert result["state"] == "green"


def test_should_send_a_commit_status_that_ends_failure_through_failure_attribution_with_a_fix():
    result = classify([], statuses=[build_commit_status("ci/jenkins", "failure", 503)])

    assert result["state"] == "red"
    assert result["fix"] is True


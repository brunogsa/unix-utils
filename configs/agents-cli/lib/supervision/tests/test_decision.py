from dataclasses import replace
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from supervision.decision import (
    Action, Cause, Channel, Client, Decision, Event, EventKind, GoalStatus, Owner, State, decide,
)


@pytest.fixture(params=[Client.CLAUDE, Client.CODEX])
def owner(request):
    return Owner(client=request.param, repository="/work/shop", session="session-3",
                 instance="client-1", run="publish-7")


@pytest.fixture
def ready(owner):
    return State(
        owner=owner, goal=GoalStatus.ABSENT, is_current=True, is_authorized=True, is_eligible=True,
        has_budget=True, is_paused=False, is_cancelled=False, is_complete=False,
        is_interrupted=False, has_policy_stop=False, has_denial=False, is_typing=False,
        has_queued_input=False, has_question=False, has_pending_consent=False,
        has_workers=False, is_compacting=False, is_waiting_for_resources=False,
        has_scheduled_continuation=False, has_native_retry=False, has_safe_effects=True,
        has_checkpoint=True, step="tests-passed", spent_steps=frozenset(),
        spent_operations=frozenset(),
    )


@pytest.fixture
def stop(owner):
    return Event(owner=owner, kind=EventKind.STOP, channel=Channel.STOP_REPLY, step="tests-passed")


@pytest.fixture
def failure(owner):
    return Event(owner=owner, kind=EventKind.OPERATION_FAILURE, channel=Channel.LIVE_OWNER,
                 step="tests-passed", operation="create-pr:shop:orders:master",
                 cause=Cause.TEMPORARY, can_repeat=True, is_within_deadline=True)


@pytest.fixture(params=[EventKind.STOP, EventKind.OPERATION_FAILURE])
def event(request, stop, failure):
    return {EventKind.STOP: stop, EventKind.OPERATION_FAILURE: failure}[request.param]


@pytest.mark.parametrize(("goal", "action", "reason"), [
    (GoalStatus.ACTIVE, Action.DEFER, "native_goal"),
    (GoalStatus.STATUS_UNKNOWN, Action.DEFER, "native_goal"),
    (GoalStatus.UNKNOWN, Action.HOLD, "goal_unknown"),
    (GoalStatus.PAUSED, Action.HOLD, "goal_paused"),
    (GoalStatus.BLOCKED, Action.HOLD, "goal_blocked"),
    (GoalStatus.USAGE_LIMITED, Action.HOLD, "goal_usage_limited"),
    (GoalStatus.COMPLETED, Action.REPORT, "goal_completed"),
])
def test_leaves_nested_implementation_with_native_goals_even_when_their_status_is_unknown(
    event, ready, goal, action, reason,
):
    assert decide(event, replace(ready, goal=goal)) == Decision(action, reason)


def test_goal_without_a_tasklist_keeps_native_control(stop, ready):
    goal = replace(stop, step=None)
    state = replace(ready, goal=GoalStatus.ACTIVE, step=None, is_eligible=None, has_checkpoint=None)
    assert decide(goal, state) == Decision(Action.DEFER, "native_goal")


@pytest.mark.parametrize(("changes", "reason"), [
    ({"is_paused": True}, "paused"),
    ({"has_question": True}, "question"),
    ({"has_pending_consent": True}, "pending_consent"),
    ({"has_queued_input": True}, "queued_input"),
    ({"has_denial": True}, "denied"),
    ({"has_policy_stop": True}, "policy_stop"),
    ({"has_budget": False}, "budget_exhausted"),
    ({"is_authorized": False}, "unauthorized"),
    ({"is_eligible": False}, "ineligible"),
    ({"is_interrupted": True}, "interrupted"),
    ({"is_current": False}, "stale_event"),
    ({"has_checkpoint": False}, "checkpoint_unavailable"),
    ({"has_safe_effects": False}, "unresolved_effects"),
    ({"is_paused": True, "has_workers": True, "is_eligible": False}, "paused"),
    ({"has_policy_stop": True, "has_scheduled_continuation": True}, "policy_stop"),
])
def test_honors_pauses_pending_questions_new_input_denials_policy_decisions_and_exhausted_limits(
    event, ready, changes, reason,
):
    assert decide(event, replace(ready, **changes)) == Decision(Action.HOLD, reason)


@pytest.mark.parametrize(("field", "reason"), [
    ("has_workers", "workers"),
    ("is_compacting", "compaction"),
    ("is_waiting_for_resources", "resource_wait"),
    ("has_scheduled_continuation", "scheduled_continuation"),
    ("has_native_retry", "native_retry"),
])
def test_waits_for_workers_compaction_resource_checks_and_scheduled_continuations(
    event, ready, field, reason,
):
    assert decide(event, replace(ready, **{field: True})) == Decision(Action.DEFER, reason)


@pytest.mark.parametrize(("field", "reason"), [
    ("is_current", "is_current_unknown"),
    ("is_authorized", "is_authorized_unknown"),
    ("is_eligible", "is_eligible_unknown"),
    ("has_budget", "has_budget_unknown"),
    ("is_paused", "is_paused_unknown"),
    ("is_cancelled", "is_cancelled_unknown"),
    ("is_complete", "is_complete_unknown"),
    ("is_interrupted", "is_interrupted_unknown"),
    ("has_policy_stop", "has_policy_stop_unknown"),
    ("has_denial", "has_denial_unknown"),
    ("is_typing", "is_typing_unknown"),
    ("has_queued_input", "has_queued_input_unknown"),
    ("has_question", "has_question_unknown"),
    ("has_pending_consent", "has_pending_consent_unknown"),
    ("has_workers", "has_workers_unknown"),
    ("is_compacting", "is_compacting_unknown"),
    ("is_waiting_for_resources", "is_waiting_for_resources_unknown"),
    ("has_scheduled_continuation", "has_scheduled_continuation_unknown"),
    ("has_native_retry", "has_native_retry_unknown"),
    ("has_safe_effects", "has_safe_effects_unknown"),
    ("has_checkpoint", "has_checkpoint_unknown"),
    ("owner", "owner_unknown"),
])
def test_holds_when_a_required_fact_is_unknown(event, ready, field, reason):
    assert decide(event, replace(ready, **{field: None})) == Decision(Action.HOLD, reason)


@pytest.mark.parametrize("field", ["client", "repository", "session", "instance", "run"])
def test_holds_when_live_ownership_differs(event, ready, field):
    other = Client.CODEX if event.owner.client == Client.CLAUDE else Client.CLAUDE
    value = other if field == "client" else "other-run"
    mismatch = replace(ready.owner, **{field: value})
    assert decide(event, replace(ready, owner=mismatch)) == Decision(Action.HOLD, "owner_mismatch")


@pytest.mark.parametrize(("run_changes", "failure_changes", "reason"), [
    ({"is_cancelled": True}, {}, "cancelled"),
    ({"is_typing": True}, {}, "typing"),
    ({"is_cancelled": True, "has_native_retry": True}, {}, "cancelled"),
    ({}, {"cause": Cause.UNKNOWN}, "unknown_cause"),
])
def test_rejects_cancellation_active_typing_and_unknown_failure_causes(
    failure, ready, run_changes, failure_changes, reason,
):
    event = replace(failure, **failure_changes)
    assert decide(event, replace(ready, **run_changes)) == Decision(Action.HOLD, reason)


@pytest.mark.parametrize(("changes", "reason"), [
    ({"cause": Cause.PERMANENT}, "permanent_failure"),
    ({"cause": Cause.POLICY}, "policy_stop"),
    ({"can_repeat": False}, "unsafe_repeat"),
    ({"can_repeat": None}, "repeatability_unknown"),
    ({"is_within_deadline": False}, "deadline_expired"),
    ({"is_within_deadline": None}, "deadline_unknown"),
    ({"operation": None}, "operation_unknown"),
    ({"channel": Channel.STOP_REPLY}, "live_owner_required"),
    ({"channel": None}, "live_owner_required"),
])
def test_only_confirmed_temporary_failures_can_reach_the_live_operation_owner(
    failure, ready, changes, reason,
):
    assert decide(replace(failure, **changes), ready) == Decision(Action.HOLD, reason)


def test_cancellation_and_active_typing_also_block_a_normal_stop(stop, ready):
    assert decide(stop, replace(ready, is_cancelled=True)) == Decision(Action.HOLD, "cancelled")
    assert decide(stop, replace(ready, is_typing=True)) == Decision(Action.HOLD, "typing")


def test_completed_work_needs_no_action(event, ready):
    assert decide(event, replace(ready, is_complete=True)) == Decision(Action.REPORT, "completed")


@pytest.mark.parametrize("channel", [None, Channel.LIVE_OWNER])
def test_normal_stop_requires_a_supported_reply(stop, ready, channel):
    assert decide(replace(stop, channel=channel), ready) == Decision(Action.HOLD, "stop_reply_required")


def test_holds_a_stop_with_only_an_unspent_operation(stop, ready, failure):
    event = replace(stop, operation=failure.operation)
    assert decide(event, ready) == Decision(Action.HOLD, "unexpected_failure_details")


def test_holds_a_stop_with_only_a_known_failure_cause(stop, ready):
    event = replace(stop, cause=Cause.TEMPORARY)
    assert decide(event, ready) == Decision(Action.HOLD, "unexpected_failure_details")


def test_failed_client_turn_cannot_request_another_turn(failure, ready):
    failed_turn = replace(failure, kind=EventKind.TURN_FAILURE, operation=None, channel=None)
    assert decide(failed_turn, ready) == Decision(Action.REPORT, "turn_failure")


@pytest.mark.parametrize(("step", "reason"), [(None, "step_unknown"), ("old-step", "step_mismatch")])
def test_requires_the_current_verified_step(event, ready, step, reason):
    assert decide(replace(event, step=step), ready) == Decision(Action.HOLD, reason)


def test_allows_standalone_continuation_after_a_verified_step(stop, ready):
    assert decide(stop, ready) == Decision(Action.CONTINUE, "early_stop")


def test_prohibits_a_second_continuation_for_the_same_step(stop, ready):
    spent = replace(ready, spent_steps=frozenset({(stop.owner.run, stop.step)}))
    assert decide(stop, spent) == Decision(Action.HOLD, "continuation_spent")


def test_new_verified_progress_earns_a_new_continuation(stop, ready):
    spent = replace(ready, spent_steps=frozenset({(stop.owner.run, stop.step)}))
    next_step = replace(stop, step="review-passed")
    assert decide(next_step, replace(spent, step=next_step.step)) == Decision(Action.CONTINUE, "early_stop")


def test_allows_one_safe_temporary_failure_retry(failure, ready):
    assert decide(failure, ready) == Decision(Action.RETRY, "temporary_failure")


@pytest.mark.parametrize(("kind", "channel"), [
    (EventKind.OPERATION_FAILURE, Channel.LIVE_OWNER),
    (EventKind.STOP, Channel.STOP_REPLY),
])
def test_spent_retry_blocks_another_attempt_and_a_continuation_for_the_same_failure(
    failure, ready, kind, channel,
):
    spent = replace(ready, spent_operations=frozenset({(failure.owner.run, failure.operation)}))
    assert decide(replace(failure, kind=kind, channel=channel), spent) == Decision(Action.HOLD, "retry_spent")


def test_a_different_operation_keeps_its_retry(failure, ready):
    spent = replace(ready, spent_operations=frozenset({(failure.owner.run, failure.operation)}))
    other = replace(failure, operation="create-pr:shop:checkout:master")
    assert decide(other, spent) == Decision(Action.RETRY, "temporary_failure")

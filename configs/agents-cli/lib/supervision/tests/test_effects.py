from dataclasses import replace
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from supervision.decision import (
    Cause, Channel, Client, Event, EventKind, GoalStatus, Owner, State, decide,
)
from supervision.effects import (
    Assessment, Create, Edit, Outcome, PullRequest, Readback, ReadStatus, Target, assess,
)


TARGET = Target(repository="orchard/shop", head="orders", revision="bc41af7" * 5 + "dc258", base="main")
BODY = "Publish the orders API."
PREVIOUS_BODY = "Orders API draft."
NUMBER = 38
EDIT_OPERATION = "edit-pr:shop:38:body"
CREATE = Create(target=TARGET, body=BODY)
EDIT = Edit(target=TARGET, body=BODY, number=NUMBER, previous_body=PREVIOUS_BODY)
PUBLISHED = PullRequest(target=TARGET, number=NUMBER, body=BODY)
DRAFT = replace(PUBLISHED, body=PREVIOUS_BODY)
FOUND = Readback(target=TARGET, status=ReadStatus.FOUND, requests=(PUBLISHED,))
MISSING = Readback(target=TARGET, status=ReadStatus.CONFIRMED_ABSENT, requests=())
BEFORE_EDIT = replace(FOUND, number=NUMBER, requests=(DRAFT,))
OTHER_TARGET = replace(TARGET, repository="orchard/warehouse")


@pytest.fixture
def failure():
    owner = Owner(client=Client.CODEX, repository="/work/shop", session="session-8",
                  instance="client-3", run="publish-4")
    return Event(owner=owner, kind=EventKind.OPERATION_FAILURE, channel=Channel.LIVE_OWNER,
                 step="publish", operation="create-pr:shop:orders:main", cause=Cause.TEMPORARY,
                 can_repeat=True, is_within_deadline=True)


@pytest.fixture
def ready(failure):
    return State(
        owner=failure.owner, goal=GoalStatus.ABSENT, is_current=True, is_authorized=True,
        is_eligible=True, has_budget=True, is_paused=False, is_cancelled=False, is_complete=False,
        is_interrupted=False, has_policy_stop=False, has_denial=False, is_typing=False,
        has_queued_input=False, has_question=False, has_pending_consent=False, has_workers=False,
        is_compacting=False, is_waiting_for_resources=False, has_scheduled_continuation=False,
        has_native_retry=False, has_safe_effects=True, has_checkpoint=True, step=failure.step,
        spent_steps=frozenset(), spent_operations=frozenset(),
    )


@pytest.mark.parametrize(("intent", "readback"), [
    (CREATE, FOUND),
    (replace(CREATE, number=NUMBER), replace(FOUND, number=NUMBER)),
    (EDIT, replace(FOUND, number=NUMBER)),
])
def test_accepts_a_matching_result_without_another_write(intent, readback, failure, ready):
    assert assess(intent, readback, decide(failure, ready)) == Assessment(Outcome.MATCH, False)


@pytest.mark.parametrize("request_target", [
    OTHER_TARGET,
    replace(TARGET, head="returns"),
    replace(TARGET, revision="b" * 40),
    replace(TARGET, base="release"),
])
def test_holds_a_pull_request_for_another_target(request_target, failure, ready):
    readback = replace(FOUND, requests=(replace(PUBLISHED, target=request_target),))
    assert assess(CREATE, readback, decide(failure, ready)) == Assessment(Outcome.CONFLICT, False)


@pytest.mark.parametrize(("intent", "readback"), [
    (CREATE, replace(FOUND, requests=(DRAFT,))),
    (replace(CREATE, number=NUMBER), replace(FOUND, number=NUMBER, requests=(replace(PUBLISHED, number=39),))),
    (EDIT, replace(BEFORE_EDIT, requests=(replace(DRAFT, number=39),))),
    (EDIT, replace(BEFORE_EDIT, requests=(replace(DRAFT, body="Concurrent review update"),))),
    (EDIT, replace(MISSING, number=NUMBER)),
])
def test_holds_a_different_request_or_body_without_switching_writes(intent, readback, failure, ready):
    assert assess(intent, readback, decide(failure, ready)) == Assessment(Outcome.CONFLICT, False)


@pytest.mark.parametrize("status", [
    ReadStatus.STALE, ReadStatus.PARTIAL, ReadStatus.DENIED, ReadStatus.UNAVAILABLE,
    ReadStatus.TIMED_OUT, ReadStatus.UNAUTHORIZED, ReadStatus.UNSUPPORTED,
])
@pytest.mark.parametrize("requests", [(), (PUBLISHED,)])
def test_holds_partial_denied_unavailable_or_timed_out_reads(status, requests, failure, ready):
    readback = Readback(target=TARGET, status=status, requests=requests)
    assert assess(CREATE, readback, decide(failure, ready)) == Assessment(Outcome.UNKNOWN, False)


@pytest.mark.parametrize("readback", [
    replace(FOUND, requests=()),
    replace(FOUND, requests=(PUBLISHED, replace(PUBLISHED, number=39))),
    replace(FOUND, requests=(replace(PUBLISHED, number=0),)),
    replace(FOUND, requests=(replace(PUBLISHED, number=True),)),
    replace(FOUND, requests=(replace(PUBLISHED, target=replace(TARGET, revision=" ")),)),
    replace(FOUND, target=OTHER_TARGET),
    replace(MISSING, target=OTHER_TARGET),
    replace(MISSING, target=replace(TARGET, repository=" ")),
    replace(MISSING, status="future-owner-signal"),
    replace(MISSING, requests=(PUBLISHED,)),
    replace(MISSING, number=NUMBER),
])
def test_holds_ambiguous_incomplete_or_misdirected_results(readback, failure, ready):
    assert assess(CREATE, readback, decide(failure, ready)) == Assessment(Outcome.UNKNOWN, False)


def test_holds_an_edit_when_the_read_did_not_target_the_original_request(failure, ready):
    readback = replace(BEFORE_EDIT, number=39)
    assert assess(EDIT, readback, decide(failure, ready)) == Assessment(Outcome.UNKNOWN, False)


def test_adopts_a_late_match_after_an_incomplete_read(failure, ready):
    decision = decide(failure, ready)
    partial = replace(FOUND, status=ReadStatus.PARTIAL)
    assert assess(CREATE, partial, decision) == Assessment(Outcome.UNKNOWN, False)
    assert assess(CREATE, FOUND, decision) == Assessment(Outcome.MATCH, False)


def test_allows_a_safe_authorized_create_after_confirmed_absence(failure, ready):
    assert assess(CREATE, MISSING, decide(failure, ready)) == Assessment(Outcome.ABSENT, True)


def test_allows_a_separate_body_update_only_while_the_original_body_is_current(failure, ready):
    edit = replace(failure, operation=EDIT_OPERATION)
    assert assess(EDIT, BEFORE_EDIT, decide(edit, ready)) == Assessment(Outcome.ABSENT, True)


@pytest.mark.parametrize(("failure_changes", "state_changes"), [
    ({"can_repeat": False}, {}),
    ({"can_repeat": None}, {}),
    ({"cause": Cause.PERMANENT}, {}),
    ({"cause": Cause.UNKNOWN}, {}),
    ({"cause": Cause.POLICY}, {}),
    ({"is_within_deadline": False}, {}),
    ({}, {"is_authorized": False}),
    ({}, {"is_authorized": None}),
    ({}, {"has_budget": False}),
    ({}, {"has_native_retry": True}),
    ({}, {"is_paused": True}),
])
def test_requires_safe_repetition_and_permission_even_after_confirmed_absence(
    failure, ready, failure_changes, state_changes,
):
    decision = decide(replace(failure, **failure_changes), replace(ready, **state_changes))
    assert assess(CREATE, MISSING, decision) == Assessment(Outcome.ABSENT, False)


def test_confirmed_absence_preserves_a_spent_allowance(failure, ready):
    spent = replace(ready, spent_operations=frozenset({(failure.owner.run, failure.operation)}))
    assert assess(CREATE, MISSING, decide(failure, spent)) == Assessment(Outcome.ABSENT, False)


def test_an_edit_still_needs_permission_when_the_old_body_matches(failure, ready):
    edit = replace(failure, operation=EDIT_OPERATION)
    denied = replace(ready, is_authorized=False)
    assert assess(EDIT, BEFORE_EDIT, decide(edit, denied)) == Assessment(Outcome.ABSENT, False)

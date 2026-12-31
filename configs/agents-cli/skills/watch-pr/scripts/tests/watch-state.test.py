"""Tests for scripts/watch_state.py, the store keeping one
JSON state file per watched pull request, so a watch
survives a turn end or a compaction.

Each test runs against a throwaway folder under tmp_path.

Usage:
  ./run-tests.py <this file>
"""

from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
import importlib.util
import json
from pathlib import Path
import sys
from threading import Barrier

import pytest

SCRIPT = Path(__file__).resolve().parent.parent / "watch_state.py"
SCRIPTS = SCRIPT.parent if SCRIPT.parent.name == "scripts" else SCRIPT.parent.parent
if SCRIPTS.parts[-5:] != ("configs", "agents-cli", "skills", "watch-pr", "scripts"):
    raise ImportError(f"Unexpected watch scripts directory: {SCRIPTS}")
sys.path.insert(0, str(SCRIPTS.parents[2] / "lib"))
from review.tests.test_decisions import MERGE, PACKAGES, review
from review.tests.test_history import assignment, challenge, recovery


spec = importlib.util.spec_from_file_location("watch_state", SCRIPT)
if spec is None or spec.loader is None:
    raise ImportError(f"cannot load {SCRIPT}")
watch_state = importlib.util.module_from_spec(spec)
spec.loader.exec_module(watch_state)

WATCH_KEY = "acme-org/shop-api#101"
WINDOW_START = "2026-11-28T09:00:00Z"
NEW_WINDOW_START = "2026-11-28T15:30:00Z"


def build_mid_watch_state():
    return {
        "window_start": WINDOW_START,
        "rounds_spent": 2,
        "reviewed_shas": ["9f3c2a71b0d4"],
        "open_fix_prs": [{"number": 207, "base": "main"}],
        "carried_layers": {"207": [2]},
        "assigned_reasons": {
            "101": {
                "reason": "conflicts with base",
                "head": "5be1d09a",
                "base_head": "c47e8812",
            }
        },
    }


def test_should_make_a_watch_resumed_after_a_turn_end_or_a_compaction_behave_at_its_next_poll_as_with_no_break(tmp_path):
    state = build_mid_watch_state()
    watch_state.write_state(tmp_path, WATCH_KEY, state)

    resumed = watch_state.read_state(tmp_path, WATCH_KEY)

    assert resumed == state
    assert resumed["window_start"] == WINDOW_START
    assert resumed["assigned_reasons"]["101"]["reason"] == "conflicts with base"


def test_should_leave_no_temp_file_beside_the_state_file_after_a_write(tmp_path):
    watch_state.write_state(tmp_path, WATCH_KEY, build_mid_watch_state())

    assert len(list(tmp_path.iterdir())) == 1


def test_should_replace_the_earlier_state_when_a_write_overwrites_it(tmp_path):
    watch_state.write_state(tmp_path, WATCH_KEY, build_mid_watch_state())
    later = build_mid_watch_state()
    later["rounds_spent"] = 3
    watch_state.write_state(tmp_path, WATCH_KEY, later)

    assert watch_state.read_state(tmp_path, WATCH_KEY)["rounds_spent"] == 3


def test_should_keep_each_watch_in_its_own_file(tmp_path):
    other_key = "acme-org/shop-api#102"
    watch_state.write_state(tmp_path, WATCH_KEY, build_mid_watch_state())
    watch_state.write_state(tmp_path, other_key, {"rounds_spent": 0})

    assert watch_state.read_state(tmp_path, WATCH_KEY)["rounds_spent"] == 2
    assert watch_state.read_state(tmp_path, other_key) == {"rounds_spent": 0}


def test_should_report_no_state_for_a_watch_never_started(tmp_path):
    assert watch_state.read_state(tmp_path, WATCH_KEY) is None


def test_should_start_a_new_watch_on_the_same_prs_with_fresh_caps_while_it_reuses_what_an_earlier_watch_left_open():
    earlier = build_mid_watch_state()

    fresh = watch_state.start_new_watch(earlier, NEW_WINDOW_START)

    assert fresh["window_start"] == NEW_WINDOW_START
    assert fresh["rounds_spent"] == 0
    assert fresh["reviewed_shas"] == []
    assert fresh["open_fix_prs"] == [{"number": 207, "base": "main"}]
    assert watch_state.next_carry_layer(fresh, "207") == 3


def test_should_start_a_first_watch_with_fresh_caps_and_nothing_to_reuse():
    fresh = watch_state.start_new_watch(None, NEW_WINDOW_START)

    assert fresh["window_start"] == NEW_WINDOW_START
    assert fresh["rounds_spent"] == 0
    assert fresh["open_fix_prs"] == []


def test_should_carry_the_first_fix_of_a_first_watch_to_layer_2_of_its_stack():
    fresh = watch_state.start_new_watch(None, NEW_WINDOW_START)

    assert watch_state.next_carry_layer(fresh, "207") == 2


@pytest.mark.parametrize(
    "content",
    [
        pytest.param("{not json", id="a file cut off mid-write"),
        pytest.param("", id="an empty file"),
        pytest.param("[1, 2]", id="valid JSON that is not a state object"),
    ],
)
def test_should_fail_the_watch_closed_when_its_state_file_is_unreadable(tmp_path, content):
    watch_state.write_state(tmp_path, WATCH_KEY, build_mid_watch_state())
    state_file = next(tmp_path.iterdir())
    state_file.write_text(content, encoding="utf-8")

    with pytest.raises(watch_state.WatchStateError):
        watch_state.read_state(tmp_path, WATCH_KEY)


def test_should_refuse_a_watch_key_that_is_not_owner_repo_and_number(tmp_path):
    with pytest.raises(watch_state.WatchStateError):
        watch_state.write_state(tmp_path, "../escape", {})


PR_1 = "acme-org/shop-api#201"
PR_2 = "acme-org/shop-api#202"
PR_3 = "acme-org/shop-api#203"
STACK = [PR_1, PR_2, PR_3]


def test_should_allow_a_second_watch_for_the_same_pull_request(tmp_path):
    assert watch_state.start_watch([PR_1], pr_exists=STACK.__contains__)["watching"] == [PR_1]
    watch_state.write_state(tmp_path, PR_1, build_mid_watch_state())

    outcome = watch_state.start_watch([PR_1, PR_2], pr_exists=STACK.__contains__)

    assert outcome == {"watching": [PR_1, PR_2], "refused": {}}


def test_should_allow_a_second_watch_for_another_layer_of_the_stack(tmp_path):
    for pull_request in STACK[:2]:
        watch_state.write_state(tmp_path, pull_request, build_mid_watch_state())

    outcome = watch_state.start_watch([PR_3], pr_exists=STACK.__contains__)

    assert outcome == {"watching": [PR_3], "refused": {}}


def test_should_report_a_missing_pull_request_and_watch_the_existing_pull_request():
    outcome = watch_state.start_watch([PR_1, PR_2], pr_exists=lambda key: key == PR_2)

    assert outcome == {"watching": [PR_2], "refused": {PR_1: "not found"}}


def test_should_refuse_a_state_that_cannot_be_saved_as_json_and_leave_no_file_behind(tmp_path):
    with pytest.raises(TypeError):
        watch_state.write_state(tmp_path, WATCH_KEY, {"reviewed_shas": {"9f3c2a71b0d4"}})

    assert list(tmp_path.iterdir()) == []


COMMENT = "PRRC_205"
REPLY = "PRRC_318"
DRAFT = "Corrigi a instalação em lote e conferi os pacotes instalados."
FIX_HEAD = f"{2:040x}"


def thread_review(*, verified):
    initial = review(1, discovered=(PACKAGES,), remaining=(PACKAGES,))
    correction = review(2, attempted=(PACKAGES,), closed=(PACKAGES,))
    if not verified:
        correction.update(verdict="pending", specialists=[], checks=[], remaining=[PACKAGES], closed=[])
    expected = assignment(correction["revision"])
    for current in (initial, correction):
        current.update(scope=expected["scope"], criteria=expected["criteria"])
    finding = initial["candidates"][0]
    finding.update(ruling_id=PACKAGES, ruling_revision=initial["revision"], ruling_round=1)
    return {"assignment": expected, "rounds": [initial, correction]}


def watch_with_thread_fix(*, verified):
    state = build_mid_watch_state()
    record = thread_review(verified=verified)
    state.update(
        rounds_spent=4,
        reviewed_shas=[record["assignment"]["revision"]],
        previous_poll_ended_at="2026-11-28T12:45:00Z",
        last_push="2026-11-28T12:40:00Z",
        address_retries=1,
        review_progress={
            "record": record,
            "replies": {COMMENT: {
                "draft": DRAFT,
                "delivery": "posted" if verified else "draft",
                "reply_id": REPLY if verified else None,
            }},
        },
    )
    return state


def test_identical_pending_delivery_can_finish_once(tmp_path):
    pending = watch_with_thread_fix(verified=False)
    rounds = pending["review_progress"]["record"]["rounds"]
    rounds.append(deepcopy(rounds[-1]))
    watch_state.write_state(tmp_path, WATCH_KEY, pending)
    saved = watch_state.read_state(tmp_path, WATCH_KEY)
    completed = watch_with_thread_fix(verified=True)

    save_and_assert_accepted(tmp_path, state=completed)
    assert watch_state.write_state(tmp_path, WATCH_KEY, completed, previous=saved) is False
    resumed = watch_state.read_state(tmp_path, WATCH_KEY)
    assert resumed == completed
    outcome = watch_state.review_decision(resumed, expected_assignment=assignment(FIX_HEAD), actual_revision=FIX_HEAD)
    assert outcome.result == "pass"
    assert outcome.round == 2
    assert outcome.closed_ids == (PACKAGES,)


def test_conflicting_pending_deliveries_cannot_replace_the_saved_approach(tmp_path):
    pending = watch_with_thread_fix(verified=False)
    watch_state.write_state(tmp_path, WATCH_KEY, pending)
    competing = deepcopy(pending)
    rounds = competing["review_progress"]["record"]["rounds"]
    rounds.append(deepcopy(rounds[-1]))
    rounds[-1]["repairs"][PACKAGES] = "Rebuild the package index"

    assert_update_refused(folder=tmp_path, saved=pending, proposed=competing)


def test_preserves_review_progress_across_polls_and_restarts_without_changing_the_watch_deadline_or_push_allowance(tmp_path):
    pending = watch_with_thread_fix(verified=False)
    watch_state.write_state(tmp_path, WATCH_KEY, pending)
    poll = watch_state.read_state(tmp_path, WATCH_KEY)
    assert poll == pending
    completed = watch_with_thread_fix(verified=True)
    poll["review_progress"] = completed["review_progress"]
    watch_state.write_state(tmp_path, WATCH_KEY, poll)
    resumed = watch_state.read_state(tmp_path, WATCH_KEY)
    assert resumed == completed

    restarted = watch_state.start_new_watch(resumed, NEW_WINDOW_START)
    assert restarted.get("review_progress") == completed["review_progress"]
    assert restarted["window_start"] == NEW_WINDOW_START
    assert restarted["rounds_spent"] == 0
    assert restarted["reviewed_shas"] == []
    assert restarted.get("address_retries", 0) == 0
    outcome = watch_state.review_decision(restarted, expected_assignment=assignment(FIX_HEAD), actual_revision=FIX_HEAD)
    assert outcome.result == "pass"
    assert outcome.round == 2
    assert outcome.closed_ids == (PACKAGES,)


def test_restart_keeps_the_pending_check_and_draft_after_the_last_allowed_push():
    earlier = watch_with_thread_fix(verified=False)
    restarted = watch_state.start_new_watch(earlier, NEW_WINDOW_START)
    assert restarted.get("review_progress") == earlier["review_progress"]
    outcome = watch_state.review_decision(restarted, expected_assignment=assignment(FIX_HEAD), actual_revision=FIX_HEAD)
    assert outcome.result == "pending"
    assert outcome.round == 2
    assert outcome.open_ids == (PACKAGES,)
    assert not outcome.can_review
    restarted["review_progress"]["replies"][COMMENT]["draft"] = "Revisei a correção."
    assert earlier["review_progress"]["replies"][COMMENT]["draft"] == DRAFT


def test_an_unconfirmed_post_must_be_reconciled_before_the_same_reply_can_be_sent_again(tmp_path):
    uncertain = watch_with_thread_fix(verified=True)
    uncertain["review_progress"]["replies"][COMMENT].update(delivery="uncertain", reply_id=None)
    watch_state.write_state(tmp_path, WATCH_KEY, uncertain)
    resumed = watch_state.start_new_watch(watch_state.read_state(tmp_path, WATCH_KEY), NEW_WINDOW_START)
    assert resumed.get("review_progress") == uncertain["review_progress"]
    resumed["review_progress"]["replies"][COMMENT]["delivery"] = "draft"

    with pytest.raises(watch_state.WatchStateError):
        watch_state.write_state(tmp_path, WATCH_KEY, resumed)
    assert watch_state.read_state(tmp_path, WATCH_KEY) == uncertain


@pytest.mark.parametrize("empty", [False, True])
def test_rejects_a_changed_head_even_before_the_first_round(*, empty):
    state = watch_with_thread_fix(verified=True)
    if empty:
        state["review_progress"].update(record={"assignment": assignment(FIX_HEAD), "rounds": []}, replies={})
    with pytest.raises(watch_state.WatchStateError):
        watch_state.review_decision(state, expected_assignment=assignment(FIX_HEAD), actual_revision="f" * 40)


def test_rejects_a_different_requested_scope_for_the_saved_approval():
    state = watch_with_thread_fix(verified=True)
    expected = dict(assignment(FIX_HEAD), scope="uninstall.sh")
    with pytest.raises(watch_state.WatchStateError):
        watch_state.review_decision(state, expected_assignment=expected, actual_revision=FIX_HEAD)


def test_an_empty_review_has_no_approval():
    state = build_mid_watch_state()
    state["review_progress"] = {"record": {"assignment": assignment(FIX_HEAD), "rounds": []}, "replies": {}}
    outcome = watch_state.review_decision(state, expected_assignment=assignment(FIX_HEAD), actual_revision=FIX_HEAD)
    assert outcome and outcome.result == "pending"
    assert outcome.round == 0


def test_legacy_watch_counters_alone_cannot_prove_approval():
    with pytest.raises(watch_state.WatchStateError):
        watch_state.review_decision(build_mid_watch_state(), expected_assignment=assignment(FIX_HEAD), actual_revision=FIX_HEAD)


def test_build_repair_and_poll_retries_leave_the_review_at_its_pending_check(tmp_path):
    pending = watch_with_thread_fix(verified=False)
    pending["rounds_spent"] = 3
    watch_state.write_state(tmp_path, WATCH_KEY, pending)
    poll = watch_state.read_state(tmp_path, WATCH_KEY)
    poll.update(rounds_spent=4, address_retries=2, previous_poll_ended_at="2026-11-28T12:50:00Z")
    watch_state.write_state(tmp_path, WATCH_KEY, poll)

    restarted = watch_state.start_new_watch(watch_state.read_state(tmp_path, WATCH_KEY), NEW_WINDOW_START)
    assert restarted.get("review_progress") == pending["review_progress"]


def test_rejects_a_different_review_identity_for_the_same_pending_correction(tmp_path):
    pending = watch_with_thread_fix(verified=False)
    watch_state.write_state(tmp_path, WATCH_KEY, pending)
    replacement = watch_with_thread_fix(verified=True)
    record = replacement["review_progress"]["record"]
    record["assignment"]["review_id"] = "install-5"
    for current in record["rounds"]:
        current["review_id"] = "install-5"

    with pytest.raises(watch_state.WatchStateError):
        watch_state.write_state(tmp_path, WATCH_KEY, replacement)
    assert watch_state.read_state(tmp_path, WATCH_KEY) == pending


def test_rejects_a_late_poll_that_would_repeat_a_repair_or_reply(tmp_path):
    watch_state.write_state(tmp_path, WATCH_KEY, watch_with_thread_fix(verified=False))
    stale = watch_state.read_state(tmp_path, WATCH_KEY)
    completed = watch_with_thread_fix(verified=True)
    watch_state.write_state(tmp_path, WATCH_KEY, completed)

    with pytest.raises(watch_state.WatchStateError):
        watch_state.write_state(tmp_path, WATCH_KEY, stale)
    assert watch_state.read_state(tmp_path, WATCH_KEY) == completed


def test_rejects_a_legacy_writer_that_would_erase_a_saved_review(tmp_path):
    watch_state.write_state(tmp_path, WATCH_KEY, build_mid_watch_state())
    completed = watch_with_thread_fix(verified=True)
    watch_state.write_state(tmp_path, WATCH_KEY, completed)
    legacy = deepcopy(completed)
    del legacy["review_progress"]

    with pytest.raises(watch_state.WatchStateError):
        watch_state.write_state(tmp_path, WATCH_KEY, legacy)
    assert watch_state.read_state(tmp_path, WATCH_KEY) == completed


def test_rejects_a_conflicting_reply_receipt_for_the_same_comment(tmp_path):
    completed = watch_with_thread_fix(verified=True)
    watch_state.write_state(tmp_path, WATCH_KEY, completed)
    competing = watch_state.read_state(tmp_path, WATCH_KEY)
    competing["review_progress"]["replies"][COMMENT]["reply_id"] = "PRRC_319"

    with pytest.raises(watch_state.WatchStateError):
        watch_state.write_state(tmp_path, WATCH_KEY, competing)
    assert watch_state.read_state(tmp_path, WATCH_KEY) == completed


def test_rejects_a_saved_review_without_its_record(tmp_path):
    state = watch_with_thread_fix(verified=True)
    del state["review_progress"]["record"]
    state_path = watch_state.get_state_path(tmp_path, WATCH_KEY)
    state_path.write_text(json.dumps(state), encoding="utf-8")
    with pytest.raises(watch_state.WatchStateError):
        watch_state.read_state(tmp_path, WATCH_KEY)


def test_rejects_a_saved_review_without_its_reply_history(tmp_path):
    state = watch_with_thread_fix(verified=True)
    del state["review_progress"]["replies"]
    state_path = watch_state.get_state_path(tmp_path, WATCH_KEY)
    state_path.write_text(json.dumps(state), encoding="utf-8")
    with pytest.raises(watch_state.WatchStateError):
        watch_state.read_state(tmp_path, WATCH_KEY)


def test_rejects_a_stale_review_ruling_before_it_can_replace_saved_work(tmp_path):
    pending = watch_with_thread_fix(verified=False)
    watch_state.write_state(tmp_path, WATCH_KEY, pending)
    completed = watch_with_thread_fix(verified=True)
    record = completed["review_progress"]["record"]
    record["rounds"][0]["candidates"][0]["ruling_revision"] = record["assignment"]["revision"]

    with pytest.raises(watch_state.WatchStateError):
        watch_state.write_state(tmp_path, WATCH_KEY, completed)
    assert watch_state.read_state(tmp_path, WATCH_KEY) == pending


COMPILER = "missing-batch-compiler"
NEXT_POLL = "2026-11-28T12:50:00Z"


def pending_discovery():
    state = watch_with_thread_fix(verified=False)
    state["review_progress"]["record"]["rounds"][-1]["candidates"] = [{
        "id": COMPILER, "category": "requirement", "aliases": [],
        "evidence": "Batch setup skips the compiler on a clean runner",
    }]
    return state


def ruling_for_compiler(ruling):
    return {
        "ruling": ruling, "ruling_id": COMPILER, "ruling_revision": FIX_HEAD, "ruling_round": 2,
        "reason": "Checked the compiler path on a second clean runner",
    }


def saved_decision(folder, *, index):
    head = f"{index:040x}"
    resumed = watch_state.read_state(folder, WATCH_KEY)
    return watch_state.review_decision(resumed, expected_assignment=assignment(head), actual_revision=head)


def save_and_assert_accepted(folder, *, state):
    rejection = None
    try:
        watch_state.write_state(folder, WATCH_KEY, state)
    except watch_state.WatchStateError as error:
        rejection = str(error)
    assert rejection is None, f"Watch rejected a valid update for {WATCH_KEY}: {rejection}"


NEXT_COMMENT = "PRRC_319"
NEXT_ASSIGNMENT = dict(assignment(FIX_HEAD), review_id="install-5", scope=f"install.sh comment {NEXT_COMMENT}")


def assign_comment(*, state, expected=NEXT_ASSIGNMENT):
    updated = deepcopy(state)
    progress = updated["review_progress"]
    progress.setdefault("completed_records", []).append(progress["record"])
    current = review(1)
    current.update(review_id=expected["review_id"], revision=expected["revision"], scope=expected["scope"],
                   criteria=expected["criteria"], verdict="pending", specialists=[], checks=[])
    progress["record"] = {"assignment": deepcopy(expected), "rounds": [current]}
    progress["replies"][NEXT_COMMENT] = {"draft": "Conferi a instalação local.", "delivery": "draft", "reply_id": None}
    return updated


@pytest.mark.parametrize("expected", [
    pytest.param(NEXT_ASSIGNMENT, id="new comment on the same commit"),
    pytest.param(dict(assignment(f"{3:040x}"), review_id="install-5"), id="same scope on a new commit"),
])
def test_a_new_assignment_after_approval_keeps_the_previous_review_and_receipt_across_restart(tmp_path, expected):
    approved = watch_with_thread_fix(verified=True)
    watch_state.write_state(tmp_path, WATCH_KEY, approved)
    updated = assign_comment(state=watch_state.read_state(tmp_path, WATCH_KEY), expected=expected)
    save_and_assert_accepted(tmp_path, state=updated)
    assert watch_state.read_state(tmp_path, WATCH_KEY) == updated

    restarted = watch_state.start_new_watch(watch_state.read_state(tmp_path, WATCH_KEY), NEW_WINDOW_START)
    save_and_assert_accepted(tmp_path, state=restarted)
    resumed = watch_state.read_state(tmp_path, WATCH_KEY)
    progress = resumed["review_progress"]
    assert progress["completed_records"] == [approved["review_progress"]["record"]]
    assert progress["replies"] == updated["review_progress"]["replies"]
    outcome = watch_state.review_decision(resumed, expected_assignment=expected, actual_revision=expected["revision"])
    assert outcome.result == "pending"
    assert outcome.round == 1
    assert outcome.closed_ids == ()
    with pytest.raises(watch_state.WatchStateError):
        watch_state.review_decision(resumed, expected_assignment=assignment(FIX_HEAD), actual_revision=FIX_HEAD)


def test_only_one_competing_comment_can_succeed_the_same_approval_and_retrying_it_is_harmless(tmp_path):
    watch_state.write_state(tmp_path, WATCH_KEY, watch_with_thread_fix(verified=True))
    ready = Barrier(2, timeout=5)

    def submit(expected):
        updated = assign_comment(state=watch_state.read_state(tmp_path, WATCH_KEY), expected=expected)
        ready.wait()
        try:
            watch_state.write_state(tmp_path, WATCH_KEY, updated)
        except watch_state.WatchStateError as error:
            return str(error)
        return updated

    competitor = dict(NEXT_ASSIGNMENT, review_id="install-6", scope="install.sh comment PRRC_320")
    with ThreadPoolExecutor(max_workers=2) as writers:
        results = list(writers.map(submit, [NEXT_ASSIGNMENT, competitor]))
    winners = [state for state in results if isinstance(state, dict)]
    assert len(winners) == 1, results
    assert watch_state.read_state(tmp_path, WATCH_KEY) == winners[0]
    save_and_assert_accepted(tmp_path, state=winners[0])
    assert watch_state.read_state(tmp_path, WATCH_KEY) == winners[0]


def assert_update_refused(*, folder, saved, proposed):
    with pytest.raises(watch_state.WatchStateError):
        watch_state.write_state(folder, WATCH_KEY, proposed)
    assert watch_state.read_state(folder, WATCH_KEY) == saved


@pytest.mark.parametrize("expected", [
    pytest.param(dict(NEXT_ASSIGNMENT, review_id=assignment()["review_id"]), id="same identity for a new comment"),
    pytest.param(dict(assignment(FIX_HEAD), review_id="install-5"), id="new identity for the same assignment"),
])
def test_a_replayed_assignment_cannot_obtain_another_review_allowance(tmp_path, expected):
    approved = watch_with_thread_fix(verified=True)
    watch_state.write_state(tmp_path, WATCH_KEY, approved)
    assert_update_refused(folder=tmp_path, saved=approved, proposed=assign_comment(state=approved, expected=expected))


@pytest.mark.parametrize("change", [
    pytest.param({"completed_records": []}, id="approval omitted"),
    pytest.param({"completed_records": [thread_review(verified=False)]}, id="approval replaced"),
    pytest.param({"replies": {}}, id="missing receipt"),
])
def test_changing_assignments_requires_the_saved_approval_and_reply_receipt(tmp_path, change):
    approved = watch_with_thread_fix(verified=True)
    watch_state.write_state(tmp_path, WATCH_KEY, approved)
    updated = assign_comment(state=approved)
    updated["review_progress"].update(change)
    assert_update_refused(folder=tmp_path, saved=approved, proposed=updated)


def test_an_earlier_notification_cannot_displace_a_pending_comment_after_restart(tmp_path):
    approved = watch_with_thread_fix(verified=True)
    pending = assign_comment(state=approved)
    save_and_assert_accepted(tmp_path, state=pending)
    resumed = watch_state.start_new_watch(watch_state.read_state(tmp_path, WATCH_KEY), NEW_WINDOW_START)
    save_and_assert_accepted(tmp_path, state=resumed)
    stale = watch_state.start_new_watch(approved, NEW_WINDOW_START)
    assert_update_refused(folder=tmp_path, saved=resumed, proposed=stale)
    replay = assign_comment(state=resumed, expected=assignment(FIX_HEAD))
    assert_update_refused(folder=tmp_path, saved=resumed, proposed=replay)


def test_later_polls_cannot_erase_or_rewrite_an_earlier_approval(tmp_path):
    pending = assign_comment(state=watch_with_thread_fix(verified=True))
    save_and_assert_accepted(tmp_path, state=pending)
    erased = deepcopy(pending)
    del erased["review_progress"]["completed_records"]
    assert_update_refused(folder=tmp_path, saved=pending, proposed=erased)
    rewritten = deepcopy(pending)
    earlier = rewritten["review_progress"]["completed_records"][0]
    earlier["rounds"][0]["candidates"][0]["reason"] = "Different evidence for the same ruling"
    assert_update_refused(folder=tmp_path, saved=pending, proposed=rewritten)


def failed_review(round_count):
    expected = assignment(f"{round_count:040x}")
    rounds = thread_review(verified=True)["rounds"][:1]
    for index in range(2, round_count + 1):
        current = review(index, remaining=(PACKAGES,))
        current.update(scope=expected["scope"], criteria=expected["criteria"])
        rounds.append(current)
    return {"assignment": expected, "rounds": rounds}


def approval_without_check():
    record = thread_review(verified=True)
    record["rounds"][-1]["checks"] = []
    return record


@pytest.mark.parametrize("record, result", [
    pytest.param(thread_review(verified=False), "pending", id="pending correction"),
    pytest.param(failed_review(2), "fail", id="failed correction"),
    pytest.param(failed_review(4), "blocked", id="round limit reached"),
    pytest.param(approval_without_check(), "blocked", id="passing verdict missing a check"),
])
def test_only_a_verified_approval_can_give_way_to_another_assignment(tmp_path, record, result):
    state = watch_with_thread_fix(verified=False)
    state["review_progress"]["record"] = record
    watch_state.write_state(tmp_path, WATCH_KEY, state)
    assert saved_decision(tmp_path, index=len(record["rounds"])).result == result
    assert_update_refused(folder=tmp_path, saved=state, proposed=assign_comment(state=state))


def approval_with_stale_ruling():
    record = thread_review(verified=True)
    record["rounds"][0]["candidates"][0]["ruling_revision"] = FIX_HEAD
    return record


def watch_after_second_approval():
    state = assign_comment(state=watch_with_thread_fix(verified=True))
    current = state["review_progress"]["record"]["rounds"][0]
    passed = review(1)
    for result in passed["specialists"] + passed["checks"]:
        result["revision"] = FIX_HEAD
    current.update(verdict="pass", specialists=passed["specialists"], checks=passed["checks"])
    return state


def test_another_approval_extends_the_ordered_history_without_reviving_an_older_identity(tmp_path):
    approved = watch_after_second_approval()
    save_and_assert_accepted(tmp_path, state=approved)
    replay = assign_comment(state=approved, expected=assignment(FIX_HEAD))
    assert_update_refused(folder=tmp_path, saved=approved, proposed=replay)
    third = dict(NEXT_ASSIGNMENT, review_id="install-6", scope="install.sh comment PRRC_320")
    updated = assign_comment(state=approved, expected=third)
    save_and_assert_accepted(tmp_path, state=updated)
    resumed = watch_state.read_state(tmp_path, WATCH_KEY)
    assert resumed["review_progress"]["completed_records"] == [
        thread_review(verified=True), approved["review_progress"]["record"],
    ]
    reordered = deepcopy(resumed)
    reordered["review_progress"]["completed_records"].reverse()
    assert_update_refused(folder=tmp_path, saved=resumed, proposed=reordered)


@pytest.mark.parametrize("history", [
    pytest.param([thread_review(verified=False)], id="pending correction"),
    pytest.param([failed_review(2)], id="failed correction"),
    pytest.param([failed_review(8)], id="exhausted review"),
    pytest.param([approval_without_check()], id="missing check"),
    pytest.param([approval_with_stale_ruling()], id="stale ruling"),
    pytest.param([thread_review(verified=True)] * 2, id="duplicate approval"),
    pytest.param(None, id="invalid list"),
])
def test_corrupt_review_history_blocks_both_reload_and_a_direct_approval(tmp_path, history):
    state = watch_after_second_approval()
    state["review_progress"]["completed_records"] = history
    watch_state.get_state_path(tmp_path, WATCH_KEY).write_text(json.dumps(state), encoding="utf-8")
    with pytest.raises(watch_state.WatchStateError):
        watch_state.read_state(tmp_path, WATCH_KEY)
    with pytest.raises(watch_state.WatchStateError):
        watch_state.review_decision(state, expected_assignment=NEXT_ASSIGNMENT, actual_revision=FIX_HEAD)


@pytest.mark.parametrize("include_verdict", [False, True], ids=["ruling alone", "ruling with verdict"])
def test_first_ruling_keeps_the_saved_discovery_in_the_same_round(tmp_path, *, include_verdict):
    watch_state.write_state(tmp_path, WATCH_KEY, pending_discovery())
    assert COMPILER in saved_decision(tmp_path, index=2).pending_work
    updated = watch_state.read_state(tmp_path, WATCH_KEY)
    current = updated["review_progress"]["record"]["rounds"][-1]
    current["candidates"][0].update(ruling_for_compiler("confirmed"))
    if include_verdict:
        completed = thread_review(verified=True)["rounds"][-1]
        current.update(verdict="fail", closed=[PACKAGES], remaining=[COMPILER],
                       specialists=completed["specialists"], checks=completed["checks"])
        current["specialists"][0].update(outcome="fail", evidence="pytest installed but compiler missing")

    save_and_assert_accepted(tmp_path, state=updated)

    assert watch_state.read_state(tmp_path, WATCH_KEY) == updated
    outcome = saved_decision(tmp_path, index=2)
    assert outcome.round == 2
    if include_verdict:
        assert outcome.result == "fail"
        assert outcome.closed_ids == (PACKAGES,)
        assert outcome.actions == {COMPILER: "repair"}
    else:
        assert outcome.result == "pending"
        assert COMPILER not in outcome.pending_work
        assert outcome.actions == {}


def test_only_one_competing_ruling_survives_and_retrying_it_preserves_the_result(tmp_path):
    watch_state.write_state(tmp_path, WATCH_KEY, pending_discovery())
    ready = Barrier(2, timeout=5)

    def deliver(ruling):
        state = watch_state.read_state(tmp_path, WATCH_KEY)
        state["review_progress"]["record"]["rounds"][-1]["candidates"][0].update(ruling_for_compiler(ruling))
        ready.wait()
        try:
            watch_state.write_state(tmp_path, WATCH_KEY, state)
        except watch_state.WatchStateError:
            return None
        return state

    with ThreadPoolExecutor(max_workers=2) as writers:
        deliveries = list(writers.map(deliver, ["confirmed", "rejected"]))

    winners = [state for state in deliveries if state is not None]
    assert len(winners) == 1
    assert watch_state.read_state(tmp_path, WATCH_KEY) == winners[0]
    watch_state.write_state(tmp_path, WATCH_KEY, winners[0])
    assert watch_state.read_state(tmp_path, WATCH_KEY) == winners[0]


@pytest.mark.parametrize("change", [
    pytest.param({"evidence": "Compiler missing only inside Docker"}, id="changed evidence"),
    pytest.param({"ruling_revision": "f" * 40}, id="different revision"),
    pytest.param({"ruling_round": 1}, id="different round"),
    pytest.param({"ruling_id": PACKAGES}, id="different defect"),
])
def test_first_ruling_cannot_change_the_saved_finding_or_its_binding(tmp_path, change):
    discovery = pending_discovery()
    watch_state.write_state(tmp_path, WATCH_KEY, discovery)
    updated = watch_state.read_state(tmp_path, WATCH_KEY)
    finding = updated["review_progress"]["record"]["rounds"][-1]["candidates"][0]
    finding.update(ruling_for_compiler("confirmed"))
    finding.update(change)
    with pytest.raises(watch_state.WatchStateError):
        watch_state.write_state(tmp_path, WATCH_KEY, updated)
    assert watch_state.read_state(tmp_path, WATCH_KEY) == discovery


def watch_after_stalls(count):
    state = watch_with_thread_fix(verified=False)
    record = state["review_progress"]["record"]
    rounds = record["rounds"]
    expected = assignment(f"{count + 1:040x}")
    record["assignment"] = expected
    rounds[1:] = []
    for index in range(2, count + 2):
        failed = review(index, attempted=(PACKAGES,), remaining=(PACKAGES,))
        failed.update(scope=expected["scope"], criteria=expected["criteria"])
        rounds.append(failed)
    if count == 2:
        rounds[1]["challenges"] = [dict(challenge("accepted"), round=2)]
        rounds[2]["repairs"][PACKAGES] = challenge("accepted")["revised_approach"]
    return state


@pytest.mark.parametrize("approve", [False, True], ids=["reservation", "reservation-and-approval"])
def test_watch_rejects_a_fabricated_repair_reservation_and_preserves_the_failed_review(tmp_path, approve):
    saved = watch_after_stalls(2)
    watch_state.write_state(tmp_path, WATCH_KEY, saved)
    proposed = deepcopy(saved)
    record = proposed["review_progress"]["record"]
    stalled = record["rounds"][-1]
    cause = "The subprocess loses the private index setting"
    trace = "The child process opens only the public index"
    approach = "Propagate the package index to the install subprocess"
    stalled["recoveries"] = [dict(
        recovery("open"), round=3, attempts=2, revision=stalled["revision"], investigator="install-tracer",
        cause=cause, causal_evidence=trace, approach=approach, authorized=True, repair_reserved=True,
        confirmation=dict(name="index-auditor", revision=stalled["revision"], cause=cause, evidence=trace),
    )]
    if approve:
        closed = review(4, attempted=(PACKAGES,), closed=(PACKAGES,))
        closed.update(scope=stalled["scope"], criteria=stalled["criteria"])
        closed["repairs"][PACKAGES] = approach
        record["rounds"].append(closed)
        record["assignment"]["revision"] = closed["revision"]
    rejection = None
    try:
        watch_state.write_state(tmp_path, WATCH_KEY, proposed)
    except watch_state.WatchStateError as error:
        rejection = str(error)
    assert rejection, "Watch accepted a reservation without a saved investigation"
    assert watch_state.read_state(tmp_path, WATCH_KEY) == saved
    assert saved_decision(tmp_path, index=3).open_ids == (PACKAGES,)


@pytest.mark.parametrize("stalls, field, receipt, expected_actions", [
    pytest.param(1, "challenges", dict(challenge("accepted"), round=2), ("challenge", "repair"), id="reassessment"),
    pytest.param(2, "recoveries", dict(recovery("open"), round=3, attempts=2), ("recovery", "recovery"), id="recovery"),
])
def test_late_evidence_preserves_the_failed_round_and_attempts(tmp_path, stalls, field, receipt, expected_actions):
    before, after = expected_actions
    watch_state.write_state(tmp_path, WATCH_KEY, watch_after_stalls(stalls))
    index = stalls + 1
    assert saved_decision(tmp_path, index=index).actions == {PACKAGES: before}
    updated = watch_state.read_state(tmp_path, WATCH_KEY)
    updated["review_progress"]["record"]["rounds"][-1][field].append(receipt)
    save_and_assert_accepted(tmp_path, state=updated)

    assert watch_state.read_state(tmp_path, WATCH_KEY) == updated
    outcome = saved_decision(tmp_path, index=index)
    assert outcome.round == index
    assert outcome.stalls == {PACKAGES: stalls}
    assert outcome.actions == {PACKAGES: after}


@pytest.mark.parametrize("field, change", [
    ("challenges", {"decision": "rejected"}),
    ("recoveries", {"evidence": "Different installation trace"}),
    ("checks", {"evidence": "Unrelated test output"}),
])
def test_late_delivery_cannot_rewrite_previous_decisions_or_checks(tmp_path, field, change):
    saved = watch_after_stalls(2)
    saved["review_progress"]["record"]["rounds"][-1]["recoveries"] = [dict(recovery("open"), round=3, attempts=2)]
    watch_state.write_state(tmp_path, WATCH_KEY, saved)
    competing = watch_state.read_state(tmp_path, WATCH_KEY)
    rounds = competing["review_progress"]["record"]["rounds"]
    current = rounds[1] if field == "challenges" else rounds[-1]
    current[field][0].update(change)
    with pytest.raises(watch_state.WatchStateError):
        watch_state.write_state(tmp_path, WATCH_KEY, competing)
    assert watch_state.read_state(tmp_path, WATCH_KEY) == saved


def test_a_later_successful_read_resets_only_consecutive_address_errors(tmp_path):
    pending = watch_with_thread_fix(verified=False)
    watch_state.write_state(tmp_path, WATCH_KEY, pending)
    poll = watch_state.read_state(tmp_path, WATCH_KEY)
    poll.update(previous_poll_ended_at=NEXT_POLL, address_retries=0)
    save_and_assert_accepted(tmp_path, state=poll)
    assert watch_state.read_state(tmp_path, WATCH_KEY) == dict(pending, previous_poll_ended_at=NEXT_POLL, address_retries=0)
    resumed = watch_state.start_new_watch(watch_state.read_state(tmp_path, WATCH_KEY), NEW_WINDOW_START)
    watch_state.write_state(tmp_path, WATCH_KEY, resumed)
    assert saved_decision(tmp_path, index=2).result == "pending"
    assert watch_state.read_state(tmp_path, WATCH_KEY)["review_progress"] == pending["review_progress"]


@pytest.mark.parametrize("update", [
    pytest.param({}, id="same poll"),
    pytest.param({"previous_poll_ended_at": "2026-11-28T12:41:00Z"}, id="older poll"),
    pytest.param({"previous_poll_ended_at": NEXT_POLL, "address_retries": 1}, id="partial decrease"),
    pytest.param({"previous_poll_ended_at": NEXT_POLL, "rounds_spent": 3}, id="restored push allowance"),
    pytest.param({"previous_poll_ended_at": NEXT_POLL, "last_push": "2026-11-28T12:30:00Z"}, id="earlier push"),
])
def test_a_retry_reset_requires_a_later_poll_and_preserved_push_history(tmp_path, update):
    failed = dict(watch_with_thread_fix(verified=False), address_retries=2)
    watch_state.write_state(tmp_path, WATCH_KEY, failed)
    poll = watch_state.read_state(tmp_path, WATCH_KEY)
    poll["address_retries"] = 0
    poll.update(update)
    with pytest.raises(watch_state.WatchStateError):
        watch_state.write_state(tmp_path, WATCH_KEY, poll)
    assert watch_state.read_state(tmp_path, WATCH_KEY) == failed


def test_a_new_window_cannot_discard_the_pending_review_after_one_stall(tmp_path):
    failed = watch_after_stalls(1)
    watch_state.write_state(tmp_path, WATCH_KEY, failed)
    restart = watch_state.start_new_watch(watch_state.read_state(tmp_path, WATCH_KEY), NEW_WINDOW_START)
    fresh = dict(assignment(FIX_HEAD), review_id="install-5")
    restart["review_progress"]["record"] = {"assignment": fresh, "rounds": []}
    with pytest.raises(watch_state.WatchStateError):
        watch_state.write_state(tmp_path, WATCH_KEY, restart)
    assert watch_state.read_state(tmp_path, WATCH_KEY) == failed
    assert saved_decision(tmp_path, index=2).actions == {PACKAGES: "challenge"}


def test_a_pending_round_cannot_lose_its_saved_ruling(tmp_path):
    ruled = pending_discovery()
    ruled["review_progress"]["record"]["rounds"][-1]["candidates"][0].update(ruling_for_compiler("confirmed"))
    watch_state.write_state(tmp_path, WATCH_KEY, ruled)
    with pytest.raises(watch_state.WatchStateError):
        watch_state.write_state(tmp_path, WATCH_KEY, pending_discovery())
    assert watch_state.read_state(tmp_path, WATCH_KEY) == ruled


@pytest.mark.parametrize("replacement", [
    pytest.param([], id="deleted check"),
    pytest.param([dict(review(2)["checks"][0], outcome="fail")], id="reversed outcome"),
])
def test_recording_a_ruling_cannot_erase_or_replace_a_passed_check(tmp_path, *, replacement):
    saved = pending_discovery()
    saved["review_progress"]["record"]["rounds"][-1]["checks"] = review(2)["checks"]
    watch_state.write_state(tmp_path, WATCH_KEY, saved)
    proposed = deepcopy(saved)
    current = proposed["review_progress"]["record"]["rounds"][-1]
    current["candidates"][0].update(ruling_for_compiler("confirmed"))
    current["checks"] = replacement
    assert_update_refused(folder=tmp_path, saved=saved, proposed=proposed)


def test_recording_a_ruling_can_complete_a_pending_check(tmp_path):
    saved = pending_discovery()
    check = review(2)["checks"][0]
    saved["review_progress"]["record"]["rounds"][-1]["checks"] = [
        dict(check, outcome="pending", evidence="pytest running"),
    ]
    watch_state.write_state(tmp_path, WATCH_KEY, saved)
    proposed = watch_state.read_state(tmp_path, WATCH_KEY)
    current = proposed["review_progress"]["record"]["rounds"][-1]
    current["candidates"][0].update(ruling_for_compiler("confirmed"))
    current["checks"] = [check]
    save_and_assert_accepted(tmp_path, state=proposed)
    assert watch_state.read_state(tmp_path, WATCH_KEY) == proposed


def pending_receipt(field):
    if field == "challenges":
        state = watch_after_stalls(1)
        receipt = dict(challenge("pending"), round=2, decision_reason="Waiting for a second trace")
    else:
        state = watch_after_stalls(2)
        receipt = dict(recovery("pending"), round=3, attempts=2)
    state["review_progress"]["record"]["rounds"][-1][field] = [receipt]
    return state


@pytest.mark.parametrize("field, resolution, action", [
    pytest.param("challenges", {"decision": "accepted", "decision_reason": "Reproduced the early exit",
                               "revised_diagnosis": "Batch mode returns before dependency setup",
                               "revised_approach": "Move batch exit after dependency setup"}, "repair", id="accepted"),
    pytest.param("challenges", {"decision": "rejected", "decision_reason": "Batch mode runs setup"}, "challenge",
                 id="rejected"),
    pytest.param("recoveries", {"status": "open"}, "recovery", id="open recovery"),
])
def test_resolving_pending_evidence_preserves_the_failed_round_across_restart(tmp_path, *, field, resolution, action):
    pending = pending_receipt(field)
    watch_state.write_state(tmp_path, WATCH_KEY, pending)
    updated = watch_state.read_state(tmp_path, WATCH_KEY)
    record = updated["review_progress"]["record"]
    record["rounds"][-1][field][0].update(resolution)
    save_and_assert_accepted(tmp_path, state=updated)
    restart = watch_state.start_new_watch(watch_state.read_state(tmp_path, WATCH_KEY), NEW_WINDOW_START)
    save_and_assert_accepted(tmp_path, state=restart)
    assert watch_state.read_state(tmp_path, WATCH_KEY)["review_progress"] == updated["review_progress"]
    index = len(record["rounds"])
    decision = saved_decision(tmp_path, index=index)
    assert decision.result == "fail"
    assert decision.round == index
    assert decision.stalls == {PACKAGES: index - 1}
    assert decision.actions == {PACKAGES: action}
    assert decision.open_ids == (PACKAGES,)
    assert_update_refused(folder=tmp_path, saved=restart, proposed=watch_state.start_new_watch(pending, NEW_WINDOW_START))


def test_opening_recovery_must_preserve_the_accepted_challenge_and_failed_repairs(tmp_path):
    saved = pending_receipt("recoveries")
    watch_state.write_state(tmp_path, WATCH_KEY, saved)
    proposed = watch_state.read_state(tmp_path, WATCH_KEY)
    rounds = proposed["review_progress"]["record"]["rounds"]
    rounds[-1]["recoveries"][0]["status"] = "open"
    rounds[-2]["challenges"][0]["decision_reason"] = "Different trace"
    assert_update_refused(folder=tmp_path, saved=saved, proposed=proposed)
    rounds[-2]["challenges"][0] = dict(challenge("accepted"), round=2)
    rounds[-1]["repairs"][PACKAGES] = "Another approach"
    assert_update_refused(folder=tmp_path, saved=saved, proposed=proposed)


@pytest.mark.parametrize("field, change", [
    ("challenges", {"id": COMPILER}),
    ("challenges", {"round": 1}),
    ("challenges", {"reason": "A different failure"}),
    ("challenges", {"prior_diagnosis": "Different starting point"}),
    ("recoveries", {"attempts": 1}),
    ("recoveries", {"evidence": "A different trace"}),
    ("recoveries", {"reason": "A different failure"}),
])
def test_a_resolution_cannot_replace_the_saved_request(tmp_path, *, field, change):
    saved = pending_receipt(field)
    watch_state.write_state(tmp_path, WATCH_KEY, saved)
    updated = watch_state.read_state(tmp_path, WATCH_KEY)
    receipt = updated["review_progress"]["record"]["rounds"][-1][field][0]
    receipt.update({"decision": "accepted"} if field == "challenges" else {"status": "open"})
    receipt.update(change)
    assert_update_refused(folder=tmp_path, saved=saved, proposed=updated)
    updated["review_progress"]["record"]["rounds"][-1][field].clear()
    assert_update_refused(folder=tmp_path, saved=saved, proposed=updated)


def approved_draft():
    state = watch_with_thread_fix(verified=True)
    state["review_progress"]["replies"][COMMENT].update(delivery="draft", reply_id=None)
    return state


def change_reply(state, **change):
    updated = deepcopy(state)
    updated["review_progress"]["replies"][COMMENT].update(change)
    return updated


def save_against_snapshot(folder, *, previous, proposed):
    try:
        return watch_state.write_state(folder, WATCH_KEY, proposed, previous=previous)
    except TypeError as error:
        if "unexpected keyword argument 'previous'" in str(error):
            pytest.fail(f"Cannot claim a reply against its saved snapshot: {error}")
        raise


@pytest.mark.parametrize("retry", [False, True], ids=["initial send", "retry after reconciliation"])
def test_only_one_of_two_concurrent_writers_can_send_the_same_reply(tmp_path, *, retry):
    saved = approved_draft()
    if retry:
        saved = change_reply(saved, delivery="uncertain")
    watch_state.write_state(tmp_path, WATCH_KEY, saved)
    ready = Barrier(2, timeout=5)
    sends = []

    def claim_and_send(_):
        snapshot = watch_state.read_state(tmp_path, WATCH_KEY)
        proposed = change_reply(snapshot, delivery="uncertain", retries=int(retry))
        ready.wait()
        claimed = save_against_snapshot(tmp_path, previous=snapshot, proposed=proposed)
        if claimed is True:
            sends.append((COMMENT, proposed["review_progress"]["replies"][COMMENT]["draft"]))
        return claimed

    with ThreadPoolExecutor(max_workers=2) as senders:
        results = list(senders.map(claim_and_send, range(2)))
    assert sends == [(COMMENT, DRAFT)]
    assert results.count(True) == results.count(False) == 1
    claimed = change_reply(saved, delivery="uncertain", retries=int(retry))
    assert watch_state.read_state(tmp_path, WATCH_KEY) == claimed
    assert save_against_snapshot(tmp_path, previous=saved, proposed=claimed) is False
    assert save_against_snapshot(tmp_path, previous=claimed, proposed=claimed) is False


def test_a_changed_poll_invalidates_a_send_even_when_the_saved_draft_matches(tmp_path):
    previous = approved_draft()
    watch_state.write_state(tmp_path, WATCH_KEY, previous)
    later = dict(previous, reviewed_shas=[FIX_HEAD, "3" * 40])
    watch_state.write_state(tmp_path, WATCH_KEY, later)
    proposed = change_reply(previous, delivery="uncertain")
    with pytest.raises(watch_state.WatchStateError):
        save_against_snapshot(tmp_path, previous=previous, proposed=proposed)
    assert watch_state.read_state(tmp_path, WATCH_KEY) == later


def test_an_unversioned_save_cannot_authorize_a_send_even_after_a_restart(tmp_path):
    draft = approved_draft()
    watch_state.write_state(tmp_path, WATCH_KEY, draft)
    uncertain = change_reply(draft, delivery="uncertain")
    assert not watch_state.write_state(tmp_path, WATCH_KEY, uncertain)
    restart = watch_state.start_new_watch(watch_state.read_state(tmp_path, WATCH_KEY), NEW_WINDOW_START)
    assert not watch_state.write_state(tmp_path, WATCH_KEY, restart)
    assert save_against_snapshot(tmp_path, previous=restart, proposed=restart) is False
    retry = change_reply(restart, retries=1)
    assert save_against_snapshot(tmp_path, previous=restart, proposed=retry) is True
    posted = change_reply(retry, delivery="posted", reply_id=REPLY)
    assert save_against_snapshot(tmp_path, previous=retry, proposed=posted) is True
    assert_update_refused(folder=tmp_path, saved=posted, proposed=change_reply(posted, retries=0))


@pytest.mark.parametrize("before, change", [
    pytest.param({}, {"draft": "Outro texto."}, id="swapped draft"),
    pytest.param({}, {"retries": 1}, id="first send spends a retry"),
    pytest.param({"delivery": "uncertain"}, {"draft": "Outro texto.", "retries": 1}, id="different retry body"),
    pytest.param({"delivery": "uncertain", "retries": 1}, {"retries": 0}, id="refund"),
    pytest.param({"delivery": "uncertain", "retries": 1}, {}, id="refund by omission"),
    pytest.param({"delivery": "uncertain", "retries": 1}, {"retries": 2}, id="second retry"),
])
def test_a_reply_claim_preserves_the_exact_draft_and_the_spent_retry(tmp_path, *, before, change):
    saved = change_reply(approved_draft(), **before)
    watch_state.write_state(tmp_path, WATCH_KEY, saved)
    proposed = change_reply(saved, delivery="uncertain", **change)
    if not change:
        del proposed["review_progress"]["replies"][COMMENT]["retries"]
    assert_update_refused(folder=tmp_path, saved=saved, proposed=proposed)
    with pytest.raises(watch_state.WatchStateError):
        save_against_snapshot(tmp_path, previous=saved, proposed=proposed)
    assert watch_state.read_state(tmp_path, WATCH_KEY) == saved


@pytest.mark.parametrize("delivery,reply_id", [
    pytest.param("posted", "   ", id="posted without a receipt"),
    pytest.param("uncertain", REPLY, id="uncertain with a receipt"),
])
def test_inconsistent_reply_receipts_block_both_save_and_reload(tmp_path, *, delivery, reply_id):
    corrupt = change_reply(approved_draft(), delivery=delivery, reply_id=reply_id)
    with pytest.raises(watch_state.WatchStateError):
        watch_state.write_state(tmp_path, WATCH_KEY, corrupt)
    watch_state.get_state_path(tmp_path, WATCH_KEY).write_text(json.dumps(corrupt), encoding="utf-8")
    with pytest.raises(watch_state.WatchStateError):
        watch_state.read_state(tmp_path, WATCH_KEY)


@pytest.mark.parametrize("count", [-1, 2, True, 1.0, "1", None])
def test_a_corrupt_retry_count_blocks_both_save_and_reload(tmp_path, *, count):
    corrupt = change_reply(approved_draft(), delivery="uncertain", retries=count)
    with pytest.raises(watch_state.WatchStateError):
        watch_state.write_state(tmp_path, WATCH_KEY, corrupt)
    watch_state.get_state_path(tmp_path, WATCH_KEY).write_text(json.dumps(corrupt), encoding="utf-8")
    with pytest.raises(watch_state.WatchStateError):
        watch_state.read_state(tmp_path, WATCH_KEY)


EXHAUSTED_HEAD = f"{4:040x}"
INDEPENDENT = dict(NEXT_ASSIGNMENT, revision=EXHAUSTED_HEAD)


def watch_with_verified_package_fix(*, reassessed=False):
    state = watch_after_stalls(2)
    _, second, third = state["review_progress"]["record"]["rounds"]
    if not reassessed:
        second["challenges"].clear()
    third.update(closed=[PACKAGES], remaining=[MERGE])
    third["candidates"] = review(3, discovered=(MERGE,))["candidates"]
    third["candidates"][0].update(category="regression", ruling_id=MERGE, ruling_revision=third["revision"], ruling_round=3)
    third["specialists"][0]["evidence"] = "Packages installed, interrupted merge lost the previous head"
    return state


def resume_package_fix(folder, *, state):
    path = watch_state.get_state_path(folder, WATCH_KEY)
    path.write_text(json.dumps(state), encoding="utf-8")
    return watch_state.read_state(folder, WATCH_KEY)


def test_restart_keeps_the_verified_package_fix_and_leaves_one_review_for_the_merge_regression(tmp_path):
    resume_package_fix(tmp_path, state=watch_with_verified_package_fix())
    decision = saved_decision(tmp_path, index=3)
    assert decision.closed_ids == (PACKAGES,)
    assert decision.open_ids == (MERGE,)
    assert decision.actions == {MERGE: "repair"}
    assert decision.round == 3
    assert decision.can_review


def test_a_merge_repair_that_stalled_during_a_saved_package_fix_needs_reassessment(tmp_path):
    state = watch_with_verified_package_fix()
    _, second, third = state["review_progress"]["record"]["rounds"]
    second["candidates"] = third["candidates"]
    third["candidates"] = []
    second["candidates"][0].update(ruling_revision=second["revision"], ruling_round=2)
    second["remaining"].append(MERGE)
    third["attempted"].append(MERGE)
    third["repairs"][MERGE] = "Persist the previous head before merging"
    resume_package_fix(tmp_path, state=state)
    decision = saved_decision(tmp_path, index=3)
    assert decision.actions == {MERGE: "challenge"}
    assert decision.closed_ids == (PACKAGES,)


@pytest.mark.parametrize("prior", ["first write", "after first stall"])
def test_a_new_package_fix_with_a_merge_regression_still_needs_reassessment(tmp_path, *, prior):
    saved = None
    if prior == "after first stall":
        saved = watch_after_stalls(1)
        watch_state.write_state(tmp_path, WATCH_KEY, saved)
    rejection = None
    try:
        watch_state.write_state(tmp_path, WATCH_KEY, watch_with_verified_package_fix())
    except watch_state.WatchStateError as error:
        rejection = str(error)
    assert rejection, "Watch accepted a new package fix without reassessing the stalled repair"
    assert watch_state.read_state(tmp_path, WATCH_KEY) == saved


def test_a_reassessed_package_fix_can_be_saved_with_a_merge_regression(tmp_path):
    state = watch_with_verified_package_fix(reassessed=True)
    save_and_assert_accepted(tmp_path, state=state)
    decision = saved_decision(tmp_path, index=3)
    assert decision.closed_ids == (PACKAGES,)
    assert decision.actions == {MERGE: "repair"}


def review_merge_after_saved_fix(*, folder, verified):
    resumed = resume_package_fix(folder, state=watch_with_verified_package_fix())
    record = resumed["review_progress"]["record"]
    final = review(4, attempted=(MERGE,), closed=(MERGE,) if verified else (), remaining=() if verified else (MERGE,))
    final.update(scope=record["assignment"]["scope"], criteria=record["assignment"]["criteria"])
    record["assignment"]["revision"] = final["revision"]
    record["rounds"].append(final)
    save_and_assert_accepted(folder, state=resumed)
    return watch_state.read_state(folder, WATCH_KEY)


def test_the_last_review_can_verify_the_merge_fix_after_a_saved_package_fix(tmp_path):
    review_merge_after_saved_fix(folder=tmp_path, verified=True)
    decision = saved_decision(tmp_path, index=4)
    assert decision.result == "pass"
    assert set(decision.closed_ids) == {PACKAGES, MERGE}
    assert decision.open_ids == ()
    assert not decision.can_review


def test_the_last_failed_merge_review_keeps_the_saved_package_fix_closed_at_the_limit(tmp_path):
    review_merge_after_saved_fix(folder=tmp_path, verified=False)
    decision = saved_decision(tmp_path, index=4)
    assert decision.result == "blocked"
    assert decision.open_ids == (MERGE,)
    assert decision.closed_ids == (PACKAGES,)
    assert not decision.can_review


def test_an_unresolved_merge_after_a_saved_package_fix_allows_an_independent_comment_at_the_limit(tmp_path):
    held = review_merge_after_saved_fix(folder=tmp_path, verified=False)
    save_and_assert_accepted(tmp_path, state=assign_after_hold(held))
    resumed = watch_state.read_state(tmp_path, WATCH_KEY)
    assert resumed["review_progress"]["held_records"] == [held["review_progress"]["record"]]
    assert resumed["review_progress"]["record"]["assignment"] == INDEPENDENT


def assign_after_hold(state, *, expected=INDEPENDENT):
    updated = assign_comment(state=state, expected=expected)
    progress = updated["review_progress"]
    progress.setdefault("held_records", []).append(progress["completed_records"].pop())
    if not progress["completed_records"]:
        del progress["completed_records"]
    return updated


def exhausted_watch():
    saved = watch_with_thread_fix(verified=False)
    saved["review_progress"]["record"] = failed_review(4)
    return saved


def former_package_reassessment(*, verified=True):
    state = watch_with_verified_package_fix()
    record = state["review_progress"]["record"]
    third = record["rounds"][-1]
    accepted = dict(challenge("accepted"), round=3)
    third.update(closed=[], remaining=[PACKAGES, MERGE], challenges=[accepted])
    third["specialists"][0]["evidence"] = "Reproduced package omission and interrupted merge"
    third["repairs"][PACKAGES] = "Provision missing dependencies before restart"
    final = review(4, attempted=(PACKAGES,), closed=(PACKAGES,) if verified else (),
                   remaining=(MERGE,) if verified else (PACKAGES, MERGE))
    final["repairs"][PACKAGES] = accepted["revised_approach"]
    final.update(scope=record["assignment"]["scope"], criteria=record["assignment"]["criteria"])
    record["rounds"].append(final)
    record["assignment"]["revision"] = final["revision"]
    return state


@pytest.mark.parametrize("verified", [True, False], ids=["package fix verified", "third stall"])
def test_an_independent_comment_can_start_after_the_former_second_stall_reassessment_at_the_limit(tmp_path, *, verified):
    state = former_package_reassessment(verified=verified)
    saved = resume_package_fix(tmp_path, state=state)
    save_and_assert_accepted(tmp_path, state=assign_after_hold(saved))
    resumed = watch_state.read_state(tmp_path, WATCH_KEY)
    decision = watch_state.review_decision(resumed, expected_assignment=INDEPENDENT, actual_revision=EXHAUSTED_HEAD)
    assert decision.result == "pending"
    assert decision.round == 1
    assert resumed["review_progress"]["held_records"] == [saved["review_progress"]["record"]]


@pytest.mark.parametrize("verified", [True, False], ids=["package fix verified", "third stall"])
def test_the_former_reassessment_keeps_the_four_review_limit_and_only_unresolved_defects(tmp_path, *, verified):
    resume_package_fix(tmp_path, state=former_package_reassessment(verified=verified))
    decision = saved_decision(tmp_path, index=4)
    assert decision.open_ids == ((MERGE,) if verified else (PACKAGES, MERGE))
    assert decision.closed_ids == ((PACKAGES,) if verified else ())
    assert decision.stalls == {PACKAGES: 0 if verified else 3, MERGE: 0}
    assert decision.result == "blocked"
    assert decision.round == 4
    assert not decision.can_review
    assert decision.actions == {}


def test_a_new_review_cannot_wait_for_two_package_stalls_before_reassessment(tmp_path):
    with pytest.raises(watch_state.WatchStateError):
        watch_state.write_state(tmp_path, WATCH_KEY, former_package_reassessment())
    assert watch_state.read_state(tmp_path, WATCH_KEY) is None


@pytest.mark.parametrize("problem", ["missing reassessment", "different repair", "missing final check"])
def test_an_unsupported_package_fix_cannot_be_held_to_start_an_independent_comment(tmp_path, *, problem):
    state = former_package_reassessment()
    _, _, third, final = state["review_progress"]["record"]["rounds"]
    if problem == "missing reassessment":
        third["challenges"].clear()
    elif problem == "different repair":
        final["repairs"][PACKAGES] = "Retry the original package installation"
    else:
        final["checks"].clear()
    resumed = resume_package_fix(tmp_path, state=state)
    assert_update_refused(folder=tmp_path, saved=resumed, proposed=assign_after_hold(resumed))


@pytest.mark.parametrize("spent", [4, 5, 7])
@pytest.mark.parametrize("verdict", ["fail", "pass"])
def test_exhausted_review_cannot_append_a_failure_or_approval_after_restart(tmp_path, spent, verdict):
    saved = watch_with_thread_fix(verified=False)
    saved["review_progress"]["record"] = failed_review(spent)
    path = watch_state.get_state_path(tmp_path, WATCH_KEY)
    path.write_text(json.dumps(saved), encoding="utf-8")
    resumed = watch_state.read_state(tmp_path, WATCH_KEY)
    proposed = deepcopy(resumed)
    record = failed_review(spent + 1)
    if verdict == "pass":
        final = review(spent + 1, attempted=(PACKAGES,), closed=(PACKAGES,))
        final.update(scope=record["assignment"]["scope"], criteria=record["assignment"]["criteria"])
        record["rounds"][-1] = final
    proposed["review_progress"]["record"] = record
    assert_update_refused(folder=tmp_path, saved=resumed, proposed=proposed)


@pytest.mark.parametrize("index", [5, 6, 7, 8])
def test_a_saved_verified_approval_survives_restart_after_the_allowance_changes(tmp_path, index):
    saved = watch_with_thread_fix(verified=True)
    record = failed_review(index)
    final = review(index, attempted=(PACKAGES,), closed=(PACKAGES,))
    final.update(scope=record["assignment"]["scope"], criteria=record["assignment"]["criteria"])
    record["rounds"][-1] = final
    saved["review_progress"]["record"] = record
    path = watch_state.get_state_path(tmp_path, WATCH_KEY)
    path.write_text(json.dumps(saved), encoding="utf-8")
    assert saved_decision(tmp_path, index=index).result == "pass"
    restart = watch_state.start_new_watch(watch_state.read_state(tmp_path, WATCH_KEY), NEW_WINDOW_START)
    save_and_assert_accepted(tmp_path, state=restart)
    assert watch_state.read_state(tmp_path, WATCH_KEY)["review_progress"]["record"] == record


@pytest.fixture(params=[
    pytest.param({"checks": []}, id="missing timeout check"),
    pytest.param({"specialists": []}, id="missing focused specialist"),
    pytest.param({"check_outcome": "fail"}, id="failed check"),
    pytest.param({"specialist_outcome": "pending"}, id="pending specialist"),
    pytest.param({"specialist_outcome": "blocked"}, id="blocked specialist"),
    pytest.param({"verdict": "blocked"}, id="blocked verdict with passing results"),
    pytest.param({"verdict": "pending"}, id="pending verdict with passing results"),
    pytest.param({"verdict": "pending", "unruled": True}, id="pending candidate ruling"),
    pytest.param({"reviewer": PACKAGES, "specialists": []}, id="missing specialist named after an open defect"),
])
def incomplete_final_review(request):
    state = exhausted_watch()
    record = state["review_progress"]["record"]
    current = record["rounds"][-1]
    changes = request.param.copy()
    reviewer = changes.pop("reviewer", "focused")
    record["assignment"].update(reviewers=[reviewer], checks=["timeout"])
    for assessment in record["rounds"]:
        assessment["specialists"][0]["name"] = reviewer
        assessment["checks"][0]["name"] = "timeout"
    if changes.pop("unruled", False):
        discovery = pending_discovery()["review_progress"]["record"]
        current["candidates"] = discovery["rounds"][-1]["candidates"]
    current["checks"][0]["outcome"] = changes.pop("check_outcome", "pass")
    current["specialists"][0]["outcome"] = changes.pop("specialist_outcome", "pass")
    current.update(changes)
    return state


@pytest.fixture(params=["ordinary repair", "former reassessment"])
def final_package_attempt(request):
    if request.param == "former reassessment":
        return former_package_reassessment(verified=False)
    state = exhausted_watch()
    final = state["review_progress"]["record"]["rounds"][-1]
    final.update(attempted=[PACKAGES], repairs={PACKAGES: "Install dependencies at restart"})
    return state


def record_failed_package_check(entry):
    entry["checks"][0].update(outcome="fail", finding_ids=[PACKAGES], evidence="Reproduced package omission")


def test_an_explained_failed_final_check_prevents_switching_comments(tmp_path, final_package_attempt):
    record_failed_package_check(final_package_attempt["review_progress"]["record"]["rounds"][-1])
    snapshot = resume_package_fix(tmp_path, state=final_package_attempt)
    assert_versioned_hold_refused(tmp_path, snapshot=snapshot)


def test_restart_rejects_a_held_review_with_an_explained_failed_final_check(tmp_path, final_package_attempt):
    record_failed_package_check(final_package_attempt["review_progress"]["record"]["rounds"][-1])
    assert_held_restart_refused(tmp_path, state=final_package_attempt)


def test_passing_final_checks_allow_a_new_comment_after_an_explained_failure(tmp_path, final_package_attempt):
    record_failed_package_check(final_package_attempt["review_progress"]["record"]["rounds"][0])
    snapshot = resume_package_fix(tmp_path, state=final_package_attempt)
    proposed = assign_after_hold(snapshot)
    assert watch_state.write_state(tmp_path, WATCH_KEY, proposed, previous=snapshot)
    assert watch_state.read_state(tmp_path, WATCH_KEY) == proposed


@pytest.mark.parametrize("stalls,action", [(0, "repair"), (1, "challenge")])
def test_an_explained_failed_package_check_allows_repair_or_reassessment(tmp_path, *, stalls, action):
    state = watch_after_stalls(stalls)
    record_failed_package_check(state["review_progress"]["record"]["rounds"][-1])
    save_and_assert_accepted(tmp_path, state=state)
    assert saved_decision(tmp_path, index=stalls + 1).actions == {PACKAGES: action}


def test_a_versioned_hold_preserves_the_active_review_when_round_four_is_incomplete(tmp_path, incomplete_final_review):
    watch_state.write_state(tmp_path, WATCH_KEY, incomplete_final_review)
    snapshot = watch_state.read_state(tmp_path, WATCH_KEY)
    assert_versioned_hold_refused(tmp_path, snapshot=snapshot)


def assert_versioned_hold_refused(folder, *, snapshot):
    path = watch_state.get_state_path(folder, WATCH_KEY)
    original = path.read_bytes()
    proposed = assign_after_hold(snapshot)
    rejection = None
    try:
        watch_state.write_state(folder, WATCH_KEY, proposed, previous=snapshot)
    except watch_state.WatchStateError as error:
        rejection = error
    assert path.read_bytes() == original
    assert type(rejection) is watch_state.WatchStateError


def test_restart_rejects_a_held_review_with_an_incomplete_fourth_round(tmp_path, incomplete_final_review):
    assert_held_restart_refused(tmp_path, state=incomplete_final_review)


def assert_held_restart_refused(folder, *, state):
    held = assign_after_hold(state)
    path = watch_state.get_state_path(folder, WATCH_KEY)
    path.write_text(json.dumps(held), encoding="utf-8")
    resumed = None
    rejection = None
    try:
        resumed = watch_state.read_state(folder, WATCH_KEY)
    except watch_state.WatchStateError as error:
        rejection = error
    assert resumed != held
    assert type(rejection) is watch_state.WatchStateError


def test_an_independent_comment_can_start_after_exhaustion_without_approving_the_blocked_fix(tmp_path):
    exhausted = exhausted_watch()
    watch_state.write_state(tmp_path, WATCH_KEY, exhausted)
    blocked = saved_decision(tmp_path, index=4)
    assert blocked.result == "blocked"
    assert blocked.open_ids == (PACKAGES,)
    assert not blocked.can_review
    pending = assign_after_hold(watch_state.read_state(tmp_path, WATCH_KEY))
    save_and_assert_accepted(tmp_path, state=pending)
    assert watch_state.read_state(tmp_path, WATCH_KEY) == pending
    restart = watch_state.start_new_watch(watch_state.read_state(tmp_path, WATCH_KEY), NEW_WINDOW_START)
    save_and_assert_accepted(tmp_path, state=restart)
    resumed = watch_state.read_state(tmp_path, WATCH_KEY)
    assert resumed["review_progress"]["held_records"] == [exhausted["review_progress"]["record"]]
    assert resumed["review_progress"].get("completed_records", []) == []
    assert resumed["review_progress"]["replies"] == pending["review_progress"]["replies"]
    outcome = watch_state.review_decision(resumed, expected_assignment=INDEPENDENT, actual_revision=EXHAUSTED_HEAD)
    assert outcome.result == "pending"
    assert outcome.round == 1
    assert outcome.closed_ids == ()
    with pytest.raises(watch_state.WatchStateError):
        watch_state.review_decision(resumed, expected_assignment=assignment(EXHAUSTED_HEAD), actual_revision=EXHAUSTED_HEAD)


@pytest.mark.parametrize("record", [
    pytest.param(thread_review(verified=False), id="pending correction"),
    pytest.param(failed_review(3), id="one more round available"),
    pytest.param(approval_without_check(), id="incomplete approval"),
    pytest.param(thread_review(verified=True), id="verified approval"),
])
def test_only_an_exhausted_unresolved_review_can_be_held(tmp_path, *, record):
    state = watch_with_thread_fix(verified=False)
    state["review_progress"]["record"] = record
    watch_state.write_state(tmp_path, WATCH_KEY, state)
    expected = dict(INDEPENDENT, revision=record["assignment"]["revision"])
    assert_update_refused(folder=tmp_path, saved=state, proposed=assign_after_hold(state, expected=expected))


@pytest.mark.parametrize("expected", [
    pytest.param(dict(INDEPENDENT, scope=assignment()["scope"]), id="same scope and head"),
    pytest.param(dict(INDEPENDENT, review_id=assignment()["review_id"]), id="same review identity"),
    pytest.param(NEXT_ASSIGNMENT, id="different head"),
])
def test_holding_an_exhausted_review_requires_an_independent_assignment_at_the_same_head(tmp_path, *, expected):
    saved = exhausted_watch()
    watch_state.write_state(tmp_path, WATCH_KEY, saved)
    assert_update_refused(folder=tmp_path, saved=saved, proposed=assign_after_hold(saved, expected=expected))


def test_a_hold_cannot_restore_watch_allowances_or_replace_evidence(tmp_path):
    saved = exhausted_watch()
    watch_state.write_state(tmp_path, WATCH_KEY, saved)
    pending = assign_after_hold(saved)
    assert_update_refused(folder=tmp_path, saved=saved, proposed=dict(pending, rounds_spent=0))
    rewritten = deepcopy(pending)
    rewritten["review_progress"]["held_records"][0]["rounds"][0]["candidates"][0]["reason"] = "Another trace"
    assert_update_refused(folder=tmp_path, saved=saved, proposed=rewritten)
    completed = deepcopy(pending)
    current = completed["review_progress"]["record"]["rounds"][0]
    passed = review(1)
    for result in passed["specialists"] + passed["checks"]:
        result["revision"] = EXHAUSTED_HEAD
    current.update(verdict="pass", specialists=passed["specialists"], checks=passed["checks"])
    assert_update_refused(folder=tmp_path, saved=saved, proposed=completed)


def test_later_polls_cannot_drop_or_edit_the_held_review(tmp_path):
    previous = watch_with_thread_fix(verified=False)
    previous["review_progress"]["record"] = failed_review(8)
    saved = assign_after_hold(previous, expected=dict(INDEPENDENT, revision=f"{8:040x}"))
    watch_state.get_state_path(tmp_path, WATCH_KEY).write_text(json.dumps(saved), encoding="utf-8")
    lost = deepcopy(saved)
    del lost["review_progress"]["held_records"]
    assert_update_refused(folder=tmp_path, saved=saved, proposed=lost)
    rewritten = deepcopy(saved)
    rewritten["review_progress"]["held_records"][0]["rounds"][0]["candidates"][0]["reason"] = "Other evidence"
    assert_update_refused(folder=tmp_path, saved=saved, proposed=rewritten)


@pytest.mark.parametrize("expected", [
    pytest.param(dict(INDEPENDENT, scope=assignment()["scope"]), id="held scope and head"),
    pytest.param(dict(INDEPENDENT, review_id=assignment()["review_id"]), id="held identity"),
])
def test_a_reload_cannot_give_a_held_assignment_another_allowance(tmp_path, *, expected):
    replay = assign_after_hold(exhausted_watch(), expected=expected)
    watch_state.get_state_path(tmp_path, WATCH_KEY).write_text(json.dumps(replay), encoding="utf-8")
    with pytest.raises(watch_state.WatchStateError):
        watch_state.read_state(tmp_path, WATCH_KEY)
    with pytest.raises(watch_state.WatchStateError):
        watch_state.review_decision(replay, expected_assignment=expected, actual_revision=EXHAUSTED_HEAD)


@pytest.mark.parametrize("history", [
    pytest.param([failed_review(3)], id="still reviewable"),
    pytest.param([thread_review(verified=True)], id="approval"),
    pytest.param([failed_review(4)] * 2, id="duplicate held assignment"),
    pytest.param(None, id="invalid list"),
])
def test_corrupt_held_reviews_block_reload_and_direct_decisions(tmp_path, *, history):
    saved = assign_after_hold(exhausted_watch())
    saved["review_progress"]["held_records"] = history
    watch_state.get_state_path(tmp_path, WATCH_KEY).write_text(json.dumps(saved), encoding="utf-8")
    with pytest.raises(watch_state.WatchStateError):
        watch_state.read_state(tmp_path, WATCH_KEY)
    with pytest.raises(watch_state.WatchStateError):
        watch_state.review_decision(saved, expected_assignment=INDEPENDENT, actual_revision=EXHAUSTED_HEAD)

"""Tests for scripts/watch_state.py, the store keeping one
JSON state file per watched pull request, so a watch
survives a turn end or a compaction.

Each test runs against a throwaway folder under tmp_path.

Usage:
  ./run-tests.py <this file>
"""

import importlib.util
import os
import subprocess
import sys
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parent.parent / "watch_state.py"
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


SESSION_A = "session-a1f3"
SESSION_B = "session-b72c"
PR_1 = "acme-org/shop-api#201"
PR_2 = "acme-org/shop-api#202"
PR_3 = "acme-org/shop-api#203"
LAYER_1 = "acme-org/shop-api#301"
LAYER_2 = "acme-org/shop-api#302"
LAYER_3 = "acme-org/shop-api#303"
STACK = [LAYER_1, LAYER_2, LAYER_3]


def everyone_alive(owner):
    return True


def only_alive(*session_ids):
    return lambda owner: owner["session_id"] in session_ids


def test_should_watch_only_the_new_pr_and_report_the_one_a_live_watch_covers_as_already_watched(tmp_path):
    watch_state.start_watch(tmp_path, SESSION_A, [PR_1], everyone_alive)

    outcome = watch_state.start_watch(tmp_path, SESSION_B, [PR_1, PR_2], everyone_alive)

    assert outcome["watching"] == [PR_2]
    assert outcome["refused"] == {PR_1: "already watched"}


def test_should_let_a_later_watch_take_the_prs_of_a_watch_whose_session_closed(tmp_path):
    watch_state.start_watch(tmp_path, SESSION_A, [PR_1], everyone_alive)

    outcome = watch_state.start_watch(tmp_path, SESSION_B, [PR_1], only_alive(SESSION_B))

    assert outcome["watching"] == [PR_1]
    assert outcome["refused"] == {}


def test_should_leave_exactly_one_watch_on_a_pr_when_two_starts_race_for_it(tmp_path):
    barrier = threading.Barrier(2)
    outcomes = {}

    def start(session_id):
        barrier.wait()
        outcomes[session_id] = watch_state.start_watch(
            tmp_path, session_id, [PR_3], everyone_alive
        )

    threads = [threading.Thread(target=start, args=(s,)) for s in (SESSION_A, SESSION_B)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    winners = [s for s, outcome in outcomes.items() if outcome["watching"] == [PR_3]]
    losers = [s for s, outcome in outcomes.items() if outcome["refused"] == {PR_3: "already watched"}]
    assert len(winners) == 1
    assert len(losers) == 1


def test_should_report_a_pr_that_is_not_found_and_leave_it_unwatched_and_unlocked(tmp_path):
    outcome = watch_state.start_watch(
        tmp_path, SESSION_A, [PR_1, PR_2], everyone_alive,
        find_pr=lambda key: [] if key == PR_2 else None,
    )

    assert outcome["watching"] == [PR_2]
    assert outcome["refused"] == {PR_1: "not found"}
    assert watch_state.start_watch(tmp_path, SESSION_B, [PR_1], everyone_alive)["watching"] == [PR_1]


def test_should_refuse_a_stack_layer_when_another_layer_of_its_stack_is_held_by_a_live_watch(tmp_path):
    watch_state.start_watch(tmp_path, SESSION_A, [LAYER_1, LAYER_2], everyone_alive)

    outcome = watch_state.start_watch(
        tmp_path, SESSION_B, [LAYER_3], everyone_alive, find_pr=lambda key: STACK
    )

    assert outcome["watching"] == []
    assert outcome["refused"] == {LAYER_3: "already watched"}


def test_should_let_one_watch_take_several_layers_of_the_same_stack(tmp_path):
    outcome = watch_state.start_watch(
        tmp_path, SESSION_A, [LAYER_1, LAYER_2], everyone_alive, find_pr=lambda key: STACK
    )

    assert outcome["watching"] == [LAYER_1, LAYER_2]


# One python3 call that takes the lock and exits, as the skill's
# start step does while the watch itself keeps polling.
ONE_SHOT_START = """
import importlib.util, sys
spec = importlib.util.spec_from_file_location("watch_state", sys.argv[1])
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
module.start_watch(sys.argv[2], sys.argv[3], [sys.argv[4]])
"""
WATCH_STARTED_AT = datetime(2026, 11, 28, 9, 0, tzinfo=timezone.utc)


def set_clock(monkeypatch, moment):
    monkeypatch.setattr(watch_state, "get_current_time", lambda: moment)


def test_should_keep_refusing_a_second_session_after_the_python_call_that_started_the_first_watch_has_exited(tmp_path):
    subprocess.run(
        [sys.executable, "-I", "-c", ONE_SHOT_START, str(SCRIPT), str(tmp_path), SESSION_A, PR_1],
        check=True,
    )

    outcome = watch_state.start_watch(tmp_path, SESSION_B, [PR_1])

    assert outcome["watching"] == []
    assert outcome["refused"] == {PR_1: "already watched"}


def test_should_keep_refusing_a_second_session_until_the_4_hour_window_and_45_min_poll_wait_of_the_first_watch_ended(tmp_path, monkeypatch):
    set_clock(monkeypatch, WATCH_STARTED_AT)
    watch_state.start_watch(tmp_path, SESSION_A, [PR_1])

    set_clock(monkeypatch, WATCH_STARTED_AT + timedelta(hours=4, minutes=44))
    outcome = watch_state.start_watch(tmp_path, SESSION_B, [PR_1])

    assert outcome["refused"] == {PR_1: "already watched"}


def test_should_let_a_later_watch_take_a_pr_once_the_window_of_the_watch_holding_it_ended(tmp_path, monkeypatch):
    set_clock(monkeypatch, WATCH_STARTED_AT)
    watch_state.start_watch(tmp_path, SESSION_A, [PR_1])

    set_clock(monkeypatch, WATCH_STARTED_AT + timedelta(hours=4, minutes=46))
    outcome = watch_state.start_watch(tmp_path, SESSION_B, [PR_1])

    assert outcome["watching"] == [PR_1]


def test_should_let_another_session_take_a_pr_the_moment_its_watch_stops(tmp_path, monkeypatch):
    set_clock(monkeypatch, WATCH_STARTED_AT)
    watch_state.start_watch(tmp_path, SESSION_A, [PR_1])

    watch_state.release_watch(tmp_path, SESSION_A, [PR_1])

    outcome = watch_state.start_watch(tmp_path, SESSION_B, [PR_1])
    assert outcome["watching"] == [PR_1]


def test_should_keep_the_lock_of_a_watch_when_another_session_releases_the_same_pr(tmp_path, monkeypatch):
    set_clock(monkeypatch, WATCH_STARTED_AT)
    watch_state.start_watch(tmp_path, SESSION_A, [PR_1])

    watch_state.release_watch(tmp_path, SESSION_B, [PR_1])

    outcome = watch_state.start_watch(tmp_path, SESSION_B, [PR_1])
    assert outcome["refused"] == {PR_1: "already watched"}


def test_should_count_a_lock_owner_alive_only_while_its_process_runs():
    finished = subprocess.Popen([sys.executable, "-c", ""])
    finished.wait()

    assert watch_state.is_process_running({"pid": os.getpid()}) is True
    assert watch_state.is_process_running({"pid": finished.pid}) is False
    assert watch_state.is_process_running({}) is False


def test_should_let_a_session_start_again_on_a_pr_whose_lock_it_already_holds(tmp_path, monkeypatch):
    set_clock(monkeypatch, WATCH_STARTED_AT)
    watch_state.start_watch(tmp_path, SESSION_A, [PR_1])

    outcome = watch_state.start_watch(tmp_path, SESSION_A, [PR_1])

    assert outcome == {"watching": [PR_1], "refused": {}}


def test_should_refuse_a_state_that_cannot_be_saved_as_json_and_leave_no_file_behind(tmp_path):
    with pytest.raises(TypeError):
        watch_state.write_state(tmp_path, WATCH_KEY, {"reviewed_shas": {"9f3c2a71b0d4"}})

    assert list(tmp_path.iterdir()) == []





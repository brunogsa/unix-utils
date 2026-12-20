"""Tests for scripts/watch_state.py, the store keeping one
JSON state file per watched pull request, so a watch
survives a turn end or a compaction.

Each test runs against a throwaway folder under tmp_path.

Usage:
  ./run-tests.py <this file>
"""

import importlib.util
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





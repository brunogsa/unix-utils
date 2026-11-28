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
        "reruns_spent": 1,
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



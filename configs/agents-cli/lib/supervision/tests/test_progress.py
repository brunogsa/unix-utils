import json
from pathlib import Path
import subprocess
import sys

import pytest


SCRIPT = Path(__file__).resolve().parents[3] / "skills/implement/scripts/implement-loop-state.py"
COMMAND = [sys.executable, "-I", str(SCRIPT), "--progress"]
MAC = "macOS rehearsal"
CLEAR = {"advice": "clear", "incident": None, "triggers": []}


def event(seconds, kind, **details):
    return {"active_seconds": seconds, "kind": kind, **details}


def replay(events, *, outcome=MAC, holds=()):
    history = {"outcome": outcome, "holds": holds, "events": events}
    result = subprocess.run(COMMAND, input=json.dumps(history), capture_output=True, text=True, timeout=10)
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout)


def test_requests_a_reader_before_the_third_macos_run_despite_a_new_error_commit_and_worker():
    events = [
        event(0, "launched", worker="Ana", commit="4ac04b4"),
        event(520, "checkpoint", error="worker opened an unpinned file"),
        event(1677, "launched", worker="Leo", commit="7fab93d7"),
        event(1681, "verified", evidence="worker uses the pinned file"),
        event(2153, "checkpoint", error="collection timed out"),
        event(2209, "before_launch"),
    ]
    assert replay(events) == {
        "outcome": MAC, "advice": "request_reader", "incident": 6, "triggers": ["third_launch"],
    }


def test_verified_progress_keeps_the_34_minute_12_second_run_clear():
    events = [
        event(0, "verified", evidence="fixture collected"),
        event(1056, "checkpoint"),
        event(1369, "verified", evidence="failure reproduced"),
        event(1529, "checkpoint"),
        event(1663, "verified", evidence="cause confirmed"),
        event(1722, "verified", evidence="repair verified"),
        event(1793, "checkpoint"),
        event(2052, "checkpoint"),
    ]
    assert replay(events) == {"outcome": MAC, **CLEAR}


def test_proposed_runs_only_count_when_started():
    events = [
        event(0, "before_launch"), event(1, "launched"),
        event(2, "before_launch"), event(3, "before_launch"), event(4, "before_launch"),
    ]
    assert replay(events) == {"outcome": MAC, **CLEAR}


def test_other_outcomes_keep_their_own_launch_count():
    events = [event(0, "launched"), event(10, "launched"), event(20, "before_launch")]
    assert replay(events) == {
        "outcome": MAC, "advice": "request_reader", "incident": 3, "triggers": ["third_launch"],
    }
    assert replay([event(0, "before_launch")], outcome="Linux rehearsal") == {
        "outcome": "Linux rehearsal", **CLEAR,
    }


def test_paused_time_does_not_push_1799_active_seconds_over_the_limit():
    events = [event(0, "checkpoint"), event(1799, "checkpoint"), event(1799, "checkpoint")]
    assert replay(events, holds=["paused"]) == {"outcome": MAC, **CLEAR, "advice": "hold"}
    assert replay(events) == {"outcome": MAC, **CLEAR}


@pytest.mark.parametrize("seconds", [1800, 1860])
def test_requests_a_reader_at_the_first_checkpoint_after_30_active_minutes_without_progress(seconds):
    events = [event(0, "launched"), event(1799, "checkpoint"), event(seconds, "checkpoint")]
    assert replay(events) == {
        "outcome": MAC, "advice": "request_reader", "incident": 3, "triggers": ["elapsed"],
    }


def test_repeating_earlier_evidence_does_not_restart_the_clock():
    events = [
        event(0, "verified", evidence="fixture collected"),
        event(100, "verified", evidence="timeout reproduced"),
        event(1700, "verified", evidence="fixture collected"),
        event(1900, "checkpoint"),
    ]
    assert replay(events) == {
        "outcome": MAC, "advice": "request_reader", "incident": 4, "triggers": ["elapsed"],
    }


@pytest.fixture
def simultaneous():
    return [
        event(0, "launched"), event(60, "launched"),
        event(1799, "checkpoint"), event(1800, "before_launch"),
    ]


def test_simultaneous_warnings_share_one_incident_even_after_replay(simultaneous):
    expected = {
        "outcome": MAC, "advice": "request_reader", "incident": 4, "triggers": ["third_launch", "elapsed"],
    }
    assert replay(simultaneous) == expected
    assert replay(simultaneous) == expected
    assert replay([*simultaneous, event(1860, "checkpoint")]) == expected


def test_new_progress_and_handoffs_keep_waiting_for_the_requested_diagnosis(simultaneous):
    events = [
        *simultaneous, event(1801, "reader_requested"), event(1920, "checkpoint"),
        event(1950, "verified", evidence="timeout reproduced"),
    ]
    expected = {
        "outcome": MAC, "advice": "await_diagnosis", "incident": 4, "triggers": ["third_launch", "elapsed"],
    }
    assert replay(events[:-1]) == expected
    assert replay(events) == expected


def test_checked_diagnosis_restarts_the_run_count_and_clock_for_the_next_incident(simultaneous):
    events = [
        *simultaneous, event(1801, "reader_requested"),
        event(2000, "resolved", evidence="confirmed worker timeout against trace"),
        event(2001, "before_launch"), event(3799, "checkpoint"),
    ]
    assert replay(events) == {"outcome": MAC, **CLEAR}
    assert replay([*events, event(3800, "checkpoint")]) == {
        "outcome": MAC, "advice": "request_reader", "incident": 9, "triggers": ["elapsed"],
    }


@pytest.mark.parametrize("hold", ["paused", "unauthorized", "question", "policy_stop", "attempt_cap"])
def test_existing_stops_take_precedence_until_released_without_losing_the_warning(hold):
    events = [event(0, "checkpoint"), event(1800, "checkpoint")]
    incident = {"outcome": MAC, "incident": 2, "triggers": ["elapsed"]}
    assert replay(events, holds=[hold]) == {**incident, "advice": "hold"}
    assert replay(events) == {**incident, "advice": "request_reader"}


@pytest.mark.parametrize("events", [
    pytest.param([], id="empty history"),
    pytest.param([event(-1, "checkpoint")], id="negative clock"),
    pytest.param([event(1, "checkpoint")], id="missing time zero"),
    pytest.param([event(0, "checkpoint"), event(True, "checkpoint")], id="boolean clock"),
    pytest.param([event(0, "checkpoint"), event(5, "checkpoint"), event(4, "checkpoint")], id="clock rewind"),
    pytest.param([event(0, "verified", evidence=" ")], id="blank evidence"),
    pytest.param([event(0, "verified")], id="missing evidence"),
    pytest.param([event(0, "unknown")], id="unknown event"),
    pytest.param([event(0, "reader_requested")], id="reader without warning"),
    pytest.param([
        event(0, "checkpoint"), event(1800, "checkpoint"), event(1801, "resolved", evidence="checked trace"),
    ], id="skipped reader"),
    pytest.param([
        event(0, "verified", evidence="trace"), event(1800, "checkpoint"),
        event(1801, "reader_requested"), event(1802, "resolved", evidence="trace"),
    ], id="reused diagnosis evidence"),
])
def test_rejects_invalid_history_without_giving_advice(events):
    history = {"outcome": MAC, "holds": [], "events": events}
    assert_rejected(json.dumps(history))


@pytest.mark.parametrize("history", [
    pytest.param({"outcome": MAC, "events": [event(0, "checkpoint")]}, id="missing holds"),
    pytest.param({"outcome": MAC, "holds": [" "], "events": [event(0, "checkpoint")]}, id="blank hold"),
    pytest.param({"outcome": " ", "holds": [], "events": [event(0, "checkpoint")]}, id="blank outcome"),
])
def test_rejects_incomplete_outcome_or_stop_information(history):
    assert_rejected(json.dumps(history))


def assert_rejected(raw):
    result = subprocess.run(COMMAND, input=raw, capture_output=True, text=True, timeout=10)
    assert result.returncode == 1
    assert result.stderr.strip()
    assert result.stdout == ""


def test_help_explains_how_to_check_progress_without_a_history():
    result = subprocess.run([*COMMAND, "--help"], input="", capture_output=True, text=True, timeout=10)
    assert result.returncode == 0
    assert "--progress" in result.stdout
    assert "stdin" in result.stdout

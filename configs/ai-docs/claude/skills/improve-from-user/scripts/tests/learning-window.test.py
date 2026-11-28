"""Tests for the batch window the batch run of
/improve-from-user reads before it proposes anything.

Every store is a fixture under pytest's tmp_path, filled
through learning_store.append_record with the record shape the
capture writes for an escaped comment.

Usage:
  ./run-tests.py <this file>
"""

import importlib
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

SKILL_SCRIPTS = Path(__file__).resolve().parent.parent
SHARED_SCRIPTS = SKILL_SCRIPTS.parents[3] / "scripts"
sys.path.insert(0, str(SHARED_SCRIPTS))
sys.path.insert(0, str(SKILL_SCRIPTS))
learning_store = importlib.import_module("learning_store")
learning_window = importlib.import_module("learning_window")

NOW = datetime(2026, 12, 2, 9, 30, tzinfo=timezone.utc)
PR_URL = "https://github.com/acme/orders/pull/412"


def append(folder, number, captured, **extra):
    record = {
        "proof_key": [f"gh:acme/orders:{number}", 1],
        "comment": f"comment {number}", "pr_url": PR_URL,
        "merged_sha": "9f2c1ab7",
        "captured_at": f"{captured:%Y-%m-%dT%H:%M:%SZ}", **extra}
    learning_store.append_record(folder, record, now=captured)


def test_should_report_their_count_and_leave_them_queued_when_improve_from_user_last_3_weeks_runs_over_a_store_holding_learnings_from_5_weeks_ago(
        tmp_path):
    for number in range(4):
        append(tmp_path, number, NOW - timedelta(weeks=5))
    for number in range(4, 10):
        append(tmp_path, number, NOW - timedelta(weeks=1))

    window = learning_window.read_window(tmp_path, weeks=3, now=NOW)

    assert len(window["outside_window"]) == 4
    assert all(not each["outcome"] for each in window["outside_window"])
    assert len(window["queued"]) == 6


def test_should_list_none_of_them_as_queued_when_a_batch_run_covers_learnings_that_already_carry_outcomes(
        tmp_path):
    for number in range(5):
        append(tmp_path, number, NOW - timedelta(days=2),
               outcome="APPLIED")

    window = learning_window.read_window(tmp_path, pr=PR_URL, now=NOW)

    assert window["queued"] == []


def test_should_report_0_queued_learnings_and_pass_completeness_when_a_batch_run_reads_an_intact_empty_store(
        tmp_path):
    window = learning_window.read_window(tmp_path, now=NOW)

    assert window["queued"] == []
    assert window["complete"] is True


def test_should_count_a_learning_inside_the_window_when_its_capture_timestamp_sits_exactly_on_the_window_start(
        tmp_path):
    append(tmp_path, 1, NOW - timedelta(weeks=3))
    append(tmp_path, 2, NOW - timedelta(weeks=3, seconds=1))

    window = learning_window.read_window(tmp_path, weeks=3, now=NOW)

    window_start = NOW - timedelta(weeks=3)
    assert [each["captured_at"] for each in window["queued"]] == [
        f"{window_start:%Y-%m-%dT%H:%M:%SZ}"]
    assert len(window["outside_window"]) == 1


def test_should_report_completeness_failed_never_nothing_to_learn_when_the_store_is_missing(
        tmp_path):
    window = learning_window.read_window(tmp_path / "never-created", now=NOW)

    assert window["complete"] is False
    assert window["queued"] == []
    assert "missing" in window["failure"]


import fcntl
import json
import os
import sys
import threading
import time
from importlib import import_module
from pathlib import Path

import pytest


@pytest.fixture
def intent_fetch(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1]))
    return import_module("issue_context.intent_fetch")


def test_retries_a_timed_out_fetch_and_decodes_its_response(intent_fetch, monkeypatch):
    outcomes = iter([(None, True, ""), ('{"title":"Example"}', False, "")])

    def run(command, timeout_seconds):
        assert command == ["test-tracker", "EX-123"]
        assert timeout_seconds == 0.5
        return next(outcomes)

    monkeypatch.setattr(intent_fetch, "run_fetcher_full", run)

    assert intent_fetch._run_with_one_retry(["test-tracker", "EX-123"], "EX-123", 0.5, json.loads) == {
        "title": "Example",
    }


def test_reports_the_key_and_last_failure_after_the_retry(intent_fetch, monkeypatch):
    outcomes = iter([(None, False, ""), (None, False, "  Service unavailable  ")])
    monkeypatch.setattr(intent_fetch, "run_fetcher_full", lambda *_: next(outcomes))

    with pytest.raises(intent_fetch.IntentFetchError, match=r"^EX-123 Service unavailable \(2 attempts\)$"):
        intent_fetch._run_with_one_retry(["test-tracker", "EX-123"], "EX-123", 0.5)


@pytest.mark.parametrize(
    ("did_time_out", "detail"),
    [(True, r"timed out after 0\.5s"), (False, "fetch failed without a diagnostic")],
)
def test_reports_a_diagnostic_when_the_fetcher_has_no_output(intent_fetch, monkeypatch, did_time_out, detail):
    monkeypatch.setattr(intent_fetch, "run_fetcher_full", lambda *_: (None, did_time_out, ""))

    with pytest.raises(intent_fetch.IntentFetchError, match=rf"^EX-123 {detail} \(2 attempts\)$"):
        intent_fetch._run_with_one_retry(["test-tracker", "EX-123"], "EX-123", 0.5)


def test_authoritative_not_found_returns_none_after_one_call(intent_fetch, monkeypatch):
    outcomes = iter([(None, False, "Failed to view issue: Issue EX-123 not found.")])
    monkeypatch.setattr(intent_fetch, "run_fetcher_full", lambda *_: next(outcomes))

    assert intent_fetch._run_with_one_retry(["test-tracker", "EX-123"], "EX-123", 0.5) is None


@pytest.fixture
def surviving_child_command(tmp_path, monkeypatch):
    ready = tmp_path / "child.pid"
    release = tmp_path / "release"
    marker = tmp_path / "child-finished"
    child_lock = tmp_path / "child.lock"
    child = (
        "import fcntl, os, sys, time; from pathlib import Path\n"
        "ready, release, marker, child_lock = map(Path, sys.argv[1:])\n"
        "lock_file = child_lock.open('w')\n"
        "fcntl.flock(lock_file, fcntl.LOCK_EX)\n"
        "temporary = ready.with_suffix('.tmp')\n"
        "temporary.write_text(str(os.getpid()))\n"
        "temporary.rename(ready)\n"
        "deadline = time.monotonic() + 4\n"
        "while not release.exists() and time.monotonic() < deadline: time.sleep(0.01)\n"
        "time.sleep(1.5)\n"
        "marker.touch()\n"
    )
    command = [
        sys.executable, "-c", "import subprocess, sys; subprocess.call(sys.argv[1:])",
        sys.executable, "-c", child, str(ready), str(release), str(marker), str(child_lock),
    ]
    real_killpg = os.killpg

    def miss_child_on_first_signal(pgid, sig):
        deadline = time.monotonic() + 3
        while not ready.exists() and time.monotonic() < deadline:
            time.sleep(0.01)
        child_pid = int(ready.read_text())
        assert os.getpgid(child_pid) == pgid
        assert pgid != os.getpgrp()
        if not release.exists():
            try:
                if os.getpgid(pgid) == pgid:
                    os.kill(pgid, sig)
            except ProcessLookupError:
                pass
            release.touch()
        else:
            real_killpg(pgid, sig)

    def assert_child_stopped():
        assert release.exists()
        deadline = time.monotonic() + 3
        with child_lock.open() as lock_file:
            while True:
                try:
                    fcntl.flock(lock_file, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    break
                except BlockingIOError:
                    assert time.monotonic() < deadline, "child still holds its lock"
                    time.sleep(0.01)
        assert not marker.exists()

    monkeypatch.setattr(os, "killpg", miss_child_on_first_signal)
    return command, assert_child_stopped


def test_fetch_timeout_stops_a_child_missed_by_the_first_group_signal(intent_fetch, surviving_child_command):
    command, assert_child_stopped = surviving_child_command

    assert intent_fetch.run_fetcher_full(command, 0.5) == (None, True, "")

    assert_child_stopped()


def test_phase_deadline_stops_a_child_missed_by_the_first_group_signal(intent_fetch, surviving_child_command):
    command, assert_child_stopped = surviving_child_command
    finished = threading.Event()

    def fetch():
        try:
            return intent_fetch.run_fetcher_full(command, 8)
        finally:
            finished.set()

    job = intent_fetch.RecordedFetch(fetch, intent_fetch.FetchTarget("ticket", "EX-123"))
    failures = []
    try:
        results = intent_fetch.run_phase({"EX-123": job}, time.monotonic() + 0.5, failures)
        assert finished.wait(6)
        assert results == {}
        assert failures == [{"role": "ticket", "ref": "EX-123", "error": intent_fetch.DEADLINE_ERROR}]
        assert_child_stopped()
    finally:
        finished.wait(8)
        intent_fetch.ABORT.clear()


def test_unexpected_tracker_failure_blocks_later_fetches(intent_fetch):
    def broken_tracker():
        raise OSError("tracker unavailable")

    try:
        with pytest.raises(OSError, match="tracker unavailable"):
            intent_fetch.run_phase({"EX-123": broken_tracker}, time.monotonic() + 5, [])

        assert intent_fetch.run_fetcher_full(["unreachable-tracker"], 5) == (None, False, "aborted")
    finally:
        intent_fetch.ABORT.clear()


def test_fetch_preserves_output_written_in_separate_reads(intent_fetch):
    command = [
        sys.executable, "-c",
        "import sys, time; print('first', flush=True); time.sleep(0.4); "
        "print('second', flush=True); time.sleep(0.4); print('diagnostic', file=sys.stderr)",
    ]

    assert intent_fetch.run_fetcher_full(command, 5) == ("first\nsecond\n", False, "diagnostic\n")

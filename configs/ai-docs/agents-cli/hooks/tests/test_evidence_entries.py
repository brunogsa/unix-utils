import hashlib
import os
import re
from datetime import datetime, timedelta, timezone
from importlib import import_module
from pathlib import Path

import pytest


FINISHED = datetime(2026, 11, 16, 14, 18, 55, tzinfo=timezone.utc)
HEADER = "=== RED 2026-11-16T14:18:55Z ==="
ASSERTION_OUTPUT = b"E   AssertionError: assert None == 12\n1 failed in 0.05s\n"
COLLECTION_OUTPUT = b"pytest session\n___ ERROR collecting tests/test_parser.py ___\n1 error in 0.05s\n"


@pytest.fixture
def entries(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1]))
    return import_module("lib.tdd_commit_evidence.evidence_entries")


@pytest.fixture
def raw_evidence(tmp_path):
    def create(output=ASSERTION_OUTPUT, offset=0, digest_matches=True):
        path = tmp_path / "parser-red.txt"
        path.write_bytes(output)
        wrote_at = FINISHED.timestamp() + offset
        os.utime(path, (wrote_at, wrote_at))
        digest = hashlib.sha256(output if digest_matches else b"another run").hexdigest()
        tail = output.decode("utf-8", errors="replace").splitlines()[-1]
        body = f"log-sha256: {digest}\nexit: 1\n{tail}\n"
        return path, body

    return create


def test_malformed_utc_suffix_cannot_date_a_transcript(entries):
    assert entries.get_run_start([{"timestamp": "2026-11-16T14:18:55XXZXX"}]) is None


def test_utc_timestamp_alone_dates_a_transcript(entries):
    assert entries.get_run_start([{"timestamp": "2026-11-16T14:18:55Z"}]) == FINISHED.timestamp()


def test_evidence_written_when_the_transcript_started_is_current(entries, tmp_path):
    evidence = tmp_path / "evidence.md"
    evidence.touch()
    os.utime(evidence, (FINISHED.timestamp(), FINISHED.timestamp()))
    assert entries.get_staleness_problem(evidence, [{"timestamp": FINISHED.isoformat()}]) is None


def test_red_dated_at_the_current_instant_can_prove_failure(entries, tmp_path):
    entry = ("RED", HEADER, "exit: 1")
    assert entries.get_entry_problem(tmp_path / "evidence.md", entry, FINISHED) is None


def test_future_red_reports_the_current_time_to_seconds(entries, tmp_path):
    now = FINISHED - timedelta(seconds=1, microseconds=250000)
    problem = entries.get_entry_problem(tmp_path / "evidence.md", ("RED", HEADER, "exit: 1"), now)
    assert "later than this call (2026-11-16T14:18:53+00:00)" in problem


def test_collection_failure_disqualifies_a_run_even_with_an_assertion(entries):
    output = COLLECTION_OUTPUT + ASSERTION_OUTPUT
    problem = entries.get_red_output_problem(output.decode())
    assert "test collection or setup error" in problem
    assert "ERROR collecting" in problem


def test_unrecognized_runner_guidance_lists_supported_test_runners(entries):
    problem = entries.get_red_output_problem("an ordinary command completed")
    for runner in ("pytest", "vitest", "jest", "go test", "node:test", "bats", "bash suite"):
        assert re.search(rf"\b{re.escape(runner)}\b", problem)


@pytest.mark.parametrize(("output", "runners"), [
    ("1 failed in 0.05s", ("pytest",)),
    ("1 failed in 0.05s\nTests: 1 failed, 1 total", ("pytest", "jest")),
])
def test_summaries_without_assertions_identify_the_detected_runners(entries, output, runners):
    problem = entries.get_red_output_problem(output)
    assert "no failed assertion" in problem
    for runner in runners:
        assert re.search(rf"\b{re.escape(runner)}\b", problem)


def test_green_exit_status_comes_from_the_capture_not_its_copied_output(entries):
    assert entries.is_passing_green(("GREEN", "build passed", "exit: 0\nexit: 1"))


def test_previous_attempts_green_cannot_close_the_current_red(entries):
    records = [("RED", "old failure", "exit: 1"), ("GREEN", "old success", "exit: 0"),
               ("RED", "new failure", "exit: 1")]
    assert entries.get_closing_green(records) is None


@pytest.mark.parametrize(("body", "expected"), [
    ("test output with no recorded status", "no `exit:` line"),
    ("exit: 3\ntest command failed", "exit 3"),
])
def test_failing_green_diagnostic_identifies_the_entry_and_exit_status(entries, tmp_path, body, expected):
    green = ("GREEN", "green after parser fix", body)
    problem = entries.get_failing_green_problem(tmp_path / "evidence.md", green)
    assert "`green after parser fix`" in problem
    assert expected in problem


def test_entry_with_no_exit_keeps_all_lines_as_header_information(entries):
    assert entries.get_entry_parts("command\nlog-sha256: digest") == (
        ["command", "log-sha256: digest"], [],
    )


def test_home_relative_raw_log_paths_are_read_from_home(entries, raw_evidence, tmp_path, monkeypatch):
    path, body = raw_evidence()
    monkeypatch.setenv("HOME", str(tmp_path))
    read = entries.read_entry_raw_log(HEADER, body, f"~/{path.name}")
    assert read.output == ASSERTION_OUTPUT.decode()
    assert read.problem is None


def test_missing_raw_log_guidance_uses_the_capture_commands_real_option(entries):
    problem = entries.get_raw_log_copy_problem(HEADER, "exit: 1", None)
    assert "`--log <path>`" in problem
    assert "`--log /absolute/path.txt`" in problem


def test_digest_mismatch_identifies_the_raw_log(entries, raw_evidence):
    path, body = raw_evidence(digest_matches=False)
    problem = entries.get_raw_log_copy_problem(HEADER, body, str(path))
    assert str(path) in problem
    assert "sha256 does not match" in problem


def test_late_raw_log_is_rejected_with_the_reason(entries, raw_evidence):
    path, body = raw_evidence(offset=3)
    read = entries.read_entry_raw_log(HEADER, body, str(path))
    assert read.output is None
    assert str(path) in read.problem
    assert "written after its RED run finished" in read.problem


def test_raw_log_written_at_the_allowed_clock_slack_is_accepted(entries, raw_evidence):
    path, body = raw_evidence(offset=2)
    read = entries.read_entry_raw_log(HEADER, body, str(path))
    assert read.output == ASSERTION_OUTPUT.decode()
    assert read.problem is None


def test_raw_log_with_invalid_utf8_preserves_the_remaining_output(entries, raw_evidence):
    output = b"pytest output: \xff\n" + ASSERTION_OUTPUT
    path, body = raw_evidence(output=output)
    read = entries.read_entry_raw_log(HEADER, body, str(path))
    assert read.output == output.decode("utf-8", errors="replace")
    assert read.problem is None


def test_valid_raw_log_without_a_test_runner_cannot_prove_red(entries, raw_evidence):
    path, body = raw_evidence(output=b"ordinary command output\n")
    problem = entries.get_raw_log_copy_problem(HEADER, body, str(path))
    assert str(path) in problem
    assert "no test runner" in problem


@pytest.mark.parametrize(("output", "early"), [(ASSERTION_OUTPUT, False), (COLLECTION_OUTPUT, True)])
def test_verified_log_distinguishes_assertion_from_collection_failure(entries, raw_evidence, output, early):
    path, body = raw_evidence(output=output)
    assert entries.shows_early_failure(HEADER, body, str(path)) is early

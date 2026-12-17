"""Tests for scripts/capture-tdd-evidence.py, the script a
tdd-green-coder runs its Verification through so the evidence entry is
written by the run itself, never typed by hand.

Each test runs the script in a subprocess with a label unique to
this test run, so its evidence file under /tmp is its own, and
removes that file afterwards.

Usage:
  ./run-tests.py <this file>
"""

import hashlib
import os
import re
import subprocess
import sys
from datetime import datetime, timedelta
from pathlib import Path

import pytest

SCRIPTS_DIR = Path(__file__).resolve().parent.parent
SCRIPT = SCRIPTS_DIR / "capture-tdd-evidence.py"

LABEL = f"pytest-capture-evidence-{os.getpid()}"
EVIDENCE = Path(f"/tmp/tdd-green-coder_evidences_{LABEL}.txt")
FAILING_RUN = "echo '2 failed, 7 passed in 0.41s'; exit 3"
PASSING_RUN = "echo '9 passed in 0.38s'"
DATE_HEADER = re.compile(r"^=== (RED|GREEN|NEVER-RED) ([A-Z][a-z]{2} [A-Z][a-z]{2} +\d{1,2} \d{2}:\d{2}:\d{2} [+-]\d{4} \d{4})")
STAMP_LINE = re.compile(r"^evidence-stamp: (RED|GREEN|NEVER-RED) ([0-9a-f]{64})$", re.MULTILINE)


@pytest.fixture(autouse=True)
def remove_evidence_file():
    yield
    EVIDENCE.unlink(missing_ok=True)


def capture(kind, command, *options):
    return subprocess.run(
        [sys.executable, str(SCRIPT), "--label", LABEL, "--kind", kind, *options, "--", command],
        capture_output=True,
        text=True,
        check=False,
    )


class TestEntryWrittenByTheRun:
    def test_should_append_a_red_entry_holding_the_command_its_real_exit_code_and_output_tail(self):
        result = capture("RED", FAILING_RUN)

        assert EVIDENCE.read_text(encoding="utf-8").splitlines()[1:] == [
            f"command: {FAILING_RUN}",
            "exit: 3",
            "2 failed, 7 passed in 0.41s",
        ]
        assert result.returncode == 3

    def test_should_head_the_entry_with_the_time_the_run_finished_in_date_output_form(self):
        before = datetime.now().astimezone().replace(microsecond=0)
        capture("GREEN", PASSING_RUN)
        after = datetime.now().astimezone()

        header = DATE_HEADER.match(EVIDENCE.read_text(encoding="utf-8"))
        assert header is not None and header.group(1) == "GREEN"
        stamp = datetime.strptime(header.group(2), "%a %b %d %H:%M:%S %z %Y")
        assert before <= stamp <= after + timedelta(seconds=1)

    def test_should_put_the_never_red_reason_in_the_header(self):
        capture("NEVER-RED", PASSING_RUN, "--reason", "the parser already skips a blank row")

        header = EVIDENCE.read_text(encoding="utf-8").splitlines()[0]
        assert header.endswith(" the parser already skips a blank row ===")

    def test_should_record_each_note_under_the_command_so_the_entry_names_where_the_command_came_from(self):
        capture("RED", FAILING_RUN, "--note", "declared in AGENTS.md", "--note", "units 1-2")

        assert EVIDENCE.read_text(encoding="utf-8").splitlines()[2:4] == [
            "note: declared in AGENTS.md",
            "note: units 1-2",
        ]

    def test_should_keep_only_the_last_forty_output_lines_in_the_entry(self):
        capture("GREEN", "seq 1 100")

        assert EVIDENCE.read_text(encoding="utf-8").splitlines()[3:] == [str(number) for number in range(61, 101)]

    def test_should_save_the_full_output_to_the_log_path_when_one_is_given(self, tmp_path):
        log = tmp_path / "verification.txt"

        capture("GREEN", "seq 1 100", "--log", str(log))

        assert log.read_text(encoding="utf-8").splitlines() == [str(number) for number in range(1, 101)]

    def test_should_record_the_sha256_of_the_full_raw_log_above_the_exit_line_when_a_log_is_saved(self, tmp_path):
        log = tmp_path / "verification.txt"

        capture("RED", FAILING_RUN, "--log", str(log))

        assert EVIDENCE.read_text(encoding="utf-8").splitlines()[1:] == [
            f"command: {FAILING_RUN}",
            f"log-sha256: {hashlib.sha256(b'2 failed, 7 passed in 0.41s\n').hexdigest()}",
            "exit: 3",
            "2 failed, 7 passed in 0.41s",
        ]


class TestLogPathReuse:
    def test_should_refuse_a_run_that_would_overwrite_an_earlier_entrys_log_with_other_output(self, tmp_path):
        log = tmp_path / "verification.txt"
        capture("RED", FAILING_RUN, "--log", str(log))
        earlier_header = EVIDENCE.read_text(encoding="utf-8").splitlines()[0]

        result = capture("GREEN", PASSING_RUN, "--log", str(log))

        assert result.returncode == 2
        assert str(log) in result.stderr
        assert earlier_header in result.stderr

    def test_should_keep_the_earlier_log_and_evidence_file_unchanged_when_it_refuses_the_reuse(self, tmp_path):
        log = tmp_path / "verification.txt"
        capture("RED", FAILING_RUN, "--log", str(log))
        evidence_before = EVIDENCE.read_text(encoding="utf-8")

        capture("GREEN", PASSING_RUN, "--log", str(log))

        assert log.read_text(encoding="utf-8") == "2 failed, 7 passed in 0.41s\n"
        assert EVIDENCE.read_text(encoding="utf-8") == evidence_before

    def test_should_allow_reusing_an_earlier_entrys_log_when_the_new_output_is_byte_identical(self, tmp_path):
        log = tmp_path / "verification.txt"
        capture("GREEN", PASSING_RUN, "--log", str(log))

        result = capture("GREEN", PASSING_RUN, "--log", str(log))

        assert result.returncode == 0
        entry_headers = [line for line in EVIDENCE.read_text(encoding="utf-8").splitlines() if DATE_HEADER.match(line)]
        assert len(entry_headers) == 2

    def test_should_overwrite_an_existing_log_file_that_no_earlier_entry_records(self, tmp_path):
        log = tmp_path / "verification.txt"
        log.write_text("output of a debugging run nobody captured\n", encoding="utf-8")

        result = capture("GREEN", PASSING_RUN, "--log", str(log))

        assert result.returncode == 0
        assert log.read_text(encoding="utf-8") == "9 passed in 0.38s\n"


class TestAppendOnly:
    def test_should_keep_a_prior_attempt_and_start_the_new_entry_on_its_own_line(self):
        EVIDENCE.write_text("=== GREEN Mon Nov 16 11:20:49 -03 2026 ===\nexit: 0", encoding="utf-8")

        capture("RED", FAILING_RUN)

        lines = EVIDENCE.read_text(encoding="utf-8").splitlines()
        assert lines[:2] == ["=== GREEN Mon Nov 16 11:20:49 -03 2026 ===", "exit: 0"]
        assert lines[2].startswith("=== RED ")


class TestSharedTmp:
    def test_should_refuse_a_symlink_planted_at_the_evidence_path_and_run_nothing(self, tmp_path):
        target = tmp_path / "victim.txt"
        target.write_text("someone else's file\n", encoding="utf-8")
        ran_marker = tmp_path / "ran"
        EVIDENCE.symlink_to(target)

        result = capture("RED", f"touch {ran_marker}; exit 1")

        assert (result.returncode, target.read_text(encoding="utf-8"), ran_marker.exists()) == (
            2,
            "someone else's file\n",
            False,
        )

    def test_should_refuse_a_hardlink_planted_at_the_evidence_path_and_run_nothing(self, tmp_path):
        target = tmp_path / "victim.txt"
        target.write_text("a file of my own\n", encoding="utf-8")
        ran_marker = tmp_path / "ran"
        os.link(target, EVIDENCE)

        result = capture("RED", f"touch {ran_marker}; exit 1")

        assert (result.returncode, target.read_text(encoding="utf-8"), ran_marker.exists()) == (
            2,
            "a file of my own\n",
            False,
        )

    def test_should_create_a_new_evidence_file_readable_by_its_owner_only(self):
        capture("GREEN", PASSING_RUN)

        assert EVIDENCE.stat().st_mode & 0o777 == 0o600


class TestStampLine:
    def test_should_print_as_its_last_line_the_sha256_of_the_entry_it_appended(self):
        EVIDENCE.write_text("=== GREEN Mon Nov 16 11:20:49 -03 2026 ===\nexit: 0\n", encoding="utf-8")

        result = capture("RED", FAILING_RUN)

        entry = EVIDENCE.read_text(encoding="utf-8").split("exit: 0\n", 1)[1]
        expected = hashlib.sha256(entry.strip().encode("utf-8")).hexdigest()
        assert result.stdout.splitlines()[-1] == f"evidence-stamp: RED {expected}"

    def test_should_print_the_entry_before_the_stamp_line_so_the_agent_reads_the_run(self):
        result = capture("RED", FAILING_RUN)

        assert "2 failed, 7 passed in 0.41s" in result.stdout
        assert STAMP_LINE.search(result.stdout) is not None


class TestBadUsage:
    @pytest.mark.parametrize(
        "arguments",
        [
            ["--label", LABEL, "--kind", "RED"],
            ["--label", LABEL, "--kind", "PASSED", "--", PASSING_RUN],
            ["--label", "../etc/x", "--kind", "RED", "--", PASSING_RUN],
            ["--label", LABEL, "--kind", "NEVER-RED", "--", PASSING_RUN],
        ],
        ids=["no-command", "unknown-kind", "label-with-a-path", "never-red-without-a-reason"],
    )
    def test_should_exit_2_with_its_usage_and_write_no_entry(self, arguments):
        result = subprocess.run([sys.executable, str(SCRIPT), *arguments], capture_output=True, text=True, check=False)

        assert (result.returncode, "usage: capture-tdd-evidence.py" in result.stderr) == (2, True)
        assert not EVIDENCE.exists()

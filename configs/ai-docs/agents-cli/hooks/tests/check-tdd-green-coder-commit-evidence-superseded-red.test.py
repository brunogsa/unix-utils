import sys
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

import tdd_commit_evidence_test_support as suite
from tdd_commit_evidence_test_support import remove_evidence_files as remove_evidence_files

PYTEST_SETUP_ERROR = (
    "____________ ERROR at setup of test_should_parse_a_negative_amount ____________\n"
    "file /repo/tests/test_parser.py, line 12\n"
    "E       fixture 'ledger' not found\n" + suite.PYTEST_ERROR_SUMMARY
)
PYTEST_COLLECTION_ERROR = suite.EARLY_FAILURES[("pytest", "import")]

EARLY_FAILURE_OUTPUTS = {"collection-error": PYTEST_COLLECTION_ERROR, "setup-error": PYTEST_SETUP_ERROR}

PYTEST_FAILURE_WITHOUT_ASSERTION = (
    "E       KeyError: 'amount'\n"
    "FAILED tests/test_parser.py::test_should_parse_a_negative_amount - KeyError: 'amount'\n"
    "============================== 1 failed in 0.05s ===============================\n"
)

FIRST_RED_STAMP = "Mon Nov 16 11:18:55 -03 2026"
FIRST_RED_FINISHED_AT = datetime(2026, 11, 16, 11, 18, 55, tzinfo=timezone(timedelta(hours=-3))).timestamp()
SECOND_RED_STAMP = "Mon Nov 16 11:19:40 -03 2026"
ERROR_EXIT_BODY = "exit: 2\n=========================== 1 error in 0.12s ===========================\n"
FAILED_EXIT_BODY = "exit: 1\n============================== 1 failed in 0.05s ===============================\n"


@dataclass(frozen=True)
class CapturedRed:
    stamp: str
    body: str
    output: str
    log_name: str
    logged_output: str | None = None
    log_written_at: float = 0
    test_command: str = "pytest"

    def __post_init__(self):
        logged_output = self.output if self.logged_output is None else self.logged_output
        suite.write_dated_file(self.log, suite.raw_log_text(self.entry, logged_output), self.log_written_at)

    @property
    def entry(self):
        return suite.with_log_digest(suite.red_entry(self.stamp, self.body), self.output)

    @property
    def log(self):
        return suite.RAW_LOG_DIR / self.log_name

    def capture_records(self, tool_use_id):
        call = (
            f"{suite.CAPTURE_SCRIPT_CALL} --label {suite.RUN_LABEL} --log {self.log} --kind RED -- '{self.test_command}'"
        )
        return suite.bash_run_records(tool_use_id, call, f"{self.entry}{suite.get_stamp_line(self.entry)}\n")


def early_failure_red(output=PYTEST_COLLECTION_ERROR):
    return CapturedRed(FIRST_RED_STAMP, ERROR_EXIT_BODY, output, "red-early.txt")


def assertion_red(stamp=SECOND_RED_STAMP):
    return CapturedRed(stamp, FAILED_EXIT_BODY, suite.ASSERTION_FAILURE_OUTPUT, "red-assertion.txt")


def green_capture_records():
    green_call = f"{suite.CAPTURE_SCRIPT_CALL} --label {suite.RUN_LABEL} --kind GREEN -- 'pytest'"
    stamp_line = suite.get_stamp_line(suite.GREEN_ENTRY)
    return suite.bash_run_records("toolu_01GreenCapture", green_call, f"{suite.GREEN_ENTRY}{stamp_line}\n")


def capture_records(*reds, green=True):
    records = [*suite.RUN_RECORDS_START]
    for index, red in enumerate(reds):
        records += red.capture_records(f"toolu_01RedCapture{index}")
    return records + (green_capture_records() if green else [])


def write_evidence(*entries):
    suite.EVIDENCE.write_text("".join(entries), encoding="utf-8")


def check_verifier_commit(tmp_path, records, **payload_fields):
    """The deny reason for a tdd-red-verifier commit, since only
    the verifier captures RED; tdd-green-coder only captures
    GREEN on the verifier's RED commit."""
    return suite.check_commit_as_written(tmp_path, records, agent_type=suite.RED_VERIFIER, **payload_fields)


class TestRedThatFailedBeforeAnyAssertionThenARedThatFailedOnOne:
    @pytest.mark.parametrize("early_failure", EARLY_FAILURE_OUTPUTS)
    def test_should_let_the_green_commit_through_since_the_later_red_supersedes_the_earlier(
        self, tmp_path, early_failure
    ):
        early, clean = early_failure_red(EARLY_FAILURE_OUTPUTS[early_failure]), assertion_red()
        write_evidence(early.entry, clean.entry, suite.GREEN_ENTRY)

        reason = check_verifier_commit(tmp_path,capture_records(early, clean))

        assert reason is None

    def test_should_let_the_red_commit_through_when_its_message_names_only_the_later_red_log(self, tmp_path):
        repo = suite.red_commit_repo(tmp_path)
        early, clean = early_failure_red(), assertion_red()
        write_evidence(early.entry, clean.entry)
        command = suite.red_commit(
            "tests/test_parser.py parser.py",
            f"-m 'RED output: {clean.log}' -m 'RED sha256: {suite.recorded_log_digest(clean.entry)}'",
        )

        records = capture_records(early, clean, green=False)

        reason = check_verifier_commit(tmp_path,records, command=command, cwd=str(repo))

        assert reason is None

    def test_should_still_deny_when_the_later_red_entry_was_typed_rather_than_captured(self, tmp_path):
        early, clean = early_failure_red(), assertion_red()
        write_evidence(early.entry, clean.entry, suite.GREEN_ENTRY)

        reason = check_verifier_commit(tmp_path,capture_records(early))

        assert reason is not None
        assert f"RED entry `=== RED {SECOND_RED_STAMP} ===` matches no evidence-stamp line" in reason


class TestRedThatFailedBeforeAnyAssertionWithNoCleanRedAfterIt:
    def test_should_deny_when_the_later_red_also_failed_on_a_collection_error(self, tmp_path):
        early = early_failure_red()
        later = CapturedRed(SECOND_RED_STAMP, ERROR_EXIT_BODY, PYTEST_COLLECTION_ERROR, "red-early-again.txt")
        write_evidence(early.entry, later.entry, suite.GREEN_ENTRY)

        reason = check_verifier_commit(tmp_path,capture_records(early, later))

        assert reason is not None
        assert "import or module-not-found error" in reason

    def test_should_deny_when_the_later_red_failed_on_no_assertion(self, tmp_path):
        early = early_failure_red()
        later = CapturedRed(SECOND_RED_STAMP, FAILED_EXIT_BODY, PYTEST_FAILURE_WITHOUT_ASSERTION, "red-key-error.txt")
        write_evidence(early.entry, later.entry, suite.GREEN_ENTRY)

        reason = check_verifier_commit(tmp_path,capture_records(early, later))

        assert reason is not None
        assert "import or module-not-found error" in reason

    def test_should_deny_when_the_later_red_ran_a_different_test_command(self, tmp_path):
        early = CapturedRed(
            FIRST_RED_STAMP, ERROR_EXIT_BODY, PYTEST_COLLECTION_ERROR, "red-early.txt",
            test_command="pytest tests/test_parser.py",
        )
        clean = CapturedRed(
            SECOND_RED_STAMP, FAILED_EXIT_BODY, suite.ASSERTION_FAILURE_OUTPUT, "red-assertion.txt",
            test_command="pytest tests/test_ledger.py",
        )
        write_evidence(early.entry, clean.entry, suite.GREEN_ENTRY)

        reason = check_verifier_commit(tmp_path,capture_records(early, clean))

        assert reason is not None
        assert "import or module-not-found error" in reason

    def test_should_deny_when_the_collection_error_red_comes_after_the_assertion_red(self, tmp_path):
        clean = assertion_red(stamp=FIRST_RED_STAMP)
        later = CapturedRed(SECOND_RED_STAMP, ERROR_EXIT_BODY, PYTEST_COLLECTION_ERROR, "red-early.txt")
        write_evidence(clean.entry, later.entry, suite.GREEN_ENTRY)

        reason = check_verifier_commit(tmp_path,capture_records(clean, later))

        assert reason is not None
        assert "import or module-not-found error" in reason


def red_commit_naming(*reds):
    messages = " ".join(
        f"-m 'RED output: {red.log}' -m 'RED sha256: {suite.recorded_log_digest(red.entry)}'" for red in reds
    )
    return suite.red_commit("tests/test_parser.py parser.py", messages)


NEVER_RED_ENTRY = (
    f"=== NEVER-RED {SECOND_RED_STAMP} the parser already skips a blank row ===\n"
    "pytest tests/test_parser.py\n"
    "exit: 0\n"
    "======================== 4 passed in 0.31s ========================\n"
)
GREEN_COMMIT_OF_PARSER = (
    "git diff --cached --quiet && git add parser.py && git commit "
    f"-m 'feat(parser): parse negative amounts' {suite.CO_AUTHOR_MESSAGE}"
)


def never_red_capture_records():
    call = (
        f"{suite.CAPTURE_SCRIPT_CALL} --label {suite.RUN_LABEL} --kind NEVER-RED "
        "--reason 'the parser already skips a blank row' -- 'pytest tests/test_parser.py'"
    )
    stamp_line = suite.get_stamp_line(NEVER_RED_ENTRY)
    return suite.bash_run_records("toolu_01NeverRedCapture", call, f"{NEVER_RED_ENTRY}{stamp_line}\n")


class TestSameLabelRedRetryAfterABlockedAttempt:
    def test_should_let_the_red_commit_through_when_an_earlier_attempt_left_a_red_this_run_never_captured(
        self, tmp_path
    ):
        repo = suite.red_commit_repo(tmp_path)
        abandoned = CapturedRed(FIRST_RED_STAMP, FAILED_EXIT_BODY, suite.ASSERTION_FAILURE_OUTPUT, "red-abandoned.txt")
        retry = assertion_red()
        write_evidence(abandoned.entry, retry.entry)

        records = capture_records(retry, green=False)

        reason = check_verifier_commit(tmp_path, records, command=red_commit_naming(retry), cwd=str(repo))

        assert reason is None

    def test_should_deny_the_red_commit_when_the_latest_red_was_not_captured_in_this_run(self, tmp_path):
        repo = suite.red_commit_repo(tmp_path)
        captured = CapturedRed(FIRST_RED_STAMP, FAILED_EXIT_BODY, suite.ASSERTION_FAILURE_OUTPUT, "red-captured.txt")
        typed = assertion_red()
        write_evidence(captured.entry, typed.entry)

        records = capture_records(captured, green=False)

        reason = check_verifier_commit(
            tmp_path, records, command=red_commit_naming(captured, typed), cwd=str(repo)
        )

        assert reason is not None
        assert f"RED entry `=== RED {SECOND_RED_STAMP} ===` matches no evidence-stamp line" in reason

    def test_should_deny_a_non_test_green_commit_when_a_typed_red_is_followed_by_a_captured_never_red(self, tmp_path):
        repo = suite.red_commit_repo(tmp_path)
        typed = assertion_red(stamp=FIRST_RED_STAMP)
        write_evidence(typed.entry, NEVER_RED_ENTRY, suite.GREEN_ENTRY)

        records = [*suite.RUN_RECORDS_START, *never_red_capture_records(), *green_capture_records()]

        reason = check_verifier_commit(tmp_path, records, command=GREEN_COMMIT_OF_PARSER, cwd=str(repo))

        assert reason is not None
        assert f"RED entry `=== RED {FIRST_RED_STAMP} ===` matches no evidence-stamp line" in reason


class TestEarlierRedWhoseRawLogIsNotItsRunsOutput:
    def test_should_deny_when_the_earlier_red_log_was_edited_to_show_a_collection_error(self, tmp_path):
        edited = CapturedRed(
            FIRST_RED_STAMP, FAILED_EXIT_BODY, PYTEST_FAILURE_WITHOUT_ASSERTION, "red-edited.txt",
            logged_output=PYTEST_COLLECTION_ERROR,
        )
        clean = assertion_red()
        write_evidence(edited.entry, clean.entry, suite.GREEN_ENTRY)

        reason = check_verifier_commit(tmp_path,capture_records(edited, clean))

        assert reason is not None
        assert "whose sha256 does not match the sha256 its entry recorded" in reason

    def test_should_deny_when_the_earlier_red_log_was_written_after_its_run_finished(self, tmp_path):
        rewritten = CapturedRed(
            FIRST_RED_STAMP, ERROR_EXIT_BODY, PYTEST_COLLECTION_ERROR, "red-rewritten.txt",
            log_written_at=FIRST_RED_FINISHED_AT + 60,
        )
        clean = assertion_red()
        write_evidence(rewritten.entry, clean.entry, suite.GREEN_ENTRY)

        reason = check_verifier_commit(tmp_path,capture_records(rewritten, clean))

        assert reason is not None
        assert "which was written after its RED run finished" in reason

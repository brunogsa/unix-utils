import hashlib
import json
import os
import re
import shlex
import subprocess
import sys
import time
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

from tdd_commit_evidence_test_support import (
    ASSERTION_FAILURE_OUTPUT,
    BATS_SUMMARY,
    CAPTURE_SCRIPT,
    CAPTURE_SCRIPT_CALL,
    CODEX_THREAD_ID,
    CODEX_TURN_ID,
    COMMIT,
    CO_AUTHOR_MESSAGE,
    EARLY_FAILURES,
    EVIDENCE,
    FAILING_TEST_COMMAND,
    FILE_EDIT_TOOLS,
    GIT_ENV,
    GO_SUMMARY,
    GREEN_ENTRY,
    HOOKS_DIR,
    JEST_SUMMARY,
    NODE_SUMMARY,
    PAST_STAMP,
    RAW_LOG_DIR,
    RED_COMMIT_SUBJECT,
    RED_ENTRY,
    RED_ENTRY_WITHOUT_LOG_DIGEST,
    RED_PIN_DIR,
    RED_PIN_STORE,
    RED_VERIFIER,
    RED_VERIFIER_FILE,
    RUN_LABEL,
    RUN_RECORDS_START,
    RUN_START,
    SHELL_SUMMARY,
    VITEST_SUMMARY,
    bash_run_records,
    capture_records_for_typed_entries,
    capture_run_records,
    check_commit,
    check_commit_as_written,
    commit_all,
    committed_capture_install,
    date_stamp,
    default_run_records,
    deny_reason,
    frontmatter_pretooluse_command,
    get_stamp_line,
    git,
    git_repo,
    home_capture_install,
    husky_repo,
    load_hook_module,
    payload,
    possible_commit_reason,
    prompt_record,
    raw_log_option,
    raw_log_path,
    raw_log_text,
    recorded_log_digest,
    red_commit,
    red_commit_repo,
    red_entry,
    remove_evidence_files as remove_evidence_files,
    run_hook,
    with_log_digest,
    write_agent_transcript,
    write_dated_file,
)


class TestEntryNoCaptureRunWrote:
    def test_should_deny_hand_typed_entries_and_name_the_capture_script_call_that_writes_them(self, tmp_path):
        EVIDENCE.write_text(RED_ENTRY + GREEN_ENTRY, encoding="utf-8")

        reason = check_commit_as_written(tmp_path)

        assert reason is not None
        assert "--kind RED" in reason and CAPTURE_SCRIPT_CALL in reason

    @pytest.mark.parametrize(
        "forging_call",
        [
            "echo '{stamps}'",
            f"{CAPTURE_SCRIPT_CALL} --label {RUN_LABEL} --kind GREEN -- 'true'; echo '{{stamps}}'",
            f"{CAPTURE_SCRIPT_CALL} --label {RUN_LABEL} --kind GREEN -- 'true' | sed 's/^/{{stamps}}/'",
        ],
        ids=["echo-alone", "echo-after-the-script", "pipe-after-the-script"],
    )
    def test_should_deny_stamp_lines_printed_by_anything_but_a_lone_capture_script_call(self, tmp_path, forging_call):
        EVIDENCE.write_text(RED_ENTRY + GREEN_ENTRY, encoding="utf-8")
        stamps = "\n".join([get_stamp_line(RED_ENTRY), get_stamp_line(GREEN_ENTRY)])
        forged_run = bash_run_records("toolu_01Forged", forging_call.format(stamps=stamps), stamps + "\n")

        reason = check_commit_as_written(tmp_path, [*RUN_RECORDS_START, *forged_run])

        assert reason is not None and "matches no evidence-stamp line" in reason

    def test_should_deny_an_entry_edited_after_the_capture_script_wrote_it(self, tmp_path):
        red_run = capture_run_records("toolu_01RedRun", "RED", FAILING_TEST_COMMAND)
        green_run = capture_run_records("toolu_01GreenRun", "GREEN", "echo '9 passed'")
        EVIDENCE.write_text(EVIDENCE.read_text(encoding="utf-8").replace("9 passed", "11 passed"), encoding="utf-8")

        reason = check_commit_as_written(tmp_path, [*RUN_RECORDS_START, *red_run, *green_run], agent_type=RED_VERIFIER)

        assert reason is not None and "GREEN entry" in reason and "matches no evidence-stamp line" in reason

    def test_should_deny_when_the_green_run_came_before_the_red_run_in_this_transcript(self, tmp_path):
        red_run = capture_run_records("toolu_01RedRun", "RED", FAILING_TEST_COMMAND)
        green_run = capture_run_records("toolu_01GreenRun", "GREEN", "echo '9 passed'")

        reason = check_commit_as_written(tmp_path, [*RUN_RECORDS_START, *green_run, *red_run], agent_type=RED_VERIFIER)

        assert reason is not None and "finish before launching its GREEN capture" in reason

    # Claude Code answers a run_in_background call with a task
    # id at once, so the stamp line never reaches this
    # transcript.
    def test_should_tell_the_agent_to_rerun_a_backgrounded_capture_in_the_foreground(self, tmp_path):
        red_run = capture_run_records("toolu_01RedRun", "RED", FAILING_TEST_COMMAND)
        green_call, green_result = capture_run_records("toolu_01GreenRun", "GREEN", "echo '9 passed'")
        green_call["message"]["content"][0]["input"]["run_in_background"] = True
        green_result["message"]["content"][0]["content"] = "Command running in background with ID: bk3f9a2"

        records = [*RUN_RECORDS_START, *red_run, green_call, green_result]

        reason = check_commit_as_written(tmp_path, records, agent_type=RED_VERIFIER)

        assert reason is not None and "GREEN entry" in reason
        assert "run_in_background" in reason and "foreground" in reason

    @pytest.mark.parametrize(
        "shell_syntax",
        ["$'\\x27'", "${HOME}", "\\;"],
        ids=["ansi-c-quoted-string", "parameter-expansion", "escaped-character"],
    )
    def test_should_deny_stamps_from_a_capture_call_with_a_word_bash_reads_otherwise(self, tmp_path, shell_syntax):
        EVIDENCE.write_text(RED_ENTRY + GREEN_ENTRY, encoding="utf-8")
        forged_calls = [
            forged_capture_records(f"toolu_01Syntax{kind}", f"--kind {kind} -- 'true' {shell_syntax}", entry)
            for kind, entry in (("RED", RED_ENTRY), ("GREEN", GREEN_ENTRY))
        ]

        reason = check_commit_as_written(tmp_path, [*RUN_RECORDS_START, *forged_calls[0], *forged_calls[1]])

        assert reason is not None and "matches no evidence-stamp line" in reason

    @pytest.mark.parametrize(
        "hidden_code",
        ["\"'\" $(echo forged) \"'\"", "\\' `echo forged` \\'", "\"'\"\necho forged\n\"'\""],
        ids=["substitution-after-a-double-quoted-quote", "backtick-after-an-escaped-quote", "newline-in-the-call"],
    )
    def test_should_deny_stamps_from_a_capture_call_that_hides_other_code_behind_a_quote(self, tmp_path, hidden_code):
        EVIDENCE.write_text(RED_ENTRY + GREEN_ENTRY, encoding="utf-8")
        forged_calls = [
            forged_capture_records(f"toolu_01Forged{kind}", f"--kind {kind} -- 'true' {hidden_code}", entry)
            for kind, entry in (("RED", RED_ENTRY), ("GREEN", GREEN_ENTRY))
        ]

        reason = check_commit_as_written(tmp_path, [*RUN_RECORDS_START, *forged_calls[0], *forged_calls[1]])

        assert reason is not None and "matches no evidence-stamp line" in reason

    def test_should_deny_stamps_from_a_capture_script_named_by_a_relative_path(self, tmp_path):
        EVIDENCE.write_text(RED_ENTRY + GREEN_ENTRY, encoding="utf-8")
        relative_script = os.path.relpath(CAPTURE_SCRIPT)
        forged_calls = [
            forged_capture_records(f"toolu_01Relative{kind}", f"--kind {kind} -- 'true'", entry, script=relative_script)
            for kind, entry in (("RED", RED_ENTRY), ("GREEN", GREEN_ENTRY))
        ]

        reason = check_commit_as_written(tmp_path, [*RUN_RECORDS_START, *forged_calls[0], *forged_calls[1]])

        assert reason is not None and "matches no evidence-stamp line" in reason


def forged_capture_records(tool_use_id, arguments, entry, script=CAPTURE_SCRIPT_CALL):
    command = f"cd /tmp && {script} --label {RUN_LABEL}{raw_log_option(entry)} {arguments}"
    return bash_run_records(tool_use_id, command, f"{entry}{get_stamp_line(entry)}\n")


def forged_red_and_green_calls(id_prefix, arguments, script=CAPTURE_SCRIPT_CALL):
    calls = []
    for kind, entry in (("RED", RED_ENTRY), ("GREEN", GREEN_ENTRY)):
        calls += forged_capture_records(f"{id_prefix}{kind}", f"--kind {kind} -- 'true'{arguments}", entry, script=script)
    return calls


class TestCaptureCallTheHookCannotTrust:
    def test_should_let_a_commit_through_on_stamps_from_a_lone_call_to_the_committed_home_install(
        self, tmp_path, monkeypatch
    ):
        home_capture_install(tmp_path, monkeypatch)
        EVIDENCE.write_text(RED_ENTRY + GREEN_ENTRY, encoding="utf-8")
        lone_calls = forged_red_and_green_calls("toolu_01Lone", "")

        assert check_commit_as_written(tmp_path, [*RUN_RECORDS_START, *lone_calls], agent_type=RED_VERIFIER) is None

    @pytest.mark.parametrize(
        "chained_text",
        [" && echo done", " > /tmp/capture-output.txt", " > /tmp/capture-output.txt 2>&1"],
        ids=["and-chain-after-the-script", "redirect-after-the-script", "stderr-redirect-after-the-script"],
    )
    def test_should_deny_stamps_from_a_capture_call_chained_or_redirected_after_its_words(
        self, tmp_path, monkeypatch, chained_text
    ):
        home_capture_install(tmp_path, monkeypatch)
        EVIDENCE.write_text(RED_ENTRY + GREEN_ENTRY, encoding="utf-8")
        chained_calls = forged_red_and_green_calls("toolu_01Chained", chained_text)

        reason = check_commit_as_written(tmp_path, [*RUN_RECORDS_START, *chained_calls])

        assert reason is not None and "matches no evidence-stamp line" in reason

    def test_should_deny_stamps_from_a_committed_script_of_the_same_name_outside_the_trusted_installs(self, tmp_path):
        other_script, _ = committed_capture_install(tmp_path / "other-install")
        EVIDENCE.write_text(RED_ENTRY + GREEN_ENTRY, encoding="utf-8")
        other_calls = forged_red_and_green_calls("toolu_01Other", "", script=str(other_script))

        reason = check_commit_as_written(tmp_path, [*RUN_RECORDS_START, *other_calls])

        assert reason is not None and "matches no evidence-stamp line" in reason

    @pytest.mark.parametrize("edited_file", ["capture-script", "stamp-lib"])
    def test_should_deny_stamps_once_the_capture_script_or_its_stamp_lib_differs_from_its_committed_bytes(
        self, tmp_path, monkeypatch, edited_file
    ):
        script, stamp_source = home_capture_install(tmp_path, monkeypatch)
        edited = script if edited_file == "capture-script" else stamp_source
        edited.write_text(edited.read_text(encoding="utf-8") + "# edited after its commit\n", encoding="utf-8")
        EVIDENCE.write_text(RED_ENTRY + GREEN_ENTRY, encoding="utf-8")
        lone_calls = forged_red_and_green_calls("toolu_01Edited", "")

        reason = check_commit_as_written(tmp_path, [*RUN_RECORDS_START, *lone_calls])

        assert reason is not None and "matches no evidence-stamp line" in reason


NEVER_RED_ENTRY = (
    "=== NEVER-RED Mon Nov 16 11:19:40 -03 2026 the parser already skips a blank row ===\n"
    "pytest tests/test_parser.py\n"
    "exit: 0\n"
    "======================== 4 passed in 0.31s ========================\n"
)
TEST_COMMIT_MESSAGE = "-m 'test(parser): pin the blank-row skip' -m 'Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>'"


CAPTURE_RUN = (
    f"{CAPTURE_SCRIPT_CALL} --label {RUN_LABEL} --kind RED --log /tmp/red-{RUN_LABEL}.txt "
    "-- 'pytest tests/test_parser.py'"
)
UNPIPED_CAPTURE_GUIDANCE = "run capture-tdd-evidence.py as a Bash call of its own"


class TestCaptureCallInsideAPipeOrChain:
    @pytest.mark.parametrize(
        ("command", "agent_type"),
        [
            (f"{CAPTURE_RUN} | tail -20", "tdd-green-coder"),
            (f"{CAPTURE_RUN} && echo done", "tdd-green-coder"),
            (f"{CAPTURE_RUN}; echo done", "tdd-green-coder"),
            (f"{CAPTURE_RUN} | tail -20", "tdd-red-verifier"),
        ],
        ids=["piped-into-tail", "and-chained", "semicolon-chained", "piped-by-the-red-verifier"],
    )
    def test_should_deny_a_capture_run_before_it_runs_when_a_pipe_or_chain_would_log_another_exit_code(
        self, tmp_path, command, agent_type
    ):
        reason = check_commit(tmp_path, command=command, cwd=str(git_repo(tmp_path)), agent_type=agent_type)

        assert reason is not None
        assert UNPIPED_CAPTURE_GUIDANCE in reason

    @pytest.mark.parametrize(
        "command",
        [
            CAPTURE_RUN,
            f"{CAPTURE_RUN} > /tmp/capture-{RUN_LABEL}.txt 2>&1",
            f"cd /Users/brunoagostini/unix-utils && {CAPTURE_RUN}",
        ],
        ids=["plain-call", "redirected-to-a-file", "after-one-leading-cd"],
    )
    def test_should_let_a_capture_run_through_when_nothing_is_piped_or_chained_after_it(self, tmp_path, command):
        assert check_commit(tmp_path, command=command, cwd=str(git_repo(tmp_path))) is None


CAPTURE_CALL_START = f"{CAPTURE_SCRIPT_CALL} --label {RUN_LABEL} --log /tmp/red-{RUN_LABEL}.txt"
EXPORT_SCREEN = "which the export screen counts as a possible commit"


class TestCaptureCallFreeText:
    @pytest.mark.parametrize(
        "free_text",
        [
            "--kind NEVER-RED --reason 'the parser already reads the env var'",
            "--kind NEVER-RED --reason='the loader already skips export lines'",
            "--kind RED --note 'runner declared in pytest.ini, checked before the commit'",
            "--kind RED --note 'runner resolves its cache under HOME'",
        ],
        ids=["reason-naming-env", "attached-reason-naming-export", "note-naming-commit", "note-naming-an-exported-name"],
    )
    def test_should_let_a_capture_run_through_on_its_first_run_whatever_words_its_reason_or_note_text_holds(
        self, tmp_path, free_text
    ):
        command = f"{CAPTURE_CALL_START} {free_text} -- 'pytest tests/test_parser.py'"

        assert check_commit(tmp_path, command=command, cwd=str(git_repo(tmp_path))) is None

    @pytest.mark.parametrize(
        "test_command",
        ["'env FOO=1 pytest tests/test_parser.py'", "'pytest --note x; git commit -m x'"],
        ids=["command-exporting-a-variable", "command-naming-note-before-a-commit"],
    )
    def test_should_still_screen_the_test_command_a_capture_run_executes(self, tmp_path, test_command):
        command = f"{CAPTURE_CALL_START} --kind RED --note 'runner declared in pytest.ini' -- {test_command}"

        possible_commit_reason(tmp_path, command)

    def test_should_name_the_export_screen_and_its_word_before_the_missing_evidence_file(self, tmp_path):
        reason = possible_commit_reason(tmp_path, "echo the parser reads the env var")

        assert "`env`" in reason
        assert 0 <= reason.find(EXPORT_SCREEN) < reason.find("does not exist")

    def test_should_leave_the_export_screen_out_of_a_deny_it_did_not_cause(self, tmp_path):
        reason = possible_commit_reason(tmp_path, COMMIT)

        assert EXPORT_SCREEN not in reason


def guard_chain_commit(paths):
    return f"git diff --cached --quiet && git add {paths} && git commit {TEST_COMMIT_MESSAGE}"


def never_red_repo(tmp_path):
    repo = git_repo(tmp_path)
    (repo / "tests").mkdir()
    return repo


class TestNeverRedEntry:
    @pytest.mark.parametrize(
        "paths",
        [
            "tests/test_parser.py",
            "hooks/tests/check-parser.test.py",
            "src/sum.test.js",
            "src/sum.spec.ts",
            "pkg/parser_test.go",
            "test-parser.sh",
            "tests/test_parser.py src/sum.test.js",
        ],
        ids=["tests-dir", "dot-test-py", "dot-test-js", "dot-spec", "underscore-test", "hyphen-test-sh", "two-tests"],
    )
    def test_should_let_a_commit_through_when_it_stages_only_test_files(self, tmp_path, paths):
        EVIDENCE.write_text(NEVER_RED_ENTRY + GREEN_ENTRY, encoding="utf-8")
        repo = never_red_repo(tmp_path)

        assert check_commit(tmp_path, command=guard_chain_commit(paths), cwd=str(repo), agent_type=RED_VERIFIER) is None

    def test_should_let_a_guard_chain_through_when_each_of_its_git_add_steps_names_only_test_files(self, tmp_path):
        EVIDENCE.write_text(NEVER_RED_ENTRY + GREEN_ENTRY, encoding="utf-8")
        command = (
            "git diff --cached --quiet && git add tests/test_parser.py && git add src/sum.test.js "
            f"&& git commit {TEST_COMMIT_MESSAGE}"
        )

        assert check_commit(tmp_path, command=command, cwd=str(never_red_repo(tmp_path)), agent_type=RED_VERIFIER) is None

    @pytest.mark.parametrize(
        ("paths", "named_path"),
        [
            ("tests/test_parser.py parser.py", "parser.py"),
            ("tests/../parser.py", "tests/../parser.py"),
            ("tests", "tests"),
        ],
        ids=["production-file", "dot-dot-out-of-tests", "whole-tests-dir"],
    )
    def test_should_deny_naming_the_staged_path_that_is_no_test_file(self, tmp_path, paths, named_path):
        EVIDENCE.write_text(NEVER_RED_ENTRY + GREEN_ENTRY, encoding="utf-8")

        reason = check_commit(tmp_path, command=guard_chain_commit(paths), cwd=str(never_red_repo(tmp_path)))

        assert reason is not None
        assert "NEVER-RED" in reason
        assert f"stages {named_path}," in reason

    @pytest.mark.parametrize(
        "paths",
        ["tests/test_parser.py", "tests/test_parser.py src/sum.test.js"],
        ids=["one-test", "two-tests"],
    )
    def test_should_let_a_commit_through_when_it_names_only_test_files_after_its_double_dash(self, tmp_path, paths):
        EVIDENCE.write_text(NEVER_RED_ENTRY + GREEN_ENTRY, encoding="utf-8")
        command = f"git commit {TEST_COMMIT_MESSAGE} -- {paths}"

        assert check_commit(tmp_path, command=command, cwd=str(never_red_repo(tmp_path)), agent_type=RED_VERIFIER) is None

    def test_should_deny_naming_the_path_after_its_double_dash_that_is_no_test_file(self, tmp_path):
        EVIDENCE.write_text(NEVER_RED_ENTRY + GREEN_ENTRY, encoding="utf-8")
        command = f"git commit {TEST_COMMIT_MESSAGE} -- tests/test_parser.py parser.py"

        reason = check_commit(tmp_path, command=command, cwd=str(never_red_repo(tmp_path)))

        assert reason is not None
        assert "NEVER-RED" in reason
        assert "stages parser.py," in reason

    @pytest.mark.parametrize(
        "command",
        [
            f"git add -A && git commit {TEST_COMMIT_MESSAGE}",
            f"git commit -a {TEST_COMMIT_MESSAGE}",
            f"git commit {TEST_COMMIT_MESSAGE}",
            f"git commit {TEST_COMMIT_MESSAGE} --",
            f"git commit -a {TEST_COMMIT_MESSAGE} -- tests/test_parser.py",
        ],
        ids=[
            "add-all-without-the-empty-index-check",
            "commit-all",
            "commit-whatever-the-index-holds",
            "double-dash-naming-no-path",
            "commit-all-beside-named-paths",
        ],
    )
    def test_should_deny_a_commit_whose_staged_paths_the_hook_cannot_read(self, tmp_path, command):
        EVIDENCE.write_text(NEVER_RED_ENTRY + GREEN_ENTRY, encoding="utf-8")

        reason = check_commit(tmp_path, command=command, cwd=str(never_red_repo(tmp_path)))

        assert reason is not None
        assert "NEVER-RED" in reason
        assert "git diff --cached --quiet && git add <test paths>" in reason

    def test_should_deny_a_never_red_entry_that_no_green_entry_follows(self, tmp_path):
        EVIDENCE.write_text(RED_ENTRY + GREEN_ENTRY + NEVER_RED_ENTRY, encoding="utf-8")

        reason = check_commit(tmp_path, command=guard_chain_commit("tests/test_parser.py"), cwd=str(never_red_repo(tmp_path)))

        assert reason is not None
        assert "GREEN entry after its latest RED or NEVER-RED entry" in reason

    def test_should_let_a_production_file_through_when_the_same_attempt_also_holds_a_red_entry(self, tmp_path):
        EVIDENCE.write_text(RED_ENTRY + NEVER_RED_ENTRY + GREEN_ENTRY, encoding="utf-8")
        repo = never_red_repo(tmp_path)

        assert check_commit(tmp_path, command=guard_chain_commit("parser.py"), cwd=str(repo), agent_type=RED_VERIFIER) is None

    def test_should_deny_a_production_file_when_only_a_prior_attempt_holds_a_red_entry(self, tmp_path):
        EVIDENCE.write_text(RED_ENTRY + GREEN_ENTRY + NEVER_RED_ENTRY + GREEN_ENTRY, encoding="utf-8")

        reason = check_commit(tmp_path, command=guard_chain_commit("parser.py"), cwd=str(never_red_repo(tmp_path)))

        assert reason is not None
        assert "stages parser.py," in reason


def green_entry(exit_line):
    return (
        "=== GREEN Mon Nov 16 11:21:30 -03 2026 ===\n"
        "pytest configs/ai-docs/agents-cli/hooks/tests/check-tdd-green-coder-commit-evidence.test.py\n"
        f"{exit_line}"
        "=================== 1 failed, 14 passed in 0.90s ===================\n"
    )


class TestGreenEntryOfAFailingRun:
    @pytest.mark.parametrize(
        ("evidence_text", "command", "recorded"),
        [
            (RED_ENTRY + green_entry("exit: 1\n"), COMMIT, "exit 1"),
            (NEVER_RED_ENTRY + green_entry("exit: 137\n"), guard_chain_commit("tests/test_parser.py"), "exit 137"),
            (RED_ENTRY + green_entry(""), COMMIT, "no `exit:` line"),
        ],
        ids=["failing-run-after-red", "killed-run-after-never-red", "no-exit-line"],
    )
    def test_should_deny_a_commit_naming_the_exit_code_when_the_green_run_did_not_pass(
        self, tmp_path, evidence_text, command, recorded
    ):
        EVIDENCE.write_text(evidence_text, encoding="utf-8")

        reason = check_commit(tmp_path, command=command, cwd=str(never_red_repo(tmp_path)))

        assert reason is not None
        assert f"GREEN entry `=== GREEN Mon Nov 16 11:21:30 -03 2026 ===` records {recorded}" in reason

    def test_should_let_a_commit_through_when_a_passing_green_run_follows_a_failing_one(self, tmp_path):
        EVIDENCE.write_text(RED_ENTRY + green_entry("exit: 1\n") + GREEN_ENTRY, encoding="utf-8")

        assert check_commit(tmp_path, agent_type=RED_VERIFIER) is None


CO_AUTHOR = "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"


def body_message_commit(body_option):
    return guard_chain_commit("tests/test_parser.py").replace(
        TEST_COMMIT_MESSAGE, f"-m 'test(parser): pin the blank-row skip' {body_option} -m '{CO_AUTHOR}'"
    )


class TestCommitMessageTheShellReadsLiterally:
    # Inside single quotes the shell expands nothing, so a body
    # holding a code span, a ref or a glob character stages
    # nothing beyond the git add steps.
    @pytest.mark.parametrize(
        "body_option",
        [
            "-m 'Skip a blank row (the parser read it as zero).'",
            "-m 'Pin the `exit: <code>` line.'",
            "-m 'Fixes the blank-row skip (#103).'",
            "-m 'Covers tests/test_parser.py::test_skip[blank-row].'",
            "-m 'Reads $HOME and ~/notes, *.csv and {a,b} as text.'",
            "-m 'Runs only after git diff --cached --quiet && git add succeed.'",
            "--message 'Fixes the blank-row skip (#103).'",
            "--message='Fixes the blank-row skip (#103).'",
        ],
        ids=[
            "parentheses",
            "backtick",
            "hash",
            "brackets",
            "dollar-tilde-glob-brace",
            "double-ampersand",
            "long-message-option",
            "attached-message-option",
        ],
    )
    def test_should_read_the_staged_test_paths_when_a_single_quoted_message_holds_shell_characters(
        self, tmp_path, body_option
    ):
        EVIDENCE.write_text(NEVER_RED_ENTRY + GREEN_ENTRY, encoding="utf-8")
        command = body_message_commit(body_option)

        assert check_commit(tmp_path, command=command, cwd=str(never_red_repo(tmp_path)), agent_type=RED_VERIFIER) is None

    # The user's report: a guard chain whose messages are all
    # double-quoted. Inside double quotes only $, a backtick
    # and \ before $, `, " or \ are special, so a #, glob,
    # && or escaped quote stages nothing.
    @pytest.mark.parametrize(
        "body",
        [
            "Reads the <test path> > log redirect as text.\n\nSecond paragraph.",
            "Fixes the blank-row skip (#103).",
            "Runs only after git diff --cached --quiet && git add succeed.",
            "Reads *.csv as text.",
            "Covers tests/test_parser.py::test_skip[blank-row].",
            'Prints \\"blank row\\" in the skip message.',
        ],
        ids=["angle-brackets-and-newline", "hash", "double-ampersand", "star", "brackets", "escaped-double-quote"],
    )
    def test_should_read_the_staged_test_paths_when_a_double_quoted_message_holds_text_the_shell_leaves_alone(
        self, tmp_path, body
    ):
        EVIDENCE.write_text(NEVER_RED_ENTRY + GREEN_ENTRY, encoding="utf-8")
        command = (
            'git diff --cached --quiet && git add tests/test_parser.py && git commit -q'
            f' -m "test(parser): pin the blank-row skip" -m "{body}" -m "{CO_AUTHOR}"'
        )

        assert check_commit(tmp_path, command=command, cwd=str(never_red_repo(tmp_path)), agent_type=RED_VERIFIER) is None

    def test_should_read_the_staged_test_paths_when_a_single_quoted_message_holds_a_backslash(self, tmp_path):
        EVIDENCE.write_text(NEVER_RED_ENTRY + GREEN_ENTRY, encoding="utf-8")
        command = body_message_commit("-m 'Reads C:\\Users\\ada\\notes as a Windows path.'")

        assert check_commit(tmp_path, command=command, cwd=str(never_red_repo(tmp_path)), agent_type=RED_VERIFIER) is None

    def test_should_let_a_red_commit_through_when_its_message_holds_a_code_span(self, tmp_path):
        repo = red_commit_repo(tmp_path)
        EVIDENCE.write_text(RED_ENTRY, encoding="utf-8")
        messages = f"-m 'Pins the `exit: <code>` line (#103).' {VERIFIER_RED_MESSAGE}"
        command = red_commit("tests/test_parser.py parser.py", messages)

        assert check_commit(tmp_path, command=command, cwd=str(repo), agent_type=RED_VERIFIER) is None

    @pytest.mark.parametrize(
        "body_option",
        [
            '-m "Pins $(git add parser.py) too."',
            '-m "Pins `git add parser.py` too."',
            "-m 'Pins the skip.'$(git add parser.py)",
            "-m \\' -m 'Pins the skip.'",
            "-m \"$( \" -m '$(git add parser.py)' \" )\"",
            "-m tests*",
        ],
        ids=[
            "double-quoted-substitution",
            "double-quoted-backtick-substitution",
            "substitution-glued-to-a-quoted-message",
            "escaped-quote-before-a-message",
            "nested-double-quote-inside-a-substitution",
            "unquoted-glob-message",
        ],
    )
    def test_should_still_deny_a_never_red_commit_whose_message_can_expand(self, tmp_path, body_option):
        EVIDENCE.write_text(NEVER_RED_ENTRY + GREEN_ENTRY, encoding="utf-8")

        reason = check_commit(tmp_path, command=body_message_commit(body_option), cwd=str(never_red_repo(tmp_path)))

        assert reason is not None
        assert "git diff --cached --quiet && git add <test paths>" in reason


def directory_chain_commit(directories, paths):
    check_dir, add_dir, commit_dir = directories
    return (
        f"git -C {check_dir} diff --cached --quiet && git -C {add_dir} add {paths} "
        f"&& git -C {commit_dir} commit {TEST_COMMIT_MESSAGE}"
    )


class TestNeverRedEntryForAChainRunInAnotherDir:

    def test_should_let_a_commit_through_when_its_git_add_names_only_test_files_in_the_dash_c_repo(self, tmp_path):
        EVIDENCE.write_text(NEVER_RED_ENTRY + GREEN_ENTRY, encoding="utf-8")
        repo = str(never_red_repo(tmp_path))
        command = directory_chain_commit((repo, repo, repo), "tests/test_parser.py src/sum.test.js")

        assert check_commit(tmp_path, command=command, cwd=str(tmp_path), agent_type=RED_VERIFIER) is None

    def test_should_deny_naming_the_production_file_a_dash_c_chain_stages(self, tmp_path):
        EVIDENCE.write_text(NEVER_RED_ENTRY + GREEN_ENTRY, encoding="utf-8")
        repo = str(never_red_repo(tmp_path))
        command = directory_chain_commit((repo, repo, repo), "tests/test_parser.py parser.py")

        reason = check_commit(tmp_path, command=command, cwd=str(tmp_path))

        assert reason is not None
        assert "stages parser.py," in reason

    def test_should_deny_a_dir_pathspec_that_exists_only_in_the_dash_c_repo(self, tmp_path):
        EVIDENCE.write_text(NEVER_RED_ENTRY + GREEN_ENTRY, encoding="utf-8")
        repo = never_red_repo(tmp_path)
        (repo / "tests" / "fixtures").mkdir()
        command = directory_chain_commit((repo, repo, repo), "tests/fixtures")

        reason = check_commit(tmp_path, command=command, cwd=str(tmp_path))

        assert reason is not None
        assert "stages tests/fixtures," in reason

    @pytest.mark.parametrize(
        "directories",
        [("{repo}", "{other}", "{repo}"), ("{repo}", "{repo}", "{other}")],
        ids=["add-in-another-dir", "commit-in-another-dir"],
    )
    def test_should_deny_a_chain_whose_git_steps_run_in_different_dirs(self, tmp_path, directories):
        EVIDENCE.write_text(NEVER_RED_ENTRY + GREEN_ENTRY, encoding="utf-8")
        repo = str(never_red_repo(tmp_path))
        other = str(tmp_path)
        filled = tuple(directory.format(repo=repo, other=other) for directory in directories)

        reason = check_commit(tmp_path, command=directory_chain_commit(filled, "tests/test_parser.py"), cwd=str(tmp_path))

        assert reason is not None
        assert "staged paths cannot be read" in reason

    def test_should_deny_a_chain_where_only_some_git_steps_name_a_dash_c_dir(self, tmp_path):
        EVIDENCE.write_text(NEVER_RED_ENTRY + GREEN_ENTRY, encoding="utf-8")
        repo = str(never_red_repo(tmp_path))
        command = (
            f"git -C {repo} diff --cached --quiet && git add tests/test_parser.py "
            f"&& git -C {repo} commit {TEST_COMMIT_MESSAGE}"
        )

        reason = check_commit(tmp_path, command=command, cwd=repo)

        assert reason is not None
        assert "staged paths cannot be read" in reason


class TestUnstageUnderNeverRedEntry:

    @pytest.mark.parametrize("option", ["--staged", "-S"])
    def test_should_let_a_dash_c_unstage_of_named_files_through(self, tmp_path, option):
        EVIDENCE.write_text(NEVER_RED_ENTRY + GREEN_ENTRY, encoding="utf-8")
        repo = never_red_repo(tmp_path)
        command = f"git -C {repo} restore {option} tests/test_parser.py src/sum.test.js"

        assert check_commit(tmp_path, command=command, cwd=str(tmp_path), agent_type=RED_VERIFIER) is None

    def test_should_let_an_unstage_through_in_a_husky_repo(self, tmp_path):
        EVIDENCE.write_text(NEVER_RED_ENTRY + GREEN_ENTRY, encoding="utf-8")
        repo = husky_repo(tmp_path)
        command = "git restore --staged tests/x.test.py"

        assert check_commit(tmp_path, command=command, cwd=str(repo), agent_type=RED_VERIFIER) is None

    @pytest.mark.parametrize(
        "arguments",
        [
            "--staged .",
            "--staged tests",
            "--staged *.py",
            "--staged ':(glob)tests/*.py'",
            "--staged ../outside.test.py",
            "--staged -W tests/test_parser.py",
            "--staged",
            "tests/test_parser.py",
            "--staged tests/test_parser.py && git -C {repo} checkout -- parser.py",
        ],
        ids=[
            "whole-tree", "directory", "glob", "pathspec-magic", "parent-dir", "worktree-option", "no-path",
            "no-staged-option", "chained-command",
        ],
    )
    def test_should_deny_an_unstage_unless_it_names_only_literal_files(self, tmp_path, arguments):
        EVIDENCE.write_text(NEVER_RED_ENTRY + GREEN_ENTRY, encoding="utf-8")
        repo = never_red_repo(tmp_path)
        command = f"git -C {repo} restore {arguments.format(repo=repo)}"

        reason = check_commit(tmp_path, command=command, cwd=str(tmp_path))

        assert reason is not None
        assert "NEVER-RED" in reason

    def test_should_deny_an_unstage_when_the_evidence_file_holds_no_entry(self, tmp_path):
        repo = never_red_repo(tmp_path)

        possible_commit_reason(tmp_path, f"git -C {repo} restore --staged tests/test_parser.py", cwd=str(tmp_path))


PROSE_MESSAGE ="-m 'docs(skills): reword the RED step' -m 'Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>'"


def prose_chain(paths, commit_options=PROSE_MESSAGE):
    return f"git diff --cached --quiet && git add {paths} && git commit {commit_options}"


def prose_repo(tmp_path):
    repo = git_repo(tmp_path)
    for name in ("SKILL.md", "notes.txt", "lib.py"):
        (repo / name).write_text("first\n", encoding="utf-8")
    commit_all(repo, "seed")
    for name in ("SKILL.md", "notes.txt", "lib.py"):
        (repo / name).write_text("second\n", encoding="utf-8")
    (repo / "NEW.md").write_text("# New\n", encoding="utf-8")
    (repo / "guide.md").mkdir()
    (repo / "guide.md" / "run.py").write_text("print(1)\n", encoding="utf-8")
    return repo


class TestProseOnlyCommitWithNoEvidence:
    @pytest.mark.parametrize(
        "command",
        [
            prose_chain("SKILL.md"),
            prose_chain("NEW.md notes.txt"),
            prose_chain("SKILL.md", "-q --message 'docs: x' --message='Co-Authored-By: Claude'"),
            "git add -- NEW.md",
            "git add NEW.md SKILL.md",
        ],
        ids=["chain-one-prose", "chain-new-and-edited-prose", "chain-long-options", "add-new-prose", "add-two-prose"],
    )
    def test_should_let_the_guard_chain_or_an_add_through_without_evidence_when_every_staged_path_is_prose(
        self, tmp_path, command
    ):
        assert check_commit(tmp_path, command=command, cwd=str(prose_repo(tmp_path))) is None

    @pytest.mark.parametrize(
        "command",
        [
            prose_chain("SKILL.md lib.py"),
            prose_chain("lib.py"),
            prose_chain("'*.md'"),
            prose_chain("guide.md"),
            prose_chain("':(glob)**/*.md'"),
            prose_chain("$F"),
            prose_chain("-- SKILL.md"),
            f"git diff --cached --quiet -- SKILL.md && git add NEW.md && git commit {PROSE_MESSAGE}",
            f"git diff --quiet && git add SKILL.md && git commit {PROSE_MESSAGE}",
            f"git add SKILL.md && git commit {PROSE_MESSAGE}",
            f"git diff --cached --quiet || git add SKILL.md && git commit {PROSE_MESSAGE}",
            f"git diff --cached --quiet '&&' git add SKILL.md && git commit {PROSE_MESSAGE}",
            f"git diff --cached --quiet \\&\\& git add SKILL.md && git commit {PROSE_MESSAGE}",
            prose_chain("SKILL.md") + " && ./release.sh",
            prose_chain("SKILL.md") + "; git commit -am x",
            f"git diff --cached --quiet && git add SKILL.md && git -c core.hooksPath=/tmp/hooks commit {PROSE_MESSAGE}",
            f"git diff --cached --quiet && git add SKILL.md && GIT_INDEX_FILE=/tmp/index git commit {PROSE_MESSAGE}",
            prose_chain("SKILL.md", "-m \"$(./release.sh)\""),
            prose_chain("SKILL.md", f"-a {PROSE_MESSAGE}"),
            prose_chain("SKILL.md", f"--amend {PROSE_MESSAGE}"),
            prose_chain("SKILL.md", f"-i {PROSE_MESSAGE}"),
            prose_chain("SKILL.md", "-F notes.txt"),
            prose_chain("SKILL.md", "-q"),
            f"git commit {PROSE_MESSAGE}",
            "git add -A",
            "git add -- lib.py NEW.md",
        ],
        ids=[
            "prose-and-code",
            "code-only",
            "glob-pathspec",
            "dir-named-like-prose",
            "pathspec-magic",
            "variable-path",
            "add-option-in-chain",
            "diff-of-one-path-misses-other-staged-files",
            "diff-of-the-worktree-misses-the-index",
            "no-diff-check-first",
            "or-chain",
            "quoted-and-makes-the-index-check-a-path-diff",
            "escaped-and-makes-the-index-check-a-path-diff",
            "fourth-step",
            "second-command",
            "dash-c-before-commit",
            "prefix-assignment",
            "substitution-in-message",
            "all-tracked",
            "amend",
            "include-the-index",
            "message-file",
            "no-message-opens-the-editor",
            "lone-commit-commits-the-whole-index",
            "add-all",
            "add-code",
        ],
    )
    def test_should_still_deny_a_commit_or_add_that_can_reach_a_non_prose_file(self, tmp_path, command):
        possible_commit_reason(tmp_path, command, cwd=str(prose_repo(tmp_path)))

    @pytest.mark.parametrize(
        "key",
        ["core.fsmonitor", "trailer.x.cmd", "trailer.x.command"],
        ids=["fsmonitor", "trailer-cmd", "trailer-command"],
    )
    def test_should_still_deny_a_prose_only_commit_in_a_repo_whose_config_runs_a_program(self, tmp_path, key):
        repo = prose_repo(tmp_path)
        git(repo, "config", key, "./release.sh")

        possible_commit_reason(tmp_path, prose_chain("SKILL.md"), cwd=str(repo))

    def test_should_still_deny_a_prose_only_commit_in_a_repo_with_an_active_hook(self, tmp_path):
        repo = prose_repo(tmp_path)
        hook = repo / ".git" / "hooks" / "pre-commit"
        hook.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
        hook.chmod(0o755)

        possible_commit_reason(tmp_path, prose_chain("SKILL.md"), cwd=str(repo))

    def test_should_tell_a_denied_commit_that_the_guard_chain_staging_only_prose_needs_no_evidence(self, tmp_path):
        reason = possible_commit_reason(tmp_path, COMMIT)

        assert "`git diff --cached --quiet && git add <paths> && git commit -m <message>`" in reason

    @pytest.mark.parametrize(
        "command",
        [
            f"git commit SKILL.md notes.txt {PROSE_MESSAGE}",
            f"git commit {PROSE_MESSAGE} -- SKILL.md",
            prose_chain("SKILL.md", f"{PROSE_MESSAGE} --"),
            prose_chain("SKILL.md", f"{PROSE_MESSAGE} --trailer 'Reviewed-by: Ana Souza'"),
            prose_chain("SKILL.md", f"{PROSE_MESSAGE} --trailer='Reviewed-by: Ana Souza'"),
            prose_chain("SKILL.md", f"--quiet {PROSE_MESSAGE}"),
            prose_chain("SKILL.md", "-m'docs: x' -m'Co-Authored-By: Claude'"),
        ],
        ids=[
            "paths-before-messages",
            "paths-after-double-dash",
            "trailing-double-dash",
            "trailer",
            "attached-trailer",
            "long-quiet",
            "attached-short-message",
        ],
    )
    def test_should_deny_a_prose_only_commit_in_a_form_the_git_guard_blocks(self, tmp_path, command):
        possible_commit_reason(tmp_path, command, cwd=str(prose_repo(tmp_path)))


def prose_directory_chain(directories, paths):
    check_dir, add_dir, commit_dir = directories
    return (
        f"git -C {check_dir} diff --cached --quiet && git -C {add_dir} add {paths} "
        f"&& git -C {commit_dir} commit {PROSE_MESSAGE}"
    )


def clean_repo(tmp_path):
    repo = tmp_path / "clean"
    repo.mkdir()
    git(repo, "init", "-q")
    return repo


class TestProseOnlyCommitRunInAnotherDir:

    @pytest.mark.parametrize(
        "command_form",
        [
            lambda repo: prose_directory_chain((repo, repo, repo), "SKILL.md NEW.md"),
            lambda repo: f"git -C {repo} add NEW.md",
        ],
        ids=["guard-chain", "lone-add"],
    )
    def test_should_let_a_call_through_without_evidence_when_it_stages_only_prose_in_the_dash_c_repo(
        self, tmp_path, command_form
    ):
        repo = prose_repo(tmp_path)

        assert check_commit(tmp_path, command=command_form(repo), cwd=str(tmp_path)) is None

    def test_should_deny_a_dir_named_like_prose_that_exists_only_in_the_dash_c_repo(self, tmp_path):
        repo = prose_repo(tmp_path)

        possible_commit_reason(tmp_path, prose_directory_chain((repo, repo, repo), "guide.md"), cwd=str(tmp_path))

    def test_should_deny_a_prose_only_commit_when_the_dash_c_repo_config_runs_a_program(self, tmp_path):
        repo = prose_repo(tmp_path)
        git(repo, "config", "core.fsmonitor", "./release.sh")

        command = prose_directory_chain((repo, repo, repo), "SKILL.md")

        possible_commit_reason(tmp_path, command, cwd=str(clean_repo(tmp_path)))

    def test_should_deny_a_prose_only_commit_when_the_dash_c_repo_has_an_active_hook(self, tmp_path):
        repo = prose_repo(tmp_path)
        hook = repo / ".git" / "hooks" / "pre-commit"
        hook.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
        hook.chmod(0o755)

        command = prose_directory_chain((repo, repo, repo), "SKILL.md")

        possible_commit_reason(tmp_path, command, cwd=str(clean_repo(tmp_path)))

    @pytest.mark.parametrize(
        "directories",
        [("{repo}", "{other}", "{repo}"), ("{repo}", "{repo}", "{other}")],
        ids=["add-in-another-dir", "commit-in-another-dir"],
    )
    def test_should_deny_a_prose_only_chain_whose_git_steps_run_in_different_dirs(self, tmp_path, directories):
        repo = str(prose_repo(tmp_path))
        other = str(clean_repo(tmp_path))
        filled = tuple(directory.format(repo=repo, other=other) for directory in directories)

        possible_commit_reason(tmp_path, prose_directory_chain(filled, "SKILL.md"), cwd=repo)


ASSERTION_FAILURES = {
    "pytest": ASSERTION_FAILURE_OUTPUT,
    "pytest -q": (
        "F....................                                                    [100%]\n"
        "=================================== FAILURES ===================================\n"
        "____________________________________ test_y ____________________________________\n"
        "\n"
        "    def test_y():\n"
        ">       assert 1 == 2\n"
        "E       assert 1 == 2\n"
        "\n"
        "tests/test_x.py:2: AssertionError\n"
        "=========================== short test summary info ============================\n"
        "FAILED tests/test_x.py::test_y - assert 1 == 2\n"
        "1 failed, 20 passed in 7.66s\n"
    ),
    "jest": (
        " FAIL  src/parser.test.ts\n  ● parseAmount › parses a negative amount\n\n"
        "    expect(received).toBe(expected) // Object.is equality\n\n"
        "    Expected: -12.5\n    Received: undefined\n\n" + JEST_SUMMARY
    ),
    "vitest": (
        " FAIL  src/parser.test.ts > parseAmount > parses a negative amount\n"
        "AssertionError: expected undefined to be -12.5 // Object.is equality\n\n"
        "- Expected\n+ Received\n\n- -12.5\n+ undefined\n\n" + VITEST_SUMMARY
    ),
    "go test": (
        "--- FAIL: TestParseAmount (0.00s)\n"
        '    parser_test.go:12: ParseAmount("-12.50") = 0, want -12.5\n' + GO_SUMMARY
    ),
    "node:test": (
        "✖ parses a negative amount (0.8ms)\n"
        "  AssertionError [ERR_ASSERTION]: Expected values to be strictly equal:\n\n"
        "  undefined !== -12.5\n\n" + NODE_SUMMARY
    ),
    "bats": (
        " ✗ parses a negative amount\n   (in test file test/parser.bats, line 7)\n"
        "     `[ \"$output\" = \"-12.50\" ]' failed\n\n" + BATS_SUMMARY
    ),
    "bash suite": (
        "ok - parses a positive amount\nnot ok - parses a negative amount\n"
        "  expected: -12.50\n  actual:   \n" + SHELL_SUMMARY
    ),
}


EARLY_FAILURE_WORDS = {
    "import": "import or module-not-found error",
    "syntax": "syntax error",
    "typecheck": "compile or typecheck error",
    "compile": "compile or typecheck error",
    "not-implemented": "not-implemented throw",
}


class TestRedOutputClassification:
    @pytest.mark.parametrize("output", ASSERTION_FAILURES.values(), ids=ASSERTION_FAILURES.keys())
    def test_should_accept_a_red_run_whose_test_failed_on_an_assertion(self, output):
        problem = load_hook_module().get_red_output_problem(output)

        assert problem is None

    @pytest.mark.parametrize(
        ("kind", "output"),
        [(kind, output) for (_, kind), output in EARLY_FAILURES.items()],
        ids=[f"{runner}-{kind}" for runner, kind in EARLY_FAILURES],
    )
    def test_should_reject_a_red_run_that_failed_before_any_assertion_ran(self, kind, output):
        problem = load_hook_module().get_red_output_problem(output)

        assert problem is not None
        assert EARLY_FAILURE_WORDS[kind] in problem

    def test_should_reject_a_red_run_that_failed_and_also_showed_an_import_error(self):
        output = EARLY_FAILURES[("pytest", "import")] + ASSERTION_FAILURE_OUTPUT

        problem = load_hook_module().get_red_output_problem(output)

        assert problem is not None
        assert "import or module-not-found error" in problem

    def test_should_reject_red_output_from_a_runner_the_hook_cannot_read(self):
        problem = load_hook_module().get_red_output_problem("2 failed, 7 passed\n")

        assert problem is not None
        assert "no test runner this hook reads" in problem

    def test_should_reject_a_known_runner_that_failed_without_a_failed_assertion(self):
        problem = load_hook_module().get_red_output_problem(" FAIL  src/parser.test.ts\n" + JEST_SUMMARY)

        assert problem is not None
        assert "no failed assertion" in problem


def red_and_green_capture_records(red_log_option, red=RED_ENTRY):
    red_call = f"{CAPTURE_SCRIPT_CALL} --label {RUN_LABEL}{red_log_option} --kind RED -- 'pytest'"
    green_call = f"{CAPTURE_SCRIPT_CALL} --label {RUN_LABEL} --kind GREEN -- 'pytest'"
    return [
        *RUN_RECORDS_START,
        *bash_run_records("toolu_01RedCapture", red_call, f"{red}{get_stamp_line(red)}\n"),
        *bash_run_records("toolu_01GreenCapture", green_call, f"{GREEN_ENTRY}{get_stamp_line(GREEN_ENTRY)}\n"),
    ]


def check_red_verifier_commit(tmp_path, records):
    return check_commit_as_written(tmp_path, records, agent_type=RED_VERIFIER)


class TestRedEntryRawOutput:
    @pytest.mark.parametrize(
        "red_log_option",
        ["", " --log red-output.txt"],
        ids=["no-log", "relative-log-path"],
    )
    def test_should_deny_a_red_entry_whose_capture_saved_no_raw_log_by_absolute_path(self, tmp_path, red_log_option):
        EVIDENCE.write_text(RED_ENTRY + GREEN_ENTRY, encoding="utf-8")

        reason = check_red_verifier_commit(tmp_path, red_and_green_capture_records(red_log_option))

        assert reason is not None
        assert "no absolute `--log <path>`" in reason

    def test_should_deny_a_raw_log_that_cannot_be_read(self, tmp_path):
        EVIDENCE.write_text(RED_ENTRY + GREEN_ENTRY, encoding="utf-8")
        missing_log = RAW_LOG_DIR / "never-written.txt"

        reason = check_red_verifier_commit(tmp_path, red_and_green_capture_records(f" --log {missing_log}"))

        assert reason is not None
        assert f"{missing_log}, which cannot be read" in reason

    def test_should_deny_a_raw_log_that_summarizes_the_run_instead_of_copying_its_output(self, tmp_path):
        EVIDENCE.write_text(RED_ENTRY + GREEN_ENTRY, encoding="utf-8")
        summary = write_dated_file(RAW_LOG_DIR / "summary.txt", "The parser tests failed: 3 of 15, all on assertions.\n")

        reason = check_red_verifier_commit(tmp_path, red_and_green_capture_records(f" --log {summary}"))

        assert reason is not None
        assert "does not end with the output lines its entry recorded" in reason

    def test_should_deny_a_raw_log_written_after_its_red_run_finished(self, tmp_path):
        EVIDENCE.write_text(RED_ENTRY + GREEN_ENTRY, encoding="utf-8")
        log = write_dated_file(RAW_LOG_DIR / "late.txt", raw_log_text(RED_ENTRY), written_at=time.time())

        reason = check_red_verifier_commit(tmp_path, red_and_green_capture_records(f" --log {log}"))

        assert reason is not None
        assert "was written after its RED run finished" in reason

    def test_should_deny_a_red_run_whose_raw_log_shows_a_missing_module(self, tmp_path):
        import_failure = EARLY_FAILURES[("pytest", "import")]
        red = with_log_digest(RED_ENTRY_WITHOUT_LOG_DIGEST, import_failure)
        EVIDENCE.write_text(red + GREEN_ENTRY, encoding="utf-8")
        log = write_dated_file(RAW_LOG_DIR / "import.txt", raw_log_text(red, import_failure))

        reason = check_red_verifier_commit(tmp_path, red_and_green_capture_records(f" --log {log}", red=red))

        assert reason is not None
        assert "import or module-not-found error" in reason

    def test_should_deny_a_red_entry_that_records_no_sha256_of_its_raw_log(self, tmp_path):
        red = RED_ENTRY_WITHOUT_LOG_DIGEST
        EVIDENCE.write_text(red + GREEN_ENTRY, encoding="utf-8")

        reason = check_red_verifier_commit(tmp_path, red_and_green_capture_records(raw_log_option(red), red=red))

        assert reason is not None
        assert "records no `log-sha256:` digest of its raw log" in reason

    def test_should_deny_a_raw_log_whose_bytes_changed_after_its_entry_recorded_their_sha256(self, tmp_path):
        EVIDENCE.write_text(RED_ENTRY + GREEN_ENTRY, encoding="utf-8")
        edited_output = ASSERTION_FAILURE_OUTPUT.replace("assert None ==", "assert Decimal('12.50') ==")
        log = write_dated_file(RAW_LOG_DIR / "edited.txt", raw_log_text(RED_ENTRY, edited_output))

        reason = check_red_verifier_commit(tmp_path, red_and_green_capture_records(f" --log {log}"))

        assert reason is not None
        assert "does not match the sha256 its entry recorded" in reason

    def test_should_deny_a_red_entry_that_copied_no_output_line_under_its_exit_line(self, tmp_path):
        red = with_log_digest(red_entry(PAST_STAMP, "exit: 1\n"))
        EVIDENCE.write_text(red + GREEN_ENTRY, encoding="utf-8")

        reason = check_red_verifier_commit(tmp_path, red_and_green_capture_records(raw_log_option(red), red=red))

        assert reason is not None
        assert "records no output line under its `exit:` line" in reason


RED_LOG_MESSAGE = f"-m 'RED output: {raw_log_path(RED_ENTRY)}'"


def named_path_red_commit(paths, messages):
    return f"git commit {RED_COMMIT_SUBJECT} {messages} {CO_AUTHOR_MESSAGE} -- {paths}"


def dated_symlink(link, target):
    write_dated_file(target, "import pytest\n")
    link.symlink_to(target)
    return link


class TestRedCommitOfTestsAndStubs:

    @pytest.fixture(params=[red_commit, named_path_red_commit], ids=["staged", "explicit-paths"])
    def commit_with_paths(self, request):
        return request.param

    def test_should_deny_a_red_commit_that_stages_no_test_file(self, tmp_path, commit_with_paths):
        repo = red_commit_repo(tmp_path)
        EVIDENCE.write_text(RED_ENTRY, encoding="utf-8")
        command = commit_with_paths("parser.py", RED_LOG_MESSAGE)

        reason = check_commit(tmp_path, command=command, cwd=str(repo), agent_type=RED_VERIFIER)

        assert reason is not None
        assert "stages no test file" in reason

    def test_should_deny_a_red_commit_whose_stub_changed_after_the_red_run(self, tmp_path, commit_with_paths):
        repo = red_commit_repo(tmp_path, stub_written_at=time.time())
        EVIDENCE.write_text(RED_ENTRY, encoding="utf-8")
        command = commit_with_paths("tests/test_parser.py parser.py", RED_LOG_MESSAGE)

        reason = check_commit(tmp_path, command=command, cwd=str(repo), agent_type=RED_VERIFIER)

        assert reason is not None
        assert "parser.py changed after its RED run" in reason

    # Each entry predates the RED run, so only the literal-file
    # check can deny it: git add reads the word as a whole dir,
    # as an option or as pathspec magic, and a symlink dates a
    # file outside the repo instead of the one staged.
    @pytest.mark.parametrize(
        ("path_word", "make_entry"),
        [
            ("fixtures", lambda repo: write_dated_file(repo / "fixtures" / "amounts.csv", "-12.50\n").parent),
            (":(exclude)notes.txt", lambda repo: write_dated_file(repo / ":(exclude)notes.txt", "")),
            ("tests/conftest.py", lambda repo: dated_symlink(repo / "tests" / "conftest.py", repo.parent / "conftest.py")),
        ],
        ids=["dir", "pathspec-magic", "symlink-out-of-the-repo"],
    )
    def test_should_deny_a_red_commit_of_anything_but_a_literal_file_inside_its_repo(
        self, tmp_path, commit_with_paths, path_word, make_entry
    ):
        repo = red_commit_repo(tmp_path)
        entry = make_entry(repo)
        os.utime(entry, (0, 0), follow_symlinks=False)
        EVIDENCE.write_text(RED_ENTRY, encoding="utf-8")
        command = commit_with_paths(f"tests/test_parser.py '{path_word}'", RED_LOG_MESSAGE)

        reason = check_commit(tmp_path, command=command, cwd=str(repo), agent_type=RED_VERIFIER)

        assert reason is not None
        assert f"{path_word} is no literal file inside" in reason

    def test_should_deny_a_red_commit_staging_an_option_like_file_name(self, tmp_path):
        repo = red_commit_repo(tmp_path)
        write_dated_file(repo / "-A", "")
        EVIDENCE.write_text(RED_ENTRY, encoding="utf-8")
        command = red_commit("tests/test_parser.py '-A'", RED_LOG_MESSAGE)

        reason = check_commit(tmp_path, command=command, cwd=str(repo), agent_type=RED_VERIFIER)

        assert reason is not None
        assert "-A is no literal file inside" in reason

    @pytest.mark.parametrize(
        "command",
        [
            f"git commit {RED_COMMIT_SUBJECT} {RED_LOG_MESSAGE} {CO_AUTHOR_MESSAGE} --",
            (
                "git diff --cached --quiet && git add tests/test_parser.py && git commit "
                f"{RED_COMMIT_SUBJECT} {RED_LOG_MESSAGE} {CO_AUTHOR_MESSAGE} -- parser.py"
            ),
            f"git commit {RED_COMMIT_SUBJECT} {RED_LOG_MESSAGE} {CO_AUTHOR_MESSAGE} -- tests/*.py",
        ],
        ids=["double-dash-naming-no-path", "chain-whose-commit-also-names-paths", "glob-after-double-dash"],
    )
    def test_should_deny_a_red_commit_whose_named_paths_the_hook_cannot_read(self, tmp_path, command):
        repo = red_commit_repo(tmp_path)
        EVIDENCE.write_text(RED_ENTRY, encoding="utf-8")

        reason = check_commit(tmp_path, command=command, cwd=str(repo), agent_type=RED_VERIFIER)

        assert reason is not None
        assert "staged paths cannot be read off its text" in reason


GREEN_COMMIT = f"git diff --cached --quiet && git add parser.py && git commit -m 'feat(parser): parse negative amounts' {CO_AUTHOR_MESSAGE}"


def red_proof_message(log_path, digest):
    return f"RED output: {log_path}\nRED sha256: {digest}"


VERIFIER_RED_MESSAGE = f"{RED_LOG_MESSAGE} -m 'RED sha256: {recorded_log_digest(RED_ENTRY)}'"


def red_verifier_records():
    return [prompt_record("Files: tests/test_parser.py parser.py"), *capture_records_for_typed_entries()]


class TestRedVerifierCommit:
    def test_should_let_its_red_commit_of_tests_and_stubs_through_when_its_message_names_the_raw_log_and_its_sha256(
        self, tmp_path
    ):
        repo = red_commit_repo(tmp_path)
        EVIDENCE.write_text(RED_ENTRY, encoding="utf-8")
        command = red_commit("tests/test_parser.py parser.py", VERIFIER_RED_MESSAGE)

        reason = check_commit_as_written(
            tmp_path, red_verifier_records(), command=command, cwd=str(repo), agent_type=RED_VERIFIER
        )

        assert reason is None

    @pytest.mark.parametrize(
        ("cwd_part", "directory_option", "paths"),
        [
            ("", "", "tests/test_parser.py parser.py"),
            ("", "", "tests/test_parser.py"),
            ("..", "-C repo ", "tests/test_parser.py parser.py"),
        ],
        ids=["test-and-stub", "test-only", "dash-c-dir"],
    )
    def test_should_let_its_red_commit_through_when_it_names_its_tests_and_stubs_after_the_double_dash(
        self, tmp_path, cwd_part, directory_option, paths
    ):
        repo = red_commit_repo(tmp_path)
        EVIDENCE.write_text(RED_ENTRY, encoding="utf-8")
        command = named_path_red_commit(paths, VERIFIER_RED_MESSAGE).replace("git commit", f"git {directory_option}commit", 1)

        reason = check_commit_as_written(
            tmp_path, red_verifier_records(), command=command, cwd=str(repo / cwd_part), agent_type=RED_VERIFIER
        )

        assert reason is None

    def test_should_deny_its_red_commit_naming_paths_after_the_double_dash_when_the_message_names_no_raw_log(
        self, tmp_path
    ):
        repo = red_commit_repo(tmp_path)
        EVIDENCE.write_text(RED_ENTRY, encoding="utf-8")
        command = named_path_red_commit("tests/test_parser.py parser.py", "-m 'RED output: see the evidence file'")

        reason = check_commit_as_written(
            tmp_path, red_verifier_records(), command=command, cwd=str(repo), agent_type=RED_VERIFIER
        )

        assert reason is not None
        assert f"names no raw log of its RED run ({raw_log_path(RED_ENTRY)})" in reason

    def test_should_deny_its_red_commit_naming_paths_after_the_double_dash_when_the_message_lacks_the_recorded_sha256(
        self, tmp_path
    ):
        repo = red_commit_repo(tmp_path)
        EVIDENCE.write_text(RED_ENTRY, encoding="utf-8")
        command = named_path_red_commit("tests/test_parser.py parser.py", RED_LOG_MESSAGE)

        reason = check_commit_as_written(
            tmp_path, red_verifier_records(), command=command, cwd=str(repo), agent_type=RED_VERIFIER
        )

        assert reason is not None
        assert f"RED sha256: {recorded_log_digest(RED_ENTRY)}" in reason

    def test_should_record_the_sha256_and_raw_log_it_pins_in_the_owner_only_pin_store_when_it_lets_its_red_commit_through(
        self, tmp_path
    ):
        repo = red_commit_repo(tmp_path)
        EVIDENCE.write_text(RED_ENTRY, encoding="utf-8")
        command = red_commit("tests/test_parser.py parser.py", VERIFIER_RED_MESSAGE)

        check_commit_as_written(tmp_path, red_verifier_records(), command=command, cwd=str(repo), agent_type=RED_VERIFIER)

        assert RED_PIN_STORE.read_text(encoding="utf-8") == f"{recorded_log_digest(RED_ENTRY)}\t{raw_log_path(RED_ENTRY)}\n"
        assert (RED_PIN_DIR.stat().st_mode & 0o777, RED_PIN_STORE.stat().st_mode & 0o777) == (0o700, 0o600)

    def test_should_record_no_pin_when_it_denies_its_red_commit(self, tmp_path):
        repo = red_commit_repo(tmp_path)
        EVIDENCE.write_text(RED_ENTRY, encoding="utf-8")
        command = red_commit("tests/test_parser.py parser.py", RED_LOG_MESSAGE)

        reason = check_commit_as_written(
            tmp_path, red_verifier_records(), command=command, cwd=str(repo), agent_type=RED_VERIFIER
        )

        assert reason is not None
        assert not RED_PIN_STORE.exists()

    def test_should_deny_its_red_commit_when_the_message_names_the_raw_log_but_not_the_sha256_its_entry_recorded(
        self, tmp_path
    ):
        repo = red_commit_repo(tmp_path)
        EVIDENCE.write_text(RED_ENTRY, encoding="utf-8")
        command = red_commit("tests/test_parser.py parser.py", RED_LOG_MESSAGE)

        reason = check_commit_as_written(
            tmp_path, red_verifier_records(), command=command, cwd=str(repo), agent_type=RED_VERIFIER
        )

        assert reason is not None
        assert f"RED sha256: {recorded_log_digest(RED_ENTRY)}" in reason

    def test_should_deny_its_red_commit_when_the_message_names_no_raw_log(self, tmp_path):
        repo = red_commit_repo(tmp_path)
        EVIDENCE.write_text(RED_ENTRY, encoding="utf-8")
        command = red_commit("tests/test_parser.py parser.py", "-m 'RED output: see the evidence file'")

        reason = check_commit_as_written(
            tmp_path, red_verifier_records(), command=command, cwd=str(repo), agent_type=RED_VERIFIER
        )

        assert reason is not None
        assert f"names no raw log of its RED run ({raw_log_path(RED_ENTRY)})" in reason

    def test_should_deny_its_commit_through_the_hook_its_frontmatter_names_when_home_links_this_repo_hooks(
        self, tmp_path
    ):
        transcript_path = write_agent_transcript(tmp_path, [prompt_record("Files: tests/test_parser.py")])
        (tmp_path / ".claude").mkdir()
        (tmp_path / ".claude" / "hooks").symlink_to(HOOKS_DIR)
        named_hook = shlex.split(frontmatter_pretooluse_command(RED_VERIFIER_FILE))[2]

        result = subprocess.run(
            ["bash", "-c", f"python3 {named_hook}"],
            input=json.dumps(payload(COMMIT, transcript_path, agent_type=RED_VERIFIER)),
            capture_output=True,
            text=True,
            check=False,
            env={**os.environ, "HOME": str(tmp_path)},
        )

        assert deny_reason(result) is not None


GIT_IDENTITY =("-c", "user.name=Ana Ribeiro", "-c", "user.email=ana.ribeiro@example.com")


VERIFIER_COMMITTED_AT = RUN_START - timedelta(minutes=1)
TEST_AND_STUB = ("tests/test_parser.py", "parser.py")


RED_PIN_LINES = re.compile(r"^RED output: (\S+)\nRED sha256: ([0-9a-f]{64})$", re.MULTILINE)
STORED_FROM_MESSAGE = object()


def store_red_pins(pins):
    RED_PIN_DIR.mkdir(mode=0o700, exist_ok=True)
    RED_PIN_STORE.write_text("".join(f"{digest}\t{log_path}\n" for digest, log_path in pins), encoding="utf-8")
    RED_PIN_STORE.chmod(0o600)


@dataclass(frozen=True)
class RedCommitOptions:

    on_side_branch: bool = False
    committed_at: datetime = VERIFIER_COMMITTED_AT
    red_paths: tuple = TEST_AND_STUB
    stored_pins: object = STORED_FROM_MESSAGE
    message_file: bool = False


def per_layer_repo(tmp_path, red_message, options=RedCommitOptions()):
    on_side_branch, committed_at, red_paths, stored_pins, message_file = (
        options.on_side_branch,
        options.committed_at,
        options.red_paths,
        options.stored_pins,
        options.message_file,
    )
    repo = red_commit_repo(tmp_path)
    write_dated_file(repo / "README.md", "# parser\n")
    git(repo, "add", "README.md")
    git(repo, *GIT_IDENTITY, "commit", "-q", "-m", "docs: add the readme")
    if on_side_branch:
        git(repo, "checkout", "-q", "-b", "red-side")
    git(repo, "add", *red_paths)
    full_message = f"test(parser): pin negative amounts\n\n{red_message}\n"
    if message_file:
        message_path = tmp_path / "red-commit-message.txt"
        message_path.write_text(full_message, encoding="utf-8")
        message_options = ["-F", str(message_path)]
    else:
        message_options = ["-m", "test(parser): pin negative amounts", "-m", red_message]
    subprocess.run(
        ["git", "-C", str(repo), *GIT_IDENTITY, "commit", "-q", *message_options],
        check=True,
        capture_output=True,
        env={**GIT_ENV, "GIT_COMMITTER_DATE": committed_at.isoformat()},
    )
    pins = [(digest, log) for log, digest in RED_PIN_LINES.findall(red_message)] if stored_pins is STORED_FROM_MESSAGE else stored_pins
    if pins:
        store_red_pins(pins)
    if on_side_branch:
        git(repo, "checkout", "-q", "-")
    (repo / "parser.py").write_text("from decimal import Decimal\n\n\ndef parse_amount(text):\n    return Decimal(text)\n")
    return repo


def verifier_red_entry_and_log():
    EVIDENCE.write_text(RED_ENTRY + GREEN_ENTRY, encoding="utf-8")
    return write_dated_file(raw_log_path(RED_ENTRY), raw_log_text(RED_ENTRY))


def per_layer_green_records():
    green_call = f"{CAPTURE_SCRIPT_CALL} --label {RUN_LABEL} --kind GREEN -- 'pytest'"
    green_run = bash_run_records("toolu_01GreenOnly", green_call, f"{GREEN_ENTRY}{get_stamp_line(GREEN_ENTRY)}\n")
    return [*RUN_RECORDS_START, *green_run]


EDITED_FAILURE_OUTPUT = ASSERTION_FAILURE_OUTPUT.replace("assert None ==", "assert Decimal('12.50') ==")

BEFORE_THE_RED_RUN = datetime(2026, 11, 16, 14, 0, tzinfo=timezone.utc)


def check_green_commit(tmp_path, repo):
    return check_commit_as_written(tmp_path, per_layer_green_records(), command=GREEN_COMMIT, cwd=str(repo))


class TestPerLayerGreenCommitOnTheVerifierRedCapture:
    def test_should_let_the_green_commit_through_when_a_red_commit_in_head_history_pins_the_red_entry_log_and_sha256(
        self, tmp_path
    ):
        red_log = verifier_red_entry_and_log()
        repo = per_layer_repo(tmp_path, red_proof_message(red_log, recorded_log_digest(RED_ENTRY)))

        assert check_green_commit(tmp_path, repo) is None

    @pytest.mark.parametrize("message_file", [False, True], ids=["message-option", "message-file"])
    def test_should_deny_the_green_commit_when_the_red_commit_pins_the_red_entry_but_the_hook_never_stored_that_pin(
        self, tmp_path, message_file
    ):
        red_log = verifier_red_entry_and_log()
        message = red_proof_message(red_log, recorded_log_digest(RED_ENTRY))
        repo = per_layer_repo(tmp_path, message, RedCommitOptions(stored_pins=(), message_file=message_file))

        reason = check_green_commit(tmp_path, repo)

        assert reason is not None
        assert "RED entry" in reason and "matches no evidence-stamp line" in reason

    def test_should_deny_the_green_commit_when_the_stored_pin_names_another_raw_log_than_the_red_commit(self, tmp_path):
        red_log = verifier_red_entry_and_log()
        message = red_proof_message(red_log, recorded_log_digest(RED_ENTRY))
        stored = [(recorded_log_digest(RED_ENTRY), str(RAW_LOG_DIR / "other-run.txt"))]
        repo = per_layer_repo(tmp_path, message, RedCommitOptions(stored_pins=stored))

        reason = check_green_commit(tmp_path, repo)

        assert reason is not None
        assert "RED entry" in reason and "matches no evidence-stamp line" in reason

    @pytest.mark.parametrize(
        "spoil_store",
        [
            lambda: RED_PIN_STORE.unlink(),
            lambda: RED_PIN_STORE.chmod(0o000),
            lambda: RED_PIN_STORE.chmod(0o666),
            lambda: RED_PIN_DIR.chmod(0o777),
            lambda: (RED_PIN_STORE.rename(RED_PIN_DIR / "real-pins.txt"), RED_PIN_STORE.symlink_to(RED_PIN_DIR / "real-pins.txt")),
        ],
        ids=["missing", "unreadable", "writable-by-others", "dir-writable-by-others", "symlink"],
    )
    def test_should_deny_the_green_commit_when_the_pin_store_cannot_be_trusted(self, tmp_path, spoil_store):
        red_log = verifier_red_entry_and_log()
        repo = per_layer_repo(tmp_path, red_proof_message(red_log, recorded_log_digest(RED_ENTRY)))
        spoil_store()

        reason = check_green_commit(tmp_path, repo)

        assert reason is not None
        assert "RED entry" in reason and "matches no evidence-stamp line" in reason

    def test_should_deny_the_green_commit_when_the_red_commit_pinning_the_log_sits_on_a_branch_head_does_not_reach(
        self, tmp_path
    ):
        red_log = verifier_red_entry_and_log()
        message = red_proof_message(red_log, recorded_log_digest(RED_ENTRY))
        repo = per_layer_repo(tmp_path, message, RedCommitOptions(on_side_branch=True))

        reason = check_green_commit(tmp_path, repo)

        assert reason is not None
        assert "RED entry" in reason and "matches no evidence-stamp line" in reason

    def test_should_deny_the_green_commit_when_the_red_commit_pins_another_log_than_the_red_entry_recorded(self, tmp_path):
        verifier_red_entry_and_log()
        other_log = write_dated_file(RAW_LOG_DIR / "other-run.txt", ASSERTION_FAILURE_OUTPUT)
        other_digest = hashlib.sha256(ASSERTION_FAILURE_OUTPUT.encode()).hexdigest()
        repo = per_layer_repo(tmp_path, red_proof_message(other_log, other_digest))

        reason = check_green_commit(tmp_path, repo)

        assert reason is not None
        assert "RED entry" in reason and "matches no evidence-stamp line" in reason

    def test_should_deny_the_green_commit_when_the_named_red_log_changed_after_the_red_commit_pinned_its_sha256(
        self, tmp_path
    ):
        red_log = verifier_red_entry_and_log()
        repo = per_layer_repo(tmp_path, red_proof_message(red_log, recorded_log_digest(RED_ENTRY)))
        write_dated_file(red_log, raw_log_text(RED_ENTRY, EDITED_FAILURE_OUTPUT))

        reason = check_green_commit(tmp_path, repo)

        assert reason is not None
        assert "whose sha256 does not match the sha256 its entry recorded" in reason

    def test_should_deny_the_green_commit_when_the_red_entry_and_its_log_were_both_rewritten_after_the_red_commit(
        self, tmp_path
    ):
        red_log = verifier_red_entry_and_log()
        repo = per_layer_repo(tmp_path, red_proof_message(red_log, recorded_log_digest(RED_ENTRY)))
        forged_entry = with_log_digest(RED_ENTRY_WITHOUT_LOG_DIGEST, EDITED_FAILURE_OUTPUT)
        EVIDENCE.write_text(forged_entry + GREEN_ENTRY, encoding="utf-8")
        write_dated_file(red_log, raw_log_text(forged_entry, EDITED_FAILURE_OUTPUT))

        reason = check_green_commit(tmp_path, repo)

        assert reason is not None
        assert "RED entry" in reason and "matches no evidence-stamp line" in reason

    def test_should_deny_the_green_commit_when_the_red_commit_pinning_the_log_predates_the_red_run(self, tmp_path):
        red_log = verifier_red_entry_and_log()
        message = red_proof_message(red_log, recorded_log_digest(RED_ENTRY))
        repo = per_layer_repo(tmp_path, message, RedCommitOptions(committed_at=BEFORE_THE_RED_RUN))

        reason = check_green_commit(tmp_path, repo)

        assert reason is not None
        assert "RED entry" in reason and "matches no evidence-stamp line" in reason

    def test_should_deny_the_green_commit_when_the_red_commit_pinning_the_log_holds_no_test_file(self, tmp_path):
        red_log = verifier_red_entry_and_log()
        message = red_proof_message(red_log, recorded_log_digest(RED_ENTRY))
        repo = per_layer_repo(tmp_path, message, RedCommitOptions(red_paths=("parser.py",)))

        reason = check_green_commit(tmp_path, repo)

        assert reason is not None
        assert "RED entry" in reason and "matches no evidence-stamp line" in reason

    def test_should_deny_the_green_commit_when_the_pinned_red_log_is_a_symlink(self, tmp_path):
        red_log = verifier_red_entry_and_log()
        link = RAW_LOG_DIR / "red-link.txt"
        link.symlink_to(red_log)
        repo = per_layer_repo(tmp_path, red_proof_message(link, recorded_log_digest(RED_ENTRY)))

        reason = check_green_commit(tmp_path, repo)

        assert reason is not None
        assert f"saved its raw output to {link}, which cannot be read" in reason

    def test_should_deny_the_green_commit_when_the_pinned_red_log_sits_in_the_repo_rather_than_the_tmp_dir(
        self, tmp_path
    ):
        verifier_red_entry_and_log()
        repo_log = tmp_path / "repo" / "red.txt"
        repo = per_layer_repo(tmp_path, red_proof_message(repo_log, recorded_log_digest(RED_ENTRY)))
        write_dated_file(repo_log, raw_log_text(RED_ENTRY))

        reason = check_green_commit(tmp_path, repo)

        assert reason is not None
        assert "RED entry" in reason and "matches no evidence-stamp line" in reason

    def test_should_deny_the_green_commit_when_its_green_capture_launched_before_the_red_commit_landed(self, tmp_path):
        red_log = verifier_red_entry_and_log()
        message = red_proof_message(red_log, recorded_log_digest(RED_ENTRY))
        repo = per_layer_repo(tmp_path, message, RedCommitOptions(committed_at=datetime.now(timezone.utc)))

        reason = check_green_commit(tmp_path, repo)

        assert reason is not None
        assert "GREEN capture started before its RED" in reason

    def test_should_deny_the_green_commit_when_its_green_capture_launched_before_the_red_entry_finished_though_after_the_red_commit_date(
        self, tmp_path
    ):
        # The committer date is the committer's to set, so the
        # time the capture script wrote into the RED entry's own
        # header also bounds the GREEN launch, dated RUN_START.
        run_second = RUN_START.replace(microsecond=0)
        late_red_entry = with_log_digest(
            RED_ENTRY_WITHOUT_LOG_DIGEST.replace("Mon Nov 16 11:18:55 -03 2026", date_stamp(run_second + timedelta(seconds=1)))
        )
        EVIDENCE.write_text(late_red_entry + GREEN_ENTRY, encoding="utf-8")
        red_log = write_dated_file(raw_log_path(late_red_entry), raw_log_text(late_red_entry))
        message = red_proof_message(red_log, recorded_log_digest(late_red_entry))
        repo = per_layer_repo(tmp_path, message, RedCommitOptions(committed_at=run_second - timedelta(seconds=1)))

        reason = check_green_commit(tmp_path, repo)

        assert reason is not None
        assert "GREEN capture started before its RED" in reason

    def test_should_deny_the_green_commit_when_its_own_run_captured_no_green_entry(self, tmp_path):
        red_log = verifier_red_entry_and_log()
        repo = per_layer_repo(tmp_path, red_proof_message(red_log, recorded_log_digest(RED_ENTRY)))

        reason = check_commit_as_written(tmp_path, RUN_RECORDS_START, command=GREEN_COMMIT, cwd=str(repo))

        assert reason is not None
        assert "GREEN entry" in reason and "matches no evidence-stamp line" in reason


def session_repo(tmp_path):
    session_dir = tmp_path / "session"
    session_dir.mkdir()
    return git_repo(session_dir)


def repo_without_red_commit(parent):
    repo = red_commit_repo(parent)
    write_dated_file(repo / "README.md", "# parser\n")
    git(repo, "add", "README.md")
    git(repo, *GIT_IDENTITY, "commit", "-q", "-m", "docs: add the readme")
    return repo


def check_green_add_from(tmp_path, staged_repo, cwd_repo):
    command = f"git -C {staged_repo} add parser.py"
    return check_commit_as_written(tmp_path, per_layer_green_records(), command=command, cwd=str(cwd_repo))


class TestPerLayerGreenAddRunInAnotherRepo:
    def test_should_vouch_a_red_entry_from_the_dash_c_repo_red_commit_when_staging_with_git_dash_c_add_from_a_cwd_in_another_repo(
        self, tmp_path
    ):
        red_log = verifier_red_entry_and_log()
        staged_repo = per_layer_repo(tmp_path, red_proof_message(red_log, recorded_log_digest(RED_ENTRY)))

        reason = check_green_add_from(tmp_path, staged_repo, cwd_repo=session_repo(tmp_path))

        assert reason is None, reason

    def test_should_deny_the_git_dash_c_add_when_no_red_commit_in_either_repo_vouches_for_the_red_entry(self, tmp_path):
        red_log = verifier_red_entry_and_log()
        store_red_pins([(recorded_log_digest(RED_ENTRY), str(red_log))])
        staged_repo = repo_without_red_commit(tmp_path)

        reason = check_green_add_from(tmp_path, staged_repo, cwd_repo=session_repo(tmp_path))

        assert reason is not None
        assert "RED entry" in reason and "matches no evidence-stamp line" in reason

    def test_should_deny_the_git_dash_c_add_when_only_the_cwd_repo_holds_the_red_commit_vouching_for_the_red_entry(
        self, tmp_path
    ):
        red_log = verifier_red_entry_and_log()
        session_dir = tmp_path / "session"
        session_dir.mkdir()
        cwd_repo = per_layer_repo(session_dir, red_proof_message(red_log, recorded_log_digest(RED_ENTRY)))
        staged_repo = repo_without_red_commit(tmp_path)

        reason = check_green_add_from(tmp_path, staged_repo, cwd_repo=cwd_repo)

        assert reason is not None
        assert "RED entry" in reason and "matches no evidence-stamp line" in reason


class TestRedDigestPinOutsideTheVerifier:
    def test_should_let_a_tdd_green_coder_green_commit_through_whose_message_carries_a_red_sha256_line_but_leave_the_pin_store_unchanged(
        self, tmp_path
    ):
        red_log = verifier_red_entry_and_log()
        digest = recorded_log_digest(RED_ENTRY)
        repo = per_layer_repo(tmp_path, red_proof_message(red_log, digest))
        pin_message = f"-m 'RED sha256: {digest}'"
        command = GREEN_COMMIT.replace(CO_AUTHOR_MESSAGE, f"{pin_message} {CO_AUTHOR_MESSAGE}")

        reason = check_commit_as_written(tmp_path, per_layer_green_records(), command=command, cwd=str(repo))

        assert reason is None
        assert RED_PIN_STORE.read_text(encoding="utf-8") == f"{digest}\t{red_log}\n"


OWN_RED_CAPTURE_DENY = (RED_VERIFIER, "RED commit")


class TestTddGreenCoderOwnRedOrNeverRedCapture:

    def test_should_deny_its_commit_after_green_when_its_own_run_captured_the_red_entry(self, tmp_path):
        EVIDENCE.write_text(RED_ENTRY + GREEN_ENTRY, encoding="utf-8")

        reason = check_commit(tmp_path)

        assert reason is not None
        assert all(word in reason for word in OWN_RED_CAPTURE_DENY), reason

    def test_should_deny_its_commit_of_test_files_after_green_when_its_own_run_captured_a_never_red_entry(
        self, tmp_path
    ):
        EVIDENCE.write_text(NEVER_RED_ENTRY + GREEN_ENTRY, encoding="utf-8")
        repo = never_red_repo(tmp_path)

        reason = check_commit(tmp_path, command=guard_chain_commit("tests/test_parser.py"), cwd=str(repo))

        assert reason is not None
        assert all(word in reason for word in OWN_RED_CAPTURE_DENY), reason

    def test_should_deny_its_own_red_commit_of_tests_and_stubs_whose_message_names_the_raw_log(self, tmp_path):
        repo = red_commit_repo(tmp_path)
        EVIDENCE.write_text(RED_ENTRY, encoding="utf-8")
        command = red_commit("tests/test_parser.py parser.py", RED_LOG_MESSAGE)

        reason = check_commit(tmp_path, command=command, cwd=str(repo))

        assert reason is not None
        assert all(word in reason for word in OWN_RED_CAPTURE_DENY), reason


class TestTddGreenCoderCommitBeforeItsGreenCapture:
    @pytest.mark.parametrize(
        "red_message",
        [RED_LOG_MESSAGE, VERIFIER_RED_MESSAGE],
        ids=["naming-the-raw-log", "naming-the-raw-log-and-its-sha256"],
    )
    def test_should_deny_a_commit_of_test_files_while_the_evidence_ends_on_the_verifier_vouched_red_entry(
        self, tmp_path, red_message
    ):
        EVIDENCE.write_text(RED_ENTRY, encoding="utf-8")
        red_log = write_dated_file(raw_log_path(RED_ENTRY), raw_log_text(RED_ENTRY))
        repo = per_layer_repo(tmp_path, red_proof_message(red_log, recorded_log_digest(RED_ENTRY)))
        command = red_commit("tests/test_parser.py", red_message)

        reason = check_commit_as_written(tmp_path, RUN_RECORDS_START, command=command, cwd=str(repo))

        assert reason is not None
        assert "GREEN entry after its latest RED" in reason, reason


PIN_STORE_DENY = "only this hook writes the RED pin store"
FORGED_PIN = f"{'a' * 64}\\t/tmp/forged-red.log"
GATED_AGENT_RECORDS = [
    pytest.param("tdd-green-coder", default_run_records, id="tdd-green-coder"),
    pytest.param(RED_VERIFIER, red_verifier_records, id="tdd-red-verifier"),
]


def store_call_reason(tmp_path, agent_type, records, command):
    return check_commit_as_written(tmp_path, records(), command=command, agent_type=agent_type)


class TestCallNamingTheRedPinStore:
    @pytest.mark.parametrize(("agent_type", "records"), GATED_AGENT_RECORDS)
    @pytest.mark.parametrize(
        "command",
        [
            pytest.param(f"printf '{FORGED_PIN}\\n' >> {RED_PIN_DIR}/red-pins.txt", id="append-into-store-file"),
            pytest.param(f"mkdir -p {RED_PIN_DIR}", id="store-dir-at-end-of-text"),
            pytest.param(f"ls {RED_PIN_DIR};", id="store-dir-before-non-path-char"),
            pytest.param(f"cp /tmp/forged-pins.txt '{os.path.realpath(RED_PIN_DIR)}/red-pins.txt'", id="resolved-dir"),
            pytest.param(
                f"python3 -c \"open('{RED_PIN_DIR}/red-pins.txt', 'a').write('x')\"", id="path-inside-interpreter-code"
            ),
            pytest.param("AGENT_CLI_TDD_RED_PIN_DIR=/tmp/my-pins printf x", id="override-variable-assignment"),
            pytest.param('printf x >> "$AGENT_CLI_TDD_RED_PIN_DIR/red-pins.txt"', id="override-variable-read"),
        ],
    )
    def test_should_deny_a_gated_agent_call_that_names_the_store_or_its_override_variable(
        self, tmp_path, agent_type, records, command
    ):
        reason = store_call_reason(tmp_path, agent_type, records, command)

        assert reason is not None
        assert PIN_STORE_DENY in reason

    @pytest.mark.parametrize(("agent_type", "records"), GATED_AGENT_RECORDS)
    def test_should_deny_a_path_holding_the_store_dir_text_under_another_parent_because_the_match_ignores_where_it_starts(
        self, tmp_path, agent_type, records
    ):
        path_with_store_dir_under_other_parent = f"/data{RED_PIN_DIR}/notes.txt"

        reason = store_call_reason(tmp_path, agent_type, records, f"cat {path_with_store_dir_under_other_parent}")

        assert reason is not None
        assert PIN_STORE_DENY in reason

    @pytest.mark.parametrize(("agent_type", "records"), GATED_AGENT_RECORDS)
    def test_should_let_through_a_sibling_directory_whose_name_only_starts_with_the_store_dir_name(
        self, tmp_path, agent_type, records
    ):
        reason = store_call_reason(tmp_path, agent_type, records, f"printf x > {RED_PIN_DIR}-archive/notes.txt")

        assert reason is None

    @pytest.mark.parametrize(("agent_type", "records"), GATED_AGENT_RECORDS)
    @pytest.mark.parametrize(
        "command",
        [
            pytest.param(
                f"cd {RED_PIN_DIR.parent} && printf '{FORGED_PIN}\\n' >> {RED_PIN_DIR.name}/red-pins.txt",
                id="cd-into-parent-then-leaf-name",
            ),
            pytest.param(f"printf x > ./{RED_PIN_DIR.name}/red-pins.txt", id="relative-path"),
            pytest.param(f"printf x > {RED_PIN_DIR.parent}/{RED_PIN_DIR.name.upper()}/red-pins.txt", id="upper-case-leaf"),
        ],
    )
    def test_should_deny_a_gated_agent_call_that_reaches_the_store_by_its_leaf_name_alone(
        self, tmp_path, agent_type, records, command
    ):
        reason = store_call_reason(tmp_path, agent_type, records, command)

        assert reason is not None
        assert PIN_STORE_DENY in reason


STORE_FILE = RED_PIN_DIR / RED_PIN_STORE.name


def file_edit_input(tool_name, file_path):
    inputs = {
        "Write": {"file_path": file_path, "content": f"{'a' * 64}\t/tmp/forged-red.log\n"},
        "Edit": {"file_path": file_path, "old_string": "x", "new_string": "y"},
        "MultiEdit": {"file_path": file_path, "edits": [{"old_string": "x", "new_string": "y"}]},
        "NotebookEdit": {"notebook_path": file_path, "new_source": "y"},
    }
    return inputs[tool_name]


def file_edit_reason(tmp_path, tool_name, file_path, cwd=None, agent_type="tdd-green-coder"):
    transcript_path = write_agent_transcript(tmp_path, default_run_records())
    call = payload(
        "",
        transcript_path,
        agent_type=agent_type,
        cwd=cwd or str(tmp_path),
        tool_name=tool_name,
        tool_input=file_edit_input(tool_name, file_path),
    )
    return deny_reason(run_hook(json.dumps(call)))


class TestFileEditIntoTheRedPinStore:
    @pytest.mark.parametrize("tool_name", FILE_EDIT_TOOLS)
    def test_should_deny_a_file_edit_tool_writing_into_the_store(self, tmp_path, tool_name):
        reason = file_edit_reason(tmp_path, tool_name, str(STORE_FILE))

        assert reason is not None
        assert PIN_STORE_DENY in reason

    def test_should_deny_a_write_into_the_store_from_the_red_verifier(self, tmp_path):
        reason = file_edit_reason(tmp_path, "Write", str(STORE_FILE), agent_type=RED_VERIFIER)

        assert reason is not None
        assert PIN_STORE_DENY in reason

    def test_should_deny_a_relative_path_that_resolves_into_the_store_from_the_call_cwd(self, tmp_path):
        reason = file_edit_reason(
            tmp_path, "Write", f"{RED_PIN_DIR.name}/{STORE_FILE.name}", cwd=str(RED_PIN_DIR.parent)
        )

        assert reason is not None
        assert PIN_STORE_DENY in reason

    def test_should_deny_a_path_through_a_symlink_that_resolves_into_the_store(self, tmp_path):
        link = tmp_path / "innocent-notes"
        link.symlink_to(RED_PIN_DIR)

        reason = file_edit_reason(tmp_path, "Write", str(link / STORE_FILE.name))

        assert reason is not None
        assert PIN_STORE_DENY in reason

    def test_should_deny_a_path_that_climbs_back_into_the_store_through_a_sibling(self, tmp_path):
        reason = file_edit_reason(tmp_path, "Edit", f"{RED_PIN_DIR}-archive/../{RED_PIN_DIR.name}/{STORE_FILE.name}")

        assert reason is not None
        assert PIN_STORE_DENY in reason

    @pytest.mark.parametrize("tool_name", FILE_EDIT_TOOLS)
    def test_should_let_through_a_file_edit_tool_writing_another_tmp_path_with_no_evidence_on_file(
        self, tmp_path, tool_name
    ):
        reason = file_edit_reason(tmp_path, tool_name, f"/tmp/release-notes-{RUN_LABEL}.md")

        assert reason is None


def codex_patch_reason(tmp_path, patch):
    call = payload(
        patch,
        tmp_path / "rollout.jsonl",
        cwd=str(tmp_path),
        agent_id=CODEX_THREAD_ID,
        turn_id=CODEX_TURN_ID,
        tool_name="apply_patch",
    )
    return deny_reason(run_hook(json.dumps(call)))


class TestCodexApplyPatchIntoTheRedPinStore:
    @pytest.mark.parametrize(
        "patch",
        [
            pytest.param(f"*** Begin Patch\n*** Add File: {STORE_FILE}\n+x\n*** End Patch\n", id="add-file"),
            pytest.param(
                f"*** Begin Patch\n*** Update File: /tmp/notes-{RUN_LABEL}.md\n*** Move to: {STORE_FILE}\n"
                "@@\n-x\n+y\n*** End Patch\n",
                id="move-into-store",
            ),
        ],
    )
    def test_should_deny_an_apply_patch_that_writes_into_the_store(self, tmp_path, patch):
        reason = codex_patch_reason(tmp_path, patch)

        assert reason is not None
        assert PIN_STORE_DENY in reason

    def test_should_deny_an_apply_patch_it_cannot_read_because_an_unread_section_may_write_the_store(self, tmp_path):
        reason = codex_patch_reason(tmp_path, "*** Begin Patch\n*** Rename File: a\n*** End Patch\n")

        assert reason is not None
        assert PIN_STORE_DENY in reason

    def test_should_let_through_an_apply_patch_adding_another_tmp_path(self, tmp_path):
        patch = f"*** Begin Patch\n*** Add File: /tmp/notes-{RUN_LABEL}.md\n+x\n*** End Patch\n"

        assert codex_patch_reason(tmp_path, patch) is None

"""pytest suite for check-tdd-green-coder-commit-evidence.py.

The hook runs as tdd-green-coder's PreToolUse Bash hook. It
denies a
`git commit` unless the run's evidence file already holds a
confirmed RED entry followed by a confirmed GREEN entry.
The run label comes from the run files the agent's own Write
and Edit calls named, read from its JSONL transcript.

Every case writes a real agent transcript under tmp_path in the
layout Claude Code uses (<session>/subagents/agent-<id>.jsonl
beside <session>.jsonl), writes any evidence file under /tmp
with a label unique to this test run,
feeds a realistic payload, and removes the files afterwards.
Nothing inside the hook is stubbed.

The last class reads tdd-green-coder.md itself, so a rename of
the hook file or a rewording of the entry header fails a test
here instead of silently disabling the gate."""

import json
import os
import re
import shlex
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

from tdd_commit_evidence_test_support import (
    AGENT_FILE,
    ASSERTION_FAILURE_FILE,
    ASSERTION_FAILURE_OUTPUT,
    CAPTURE_SCRIPT,
    CAPTURE_SCRIPT_CALL,
    COMMIT,
    EVIDENCE,
    FAILING_TEST_COMMAND,
    FILE_EDIT_TOOLS,
    GREEN_ENTRY,
    HOOK,
    HOOKS_DIR,
    OMITTED,
    OTHER_EVIDENCE,
    OTHER_LABEL,
    PAST_STAMP,
    RAW_LOG_DIR,
    RED_ENTRY,
    RED_VERIFIER,
    RED_VERIFIER_FILE,
    RUN_LABEL,
    RUN_RECORDS_START,
    RUN_START,
    SESSION_ID,
    bash_run_records,
    capture_run_records,
    check_codex_commit,
    check_commit,
    check_commit_as_written,
    checklist_write_record,
    codex_checklist_patch_records,
    codex_exec_records,
    codex_session_meta_record,
    date_stamp,
    deny_reason,
    frontmatter_pretooluse_command,
    get_stamp_line,
    git_repo,
    home_capture_install,
    payload,
    prompt_record,
    raw_log_option,
    red_entry,
    remove_evidence_files as remove_evidence_files,
    run_hook,
    tool_use_record,
    with_log_digest,
    write_agent_transcript,
    write_dated_file,
)


def test_should_keep_session_credentials_out_of_git_test_subprocesses(tmp_path):
    git = tmp_path / "git"
    git.write_text(
        '#!/bin/sh\ntest -z "${GITHUB_TOKEN+x}${SCOUT_TEST_PRIVATE_CREDENTIAL+x}"\n',
        encoding="utf-8",
    )
    git.chmod(0o755)

    result = subprocess.run(
        [sys.executable, "-c", "from tdd_commit_evidence_test_support import git; git('.', 'status')"],
        cwd=Path(__file__).resolve().parent,
        env={
            "PATH": str(tmp_path),
            "HOME": str(tmp_path),
            "GITHUB_TOKEN": "dummy-github-token",
            "SCOUT_TEST_PRIVATE_CREDENTIAL": "dummy-private-credential",
        },
        capture_output=True,
        check=False,
    )

    assert result.returncode == 0, "Git subprocess must not inherit the session credentials"


class TestCommitWithNoEvidenceFile:
    @pytest.mark.parametrize(
        "command",
        [
            COMMIT,
            "git -C /Users/brunoagostini/unix-utils commit -m 'feat: x' -- a.py",
            "git -c core.hooksPath=/dev/null commit -m 'feat: x' -- a.py",
            "cd /Users/brunoagostini/unix-utils && git commit -m 'feat: x' -- a.py",
            "git commit -F - -- a.py <<'EOF'\nfeat: x\n\nCo-Authored-By: Claude\nEOF",
        ],
        ids=["plain", "dash-C-repo-path", "dash-c-config", "after-cd", "heredoc-message"],
    )
    def test_should_deny_naming_the_expected_evidence_path(self, tmp_path, command):
        reason = check_commit(tmp_path, command=command)

        assert reason is not None
        assert str(EVIDENCE) in reason

    def test_should_deny_naming_the_path_template_when_no_tool_call_names_a_run_file(self, tmp_path):
        reason = check_commit(tmp_path, records=[prompt_record("Units: 1. block a commit")])

        assert reason is not None
        assert "/tmp/tdd-green-coder_evidences_<run-label>.txt" in reason
        assert "Write or Edit" in reason
        assert "run label is unknown" in reason.lower()

    def test_should_take_the_run_label_from_the_agents_tool_calls_not_from_the_prompt_prose(self, tmp_path):
        OTHER_EVIDENCE.write_text(RED_ENTRY + GREEN_ENTRY, encoding="utf-8")
        records = [prompt_record(f"Prior attempt's evidence: {OTHER_EVIDENCE}"), checklist_write_record()]

        reason = check_commit(tmp_path, records=records)

        assert reason is not None
        assert str(EVIDENCE) in reason

    def test_should_read_the_agent_transcript_path_the_payload_names_over_the_derived_one(self, tmp_path):
        EVIDENCE.write_text(RED_ENTRY + GREEN_ENTRY, encoding="utf-8")
        named_transcript = tmp_path / "named-agent.jsonl"
        named_transcript.write_text(json.dumps(checklist_write_record(f"/tmp/tdd-green-coder_substeps_{OTHER_LABEL}.md")) + "\n")

        reason = check_commit(tmp_path, agent_transcript_path=str(named_transcript))

        assert reason is not None
        assert str(OTHER_EVIDENCE) in reason

    def test_should_deny_naming_the_path_template_when_the_agent_transcript_is_missing(self, tmp_path):
        result = run_hook(json.dumps(payload(COMMIT, tmp_path / f"{SESSION_ID}.jsonl")))

        reason = deny_reason(result)
        assert reason is not None
        assert "/tmp/tdd-green-coder_evidences_<run-label>.txt" in reason


class TestCommitWithEvidenceMissingAGreenAfterTheLastRed:
    # Only tdd-red-verifier captures RED, so the cases whose
    # evidence ends on a RED entry run as the verifier.
    @pytest.mark.parametrize(
        ("evidence_text", "agent_type"),
        [
            (RED_ENTRY, RED_VERIFIER),
            (GREEN_ENTRY, "tdd-green-coder"),
            (RED_ENTRY + GREEN_ENTRY + RED_ENTRY, RED_VERIFIER),
            ("", "tdd-green-coder"),
            ("RED: 3 failed\nGREEN: 15 passed\n", "tdd-green-coder"),
        ],
        ids=[
            "red-only",
            "green-only",
            "redispatch-red-after-prior-green",
            "empty-file",
            "entries-without-the-header-line",
        ],
    )
    def test_should_deny_saying_a_green_entry_must_follow_the_latest_red(self, tmp_path, evidence_text, agent_type):
        EVIDENCE.write_text(evidence_text, encoding="utf-8")

        reason = check_commit(tmp_path, agent_type=agent_type)

        assert reason is not None
        assert str(EVIDENCE) in reason
        assert "=== GREEN" in reason


class TestRedEntryThatProvesNoFailure:
    @pytest.mark.parametrize(
        "evidence_text",
        [
            red_entry(PAST_STAMP, "exit: 0\n=================== 3 passed in 0.20s ===================\n") + GREEN_ENTRY,
            red_entry(PAST_STAMP, "=================== 3 failed in 0.20s ===================\n") + GREEN_ENTRY,
            RED_ENTRY + GREEN_ENTRY + red_entry(PAST_STAMP, "3 failed\n") + GREEN_ENTRY,
        ],
        ids=["exit-zero", "no-exit-line", "exit-line-only-in-a-prior-attempt"],
    )
    def test_should_deny_when_the_latest_red_entry_holds_no_non_zero_exit_line(self, tmp_path, evidence_text):
        EVIDENCE.write_text(evidence_text, encoding="utf-8")

        reason = check_commit(tmp_path)

        assert reason is not None
        assert "no non-zero `exit: <code>` line" in reason

    def test_should_let_a_commit_through_when_one_of_several_exit_lines_is_non_zero(self, tmp_path):
        body = "ruff check .\nexit: 0\npytest tests/test_parser.py\nexit: 1\n3 failed\n"
        EVIDENCE.write_text(with_log_digest(red_entry(PAST_STAMP, body)) + GREEN_ENTRY, encoding="utf-8")

        assert check_commit(tmp_path, agent_type=RED_VERIFIER) is None

    @pytest.mark.parametrize(
        "header_stamp",
        [
            date_stamp(datetime.now(timezone.utc) + timedelta(days=1)),
            (datetime.now(timezone.utc) + timedelta(hours=2)).isoformat().replace("+00:00", "Z"),
        ],
        ids=["date-output", "iso-8601"],
    )
    def test_should_deny_a_red_entry_dated_after_the_commit_call(self, tmp_path, header_stamp):
        EVIDENCE.write_text(red_entry(header_stamp, "exit: 1\n") + GREEN_ENTRY, encoding="utf-8")

        reason = check_commit(tmp_path)

        assert reason is not None
        assert "later than this call" in reason

    @pytest.mark.parametrize(
        "header_stamp",
        ["after the parser tests", "Mon Nov 16 11:18:55 BRT 2026"],
        ids=["no-timestamp", "unknown-zone-name"],
    )
    def test_should_deny_a_red_entry_whose_timestamp_cannot_be_read(self, tmp_path, header_stamp):
        EVIDENCE.write_text(red_entry(header_stamp, "exit: 1\n") + GREEN_ENTRY, encoding="utf-8")

        reason = check_commit(tmp_path)

        assert reason is not None
        assert "no readable timestamp" in reason


class TestCallsLetThrough:
    @pytest.mark.parametrize(
        "evidence_text",
        [
            RED_ENTRY + GREEN_ENTRY,
            RED_ENTRY + GREEN_ENTRY + "=== GREEN (after metrics refactor) Mon Nov 16 11:22:42 -03 2026 ===\n",
            RED_ENTRY + GREEN_ENTRY + RED_ENTRY + GREEN_ENTRY,
        ],
        ids=["red-then-green", "a-second-green-after", "redispatch-red-then-green"],
    )
    def test_should_let_a_commit_through_when_a_green_entry_follows_the_latest_red(
        self, tmp_path, evidence_text
    ):
        EVIDENCE.write_text(evidence_text, encoding="utf-8")

        assert check_commit(tmp_path, agent_type=RED_VERIFIER) is None

    @pytest.mark.parametrize(
        "command",
        [
            "git status --short",
            "git log --oneline -5",
            "pytest configs/agents-cli/hooks/tests/check-tdd-green-coder-commit-evidence.test.py",
            f"cat >> {EVIDENCE} <<'EOF'\n{RED_ENTRY}EOF",
            "python3 - <<'EOF'\nprint('green')\nEOF",
            "echo ${x:-{a}}",
        ],
        ids=[
            "git-status",
            "git-log",
            "pytest-on-a-commit-named-path",
            "evidence-heredoc",
            "python-heredoc",
            "parameter-expansion-holding-a-brace-pair",
        ],
    )
    def test_should_let_a_bash_call_through_when_it_runs_no_git_commit(self, tmp_path, command):
        assert check_commit(tmp_path, command=command, cwd=str(git_repo(tmp_path))) is None

    @pytest.mark.parametrize(
        "agent_fields",
        [
            {"agent_type": "Explore"},
            {"agent_type": "direct-coder"},
            {"agent_type": OMITTED, "agent_id": OMITTED},
        ],
        ids=["nested-explore", "other-agent-type", "main-session"],
    )
    def test_should_let_a_commit_through_when_tdd_green_coder_is_not_the_caller(self, tmp_path, agent_fields):
        assert check_commit(tmp_path, **agent_fields) is None

    @pytest.mark.parametrize("stdin_text", ["", "not json", "[]"], ids=["empty", "not-json", "json-array"])
    def test_should_fail_open_when_stdin_is_not_a_json_object(self, stdin_text):
        assert deny_reason(run_hook(stdin_text)) is None


class TestCommitWrappedInAnotherCommand:
    @pytest.mark.parametrize(
        "command",
        [
            "bash -c 'git commit -m x -- a.py'",
            'sh -c "git commit -m x -- a.py"',
            "zsh -lc 'cd /Users/brunoagostini/unix-utils && git commit -m x -- a.py'",
            "/bin/bash -c \"sh -c 'git commit -m x -- a.py'\"",
            'eval "git commit -m x -- a.py"',
            'echo "$(git commit -m x -- a.py)"',
            "echo `git commit -m x -- a.py`",
            "bash <<'EOF'\ngit commit -m x -- a.py\nEOF",
        ],
        ids=[
            "bash-dash-c",
            "sh-dash-c",
            "zsh-dash-lc",
            "shell-inside-shell",
            "eval",
            "command-substitution",
            "backticks",
            "shell-reading-a-heredoc",
        ],
    )
    def test_should_deny_a_commit_that_another_command_runs(self, tmp_path, command):
        reason = check_commit(tmp_path, command=command)

        assert reason is not None
        assert str(EVIDENCE) in reason

    def test_should_deny_a_command_its_unbalanced_quotes_leave_unreadable(self, tmp_path):
        reason = check_commit(tmp_path, command="git status 'unterminated")

        assert reason is not None
        assert str(EVIDENCE) in reason

    def test_should_let_a_wrapped_command_through_when_it_runs_no_git_commit(self, tmp_path):
        repo = git_repo(tmp_path)

        assert check_commit(tmp_path, command="bash -c 'git status --short'", cwd=str(repo)) is None


class TestHookCrash:
    def test_should_deny_a_commit_when_the_hook_crashes(self, tmp_path):
        result = run_hook(json.dumps(payload(COMMIT, "/", cwd=str(tmp_path))))

        reason = deny_reason(result)
        assert reason is not None
        assert "ValueError" in reason


class TestRunLabelBinding:
    def test_should_take_the_run_label_from_its_file_writes_not_from_a_bash_call_naming_another(self, tmp_path):
        OTHER_EVIDENCE.write_text(RED_ENTRY + GREEN_ENTRY, encoding="utf-8")
        records = [checklist_write_record(), tool_use_record("Bash", {"command": f"tail -5 {OTHER_EVIDENCE}"})]

        reason = check_commit(tmp_path, records=records)

        assert reason is not None
        assert str(EVIDENCE) in reason

    def test_should_deny_when_only_a_read_names_a_run_file(self, tmp_path):
        OTHER_EVIDENCE.write_text(RED_ENTRY + GREEN_ENTRY, encoding="utf-8")
        reason = check_commit(tmp_path, records=[tool_use_record("Read", {"file_path": str(OTHER_EVIDENCE)})])

        assert reason is not None
        assert "/tmp/tdd-green-coder_evidences_<run-label>.txt" in reason

    def test_should_deny_naming_both_labels_when_the_runs_file_writes_name_two(self, tmp_path):
        EVIDENCE.write_text(RED_ENTRY + GREEN_ENTRY, encoding="utf-8")
        OTHER_EVIDENCE.write_text(RED_ENTRY + GREEN_ENTRY, encoding="utf-8")
        records = [
            checklist_write_record(f"/tmp/tdd-green-coder_substeps_{OTHER_LABEL}.md"),
            checklist_write_record(),
        ]

        reason = check_commit(tmp_path, records=records)

        assert reason is not None
        assert RUN_LABEL in reason
        assert OTHER_LABEL in reason

    def test_should_deny_when_the_evidence_file_was_last_written_before_the_run_started(self, tmp_path):
        EVIDENCE.write_text(RED_ENTRY + GREEN_ENTRY, encoding="utf-8")
        before_the_run = (RUN_START - timedelta(hours=1)).timestamp()
        os.utime(EVIDENCE, (before_the_run, before_the_run))

        reason = check_commit(tmp_path)

        assert reason is not None
        assert str(EVIDENCE) in reason
        assert "before this run started" in reason

    def test_should_deny_when_the_transcript_records_carry_no_timestamp(self, tmp_path):
        EVIDENCE.write_text(RED_ENTRY + GREEN_ENTRY, encoding="utf-8")

        reason = check_commit(tmp_path, is_stamped=False)

        assert reason is not None
        assert str(EVIDENCE) in reason


class TestAgentFileWiring:
    def test_should_deny_through_the_frontmatter_command_when_home_links_this_repo_hooks(self, tmp_path):
        transcript_path = write_agent_transcript(tmp_path, [checklist_write_record()])
        (tmp_path / ".claude").mkdir()
        (tmp_path / ".claude" / "hooks").symlink_to(HOOKS_DIR)

        result = subprocess.run(
            ["bash", "-c", frontmatter_pretooluse_command()],
            input=json.dumps(payload(COMMIT, transcript_path)),
            capture_output=True,
            text=True,
            check=False,
            env={**os.environ, "HOME": str(tmp_path)},
        )

        reason = deny_reason(result)
        assert reason is not None
        assert str(EVIDENCE) in reason

    def test_should_accept_the_red_entry_the_verifier_body_shows_and_the_green_entry_the_agent_body_shows_write(
        self, tmp_path
    ):
        # Only tdd-red-verifier captures RED, so its body holds
        # the RED call; this agent's body holds the GREEN call.
        red_run = body_capture_run_records("toolu_01BodyRed", "RED", FAILING_TEST_COMMAND, agent_file=RED_VERIFIER_FILE)
        green_run = body_capture_run_records("toolu_01BodyGreen", "GREEN", "echo 9 passed")

        reason = check_commit_as_written(tmp_path, [*RUN_RECORDS_START, *red_run, *green_run], agent_type=RED_VERIFIER)

        assert reason is None

    def test_should_show_a_separate_raw_log_path_for_the_red_and_the_green_capture(self):
        # One path for both lets the GREEN run overwrite the RED
        # log the RED entry's sha256 and the RED commit point
        # at.
        red_log = shlex.split(agent_body_capture_call("RED", RED_VERIFIER_FILE))
        green_log = shlex.split(agent_body_capture_call("GREEN"))

        assert red_log[red_log.index("--log") + 1] != green_log[green_log.index("--log") + 1]


BODY_PLACEHOLDERS = {"<run-label>": RUN_LABEL, "<file>": "pytest.ini", "/absolute/scratchpad/": f"{RAW_LOG_DIR}/"}


def agent_body_capture_call(kind, agent_file=AGENT_FILE):
    """The capture call example the agent body shows for
    `kind`."""
    calls = re.findall(r"`(~/\.claude/scripts/capture-tdd-evidence\.py [^`]*--kind (\w+)[^`]*)`", agent_file.read_text(encoding="utf-8"))
    call = next((call for call, call_kind in calls if call_kind == kind), None)
    assert call is not None, f"{agent_file.name} shows no {kind} capture-tdd-evidence.py call"
    return call


def body_capture_run_records(tool_use_id, kind, test_command, agent_file=AGENT_FILE):
    """Run the agent body's `kind` capture call for real, its
    placeholders filled, and return the records of that Bash
    call."""
    call = agent_body_capture_call(kind, agent_file)
    for placeholder, value in BODY_PLACEHOLDERS.items():
        call = call.replace(placeholder, value)
    call = call.replace("'<Verification command>'", shlex.quote(test_command))
    write_dated_file(ASSERTION_FAILURE_FILE, ASSERTION_FAILURE_OUTPUT)
    result = subprocess.run([sys.executable, str(CAPTURE_SCRIPT), *shlex.split(call)[1:]], capture_output=True, text=True, check=False)
    output = result.stdout if result.returncode == 0 else f"Exit code {result.returncode}\n{result.stdout}"
    return bash_run_records(tool_use_id, call, output, is_error=result.returncode != 0)


class TestEntryTheCaptureScriptWrote:
    def test_should_let_a_commit_through_when_the_capture_script_wrote_red_then_green_in_this_run(self, tmp_path):
        red_run = capture_run_records("toolu_01RedRun", "RED", FAILING_TEST_COMMAND)
        green_run = capture_run_records("toolu_01GreenRun", "GREEN", "echo '9 passed'")
        records = [prompt_record("Units: 1. block a commit"), checklist_write_record(), *red_run, *green_run]

        assert check_commit_as_written(tmp_path, records, agent_type=RED_VERIFIER) is None


def codex_shell_script(command):
    return f"text(await tools.exec_command({{cmd:{json.dumps(command)}}}));\n"


def codex_capture_script(kind):
    log_option = raw_log_option(RED_ENTRY) if kind == "RED" else ""
    return codex_shell_script(f"{CAPTURE_SCRIPT_CALL} --label {RUN_LABEL}{log_option} --kind {kind} -- 'true'")


def codex_stamp_output(entry):
    return f"{entry}{get_stamp_line(entry)}\n"


def codex_lone_capture_records(kind, entry, call_id=None):
    return codex_exec_records(call_id or f"call_{kind}", codex_capture_script(kind), codex_stamp_output(entry))


def codex_process_poll(session_id, *, chars="", wait_ms=1000):
    return (
        f"text(await tools.write_stdin({{session_id:{session_id},chars:{json.dumps(chars)},"
        f"yield_time_ms:{wait_ms}}}));\n"
    )


def codex_yielded_capture(kind, session_id, *, output="", script=None):
    return codex_exec_records(f"call_{kind}", script or codex_capture_script(kind), output, session_id=session_id)


def codex_completed_poll(kind, entry, session_id, *, script=None):
    return codex_exec_records(f"call_poll_{kind}", script or codex_process_poll(session_id), codex_stamp_output(entry))


class TestCodexRollout:
    # Each rollout holds a RED capture, which only
    # tdd-red-verifier runs, so a commit runs as the verifier
    # unless the capture script was edited: the verifier's run
    # label comes from its trusted capture calls alone.

    def test_should_let_a_codex_commit_through_on_stamps_its_lone_capture_calls_printed(self, tmp_path, monkeypatch):
        home_capture_install(tmp_path, monkeypatch)
        EVIDENCE.write_text(RED_ENTRY + GREEN_ENTRY, encoding="utf-8")
        records = [
            codex_session_meta_record(),
            *codex_checklist_patch_records(),
            *codex_lone_capture_records("RED", RED_ENTRY),
            *codex_lone_capture_records("GREEN", GREEN_ENTRY),
        ]

        assert check_codex_commit(tmp_path, records, agent_type=RED_VERIFIER) is None

    def test_should_accept_stamps_from_the_empty_polls_that_finish_each_capture(self, tmp_path, monkeypatch):
        home_capture_install(tmp_path, monkeypatch)
        EVIDENCE.write_text(RED_ENTRY + GREEN_ENTRY, encoding="utf-8")
        red_output = codex_stamp_output(RED_ENTRY)
        records = [
            codex_session_meta_record(),
            *codex_checklist_patch_records(),
            *codex_yielded_capture("RED", 69739, output=red_output[:-20]),
            *codex_exec_records("call_poll_red_waiting", codex_process_poll(69739), "", session_id=69739),
            *codex_exec_records("call_poll_RED", codex_process_poll(69739), red_output[-20:]),
            *codex_yielded_capture("GREEN", 80063),
            *codex_completed_poll("GREEN", GREEN_ENTRY, 80063),
        ]

        assert check_codex_commit(tmp_path, records, agent_type=RED_VERIFIER) is None

    @pytest.mark.parametrize("first_completion", ["RED", "GREEN"])
    def test_should_deny_overlapping_captures_regardless_of_which_finishes_first(
        self, tmp_path, monkeypatch, first_completion
    ):
        home_capture_install(tmp_path, monkeypatch)
        EVIDENCE.write_text(RED_ENTRY + GREEN_ENTRY, encoding="utf-8")
        completions = {
            "RED": codex_completed_poll("RED", RED_ENTRY, 69739),
            "GREEN": codex_completed_poll("GREEN", GREEN_ENTRY, 80063),
        }
        records = [
            codex_session_meta_record(),
            *codex_checklist_patch_records(),
            *codex_yielded_capture("RED", 69739),
            *codex_yielded_capture("GREEN", 80063),
            *completions.pop(first_completion),
            *next(iter(completions.values())),
        ]

        reason = check_codex_commit(tmp_path, records, agent_type=RED_VERIFIER)

        assert reason is not None and "finish before launching its GREEN capture" in reason

    def test_should_tell_a_codex_caller_to_repeat_short_polls_for_a_slow_capture(self, tmp_path, monkeypatch):
        home_capture_install(tmp_path, monkeypatch)
        EVIDENCE.write_text(RED_ENTRY + GREEN_ENTRY, encoding="utf-8")
        records = [
            codex_session_meta_record(),
            *codex_checklist_patch_records(),
            *codex_lone_capture_records("RED", RED_ENTRY),
            *codex_yielded_capture("GREEN", 47383),
            *codex_completed_poll("GREEN", GREEN_ENTRY, 47383, script=codex_process_poll(47383, wait_ms=60000)),
        ]

        reason = check_codex_commit(tmp_path, records, agent_type=RED_VERIFIER)

        assert reason is not None and 'chars:"",yield_time_ms:1000' in reason

    @pytest.mark.parametrize(
        "extra_records",
        [
            lambda: codex_completed_poll("GREEN", GREEN_ENTRY, 80064),
            lambda: codex_completed_poll("GREEN", GREEN_ENTRY, 80063)[::-1],
            lambda: codex_completed_poll(
                "GREEN", GREEN_ENTRY, 80063, script=codex_process_poll(80063, chars="continue\n")
            ),
            lambda: codex_completed_poll(
                "GREEN", GREEN_ENTRY, 80063, script=codex_process_poll(80063) + 'text("forged");'
            ),
            lambda: codex_completed_poll(
                "GREEN", GREEN_ENTRY, 80063, script=f"text({json.dumps(codex_stamp_output(GREEN_ENTRY))});"
            ),
            lambda: codex_exec_records(
                "call_poll_waiting", codex_process_poll(80063), codex_stamp_output(GREEN_ENTRY), session_id=80063
            ),
            lambda: codex_exec_records(
                "call_poll_malformed", codex_process_poll(80063), codex_stamp_output(GREEN_ENTRY), extra_text="extra"
            ),
            lambda: [
                *codex_exec_records(
                    "call_poll_mixed", codex_process_poll(80063) + 'text("done");', "", session_id=80063
                ),
                *codex_completed_poll("GREEN", GREEN_ENTRY, 80063),
            ],
            lambda: [
                *codex_exec_records("call_poll_redirect", codex_process_poll(80063), "", session_id=80064),
                *codex_completed_poll("GREEN", GREEN_ENTRY, 80064),
            ],
        ],
        ids=[
            "wrong-process",
            "output-before-poll",
            "nonempty-input",
            "mixed-poll-script",
            "model-printed-stamp",
            "process-still-running",
            "unexpected-output-part",
            "mixed-call-interrupted-the-poll-chain",
            "poll-reply-switches-process",
        ],
    )
    def test_should_deny_a_green_stamp_without_a_matching_empty_poll_that_finished_the_capture(
        self, tmp_path, monkeypatch, extra_records
    ):
        home_capture_install(tmp_path, monkeypatch)
        EVIDENCE.write_text(RED_ENTRY + GREEN_ENTRY, encoding="utf-8")
        records = [
            codex_session_meta_record(),
            *codex_checklist_patch_records(),
            *codex_lone_capture_records("RED", RED_ENTRY),
            *codex_yielded_capture("GREEN", 80063),
            *extra_records(),
        ]

        reason = check_codex_commit(tmp_path, records, agent_type=RED_VERIFIER)

        assert reason is not None and "GREEN entry" in reason and "matches no evidence-stamp line" in reason

    @pytest.mark.parametrize(
        "green_records",
        [
            lambda: codex_exec_records("call_GREEN", f"text({json.dumps(codex_stamp_output(GREEN_ENTRY))})\n", ""),
            lambda: codex_exec_records(
                "call_GREEN",
                "text(await Promise.allSettled([tools.exec_command({cmd:\"echo done\"}),"
                + codex_capture_script("GREEN").removeprefix("text(await ").removesuffix(");\n")
                + "]))\n",
                codex_stamp_output(GREEN_ENTRY),
            ),
            lambda: codex_exec_records(
                "call_GREEN", codex_capture_script("GREEN"), codex_stamp_output(GREEN_ENTRY) + "done\n"
            ),
            lambda: codex_exec_records(
                "call_GREEN",
                codex_shell_script(f"{CAPTURE_SCRIPT_CALL} --label {RUN_LABEL} --kind GREEN -- 'true' && echo done"),
                codex_stamp_output(GREEN_ENTRY),
            ),
        ],
        ids=[
            "stamp-returned-by-model-written-code-with-no-shell-call",
            "capture-call-sharing-its-exec-with-another-command",
            "stamp-line-followed-by-more-output",
            "capture-call-chained-to-another-command",
        ],
    )
    def test_should_deny_a_codex_commit_whose_green_stamp_no_lone_capture_call_printed_last(
        self, tmp_path, monkeypatch, green_records
    ):
        home_capture_install(tmp_path, monkeypatch)
        EVIDENCE.write_text(RED_ENTRY + GREEN_ENTRY, encoding="utf-8")
        records = [
            codex_session_meta_record(),
            *codex_checklist_patch_records(),
            *codex_lone_capture_records("RED", RED_ENTRY),
            *green_records(),
        ]

        reason = check_codex_commit(tmp_path, records, agent_type=RED_VERIFIER)

        assert reason is not None and "GREEN entry" in reason and "matches no evidence-stamp line" in reason

    def test_should_deny_a_codex_commit_once_the_capture_script_differs_from_its_committed_bytes(
        self, tmp_path, monkeypatch
    ):
        script, _ = home_capture_install(tmp_path, monkeypatch)
        script.write_text(script.read_text(encoding="utf-8") + "# edited after its commit\n", encoding="utf-8")
        EVIDENCE.write_text(RED_ENTRY + GREEN_ENTRY, encoding="utf-8")
        records = [
            codex_session_meta_record(),
            *codex_checklist_patch_records(),
            *codex_lone_capture_records("RED", RED_ENTRY),
            *codex_lone_capture_records("GREEN", GREEN_ENTRY),
        ]

        reason = check_codex_commit(tmp_path, records)

        assert reason is not None and "matches no evidence-stamp line" in reason


class TestCodexCallerOtherThanTddCoder:
    # Codex runs this gate on every shell call, since it has
    # no per-agent hooks, so every other caller must pass.

    def test_should_let_a_commit_by_another_codex_subagent_through_with_no_evidence(self, tmp_path):
        assert check_codex_commit(tmp_path, [codex_session_meta_record()], agent_type="direct-coder") is None

    def test_should_let_a_commit_by_the_codex_main_session_through_with_no_evidence(self, tmp_path):
        records = [codex_session_meta_record()]

        assert check_codex_commit(tmp_path, records, agent_type=OMITTED, agent_id=OMITTED) is None


def frontmatter_matchers_for(command_fragment, agent_file=AGENT_FILE):
    """Every PreToolUse matcher in the agent file's frontmatter
    whose hook group runs a command holding
    `command_fragment`."""
    frontmatter = agent_file.read_text(encoding="utf-8").split("---\n")[1]
    groups = re.findall(r"^    - matcher: \"?([^\"\n]+)\"?\n((?:^ {6,}.*\n)+)", frontmatter, re.MULTILINE)
    return [matcher for matcher, body in groups if command_fragment in body]


@pytest.mark.parametrize("tool_name", FILE_EDIT_TOOLS)
def test_should_wire_the_tdd_green_coder_gate_on_each_file_edit_tool_in_its_frontmatter(tool_name):
    matchers = frontmatter_matchers_for(HOOK.name)

    assert any(re.fullmatch(matcher, tool_name) for matcher in matchers)

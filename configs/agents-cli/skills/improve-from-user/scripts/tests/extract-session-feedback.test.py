"""CLI and transcript processing tests for
extract-session-feedback.py.

Each CLI test writes JSONL transcripts into a tmp_path project
directory and passes it through --project-dirs, so no test
reads the real ~/.claude/projects or resolves the default
read scope.

Usage:
  ./run-tests.py <this file>
"""

import importlib.util
import json
import os
import subprocess
import sys
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent.parent
CHECKOUT_SCRIPTS = SCRIPTS.parent if SCRIPTS.name == "mutants" else SCRIPTS
SCRIPT = SCRIPTS / "extract-session-feedback.py"
sys.path.insert(0, str(CHECKOUT_SCRIPTS.parents[2] / "scripts" / "tests"))
run_python_cli = importlib.import_module("python_cli").run_python_cli

DAY = 86400

# What Claude Code injects as a type "user" record when a
# background subagent or command finishes - harness text, not
# the user's words. The leading newline checks that the filter
# still matches after whitespace.
BACKGROUND_TASK_NOTIFICATION = (
    "\n<task-notification>\n<task-id>b7f3c2a1</task-id>\n<status>completed</status>\n"
    '<summary>Background command "Run the test suite" completed (exit code 0)</summary>\n'
    "</task-notification>"
)


def _load_script_module():
    spec = importlib.util.spec_from_file_location("extract-session-feedback", SCRIPT)
    if spec is None or spec.loader is None:
        raise ImportError(f"cannot build an import spec for {SCRIPT}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _user_line(text, timestamp="2026-01-01T00:00:00"):
    return json.dumps({"type": "user", "timestamp": timestamp, "message": {"content": text}})


def _assistant_line(text):
    return json.dumps({"type": "assistant", "message": {"content": [{"type": "text", "text": text}]}})


def _two_turn_lines(first_turn, second_turn):
    return [
        _user_line(first_turn),
        _assistant_line("ack"),
        _user_line(second_turn, timestamp="2026-01-01T00:01:00"),
        _assistant_line("ack2"),
    ]


def _write_transcript(path, lines, seconds_ago=0):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    modified_at = path.stat().st_mtime - seconds_ago
    os.utime(path, (modified_at, modified_at))


def _run_script(args, session_id=None):
    # The inherited environment carries coverage's subprocess
    # hook; the running-session id is set or cleared explicitly.
    env = {**os.environ}
    env.pop("CLAUDE_CODE_SESSION_ID", None)
    if session_id:
        env["CLAUDE_CODE_SESSION_ID"] = session_id
    else:
        return run_python_cli(CHECKOUT_SCRIPTS / SCRIPT.name, *args, env=env)
    return subprocess.run(
        [sys.executable, str(CHECKOUT_SCRIPTS / SCRIPT.name), *args],
        capture_output=True,
        text=True,
        env=env,
    )


class TestHappyPath:
    def test_should_keep_each_transcripts_verbatim_turns_in_session_order(self, tmp_path):
        first = tmp_path / "first.jsonl"
        second = tmp_path / "second.jsonl"
        _write_transcript(first, [
            _user_line("Retry after the first failure."),
            _assistant_line("I'll add one retry."),
            json.dumps({"type": "system", "subtype": "compact_boundary"}),
            _user_line("Keep the last error in the log."),
        ])
        _write_transcript(second, _two_turn_lines("Keep the original timeout.", "Show the error to the caller."))

        output = _load_script_module().build_extract([str(first), str(second)])

        assert output.index(f"## Session 1/2: {first}") < output.index(f"## Session 2/2: {second}")
        _, first_session, second_session = output.split("## Session ")
        assert "2 user turns · 1 compaction boundaries" in first_session
        assert (
            first_session.index("USER:\nRetry after the first failure.\nNEXT: tools=[] · I'll add one retry.")
            < first_session.index("COMPACTION BOUNDARY [line 3]")
            < first_session.index("USER:\nKeep the last error in the log.")
        )
        assert "2 user turns · 0 compaction boundaries" in second_session
        assert "USER:\nKeep the original timeout." in second_session
        assert "USER:\nShow the error to the caller." in second_session

    def test_should_select_a_transcript_modified_in_the_since_window_with_two_real_user_turns(self, tmp_path):
        _write_transcript(
            tmp_path / "qualifies.jsonl",
            _two_turn_lines("first real user correction about the API contract", "second real user correction about the same contract"),
            seconds_ago=DAY,
        )

        result = _run_script(["--since", "7", "--project-dirs", str(tmp_path)])

        assert "qualifies.jsonl" in result.stdout

    def test_should_skip_a_transcript_modified_before_the_since_window(self, tmp_path):
        _write_transcript(
            tmp_path / "too_old.jsonl",
            _two_turn_lines("an old correction outside the window", "a second old correction outside the window"),
            seconds_ago=10 * DAY,
        )

        result = _run_script(["--since", "7", "--project-dirs", str(tmp_path)])

        assert "too_old.jsonl" not in result.stdout

    def test_should_skip_a_transcript_with_fewer_than_two_real_user_turns(self, tmp_path):
        _write_transcript(
            tmp_path / "too_few_turns.jsonl",
            [_user_line("only one real user turn in this file"), _assistant_line("ack")],
            seconds_ago=DAY,
        )

        result = _run_script(["--since", "7", "--project-dirs", str(tmp_path)])

        assert "too_few_turns.jsonl" not in result.stdout

    def test_should_print_the_corpus_survey_before_any_session_content(self, tmp_path):
        _write_transcript(
            tmp_path / "session_one.jsonl",
            _two_turn_lines("first session first real user correction", "first session second real user correction"),
            seconds_ago=DAY,
        )
        _write_transcript(
            tmp_path / "session_two.jsonl",
            _two_turn_lines("second session first real user correction", "second session second real user correction"),
            seconds_ago=DAY,
        )

        result = _run_script(["--since", "7", "--project-dirs", str(tmp_path)])

        output_lines = result.stdout.splitlines()
        survey_index = next(i for i, line in enumerate(output_lines) if line.startswith("# corpus survey"))
        session_index = next(i for i, line in enumerate(output_lines) if line.startswith("## Session"))
        assert survey_index < session_index


class TestCornerCases:
    def test_should_skip_the_running_sessions_own_transcript_even_when_it_qualifies(self, tmp_path):
        _write_transcript(
            tmp_path / "current-session-id.jsonl",
            _two_turn_lines("this run mining its own prompts, first turn", "this run mining its own prompts, second turn"),
            seconds_ago=DAY,
        )
        _write_transcript(
            tmp_path / "other-session-id.jsonl",
            _two_turn_lines("an unrelated other session, first turn", "an unrelated other session, second turn"),
            seconds_ago=DAY,
        )

        result = _run_script(["--since", "7", "--project-dirs", str(tmp_path)], session_id="current-session-id")

        assert "current-session-id.jsonl" not in result.stdout

    def test_should_keep_other_qualifying_transcripts_when_the_running_session_is_excluded(self, tmp_path):
        _write_transcript(
            tmp_path / "current-session-id.jsonl",
            _two_turn_lines("this run mining its own prompts, first turn", "this run mining its own prompts, second turn"),
            seconds_ago=DAY,
        )
        _write_transcript(
            tmp_path / "other-session-id.jsonl",
            _two_turn_lines("an unrelated other session, first turn", "an unrelated other session, second turn"),
            seconds_ago=DAY,
        )

        result = _run_script(["--since", "7", "--project-dirs", str(tmp_path)], session_id="current-session-id")

        assert "other-session-id.jsonl" in result.stdout

    def test_should_include_a_transcript_modified_6_days_ago_when_since_is_omitted(self, tmp_path):
        _write_transcript(
            tmp_path / "within_default.jsonl",
            _two_turn_lines("six days ago first real user correction", "six days ago second real user correction"),
            seconds_ago=6 * DAY,
        )

        result = _run_script(["--project-dirs", str(tmp_path)])

        assert "within_default.jsonl" in result.stdout

    def test_should_skip_a_transcript_modified_10_days_ago_when_since_is_omitted(self, tmp_path):
        _write_transcript(
            tmp_path / "outside_default.jsonl",
            _two_turn_lines("ten days ago first real user correction", "ten days ago second real user correction"),
            seconds_ago=10 * DAY,
        )

        result = _run_script(["--project-dirs", str(tmp_path)])

        assert "outside_default.jsonl" not in result.stdout

    def test_should_report_zero_qualifying_sessions_when_the_project_dir_holds_no_transcripts(self, tmp_path):
        result = _run_script(["--since", "7", "--project-dirs", str(tmp_path)])

        assert "0 qualifying sessions" in result.stdout

    def test_should_print_no_estimated_tokens_line_when_zero_sessions_qualify(self, tmp_path):
        result = _run_script(["--since", "7", "--project-dirs", str(tmp_path)])

        assert "estimated tokens" not in result.stdout

    def test_should_still_exit_0_when_a_live_appending_transcript_ends_in_a_malformed_line(self, tmp_path):
        lines = _two_turn_lines("first real user correction before truncation", "second real user correction before truncation")
        lines.append('{"type":"user","timestamp":"2026-01-01T00:02:00","message":{"content":"trunc')
        _write_transcript(tmp_path / "live_appending.jsonl", lines, seconds_ago=DAY)

        result = _run_script(["--since", "7", "--project-dirs", str(tmp_path)])

        assert result.returncode == 0

    def test_should_keep_the_turns_before_a_malformed_trailing_line(self, tmp_path):
        lines = _two_turn_lines("first real user correction before truncation", "second real user correction before truncation")
        lines.append('{"type":"user","timestamp":"2026-01-01T00:02:00","message":{"content":"trunc')
        _write_transcript(tmp_path / "live_appending.jsonl", lines, seconds_ago=DAY)

        result = _run_script(["--since", "7", "--project-dirs", str(tmp_path)])

        assert "second real user correction before truncation" in result.stdout

    def test_should_mark_a_7000_char_user_turn_as_truncated_with_its_full_length(self, tmp_path):
        lines = [
            _user_line("x" * 7000),
            _assistant_line("ack"),
            _user_line("a short second real user turn", timestamp="2026-01-01T00:01:00"),
            _assistant_line("ack2"),
        ]
        _write_transcript(tmp_path / "oversized_turn.jsonl", lines, seconds_ago=DAY)

        result = _run_script(["--since", "7", "--project-dirs", str(tmp_path)])

        assert "…[truncated, 7000 chars total]" in result.stdout

    def test_should_still_count_a_truncated_user_turn_toward_the_two_turn_filter(self, tmp_path):
        lines = [
            _user_line("x" * 7000),
            _assistant_line("ack"),
            _user_line("a short second real user turn", timestamp="2026-01-01T00:01:00"),
            _assistant_line("ack2"),
        ]
        _write_transcript(tmp_path / "oversized_turn.jsonl", lines, seconds_ago=DAY)

        result = _run_script(["--since", "7", "--project-dirs", str(tmp_path)])

        assert "oversized_turn.jsonl" in result.stdout

    def test_should_count_only_real_user_prose_turns_not_tool_result_meta_slash_command_or_compaction_summary(self, tmp_path):
        fixture = tmp_path / "mixed_turns.jsonl"
        fixture.write_text(
            "\n".join(
                [
                    json.dumps({"type": "user", "message": {"content": "a real prose correction about the API contract"}}),
                    json.dumps({"type": "user", "isMeta": True, "message": {"content": "meta housekeeping turn"}}),
                    json.dumps({"type": "user", "message": {"content": [{"type": "tool_result", "content": "tool output"}]}}),
                    json.dumps({"type": "user", "message": {"content": "<command-name>improve-from-user</command-name>\n<command-message>run it</command-message>"}}),
                    json.dumps({"type": "user", "isCompactSummary": True, "message": {"content": "compaction summary text"}}),
                    _assistant_line("ack"),
                ]
            )
            + "\n",
            encoding="utf-8",
        )

        count = _load_script_module().count_real_user_turns(str(fixture))

        assert count == 1

    def test_should_skip_a_transcript_whose_only_second_user_turn_is_a_background_task_notification(self, tmp_path):
        _write_transcript(
            tmp_path / "one_real_turn_plus_notification.jsonl",
            _two_turn_lines("the only real user correction in this session", BACKGROUND_TASK_NOTIFICATION),
            seconds_ago=DAY,
        )

        result = _run_script(["--since", "7", "--project-dirs", str(tmp_path)])

        assert "one_real_turn_plus_notification.jsonl" not in result.stdout

    def test_should_leave_background_task_notifications_out_of_the_survey_turn_count(self, tmp_path):
        lines = _two_turn_lines("first real user correction about retries", "second real user correction about retries")
        lines.append(_user_line(BACKGROUND_TASK_NOTIFICATION, timestamp="2026-01-01T00:02:00"))
        _write_transcript(tmp_path / "with_notification.jsonl", lines, seconds_ago=DAY)

        result = _run_script(["--since", "7", "--project-dirs", str(tmp_path)])

        assert "1 files · 2 real user turns" in result.stdout

    def test_should_leave_background_task_notifications_out_of_the_emitted_user_turns(self, tmp_path):
        lines = _two_turn_lines("first real user correction about retries", "second real user correction about retries")
        lines.append(_user_line(BACKGROUND_TASK_NOTIFICATION, timestamp="2026-01-01T00:02:00"))
        _write_transcript(tmp_path / "with_notification.jsonl", lines, seconds_ago=DAY)

        result = _run_script(["--since", "7", "--project-dirs", str(tmp_path)])

        assert "task-notification" not in result.stdout


RETRY_QUESTION = {
    "question": "Should a failed school sync be retried automatically?",
    "header": "Retry",
    "multiSelect": False,
    "options": [
        {"label": "Retry once (Recommended)", "description": "One more attempt, then an error callback."},
        {"label": "Never retry", "description": "Report the first failure straight away."},
    ],
}

LOGGING_QUESTION = {
    "question": "Where should the sync failure be logged?",
    "header": "Logging",
    "multiSelect": False,
    "options": [
        {"label": "Controller (Recommended)", "description": "The controller owns the log line."},
        {"label": "Use case", "description": "The use case logs where it fails."},
    ],
}

UNRANKED_QUESTION = {
    "question": "Which brand should the first release cover?",
    "header": "Brand",
    "multiSelect": False,
    "options": [
        {"label": "Pleno", "description": "The smaller catalog."},
        {"label": "Sistema Ari de Sa", "description": "The larger catalog."},
    ],
}

ASK_TOOL_USE_ID = "toolu_01AskRetryQuestion"
ASK_RESULT_TIMESTAMP = "2026-01-01T00:05:00"
REJECTED_TOOL_USE_TEXT = (
    "The user doesn't want to proceed with this tool use. The tool use was rejected "
    "(eg. if it was a file edit, the new_string was NOT written to the file). "
    "STOP what you are doing and wait for the user to tell you how to proceed."
)


def _ask_question_line(questions):
    block = {"type": "tool_use", "id": ASK_TOOL_USE_ID, "name": "AskUserQuestion", "input": {"questions": questions}}
    return json.dumps({"type": "assistant", "message": {"content": [block]}})


def _ask_answer_line(questions, answers, notes_by_question=None, with_structured_result=True):
    answer_text = ", ".join(f'"{question}"="{answer}"' for question, answer in answers.items())
    block = {
        "type": "tool_result",
        "tool_use_id": ASK_TOOL_USE_ID,
        "content": f"The user answered: {answer_text}. You can now continue with these answers in mind.",
    }
    record = {"type": "user", "timestamp": ASK_RESULT_TIMESTAMP, "message": {"content": [block]}}
    if with_structured_result:
        annotations = {question: {"notes": notes} for question, notes in (notes_by_question or {}).items()}
        record["toolUseResult"] = {"questions": [], "answers": answers, "annotations": annotations}
    return json.dumps(record)


def _ask_rejection_line():
    block = {"type": "tool_result", "tool_use_id": ASK_TOOL_USE_ID, "is_error": True, "content": REJECTED_TOOL_USE_TEXT}
    return json.dumps(
        {
            "type": "user",
            "timestamp": ASK_RESULT_TIMESTAMP,
            "message": {"content": [block]},
            "toolUseResult": "User rejected tool use",
        }
    )


def _session_with_ask(tmp_path, ask_lines, prose_turns=2):
    lines = _two_turn_lines("first real user correction about retries", "second real user correction about retries")[: prose_turns * 2]
    _write_transcript(tmp_path / "interview.jsonl", lines + ask_lines, seconds_ago=DAY)
    return _run_script(["--since", "7", "--project-dirs", str(tmp_path)]).stdout


class TestAskUserQuestionAnswers:
    def test_should_emit_an_answer_that_picks_an_option_other_than_the_recommended_one(self, tmp_path):
        stdout = _session_with_ask(
            tmp_path,
            [_ask_question_line([RETRY_QUESTION]), _ask_answer_line([RETRY_QUESTION], {RETRY_QUESTION["question"]: "Never retry"})],
        )

        assert "[AskUserQuestion answer]" in stdout
        assert RETRY_QUESTION["question"] in stdout
        assert "Retry once (Recommended)" in stdout
        assert "ANSWER: Never retry" in stdout

    def test_should_head_the_emitted_answer_with_the_timestamp_of_the_answer_turn(self, tmp_path):
        stdout = _session_with_ask(
            tmp_path,
            [_ask_question_line([RETRY_QUESTION]), _ask_answer_line([RETRY_QUESTION], {RETRY_QUESTION["question"]: "Never retry"})],
        )

        assert f"#### turn @ {ASK_RESULT_TIMESTAMP}" in stdout

    def test_should_emit_a_typed_free_text_answer_that_matches_none_of_the_options(self, tmp_path):
        typed_answer = "Retry three times with backoff, the ERP is flaky on Mondays"
        stdout = _session_with_ask(
            tmp_path,
            [_ask_question_line([RETRY_QUESTION]), _ask_answer_line([RETRY_QUESTION], {RETRY_QUESTION["question"]: typed_answer})],
        )

        assert f"ANSWER: {typed_answer}" in stdout

    def test_should_emit_a_recommended_answer_that_carries_notes_with_the_notes_verbatim(self, tmp_path):
        notes = "Retry once, but only for timeouts, never for validation errors"
        stdout = _session_with_ask(
            tmp_path,
            [
                _ask_question_line([RETRY_QUESTION]),
                _ask_answer_line(
                    [RETRY_QUESTION],
                    {RETRY_QUESTION["question"]: "Retry once (Recommended)"},
                    notes_by_question={RETRY_QUESTION["question"]: notes},
                ),
            ],
        )

        assert f"NOTES: {notes}" in stdout

    def test_should_list_only_the_corrected_questions_when_one_call_mixes_recommended_and_other_picks(self, tmp_path):
        questions = [RETRY_QUESTION, LOGGING_QUESTION]
        stdout = _session_with_ask(
            tmp_path,
            [
                _ask_question_line(questions),
                _ask_answer_line(
                    questions,
                    {RETRY_QUESTION["question"]: "Retry once (Recommended)", LOGGING_QUESTION["question"]: "Use case"},
                ),
            ],
        )

        assert LOGGING_QUESTION["question"] in stdout
        assert RETRY_QUESTION["question"] not in stdout

    def test_should_emit_any_answer_when_the_question_offers_no_recommended_option(self, tmp_path):
        stdout = _session_with_ask(
            tmp_path,
            [_ask_question_line([UNRANKED_QUESTION]), _ask_answer_line([UNRANKED_QUESTION], {UNRANKED_QUESTION["question"]: "Pleno"})],
        )

        assert "ANSWER: Pleno" in stdout

    def test_should_read_the_answer_from_the_result_text_when_the_result_has_no_structured_answers(self, tmp_path):
        stdout = _session_with_ask(
            tmp_path,
            [
                _ask_question_line([RETRY_QUESTION]),
                _ask_answer_line([RETRY_QUESTION], {RETRY_QUESTION["question"]: "Never retry"}, with_structured_result=False),
            ],
        )

        assert "ANSWER: Never retry" in stdout

    def test_should_leave_out_an_answer_where_every_question_picked_the_recommended_option_without_notes(self, tmp_path):
        questions = [RETRY_QUESTION, LOGGING_QUESTION]
        stdout = _session_with_ask(
            tmp_path,
            [
                _ask_question_line(questions),
                _ask_answer_line(
                    questions,
                    {RETRY_QUESTION["question"]: "Retry once (Recommended)", LOGGING_QUESTION["question"]: "Controller (Recommended)"},
                ),
            ],
        )

        assert "[AskUserQuestion answer]" not in stdout

    def test_should_emit_nothing_when_the_user_rejected_the_question(self, tmp_path):
        stdout = _session_with_ask(tmp_path, [_ask_question_line([RETRY_QUESTION]), _ask_rejection_line()])

        assert "[AskUserQuestion answer]" not in stdout
        assert "doesn't want to proceed" not in stdout


class TestAskUserQuestionAnswersCountTowardTheTwoTurnFilter:
    def test_should_select_a_transcript_with_one_prose_turn_and_one_corrected_answer(self, tmp_path):
        stdout = _session_with_ask(
            tmp_path,
            [_ask_question_line([RETRY_QUESTION]), _ask_answer_line([RETRY_QUESTION], {RETRY_QUESTION["question"]: "Never retry"})],
            prose_turns=1,
        )

        assert "interview.jsonl" in stdout
        assert "1 files · 2 real user turns" in stdout

    def test_should_skip_a_transcript_whose_only_other_turn_is_an_all_recommended_answer(self, tmp_path):
        stdout = _session_with_ask(
            tmp_path,
            [
                _ask_question_line([RETRY_QUESTION]),
                _ask_answer_line([RETRY_QUESTION], {RETRY_QUESTION["question"]: "Retry once (Recommended)"}),
            ],
            prose_turns=1,
        )

        assert "interview.jsonl" not in stdout

    def test_should_skip_a_transcript_whose_only_other_turn_is_a_rejected_question(self, tmp_path):
        stdout = _session_with_ask(tmp_path, [_ask_question_line([RETRY_QUESTION]), _ask_rejection_line()], prose_turns=1)

        assert "interview.jsonl" not in stdout


class TestSurveyEstimate:
    def test_should_estimate_the_size_of_the_extract_text_that_follows_the_survey_line(self, tmp_path):
        # Short turns make the per-turn header, NEXT line and
        # session header a large share of the emitted text.
        lines = []
        for n in range(20):
            lines.append(_user_line(f"fix {n}", timestamp=f"2026-01-01T00:{n:02d}:00"))
            lines.append(_assistant_line(f"ok {n}"))
        _write_transcript(tmp_path / "short_turns.jsonl", lines, seconds_ago=DAY)

        result = _run_script(["--since", "7", "--project-dirs", str(tmp_path)])

        survey_line, extract_text = result.stdout.split("\n", 1)
        reported = int(survey_line.rsplit("~", 1)[1].split(" ")[0])
        assert reported == len(extract_text) // 4


class TestBrokenPipe:
    def test_should_exit_quietly_when_the_reader_closes_stdout_early(self, tmp_path):
        # ~150KB of output overflows the 64KB pipe buffer, so
        # the write lands after the reader is gone.
        lines = []
        for n in range(30):
            lines.append(_user_line("x" * 5000, timestamp=f"2026-01-01T00:{n:02d}:00"))
            lines.append(_assistant_line("ack"))
        _write_transcript(tmp_path / "big.jsonl", lines, seconds_ago=DAY)
        env = {**os.environ}
        env.pop("CLAUDE_CODE_SESSION_ID", None)

        proc = subprocess.Popen(
            [sys.executable, str(CHECKOUT_SCRIPTS / SCRIPT.name), "--since", "7", "--project-dirs", str(tmp_path)],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            env=env,
        )
        assert proc.stdout is not None and proc.stderr is not None
        proc.stdout.readline()
        proc.stdout.close()
        stderr = proc.stderr.read()
        proc.wait()

        assert "Traceback" not in stderr and "BrokenPipeError" not in stderr


class TestFailureScenarios:
    def test_should_exit_nonzero_when_given_the_removed_session_id_project_dir_and_cwd_flags(self):
        result = _run_script(["--session-id", "fake-session", "--project-dir", "/nonexistent", "--cwd", "/nonexistent"])

        assert result.returncode != 0

    def test_should_report_unrecognized_arguments_when_given_the_removed_session_id_project_dir_and_cwd_flags(self):
        result = _run_script(["--session-id", "fake-session", "--project-dir", "/nonexistent", "--cwd", "/nonexistent"])

        assert "unrecognized arguments" in result.stderr

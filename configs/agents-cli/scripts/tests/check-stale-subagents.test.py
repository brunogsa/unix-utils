"""Prove check-stale-subagents reports background subagents
that stopped writing their transcript (stuck) or ran past the
32-minute soft limit (long-running), without ever killing one.

Variables only tests set pin the inputs: STALE_SUBAGENTS_NOW
(ISO-8601 UTC "now"), STALE_SUBAGENTS_STATE_DIR (the dedupe and
pidfile folder) and STALE_SUBAGENTS_POLL_SECONDS (watch period).

Usage:
  ./run-tests.py <this file>
"""

import importlib
import json
import os
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import NamedTuple, Optional

sys.path.insert(0, str(Path(__file__).resolve().parent))
run_python_cli = importlib.import_module("python_cli").run_python_cli

SCRIPT = Path(__file__).resolve().parent.parent / "check-stale-subagents.py"
UTC_TIME_FORMAT = "%Y-%m-%dT%H:%M:%SZ"
NOW = datetime(2026, 11, 25, 17, 5, 0, tzinfo=timezone.utc)
SESSION_ID = "66fb132b-e95f-4fd1-a69d-d6bcc2d0db9d"
INTERRUPT_TEXT = "[Request interrupted by user]"

# Claude Code writes this text instead when the user rejects a
# pending tool call, which also ends the subagent's run.
TOOL_USE_INTERRUPT_TEXT = "[Request interrupted by user for tool use]"
STUCK_ACTION = "stop it (TaskStop) and re-dispatch a smaller slice"
LONG_ACTION = ("32-min soft limit: consider splitting its scope "
               "or check whether it is stuck")
NO_UNFINISHED_LINE = "no unfinished subagents left"
WATCH_TIMEOUT_SECONDS = 20


def stamp(moment):
    return moment.strftime(UTC_TIME_FORMAT)


def millisecond_stamp(moment):
    return moment.strftime("%Y-%m-%dT%H:%M:%S.") + f"{moment.microsecond // 1000:03d}Z"


def minutes_ago(minutes):
    return NOW - timedelta(minutes=minutes)


def prompt_line(agent_id, moment):
    return {
        "parentUuid": None, "isSidechain": True, "agentId": agent_id,
        "type": "user", "timestamp": millisecond_stamp(moment),
        "message": {"role": "user", "content": "You are one Wave 2 fan-out lens of the code-review-pipeline."}}


def api_request_line(agent_id, moment):
    return {"isSidechain": True, "agentId": agent_id, "type": "api-request",
            "timestamp": millisecond_stamp(moment)}


def user_text_line(agent_id, moment, text):
    return {
        "isSidechain": True, "agentId": agent_id, "type": "user",
        "timestamp": millisecond_stamp(moment),
        "message": {"role": "user", "content": [{"type": "text", "text": text}]}}


def assistant_line(agent_id, moment, part, stop_reason):
    content = {"text": {"type": "text", "text": "Status: done. Commits: 3 on master."},
               "tool_use": {"type": "tool_use", "id": "toolu_01Ab", "name": "Bash",
                            "input": {"command": "./run-tests.py"}}}[part]
    return {
        "isSidechain": True, "agentId": agent_id, "type": "assistant",
        "timestamp": millisecond_stamp(moment),
        "message": {"role": "assistant", "stop_reason": stop_reason, "content": [content]}}


def set_mtime(path, moment):
    os.utime(path, (moment.timestamp(), moment.timestamp()))


class AgentFixture(NamedTuple):
    started_min_ago: int
    last_write_min_ago: int
    description: str = "Review lens correctness - opus high"
    is_finished: bool = False
    parent_agent_id: Optional[str] = None

    # Set, the transcript ends in a user message with this text.
    last_user_text: Optional[str] = None

    # Set to ("text" | "tool_use", stop reason), the transcript
    # ends in an assistant record holding that one part.
    last_assistant: Optional[tuple] = None

    # A SendMessage resume rewrites meta.json; unset means the
    # meta was last written at dispatch.
    meta_written_min_ago: Optional[int] = None


class StaleSubagentsTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.transcript_path = self.root / f"{SESSION_ID}.jsonl"
        self.transcript_path.write_text("")
        self.subagents_dir = self.root / SESSION_ID / "subagents"
        self.subagents_dir.mkdir(parents=True)
        self.state_dir = self.root / "state"

    def write_agent(self, agent_id, **shape):
        fixture = AgentFixture(**shape)
        started = minutes_ago(fixture.started_min_ago)
        last_write = minutes_ago(fixture.last_write_min_ago)
        meta = {"agentType": "reviewer", "description": fixture.description,
                "spawnDepth": 2 if fixture.parent_agent_id else 1, "requestShape": "background"}
        if fixture.parent_agent_id:
            meta["parentAgentId"] = fixture.parent_agent_id
        if fixture.is_finished:
            meta["finished"] = True
        if fixture.last_assistant is not None:
            last = assistant_line(agent_id, last_write, *fixture.last_assistant)
        elif fixture.last_user_text is not None:
            last = user_text_line(agent_id, last_write, fixture.last_user_text)
        else:
            last = api_request_line(agent_id, last_write)
        transcript = self.subagents_dir / f"agent-{agent_id}.jsonl"
        lines = [prompt_line(agent_id, started), last]
        transcript.write_text("".join(json.dumps(line) + "\n" for line in lines))
        meta_path = self.subagents_dir / f"agent-{agent_id}.meta.json"
        meta_path.write_text(json.dumps(meta))
        meta_written = fixture.meta_written_min_ago
        set_mtime(meta_path, started if meta_written is None else minutes_ago(meta_written))
        set_mtime(transcript, last_write)
        return transcript

    def seed_watcher_pid(self, pid):
        self.watcher_pidfile().parent.mkdir(parents=True, exist_ok=True)
        self.watcher_pidfile().write_text(str(pid))

    def environment(self, now=NOW):
        return {**os.environ,
                "STALE_SUBAGENTS_NOW": stamp(now),
                "STALE_SUBAGENTS_STATE_DIR": str(self.state_dir),
                "STALE_SUBAGENTS_POLL_SECONDS": "0.05"}

    def run_script(self, mode, stdin_text, now=NOW):
        return run_python_cli(SCRIPT, mode, stdin=stdin_text, env=self.environment(now))

    def run_script_subprocess(self, mode, stdin_text, now=NOW):
        return subprocess.run(
            [sys.executable, str(SCRIPT), mode], input=stdin_text,
            capture_output=True, text=True, timeout=30, env=self.environment(now))

    def run_hook(self, payload, now=NOW):
        return self.run_script("--hook", json.dumps(payload), now)

    def run_session_start(self, source, now):
        payload = {"session_id": SESSION_ID, "hook_event_name": "SessionStart",
                   "source": source, "transcript_path": str(self.transcript_path)}
        return self.run_script("--session-start", json.dumps(payload), now)

    def prompt_payload(self, **extra):
        return {"session_id": SESSION_ID, "hook_event_name": "UserPromptSubmit",
                "transcript_path": str(self.transcript_path), **extra}

    def tool_payload(self, tool_name="Read", tool_input=None, session_id=SESSION_ID):
        return {"session_id": session_id, "hook_event_name": "PostToolUse",
                "transcript_path": str(self.transcript_path),
                "tool_name": tool_name, "tool_input": tool_input or {}}

    def background_dispatch_payload(self):
        # Claude Code sends this flag as the string "true".
        return self.tool_payload("Agent", {"description": "Review lens security - opus high",
                                           "run_in_background": "true"})

    def additional_context(self, result):
        self.assertEqual(0, result.returncode, result.stderr)
        output = json.loads(result.stdout)
        self.assertEqual("PostToolUse", output["hookSpecificOutput"]["hookEventName"])
        return output["hookSpecificOutput"]["additionalContext"]

    def watcher_pidfile(self):
        return self.state_dir / SESSION_ID / "watcher.pid"

    def watch_command_text(self):
        return f"--watch --subagents-dir {self.subagents_dir} --session-id {SESSION_ID}"

    def run_watch(self):
        return subprocess.run(
            [sys.executable, str(SCRIPT), "--watch", "--subagents-dir", str(self.subagents_dir),
             "--session-id", SESSION_ID],
            capture_output=True, text=True, timeout=WATCH_TIMEOUT_SECONDS, env=self.environment())


class StuckDetectionTest(StaleSubagentsTest):
    def setUp(self):
        super().setUp()

        # A live watcher keeps the start-the-watcher line out of
        # these tests, which pin only what gets reported.
        self.seed_watcher_pid(os.getpid())

    def test_should_report_a_leaf_subagent_as_stuck_with_its_id_type_description_and_idle_minutes_when_its_transcript_was_last_written_exactly_16_minutes_ago(self):
        self.write_agent("a075cb0485a3b0a16", started_min_ago=21, last_write_min_ago=16)

        result = self.run_script_subprocess("--hook", json.dumps(self.prompt_payload()))

        self.assertEqual(0, result.returncode, result.stderr)
        [line] = result.stdout.splitlines()
        self.assertIn("a075cb0485a3b0a16", line)
        self.assertIn("reviewer", line)
        self.assertIn("Review lens correctness - opus high", line)
        self.assertIn("16 min", line)
        self.assertIn(STUCK_ACTION, line)

    def test_should_report_nothing_for_a_leaf_subagent_whose_transcript_was_last_written_15_minutes_ago(self):
        self.write_agent("a075cb0485a3b0a16", started_min_ago=20, last_write_min_ago=15)

        result = self.run_hook(self.prompt_payload())

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual("", result.stdout)

    def test_should_ignore_a_finished_subagent_however_long_ago_it_last_wrote(self):
        self.write_agent("a1360fa303a2688db", started_min_ago=90, last_write_min_ago=40, is_finished=True)

        result = self.run_hook(self.prompt_payload())

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual("", result.stdout)

    def test_should_not_parse_a_finished_subagent_s_meta_again_on_a_later_hook_call_of_the_same_session(self):
        self.write_agent("a6ae823f37d5e003e", started_min_ago=31, last_write_min_ago=30)
        self.write_agent("a885c47c7ef41f2b1", started_min_ago=30, last_write_min_ago=2, is_finished=True,
                         parent_agent_id="a6ae823f37d5e003e")
        first = self.run_hook(self.tool_payload())
        meta_path = self.subagents_dir / "agent-a885c47c7ef41f2b1.meta.json"
        meta_mtime = meta_path.stat().st_mtime
        meta_path.write_text("not json")
        os.utime(meta_path, (meta_mtime, meta_mtime))

        second = self.run_hook(self.prompt_payload())

        self.assertEqual("", first.stdout)
        self.assertEqual(0, second.returncode, second.stderr)
        self.assertEqual("", second.stdout)

    def test_should_report_a_finished_subagent_again_once_a_resume_rewrites_its_meta_without_the_finished_flag(self):
        self.write_agent("a1360fa303a2688db", started_min_ago=90, last_write_min_ago=40, is_finished=True)
        first = self.run_hook(self.tool_payload())

        self.write_agent("a1360fa303a2688db", started_min_ago=90, last_write_min_ago=40,
                         meta_written_min_ago=3)
        second = self.run_hook(self.prompt_payload())

        self.assertEqual("", first.stdout)
        self.assertIn("a1360fa303a2688db", second.stdout)

    def test_should_ignore_a_subagent_the_user_interrupted_even_though_it_never_got_marked_finished(self):
        self.write_agent("a056ca614d316507a", started_min_ago=60, last_write_min_ago=22,
                         last_user_text=INTERRUPT_TEXT)

        result = self.run_hook(self.prompt_payload())

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual("", result.stdout)

    def test_should_ignore_a_subagent_whose_run_ended_when_the_user_rejected_its_tool_call_however_long_ago_it_last_wrote(self):
        self.write_agent("ada1b75eaabaeeab7", started_min_ago=239, last_write_min_ago=223,
                         last_user_text=TOOL_USE_INTERRUPT_TEXT)

        result = self.run_hook(self.prompt_payload())

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual("", result.stdout)

    def test_should_ignore_a_subagent_whose_transcript_ends_in_its_final_answer_with_no_tool_call_however_long_ago_it_wrote_it(self):
        for stop_reason in ("end_turn", "stop_sequence"):
            with self.subTest(stop_reason=stop_reason):
                self.write_agent("a7d41e0c9b2f68a35", started_min_ago=540, last_write_min_ago=520,
                                 last_assistant=("text", stop_reason))

                result = self.run_hook(self.prompt_payload())

                self.assertEqual(0, result.returncode, result.stderr)
                self.assertEqual("", result.stdout)

    def test_should_still_report_as_stuck_a_subagent_idle_past_16_minutes_whose_last_transcript_line_is_a_tool_call_with_no_result(self):
        self.write_agent("a52be8f1c03d94e76", started_min_ago=60, last_write_min_ago=17,
                         last_assistant=("tool_use", "tool_use"))

        result = self.run_hook(self.prompt_payload())

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertIn("STUCK subagent a52be8f1c03d94e76", result.stdout)

    def test_should_still_report_as_stuck_a_subagent_idle_past_16_minutes_whose_last_transcript_line_is_a_user_message_that_is_no_interrupt(self):
        self.write_agent("a3f9c2d8e14b7a605", started_min_ago=239, last_write_min_ago=223,
                         last_user_text="Continue from the reconciled checklist and report back.")

        result = self.run_hook(self.prompt_payload())

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertIn("STUCK subagent a3f9c2d8e14b7a605", result.stdout)

    def test_should_not_report_a_parent_or_child_idle_for_30_minutes_while_a_grandchild_wrote_its_transcript_2_minutes_ago(self):
        self.write_agent("a6ae823f37d5e003e", started_min_ago=31, last_write_min_ago=30,
                         description="Auto-review pipeline run 1 retry - opus high")
        self.write_agent("a885c47c7ef41f2b1", started_min_ago=30, last_write_min_ago=30,
                         parent_agent_id="a6ae823f37d5e003e")
        self.write_agent("a3c0de92031e9ae0f", started_min_ago=29, last_write_min_ago=2,
                         parent_agent_id="a885c47c7ef41f2b1")

        result = self.run_hook(self.prompt_payload())

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual("", result.stdout)

    def test_should_report_only_long_running_with_the_soft_limit_advice_when_a_subagent_ran_33_minutes_and_wrote_1_minute_ago(self):
        self.write_agent("a211b5383f2ad15ba", started_min_ago=33, last_write_min_ago=1,
                         description="Metrics-lens review retry - opus high")

        result = self.run_hook(self.prompt_payload())

        self.assertEqual(0, result.returncode, result.stderr)
        [line] = result.stdout.splitlines()
        self.assertIn("a211b5383f2ad15ba", line)
        self.assertIn("33 min", line)
        self.assertIn(LONG_ACTION, line)
        self.assertNotIn(STUCK_ACTION, line)

    def test_should_count_a_resumed_subagent_s_runtime_from_its_resume_so_a_first_line_40_minutes_old_with_meta_rewritten_5_minutes_ago_is_not_long_running(self):
        self.write_agent("a075cb0485a3b0a16", started_min_ago=40, last_write_min_ago=1,
                         meta_written_min_ago=5)

        result = self.run_hook(self.prompt_payload())

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual("", result.stdout)

    def test_should_report_only_stuck_when_a_subagent_is_both_idle_past_16_minutes_and_running_past_32_minutes(self):
        self.write_agent("a39b02d7e4209c601", started_min_ago=40, last_write_min_ago=20)

        result = self.run_hook(self.prompt_payload())

        self.assertEqual(0, result.returncode, result.stderr)
        [line] = result.stdout.splitlines()
        self.assertIn(STUCK_ACTION, line)
        self.assertNotIn(LONG_ACTION, line)

    def test_should_skip_an_unreadable_meta_file_and_a_garbled_transcript_line_and_still_report_the_stuck_subagent(self):
        transcript = self.write_agent("a523d78c9f2d0c21c", started_min_ago=25, last_write_min_ago=20)
        with transcript.open("a") as handle:
            handle.write('{"type": "assistant", "timest\n')
        set_mtime(transcript, minutes_ago(20))
        (self.subagents_dir / "agent-abrokenmeta000000.meta.json").write_text("{not json")
        (self.subagents_dir / "agent-abrokenmeta000000.jsonl").write_text("garbage\n")

        result = self.run_hook(self.prompt_payload())

        self.assertEqual(0, result.returncode, result.stderr)
        [line] = result.stdout.splitlines()
        self.assertIn("a523d78c9f2d0c21c", line)

    def test_should_list_ten_subagents_then_one_line_counting_the_rest_when_twelve_are_stuck(self):
        for index in range(12):
            self.write_agent(f"a{index:02d}c663799120c1b6", started_min_ago=25, last_write_min_ago=20)

        result = self.run_hook(self.prompt_payload())

        self.assertEqual(0, result.returncode, result.stderr)
        lines = result.stdout.splitlines()
        self.assertEqual(11, len(lines))
        self.assertEqual("...and 2 more stuck/long subagents", lines[-1])

    def test_should_list_a_stuck_subagent_ahead_of_eleven_long_running_ones_when_the_report_is_capped_at_ten(self):
        for index in range(11):
            self.write_agent(f"a{index:02d}b5383f2ad15ba", started_min_ago=40, last_write_min_ago=1)
        self.write_agent("a075cb0485a3b0a16", started_min_ago=25, last_write_min_ago=20)

        result = self.run_hook(self.prompt_payload())

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertIn("a075cb0485a3b0a16", result.stdout)


class OrphanTest(StaleSubagentsTest):
    def test_should_print_nothing_and_exit_0_when_a_session_starts(self):
        payload = {"session_id": SESSION_ID, "hook_event_name": "SessionStart",
                   "source": "startup", "transcript_path": str(self.transcript_path)}
        result = self.run_script_subprocess("--session-start", json.dumps(payload), minutes_ago(10))

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual("", result.stdout)

    def test_should_exit_0_with_no_stdout_when_the_session_start_payload_is_not_json(self):
        result = self.run_script("--session-start", "{not json")

        self.assertEqual(0, result.returncode)
        self.assertEqual("", result.stdout)

    def test_should_ignore_a_subagent_last_written_before_this_claude_code_process_started(self):
        self.write_agent("a1d6f3f7026a82123", started_min_ago=30, last_write_min_ago=20)
        self.run_session_start("resume", minutes_ago(10))

        result = self.run_hook(self.prompt_payload())

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual("", result.stdout)

    def test_should_still_report_a_stuck_subagent_last_written_after_this_claude_code_process_started(self):
        self.write_agent("a075cb0485a3b0a16", started_min_ago=25, last_write_min_ago=20)
        self.run_session_start("startup", minutes_ago(30))

        result = self.run_hook(self.prompt_payload())

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertIn("STUCK subagent a075cb0485a3b0a16", result.stdout)

    def test_should_keep_the_process_start_time_when_a_compaction_starts_the_session_again(self):
        self.write_agent("a075cb0485a3b0a16", started_min_ago=25, last_write_min_ago=20)
        self.run_session_start("startup", minutes_ago(30))
        self.run_session_start("compact", minutes_ago(5))

        result = self.run_hook(self.prompt_payload())

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertIn("STUCK subagent a075cb0485a3b0a16", result.stdout)


class HookEventsTest(StaleSubagentsTest):
    def test_should_stay_silent_when_the_hook_fires_for_a_subagent_s_own_tool_call(self):
        self.write_agent("a075cb0485a3b0a16", started_min_ago=21, last_write_min_ago=20)

        result = self.run_hook({**self.tool_payload(), "agent_id": "a075cb0485a3b0a16"})

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual("", result.stdout)

    def test_should_report_a_stuck_subagent_once_after_a_tool_call_and_stay_silent_on_the_next_tool_call(self):
        self.write_agent("a075cb0485a3b0a16", started_min_ago=21, last_write_min_ago=20)

        first = self.run_hook(self.tool_payload())
        second = self.run_hook(self.tool_payload())

        self.assertIn("a075cb0485a3b0a16", self.additional_context(first))
        self.assertEqual(0, second.returncode, second.stderr)
        self.assertEqual("", second.stdout)

    def test_should_repeat_every_current_breach_on_each_user_prompt(self):
        self.write_agent("a075cb0485a3b0a16", started_min_ago=21, last_write_min_ago=20)

        first = self.run_hook(self.prompt_payload())
        second = self.run_hook(self.prompt_payload())

        self.assertIn("a075cb0485a3b0a16", first.stdout)
        self.assertIn("a075cb0485a3b0a16", second.stdout)

    def test_should_not_repeat_after_a_tool_call_a_breach_the_user_prompt_already_reported(self):
        self.write_agent("a075cb0485a3b0a16", started_min_ago=21, last_write_min_ago=20)

        self.run_hook(self.prompt_payload())
        result = self.run_hook(self.tool_payload())

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual("", result.stdout)

    def test_should_tell_main_to_start_the_watcher_with_the_subagents_folder_and_session_id_after_a_background_dispatch_while_a_subagent_runs_and_no_watcher_does(self):
        self.write_agent("a075cb0485a3b0a16", started_min_ago=1, last_write_min_ago=0)

        result = self.run_hook(self.background_dispatch_payload())

        context = self.additional_context(result)
        self.assertIn("run_in_background", context)
        self.assertIn(self.watch_command_text(), context)

    def test_should_tell_main_to_start_the_watcher_on_a_user_prompt_while_a_subagent_runs_and_no_watcher_does(self):
        self.write_agent("a075cb0485a3b0a16", started_min_ago=3, last_write_min_ago=1)

        result = self.run_hook(self.prompt_payload())

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertIn(self.watch_command_text(), result.stdout)

    def test_should_tell_main_to_start_the_watcher_after_any_tool_call_when_the_recorded_watcher_process_has_exited(self):
        self.write_agent("a075cb0485a3b0a16", started_min_ago=3, last_write_min_ago=1)
        exited_process = subprocess.Popen([sys.executable, "-c", "pass"])
        exited_process.wait()
        self.seed_watcher_pid(exited_process.pid)

        result = self.run_script_subprocess("--hook", json.dumps(self.tool_payload()))

        self.assertIn(self.watch_command_text(), self.additional_context(result))

    def test_should_not_ask_for_a_watcher_while_the_recorded_watcher_is_alive(self):
        self.write_agent("a075cb0485a3b0a16", started_min_ago=3, last_write_min_ago=1)
        self.seed_watcher_pid(os.getpid())

        result = self.run_script_subprocess("--hook", json.dumps(self.background_dispatch_payload()))

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual("", result.stdout)

    def test_should_not_ask_for_a_watcher_when_every_subagent_has_finished_or_was_interrupted(self):
        self.write_agent("a1360fa303a2688db", started_min_ago=90, last_write_min_ago=40, is_finished=True)
        self.write_agent("a056ca614d316507a", started_min_ago=60, last_write_min_ago=22,
                         last_user_text=INTERRUPT_TEXT)

        result = self.run_hook(self.background_dispatch_payload())

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual("", result.stdout)

    def test_should_not_ask_again_for_the_watcher_within_2_minutes_of_the_last_request(self):
        self.write_agent("a075cb0485a3b0a16", started_min_ago=3, last_write_min_ago=1)

        self.run_hook(self.tool_payload())
        result = self.run_hook(self.tool_payload(), now=NOW + timedelta(seconds=119))

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual("", result.stdout)

    def test_should_ask_again_for_the_watcher_when_none_appeared_2_minutes_after_the_last_request(self):
        self.write_agent("a075cb0485a3b0a16", started_min_ago=3, last_write_min_ago=1)

        self.run_hook(self.tool_payload())
        result = self.run_hook(self.tool_payload(), now=NOW + timedelta(minutes=2))

        self.assertIn(self.watch_command_text(), self.additional_context(result))

    def test_should_keep_dedupe_state_inside_the_state_folder_when_the_session_id_tries_to_climb_out_of_it(self):
        self.write_agent("a075cb0485a3b0a16", started_min_ago=21, last_write_min_ago=20)
        self.state_dir.mkdir()

        result = self.run_hook(self.tool_payload(session_id="../../escaped"))

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertFalse((self.root / "escaped").exists())
        self.assertFalse(self.root.parent.joinpath("escaped").exists())
        written = [path for path in self.root.rglob("*") if path.is_file()
                   and self.state_dir not in path.parents and self.subagents_dir not in path.parents]
        self.assertEqual([self.transcript_path], written)

    def test_should_stay_silent_for_a_session_id_made_only_of_dots(self):
        self.write_agent("a075cb0485a3b0a16", started_min_ago=21, last_write_min_ago=20)

        result = self.run_hook(self.tool_payload(session_id=".."))

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual("", result.stdout)

    def test_should_exit_0_with_a_skip_line_on_stderr_and_no_stdout_when_the_hook_payload_is_not_json(self):
        result = self.run_script("--hook", "{not json")

        self.assertEqual(0, result.returncode)
        self.assertEqual("", result.stdout)
        self.assertIn("stale subagent check skipped", result.stderr)


class WatchModeTest(StaleSubagentsTest):
    def test_should_exit_naming_the_new_stuck_subagent_and_the_command_that_re_arms_the_watcher(self):
        self.write_agent("a075cb0485a3b0a16", started_min_ago=21, last_write_min_ago=20)

        result = self.run_watch()

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertIn("a075cb0485a3b0a16", result.stdout)
        self.assertIn(STUCK_ACTION, result.stdout)
        self.assertIn(self.watch_command_text(), result.stdout)

    def test_should_remove_its_pidfile_on_exit_so_the_next_hook_asks_to_re_arm(self):
        self.write_agent("a075cb0485a3b0a16", started_min_ago=21, last_write_min_ago=20)
        self.seed_watcher_pid(999999)

        self.run_watch()

        self.assertFalse(self.watcher_pidfile().exists())

    def test_should_exit_saying_no_unfinished_subagents_are_left_when_only_finished_and_interrupted_ones_remain(self):
        self.write_agent("a1360fa303a2688db", started_min_ago=90, last_write_min_ago=40, is_finished=True)
        self.write_agent("a056ca614d316507a", started_min_ago=60, last_write_min_ago=22,
                         last_user_text=INTERRUPT_TEXT)

        result = self.run_watch()

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(NO_UNFINISHED_LINE, result.stdout.strip())


if __name__ == "__main__":
    unittest.main()

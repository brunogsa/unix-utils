"""Blackbox tests for post-resume-prompt-after-api-error.py.

Usage:
  ./run-tests.py configs/ai-docs/agents-cli/hooks/tests/\
post-resume-prompt-after-api-error.test.py
"""

import hashlib
import importlib
import json
import os
import re
import resource
import shlex
import subprocess
import sys
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import pytest

HOOK = (Path(__file__).resolve().parents[1] / "post-resume-prompt-after-api-error.py").resolve()
sys.path.insert(0, str(HOOK.parent.parent / "scripts/tests"))
run_python_cli = importlib.import_module("python_cli").run_python_cli
STATE_DIR_NAME = ".claude-stopfailure-resume"
DEFAULT_PANE = "%9"
OTHER_PANE = "%27"
FAKE_TMUX_SOCKET = "/tmp/fake-tmux-socket,1,0"
FIRST_PROMPT = (
    "[auto-resume 1/3] The auto-resume hook sent this prompt after a transient API error"
    " ended the previous turn. Re-ground from your /tmp scratchpad and the TaskList,"
    " then continue exactly where you left off."
)

STUB_TMUX = """#!{python}
import json
import os
import resource
import subprocess
import sys

# The write-obstacle case lowers the soft file-size limit for the hook; the stub raises it back so its log still lands.
_, hard_limit = resource.getrlimit(resource.RLIMIT_FSIZE)
resource.setrlimit(resource.RLIMIT_FSIZE, (hard_limit, hard_limit))

args = sys.argv[1:]
with open(os.environ["TMUX_STUB_LOG"], "a", encoding="utf-8") as log:
    log.write(json.dumps(args) + "\\n")
if args[:1] == ["display-message"]:
    print(os.environ.get("STUB_PANE_COMMAND", "2.1.226"))
if args[:1] == ["run-shell"]:
    stop_payload = os.environ.get("STUB_STOP_PAYLOAD")
    if stop_payload:
        subprocess.run([sys.executable, os.environ["STUB_RESUME_HOOK"], "--reset"], input=stop_payload, text=True, check=False)
    if os.environ.get("STUB_REJECT_SCHEDULE", "0") != "0":
        sys.exit(1)
"""


def server_error_payload(session_id):
    return json.dumps(
        {
            "session_id": session_id,
            "hook_event_name": "StopFailure",
            "error_details": {"error": "server_error", "message": "Server error mid-response"},
        }
    )


def stop_payload(session_id):
    return json.dumps({"session_id": session_id})


def session_key(session_id):
    return hashlib.sha256(json.dumps(session_id, ensure_ascii=False).encode()).hexdigest()


def private_dir(path):
    path.mkdir()
    path.chmod(0o700)
    return path


def lower_file_size_limit():
    _, hard_limit = resource.getrlimit(resource.RLIMIT_FSIZE)
    resource.setrlimit(resource.RLIMIT_FSIZE, (0, hard_limit))


@dataclass(frozen=True)
class HookLaunch:
    home: Path | None = None
    tmux: str | None = FAKE_TMUX_SOCKET
    pane: str | None = DEFAULT_PANE
    preexec: Callable[[], None] | None = None


class Harness:
    def __init__(self, tmp_path, stub_tmux):
        self.tmp_path = tmp_path
        self.home = private_dir(tmp_path / "home")
        self.tmux_log = tmp_path / "tmux.jsonl"
        stub_bin = tmp_path / "bin"
        stub_bin.mkdir()
        (stub_bin / "tmux").symlink_to(stub_tmux)
        self.path = f"{stub_bin}{os.pathsep}{os.environ.get('PATH', '')}"
        self.result = None

    def env(self, launch, stub_env):
        env = {
            "PATH": self.path,
            "HOME": str(launch.home or self.home),
            "TMUX_STUB_LOG": str(self.tmux_log),
            "STUB_RESUME_HOOK": str(HOOK),
            **stub_env,
        }
        if launch.tmux is not None:
            env["TMUX"] = launch.tmux
        if launch.pane is not None:
            env["TMUX_PANE"] = launch.pane
        return env

    def run(self, payload, *args, launch=HookLaunch(), **stub_env):
        self.tmux_log.write_text("")
        self.result = subprocess.run(
            [sys.executable, str(HOOK), *args],
            input=payload,
            env=self.env(launch, stub_env),
            capture_output=True,
            text=True,
            timeout=30,
            preexec_fn=launch.preexec,
        )
        return self.result

    def run_in_process(self, payload, *args, launch=HookLaunch(), **stub_env):
        self.tmux_log.write_text("")
        self.result = run_python_cli(HOOK, *args, stdin=payload, env=self.env(launch, stub_env))
        return self.result

    def replay(self, delayed_command, *, in_process=False, **stub_env):
        argv = shlex.split(delayed_command)
        assert argv[:3] == [sys.executable, str(HOOK), "--send"], argv
        assert len(argv) == 7, argv
        assert re.fullmatch(r"%[0-9]+", argv[3]) and argv[4] in ("1", "2", "3"), argv
        assert re.fullmatch(r"[a-f0-9]{64}", argv[5]), argv
        assert re.fullmatch(r"[a-f0-9]{32}", argv[6]), argv
        launch = HookLaunch(tmux=None, pane=None)
        if in_process:
            return self.run_in_process("", *argv[2:], launch=launch, **stub_env)
        self.tmux_log.write_text("")
        self.result = subprocess.run(
            argv,
            input="",
            env=self.env(launch, stub_env),
            capture_output=True,
            text=True,
            timeout=30,
        )
        return self.result

    def tmux_calls(self):
        return [json.loads(line) for line in self.tmux_log.read_text().splitlines()]

    def scheduled(self):
        return [call for call in self.tmux_calls() if call[:3] == ["run-shell", "-b", "-d"]]

    def scheduled_delay(self):
        schedules = self.scheduled()
        return schedules[-1][3] if schedules else ""

    def scheduled_command(self):
        schedules = [call for call in self.scheduled() if len(call) == 5]
        return schedules[-1][4] if schedules else ""

    def state_file(self, session_id, home=None):
        return (home or self.home) / STATE_DIR_NAME / f"{session_key(session_id)}.count"

    def retry_state(self, session_id):
        state_file = self.state_file(session_id)
        return state_file.read_text() if state_file.is_file() else "absent"

    def assert_skip(self, session_id, previous_state):
        assert self.result is not None
        assert self.result.returncode == 0, self.result.stderr
        assert self.tmux_calls() == []
        assert self.retry_state(session_id) == previous_state


@pytest.fixture(scope="module")
def stub_tmux(tmp_path_factory):
    stub = tmp_path_factory.mktemp("stub-tmux") / "tmux"
    stub.write_text(STUB_TMUX.format(python=sys.executable))
    stub.chmod(0o555)
    return stub


@pytest.fixture
def hook(tmp_path, stub_tmux):
    return Harness(tmp_path, stub_tmux)


class TestHappyPath:
    @pytest.mark.parametrize("pane", [DEFAULT_PANE, OTHER_PANE])
    def test_schedules_the_delayed_handler_for_this_pane_after_the_first_backoff(self, hook, pane):
        session_id = "4b1f2c6e-server-error"
        hook.run(stop_payload(session_id), "--reset")
        hook.run(server_error_payload(session_id), launch=HookLaunch(pane=pane))

        assert hook.scheduled()[0][:4] == ["run-shell", "-b", "-d", "15"]
        delayed = shlex.split(hook.scheduled_command())
        assert delayed[:6] == [sys.executable, str(HOOK), "--send", pane, "1", session_key(session_id)]
        assert re.fullmatch(r"[a-f0-9]{32}", delayed[6])

    @pytest.mark.parametrize("kind", ["server_error", "timeout", "overloaded_error", "Overloaded"])
    def test_schedules_a_resume_for_each_transient_error_kind(self, hook, kind):
        hook.run_in_process(json.dumps({"session_id": "4b1f2c6e-kind", "error": kind}))

        assert hook.scheduled_delay() == "15"

    def test_waits_longer_before_each_consecutive_resume(self, hook):
        session_id = "4b1f2c6e-backoff"
        delays = []
        for _ in range(3):
            hook.run_in_process(server_error_payload(session_id))
            delays.append(hook.scheduled_delay())

        assert delays == ["15", "60", "180"]

    def test_types_one_literal_recovery_prompt_then_a_separate_enter_when_the_delayed_handler_runs(self, hook):
        session_id = "4b1f2c6e-prompt"
        hook.run(server_error_payload(session_id), launch=HookLaunch(pane=OTHER_PANE))
        hook.replay(hook.scheduled_command())

        assert hook.result.returncode == 0, hook.result.stderr
        assert hook.tmux_calls() == [
            ["display-message", "-t", OTHER_PANE, "-p", "#{pane_current_command}"],
            ["send-keys", "-t", OTHER_PANE, "-l", FIRST_PROMPT],
            ["send-keys", "-t", OTHER_PANE, "Enter"],
        ]


class TestSkippedFailures:
    @pytest.mark.parametrize(
        "event",
        [
            pytest.param(
                {"error_details": {"error": "rate_limit", "message": "Claude usage limit reached"}},
                id="rate limit",
            ),
            pytest.param(
                {
                    "error_details": {"error": "rate_limit"},
                    "last_assistant_message": "I was explaining the mid-response server_error handler when this turn ended.",
                },
                id="rate limit whose last message mentions a mid-response server error",
            ),
            pytest.param(
                {"error_details": {"error": "invalid_request", "message": "Prompt is too long"}},
                id="over-long prompt",
            ),
            pytest.param(
                {
                    "agent_id": "agent-a3d57f1063a3d",
                    "agent_type": "general-purpose",
                    "error_details": {"error": "server_error"},
                },
                id="server error from a subagent",
            ),
        ],
    )
    def test_skips_a_failure_another_turn_cannot_fix_or_a_live_main_turn_will_retry(self, hook, event):
        session_id = "4b1f2c6e-skip"
        hook.run_in_process(json.dumps({"session_id": session_id, **event}))

        hook.assert_skip(session_id, "absent")

    def test_skips_a_server_error_outside_tmux(self, hook):
        session_id = "4b1f2c6e-no-tmux"
        hook.run_in_process(server_error_payload(session_id), launch=HookLaunch(tmux="", pane=""))

        hook.assert_skip(session_id, "absent")

    def test_skips_an_unrecognized_error_and_keeps_the_pending_reservation(self, hook):
        session_id = "4b1f2c6e-unknown"
        hook.run_in_process(server_error_payload(session_id))
        previous_state = hook.retry_state(session_id)

        hook.run_in_process(json.dumps({"session_id": session_id, "error_details": {"error": "some_new_error_class"}}))

        hook.assert_skip(session_id, previous_state)


class TestResumeBudget:
    def test_schedules_nothing_on_the_fourth_consecutive_failure(self, hook):
        session_id = "4b1f2c6e-budget"
        for _ in range(3):
            hook.run_in_process(server_error_payload(session_id))
        previous_state = hook.retry_state(session_id)

        hook.run_in_process(server_error_payload(session_id))

        hook.assert_skip(session_id, previous_state)

    def test_starts_the_budget_over_at_the_first_backoff_after_a_clean_stop(self, hook):
        session_id = "4b1f2c6e-reset"
        hook.run_in_process(server_error_payload(session_id))
        hook.run_in_process(server_error_payload(session_id))
        hook.run_in_process(stop_payload(session_id), "--reset")

        assert not hook.state_file(session_id).exists()
        hook.run_in_process(server_error_payload(session_id))
        assert hook.scheduled_delay() == "15"

    def test_keeps_an_aged_exhausted_budget_capped_until_a_clean_stop(self, hook):
        session_id = "4b1f2c6e-aged"
        for _ in range(3):
            hook.run_in_process(server_error_payload(session_id))
        previous_state = hook.retry_state(session_id)
        os.utime(hook.state_file(session_id), (946684800, 946684800))

        hook.run_in_process(server_error_payload(session_id))
        hook.assert_skip(session_id, previous_state)

        hook.run_in_process(stop_payload(session_id), "--reset")
        hook.run_in_process(server_error_payload(session_id))
        assert hook.scheduled_delay() == "15"


class TestPrivateReservationState:
    def test_keeps_one_session_budget_per_private_home(self, hook, tmp_path):
        session_id = "4b1f2c6e-home"
        other_home = private_dir(tmp_path / "other-home")
        hook.run_in_process(server_error_payload(session_id))
        assert hook.state_file(session_id).is_file()

        hook.run_in_process(server_error_payload(session_id), launch=HookLaunch(home=other_home))
        assert hook.scheduled_delay() == "15"

        hook.run_in_process(stop_payload(session_id), "--reset", launch=HookLaunch(home=other_home))
        hook.run_in_process(server_error_payload(session_id))
        assert hook.scheduled_delay() == "60"

    def test_gives_session_ids_that_differ_only_in_punctuation_separate_budgets(self, hook):
        hook.run_in_process(server_error_payload("4b1f2c6e-a.b"))
        assert hook.scheduled_delay() == "15"

        hook.run_in_process(server_error_payload("4b1f2c6e-a@b"))
        assert hook.scheduled_delay() == "15"

    def test_skips_without_creating_state_when_the_home_is_world_writable(self, hook, tmp_path):
        session_id = "4b1f2c6e-nonprivate"
        shared_home = tmp_path / "shared-home"
        shared_home.mkdir()
        shared_home.chmod(0o777)

        hook.run(server_error_payload(session_id), launch=HookLaunch(home=shared_home))

        hook.assert_skip(session_id, "absent")
        assert not (shared_home / STATE_DIR_NAME).exists()

    def test_skips_and_reports_it_when_the_reservation_cannot_be_written(self, hook):
        session_id = "4b1f2c6e-unwritable"
        hook.run(server_error_payload(session_id), launch=HookLaunch(preexec=lower_file_size_limit))

        hook.assert_skip(session_id, "absent")
        assert "could not persist the retry reservation" in hook.result.stderr
        assert list((hook.home / STATE_DIR_NAME).iterdir()) == []

        hook.run(server_error_payload(session_id))
        assert hook.scheduled_delay() == "15"


class TestDelayedReservations:
    def test_ignores_a_queued_retry_after_a_clean_stop_and_after_a_new_first_attempt(self, hook):
        session_id = "4b1f2c6e-stopped"
        hook.run(server_error_payload(session_id))
        stopped_command = hook.scheduled_command()
        hook.run(stop_payload(session_id), "--reset")

        hook.replay(stopped_command)
        hook.assert_skip(session_id, "absent")

        hook.run(server_error_payload(session_id))
        new_state = hook.retry_state(session_id)
        hook.replay(stopped_command)
        hook.assert_skip(session_id, new_state)

    def test_ignores_a_queued_retry_superseded_by_a_newer_one(self, hook):
        session_id = "4b1f2c6e-superseded"
        hook.run(server_error_payload(session_id))
        older_command = hook.scheduled_command()
        hook.run(server_error_payload(session_id), launch=HookLaunch(pane=OTHER_PANE))
        newer_state = hook.retry_state(session_id)

        hook.replay(older_command)

        hook.assert_skip(session_id, newer_state)

    def test_reports_a_rejected_schedule_and_keeps_the_first_backoff_for_the_next_failure(self, hook):
        session_id = "4b1f2c6e-rejection"
        hook.run(server_error_payload(session_id), STUB_REJECT_SCHEDULE="1")
        assert "tmux rejected retry scheduling for pane %9" in hook.result.stderr

        hook.run(server_error_payload(session_id))
        assert hook.scheduled_delay() == "15"

    def test_restores_the_preceding_retry_when_its_replacement_is_rejected(self, hook):
        session_id = "4b1f2c6e-rejected-replacement"
        hook.run(server_error_payload(session_id))
        previous_command = hook.scheduled_command()
        previous_state = hook.retry_state(session_id)

        hook.run(server_error_payload(session_id), STUB_REJECT_SCHEDULE="1")
        assert hook.retry_state(session_id) == previous_state

        hook.replay(previous_command)
        assert [call[0] for call in hook.tmux_calls()].count("display-message") == 1

    def test_leaves_no_reservation_when_a_clean_stop_lands_before_the_schedule_rejection(self, hook):
        session_id = "4b1f2c6e-stop-then-reject"
        hook.run(server_error_payload(session_id))

        hook.run(
            server_error_payload(session_id),
            STUB_REJECT_SCHEDULE="1",
            STUB_STOP_PAYLOAD=stop_payload(session_id),
        )

        assert hook.retry_state(session_id) == "absent"


class TestGuardingKeystrokes:
    @pytest.mark.parametrize("shell", ["bash", "zsh", "sh", "fish", "dash", "ksh"])
    def test_inspects_the_pane_but_types_nothing_when_claude_code_has_exited_to_a_shell(self, hook, shell):
        session_id = "4b1f2c6e-shell"
        hook.run_in_process(server_error_payload(session_id))

        hook.replay(hook.scheduled_command(), in_process=True, STUB_PANE_COMMAND=shell)

        assert hook.result.returncode == 0, hook.result.stderr
        assert hook.tmux_calls() == [["display-message", "-t", DEFAULT_PANE, "-p", "#{pane_current_command}"]]


class TestTranscriptClassification:
    def write_transcript(self, hook, lines):
        transcript = hook.tmp_path / "transcript.jsonl"
        transcript.write_text("".join(f"{line}\n" for line in lines))
        return transcript

    def run_with_transcript(self, hook, session_id, transcript, **event):
        hook.run_in_process(json.dumps({"session_id": session_id, "transcript_path": str(transcript), **event}))

    def test_resumes_from_the_transcript_server_error_when_the_event_omits_the_error_kind(self, hook):
        transcript = self.write_transcript(
            hook,
            [
                '{"type":"user","message":{"role":"user","content":"keep going"}}',
                '{"type":"assistant","isApiErrorMessage":true,"error":"server_error",'
                '"message":{"content":[{"type":"text","text":"API Error: Server error mid-response."}]}}',
            ],
        )

        self.run_with_transcript(hook, "4b1f2c6e-transcript", transcript)

        assert hook.scheduled_delay() == "15"

    def test_skips_when_the_newest_transcript_error_is_a_rate_limit_after_an_older_server_error(self, hook):
        session_id = "4b1f2c6e-transcript-latest"
        transcript = self.write_transcript(
            hook,
            [
                '{"type":"assistant","isApiErrorMessage":true,"error":"server_error"}',
                '{"type":"user","message":{"role":"user","content":"keep going"}}',
                '{"type":"assistant","isApiErrorMessage":true,"error":"rate_limit",'
                '"message":{"content":[{"type":"text","text":"Claude usage limit reached."}]}}',
            ],
        )

        self.run_with_transcript(hook, session_id, transcript)

        hook.assert_skip(session_id, "absent")

    def test_resumes_from_the_newest_well_formed_api_error_past_spaced_json_user_text_and_a_truncated_line(self, hook):
        transcript = self.write_transcript(
            hook,
            [
                '{"type":"assistant","isApiErrorMessage":true,"error":"rate_limit"}',
                '{ "type": "assistant", "isApiErrorMessage": true, "error": "server_error" }',
                '{"type":"user","message":{"text":"rate_limit"}}',
                '{"isApiErrorMessage":true,"error":"rate_limit"',
            ],
        )

        self.run_with_transcript(hook, "4b1f2c6e-transcript-newer-transient", transcript)

        assert hook.scheduled_delay() == "15"

    @pytest.mark.parametrize(
        "event",
        [
            pytest.param({"error": "server_error"}, id="top-level server error"),
            pytest.param({"error_details": {"error": "timeout"}}, id="nested timeout"),
        ],
    )
    def test_resumes_on_the_current_event_kind_despite_an_older_transcript_rate_limit(self, hook, event):
        transcript = self.write_transcript(hook, ['{"isApiErrorMessage":true,"error":"rate_limit"}'])

        self.run_with_transcript(hook, "4b1f2c6e-current-kind", transcript, **event)

        assert hook.scheduled_delay() == "15"

    def test_skips_a_top_level_unrecognized_kind_over_a_nested_and_an_older_transcript_server_error(self, hook):
        session_id = "4b1f2c6e-current-unknown"
        transcript = self.write_transcript(hook, ['{"isApiErrorMessage":true,"error":"server_error"}'])

        self.run_with_transcript(
            hook, session_id, transcript, error="unknown", error_details={"error": "server_error"}
        )

        hook.assert_skip(session_id, "absent")

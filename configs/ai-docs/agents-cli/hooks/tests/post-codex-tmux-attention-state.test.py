"""pytest suite for post-codex-tmux-attention-state.py.

The hook is copied next to a fake post-tmux-attention-notification.sh,
the only boundary faked: the fake appends the state it was
called with to a log file, so each case reads back what the
real tint script would have been told.
"""

import json
import os
import shutil
import stat
import subprocess
import sys
from pathlib import Path

import pytest

HOOKS_DIR = Path(__file__).resolve().parent.parent
HOOK_SOURCE = HOOKS_DIR / "post-codex-tmux-attention-state.py"
NOTIFICATION_SCRIPT = HOOKS_DIR / "post-tmux-attention-notification.sh"

FAKE_SCRIPT = """#!/bin/bash
echo "$1" >> "$FAKE_TMUX_LOG"
"""


FAILING_FAKE_SCRIPT = """#!/bin/bash
echo "$1" >> "$FAKE_TMUX_LOG"
echo "tmux: no server running" >&2
exit 2
"""


KNOWN_PANE = "%1"
STALE_PANE = "%19"

# Models tmux 3.x: only KNOWN_PANE exists.
# display-message on an unknown pane prints an empty line and
# still exits 0; list-panes -a prints one live pane id per line.
FAKE_TMUX = f"""#!/bin/bash
if [ "$1" = "list-panes" ]; then
  echo "{KNOWN_PANE}"
  exit 0
fi
if [ "$1" = "display-message" ]; then
  [ "$4" = "{KNOWN_PANE}" ] && echo "$4" || echo
  exit 0
fi
exit 2
"""


def run_hook(tmp_path, payload, in_tmux=True, fake_script=FAKE_SCRIPT,
             pane=KNOWN_PANE):
    """Run the hook; a str payload is sent as raw stdin text."""
    hook = tmp_path / "post-codex-tmux-attention-state.py"
    shutil.copy(HOOK_SOURCE, hook)
    fake = tmp_path / "post-tmux-attention-notification.sh"
    fake.write_text(fake_script)
    fake.chmod(fake.stat().st_mode | stat.S_IXUSR)
    log = tmp_path / "calls.log"
    env = {k: v for k, v in os.environ.items() if k != "TMUX"}
    env["FAKE_TMUX_LOG"] = str(log)
    env.pop("TMUX_PANE", None)
    if in_tmux:
        env["TMUX"] = "/tmp/tmux-501/default,1234,0"
    if pane:
        env["TMUX_PANE"] = pane
        bin_dir = tmp_path / "bin"
        bin_dir.mkdir()
        fake_tmux = bin_dir / "tmux"
        fake_tmux.write_text(FAKE_TMUX)
        fake_tmux.chmod(fake_tmux.stat().st_mode | stat.S_IXUSR)
        env["PATH"] = f"{bin_dir}{os.pathsep}{env['PATH']}"
    result = subprocess.run(
        [sys.executable, str(hook)],
        input=payload if isinstance(payload, str) else json.dumps(payload),
        capture_output=True,
        text=True,
        env=env,
    )
    calls = log.read_text().split() if log.exists() else []
    return result, calls


def stop_payload(message):
    return {"hook_event_name": "Stop", "last_assistant_message": message}


def test_should_mark_the_window_as_waiting_when_the_trimmed_last_reply_ends_with_a_question_mark(tmp_path):
    result, calls = run_hook(
        tmp_path, stop_payload("I can split it in two commits.\nShall I proceed?  \n")
    )

    assert result.returncode == 0
    assert calls == ["notification"]


@pytest.mark.parametrize("ending", ["?\t\n", "? \r\n", "?\n\n\n"])
def test_should_treat_a_reply_ending_in_a_question_mark_and_trailing_whitespace_as_a_question(
    tmp_path, ending
):
    result, calls = run_hook(
        tmp_path, stop_payload("Want me to run the full suite" + ending)
    )

    assert result.returncode == 0
    assert calls == ["notification"]


def test_should_exit_0_with_no_output_when_the_session_is_not_inside_tmux(tmp_path):
    result, calls = run_hook(
        tmp_path, stop_payload("Shall I proceed?"), in_tmux=False
    )

    assert result.returncode == 0
    assert result.stdout == ""
    assert result.stderr == ""
    assert calls == []


def test_should_exit_1_never_2_when_the_tmux_script_fails(tmp_path):
    result, calls = run_hook(
        tmp_path, stop_payload("All done."), fake_script=FAILING_FAKE_SCRIPT
    )

    assert calls == ["done"]
    assert result.returncode == 1
    assert result.stderr.startswith("post-codex-tmux-attention-state:")


def test_should_explain_on_stderr_when_the_tmux_script_fails(tmp_path):
    result, _ = run_hook(
        tmp_path, stop_payload("All done."), fake_script=FAILING_FAKE_SCRIPT
    )

    assert "tmux: no server running" in result.stderr


def test_should_exit_1_never_2_when_stdin_is_not_json(tmp_path):
    result, calls = run_hook(tmp_path, "this is not json {")

    assert result.returncode == 1
    assert calls == []


def test_should_explain_on_stderr_when_stdin_is_not_json(tmp_path):
    result, _ = run_hook(tmp_path, "this is not json {")

    assert result.stderr.startswith("post-codex-tmux-attention-state:")
    assert "JSONDecodeError" in result.stderr


def test_should_mark_the_window_as_done_when_the_last_reply_ends_any_other_way(tmp_path):
    result, calls = run_hook(
        tmp_path, stop_payload("Is it fixed? Yes, the tests pass now.\n")
    )

    assert result.returncode == 0
    assert calls == ["done"]


def test_should_mark_the_window_as_waiting_on_a_permission_request(tmp_path):
    result, calls = run_hook(
        tmp_path,
        {"hook_event_name": "PermissionRequest", "tool_name": "Bash"},
    )

    assert result.returncode == 0
    assert calls == ["notification"]


def test_should_skip_the_tint_and_exit_0_with_a_note_when_the_pane_is_unknown_to_tmux(tmp_path):
    result, calls = run_hook(
        tmp_path, stop_payload("All done."), pane=STALE_PANE
    )

    assert result.returncode == 0
    assert calls == []
    assert result.stderr.strip() == (
        f"post-codex-tmux-attention-state: pane {STALE_PANE} not found "
        "(stale daemon env?), skipping tint"
    )


def test_should_tint_the_window_when_the_pane_is_known_to_tmux(tmp_path):
    result, calls = run_hook(
        tmp_path, stop_payload("All done."), pane=KNOWN_PANE
    )

    assert result.returncode == 0
    assert calls == ["done"]


def test_should_exit_1_when_the_tint_script_fails_on_a_known_pane(tmp_path):
    result, calls = run_hook(
        tmp_path,
        stop_payload("All done."),
        fake_script=FAILING_FAKE_SCRIPT,
        pane=KNOWN_PANE,
    )

    assert calls == ["done"]
    assert result.returncode == 1


@pytest.mark.parametrize(
    ("event", "tool", "response"),
    [
        ("PreToolUse", "request_user_input", None),
        ("PostToolUse", "request_user_input_async", '{"accepted":true}'),
    ],
    ids=["blocking questionnaire", "delivered asynchronous question"],
)
def test_should_mark_waiting_when_codex_asks_a_structured_question(tmp_path, event, tool, response):
    result, calls = run_hook(
        tmp_path,
        {"hook_event_name": event, "tool_name": tool, "tool_response": response},
    )

    assert result.returncode == 0
    assert calls == ["notification"]


@pytest.mark.parametrize(
    "response", ['{"accepted":false}', "questions must not be empty"],
    ids=["rejected", "error"],
)
def test_should_stay_silent_when_codex_cannot_deliver_an_async_question(tmp_path, response):
    result, calls = run_hook(
        tmp_path,
        {
            "hook_event_name": "PostToolUse",
            "tool_name": "request_user_input_async",
            "tool_response": response,
        },
    )

    assert result.returncode == 0
    assert calls == []


def test_should_stay_silent_for_a_subagent_question(tmp_path):
    result, calls = run_hook(
        tmp_path,
        {
            "hook_event_name": "PreToolUse",
            "tool_name": "request_user_input",
            "agent_id": "a5605242-bc46-4a53-a71f-b2a351688587",
        },
    )

    assert result.returncode == 0
    assert calls == []


def test_should_skip_the_alert_when_tmux_has_no_target_pane(tmp_path):
    result, calls = run_hook(tmp_path, stop_payload("Shall I proceed?"), pane=None)

    assert result.returncode == 0
    assert calls == []


@pytest.fixture
def sound_notification(tmp_path):
    tmux = tmp_path / "tmux"
    tmux.write_text('#!/bin/bash\nif [ "$1" = "display-message" ]; then echo "$FAKE_VIEW"; fi\n')
    tmux.chmod(0o700)
    player = tmp_path / "afplay"
    player.write_text("#!/bin/bash\nexit 0\n")
    player.chmod(0o700)

    def run(*, view, state="notification", mode=("--pane-attention",)):
        env = {
            **os.environ,
            "PATH": f"{tmp_path}{os.pathsep}{os.environ['PATH']}",
            "FAKE_VIEW": view,
            "TMUX": "/tmp/test-tmux/default,1234,0",
            "TMUX_PANE": KNOWN_PANE,
        }
        result = subprocess.run(
            ["bash", "-x", str(NOTIFICATION_SCRIPT), state, *mode],
            env=env, input="", check=True, text=True, capture_output=True,
        )
        executed = result.stderr.splitlines()
        return [line.removeprefix("+ afplay ") for line in executed if line.startswith("+ afplay ")]

    return run


@pytest.mark.parametrize(
    "view", ["0 1 1", "1 0 1"],
    ids=["another split is focused", "another window is focused"],
)
def test_should_play_the_codex_waiting_sound_outside_the_focused_pane(sound_notification, view):
    assert sound_notification(view=view) == ["/System/Library/Sounds/Tink.aiff"]


def test_should_keep_the_codex_waiting_sound_silent_in_the_focused_pane(sound_notification):
    assert sound_notification(view="1 1 2") == []


@pytest.mark.parametrize(
    ("state", "mode"), [("notification", ()), ("done", ("--pane-attention",))],
    ids=["claude waiting", "codex completion"],
)
def test_should_keep_other_sounds_silent_in_a_visible_split(sound_notification, state, mode):
    assert sound_notification(view="0 1 1", state=state, mode=mode) == []

"""pytest suite for post-codex-tmux-attention-state.py.

The hook is copied next to a fake
post-tmux-attention-notification.py, the only boundary faked:
the fake appends the state it was called with to a log file, so
each case reads back what the real tint script would have been
told.
"""

import importlib
import json
import shutil
import stat
import subprocess
import sys
from pathlib import Path

import pytest

HOOKS_DIR = Path(__file__).resolve().parent.parent
HOOK_SOURCE = HOOKS_DIR / "post-codex-tmux-attention-state.py"
sys.path.insert(0, str(HOOKS_DIR.parent / "scripts/tests"))
run_python_cli = importlib.import_module("python_cli").run_python_cli
SYSTEM_PATH = "/usr/bin:/bin"

FAKE_SCRIPT = """import os, sys
with open(os.environ["FAKE_TMUX_LOG"], "a") as log:
    log.write(sys.argv[1] + "\\n")
"""


FAILING_FAKE_SCRIPT = FAKE_SCRIPT + """sys.stderr.write("tmux: no server running\\n")
sys.exit(2)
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


def run_hook(tmp_path, payload, in_tmux=True, fake_script=FAKE_SCRIPT, pane: str | None = KNOWN_PANE):
    """Run the hook; a str payload is sent as raw stdin text."""
    hook = tmp_path / "post-codex-tmux-attention-state.py"
    shutil.copy(HOOK_SOURCE, hook)
    fake = tmp_path / "post-tmux-attention-notification.py"
    fake.write_text(fake_script)
    log = tmp_path / "calls.log"
    home = tmp_path / "home"
    home.mkdir()
    env = {"PATH": SYSTEM_PATH, "HOME": str(home), "FAKE_TMUX_LOG": str(log)}
    if in_tmux:
        env["TMUX"] = "/tmp/tmux-501/default,1234,0"
    if pane:
        env["TMUX_PANE"] = pane
        bin_dir = tmp_path / "bin"
        bin_dir.mkdir()
        fake_tmux = bin_dir / "tmux"
        fake_tmux.write_text(FAKE_TMUX)
        fake_tmux.chmod(fake_tmux.stat().st_mode | stat.S_IXUSR)
        env["PATH"] = f"{bin_dir}:{SYSTEM_PATH}"
    if isinstance(payload, str):
        result = subprocess.run(
            [sys.executable, str(hook)], input=payload, capture_output=True, text=True, env=env,
        )
    else:
        result = run_python_cli(hook, stdin=json.dumps(payload), env=env)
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
        tmp_path, json.dumps(stop_payload("All done.")), fake_script=FAILING_FAKE_SCRIPT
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
        tmp_path, json.dumps(stop_payload("All done.")), pane=KNOWN_PANE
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

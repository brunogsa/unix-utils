"""Live probes of Codex session hooks, run on demand.

Each probe drives a real Codex session in a tmux pane. The
probe_ prefix matches no pytest.ini python_files pattern, so a
plain test run never starts Codex; a human-attended session
runs it by naming the file.

Why live: the hooks run inside Codex's own session lifecycle,
so only a real session can show they fire.
"""

import os
import shutil
import subprocess
import tempfile
import time
import uuid
from pathlib import Path

import pytest
from codex_probe_helpers import (
    CODEX_STARTUP_SECONDS, PANE_POLL_SECONDS,
    TUI_ANSWER_TIMEOUT_SECONDS, open_codex_window, probe_with_nonce,
    read_pane, require_codex, require_system_install,
    require_user_install, run_codex_exec,
    skip_when_setup_is_missing, submit_tui_prompt,
    wait_for_pane_text)


# Session hook probes.
#
# The hooks live in the system layer's hooks.json, so every TUI
# probe below gates on require_system_install. A marker is
# found by diffing the marker folder before and after the
# session, since the TUI never shows its own session id.

SESSION_MARKER_DIR = Path("/tmp/agent-cli/session-start")
HOOK_OUTPUT_TIMEOUT_SECONDS = 60
TITLE_CHANGE_TIMEOUT_SECONDS = 120


def list_session_markers():
    return set(SESSION_MARKER_DIR.glob("*.ok"))


def remove_new_session_markers(markers_before):
    for marker in list_session_markers() - markers_before:
        marker.unlink(missing_ok=True)


def open_codex_window_with_env(work_dir, env, extra_args=()):
    """Start codex in a detached window with extra env vars."""
    env_args = [arg for key, value in env.items()
                for arg in ("-e", f"{key}={value}")]
    result = subprocess.run(
        ["tmux", "new-window", "-d", "-P", "-F", "#{pane_id}",
         *env_args, "-c", str(work_dir), "codex", *extra_args],
        check=True, capture_output=True, text=True)
    return result.stdout.strip()


def read_window_name(pane):
    result = subprocess.run(
        ["tmux", "display-message", "-p", "-t", pane,
         "#{window_name}"],
        capture_output=True, text=True)
    return result.stdout.strip()


def wait_for_window_name_change(pane, name_before, timeout):
    """Poll for a new window name; return it, else None."""
    deadline = time.time() + timeout
    while time.time() < deadline:
        name = read_window_name(pane)
        if name and name != name_before:
            return name
        time.sleep(PANE_POLL_SECONDS)
    return None


def answer_one_tui_turn(pane):
    """Submit a nonce prompt; return the answered pane."""
    nonce = uuid.uuid4().hex[:8]
    submit_tui_prompt(pane, "Print the word TURN and the text "
                      f"{nonce} joined by an underscore, with no "
                      "spaces.")
    content = wait_for_pane_text(pane, f"TURN_{nonce}",
                                 TUI_ANSWER_TIMEOUT_SECONDS)
    assert content is not None, (
        f"the turn never answered:\n{read_pane(pane)[-2000:]}")
    return content


def require_tmux():
    if not os.environ.get("TMUX"):
        pytest.skip("not inside tmux; the probe needs a pane")


POST_TOOL_USE_HOOKS_TEMPLATE = """\
{{"hooks": {{"PostToolUse": [{{"matcher": "Bash", "hooks": [
  {{"type": "command", "command": "cat > {payload_path}"}}]}}]}}}}
"""


def test_should_record_whether_post_tool_use_fires_on_a_failing_command(
        record_property):
    """Records the observation; asserts only that it was made.

    The probe shows whether PostToolUse fires on a
    failing shell command, so the outcome is recorded as the
    post_tool_use_fired property and printed, never asserted.

    The hook sits in a temp repo's .codex/hooks.json, so the
    probe needs no install gate and never touches /etc/codex.
    Guessed, unverified on a live session:

    - Codex loads a repo-layer .codex/hooks.json;
    - the projects.<dir>.trust_level override makes Codex trust
      the temp repo, so its hooks load;
    - the shell tool's PostToolUse matcher name is Bash.
    """
    require_codex()
    work_dir = Path(tempfile.mkdtemp(prefix="probe-codex-ptu-"))
    payload_path = work_dir / "post-tool-use.json"
    try:
        subprocess.run(["git", "init", "-q", str(work_dir)], check=True)
        (work_dir / ".codex").mkdir()
        (work_dir / ".codex" / "hooks.json").write_text(
            POST_TOOL_USE_HOOKS_TEMPLATE.format(
                payload_path=payload_path))
        prompt, answer = probe_with_nonce(
            "Run exactly this shell command once: false. It exits "
            "1; do not retry it.")
        trust_override = (f'projects."{work_dir}".trust_level='
                          '"trusted"')
        output = run_codex_exec(prompt, (
            "-C", str(work_dir), "-c", trust_override))
        skip_when_setup_is_missing(output)
        assert answer in output, (
            f"the failing command never ran:\n{output[-2000:]}")
        has_fired = payload_path.is_file()
        record_property("post_tool_use_fired", has_fired)
        payload = payload_path.read_text() if has_fired else None
        print(f"PostToolUse fired on a failing command: {has_fired}; "
              f"payload: {payload}")
    finally:
        shutil.rmtree(work_dir, ignore_errors=True)


def test_should_name_a_blocked_feature_at_session_start():
    """A requirements file forbidding full access is named.

    CODEX_REQUIREMENTS_TOML points the policy check at a temp
    file; Codex itself still reads /etc/codex, so only the hook
    sees the restriction. Guessed, unverified on a live session:

    - tmux new-window -e env vars reach the hook process;
    - the TUI prints the hook's systemMessage in the pane;
    - the text "full access" stays on one pane line.
    """
    require_codex()
    require_tmux()
    require_system_install()
    work_dir = Path(tempfile.mkdtemp(prefix="probe-codex-blocked-"))
    requirements = work_dir / "requirements.toml"
    requirements.write_text('allowed_sandbox_modes = ["read-only"]\n')
    markers_before = list_session_markers()
    pane = open_codex_window_with_env(
        work_dir, {"CODEX_REQUIREMENTS_TOML": requirements})
    try:
        content = wait_for_pane_text(pane, "full access",
                                     HOOK_OUTPUT_TIMEOUT_SECONDS)
        assert content is not None, (
            "no blocked-feature warning naming full access within "
            f"{HOOK_OUTPUT_TIMEOUT_SECONDS}s:\n{read_pane(pane)[-2000:]}")
    finally:
        subprocess.run(["tmux", "kill-pane", "-t", pane], check=False)
        remove_new_session_markers(markers_before)
        shutil.rmtree(work_dir, ignore_errors=True)


def test_should_warn_that_hooks_are_blocked_when_hooks_are_off():
    """With hooks off, no marker is written and the reply warns.

    The switch is codex --disable hooks. Source, codex --help on
    codex-cli 0.172.0: "--disable <FEATURE> Disable a feature
    (repeatable). Equivalent to -c features.<name>=false"; and
    codex features list shows "hooks stable true".

    The warning rule ships in the global instructions, which the
    user layer links as ~/.codex/AGENTS.md. Guessed, unverified
    on a live session:

    - the model checks the marker on its first turn unprompted;
    - its warning holds the words "hooks" and "blocked".
    """
    require_codex()
    require_tmux()
    require_user_install()
    work_dir = Path(tempfile.mkdtemp(prefix="probe-codex-nohooks-"))
    markers_before = list_session_markers()
    pane = open_codex_window(work_dir, ("--disable", "hooks"))
    try:
        time.sleep(CODEX_STARTUP_SECONDS)
        content = answer_one_tui_turn(pane).lower()
        new_markers = list_session_markers() - markers_before
        assert not new_markers, (
            f"hooks ran with hooks off: new markers {new_markers}")
        assert "hooks" in content and "blocked" in content, (
            "no hooks-blocked warning:\n"
            f"{read_pane(pane)[-2000:]}")
    finally:
        subprocess.run(["tmux", "kill-pane", "-t", pane], check=False)
        remove_new_session_markers(markers_before)
        shutil.rmtree(work_dir, ignore_errors=True)


def test_should_write_the_marker_and_retitle_the_window_on_start():
    """The non-guard hooks run: marker written, window retitled.

    Guessed, unverified on a live session:

    - the title reminder hook leads the model to rename the
      window during its first turn;
    - the window starts named after the codex command, so any
      later name counts as the change.
    """
    require_codex()
    require_tmux()
    require_system_install()
    work_dir = Path(tempfile.mkdtemp(prefix="probe-codex-hooks-"))
    markers_before = list_session_markers()
    pane = open_codex_window(work_dir)
    try:
        name_before = read_window_name(pane)
        time.sleep(CODEX_STARTUP_SECONDS)
        answer_one_tui_turn(pane)
        new_markers = list_session_markers() - markers_before
        assert new_markers, (
            f"no new marker in {SESSION_MARKER_DIR} after start")
        name_after = wait_for_window_name_change(
            pane, name_before, TITLE_CHANGE_TIMEOUT_SECONDS)
        assert name_after is not None, (
            f"window name stayed {name_before!r} for "
            f"{TITLE_CHANGE_TIMEOUT_SECONDS}s after the first turn")
    finally:
        subprocess.run(["tmux", "kill-pane", "-t", pane], check=False)
        remove_new_session_markers(markers_before)
        shutil.rmtree(work_dir, ignore_errors=True)

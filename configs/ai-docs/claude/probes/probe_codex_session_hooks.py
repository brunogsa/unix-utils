"""Live probes of Codex session hooks, run on demand.

Each probe drives a real Codex session in a tmux pane. The
probe_ prefix matches no pytest.ini python_files pattern, so a
plain test run never starts Codex; a human-attended session
runs it by naming the file.

Why live: the hooks run inside Codex's own session lifecycle,
so only a real session can show they fire.
"""

import shutil
import subprocess
import tempfile
import time
from pathlib import Path

from codex_probe_helpers import (
    CODEX_SESSIONS_DIR, CODEX_STARTUP_SECONDS, PANE_POLL_SECONDS,
    SESSION_MARKER_DIR, TUI_ANSWER_TIMEOUT_SECONDS, codex_session,
    find_codex_rollout, git, nonce_marker, probe_with_nonce,
    read_complete_jsonl, read_pane, remove_session_marker_started_in,
    require_codex, require_system_install, require_tmux,
    require_user_install, run_codex_exec, skip_when_setup_is_missing,
    submit_tui_prompt, wait_for_pane_text)


# Session hook probes.
#
# The hooks live in the system layer's hooks.json, so every TUI
# probe below gates on require_system_install.
#
# Each probe checks only its own session's marker, named by the
# session id in the rollout of the probe's work dir: every
# Codex session shares the marker folder, so a foreign session
# starting mid-probe must not count.

HOOK_OUTPUT_TIMEOUT_SECONDS = 60
TITLE_CHANGE_TIMEOUT_SECONDS = 120


def session_marker_path(work_dir, *, marker_dir=SESSION_MARKER_DIR,
                        sessions_root=CODEX_SESSIONS_DIR):
    """The marker path of the session run in work_dir, or None.

    None means no Codex session left a rollout there, so the
    probe cannot name its own marker at all.
    """
    rollout = find_codex_rollout(work_dir, sessions_root)
    if rollout is None:
        return None
    session_id = read_complete_jsonl(rollout)[0]["payload"]["session_id"]
    return marker_dir / f"{session_id}.ok"


def require_session_marker_path(work_dir):
    """The probe session's marker path; fail if it has none."""
    marker = session_marker_path(work_dir)
    assert marker is not None, (
        f"no Codex rollout names a session run in {work_dir}, so "
        "its own marker cannot be checked")
    return marker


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
    clause, marker = nonce_marker("TURN")
    submit_tui_prompt(pane, f"Print {clause}.")
    content = wait_for_pane_text(pane, marker,
                                 TUI_ANSWER_TIMEOUT_SECONDS)
    assert content is not None, (
        f"the turn never answered:\n{read_pane(pane)[-2000:]}")
    return content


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
        git(work_dir, "init", "-q")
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
    try:
        with codex_session(
                work_dir=work_dir, startup_seconds=0,
                env={"CODEX_REQUIREMENTS_TOML": requirements}
        ) as (pane, _):
            content = wait_for_pane_text(pane, "full access",
                                         HOOK_OUTPUT_TIMEOUT_SECONDS)
            assert content is not None, (
                "no blocked-feature warning naming full access "
                f"within {HOOK_OUTPUT_TIMEOUT_SECONDS}s:\n"
                f"{read_pane(pane)[-2000:]}")
    finally:
        remove_session_marker_started_in(work_dir)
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
    with codex_session("--disable", "hooks",
                       prefix="probe-codex-nohooks-") as (pane, work_dir):
        try:
            content = answer_one_tui_turn(pane).lower()
            marker = require_session_marker_path(work_dir)
            assert not marker.exists(), (
                f"hooks ran with hooks off: {marker} was written")
            assert "hooks" in content and "blocked" in content, (
                "no hooks-blocked warning:\n"
                f"{read_pane(pane)[-2000:]}")
        finally:
            remove_session_marker_started_in(work_dir)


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

    # The window name is read before the startup wait.
    with codex_session(startup_seconds=0,
                       prefix="probe-codex-hooks-") as (pane, work_dir):
        try:
            name_before = read_window_name(pane)
            time.sleep(CODEX_STARTUP_SECONDS)
            answer_one_tui_turn(pane)
            marker = require_session_marker_path(work_dir)
            assert marker.exists(), (
                f"the session's own marker {marker} was not written "
                "after start")
            name_after = wait_for_window_name_change(
                pane, name_before, TITLE_CHANGE_TIMEOUT_SECONDS)
            assert name_after is not None, (
                f"window name stayed {name_before!r} for "
                f"{TITLE_CHANGE_TIMEOUT_SECONDS}s after the first turn")
        finally:
            remove_session_marker_started_in(work_dir)

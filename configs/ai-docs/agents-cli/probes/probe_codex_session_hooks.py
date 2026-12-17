"""Live probes of Codex session hooks, run on demand.

Each probe drives a real Codex session in a tmux pane. The
probe_ prefix matches no pytest.ini python_files pattern, so a
plain test run never starts Codex; a human-attended session
runs it by naming the file.

Why live: the hooks run inside Codex's own session lifecycle,
so only a real session can show they fire.
"""

import re
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

from codex_probe_helpers import (
    PANE_POLL_SECONDS,
    TUI_ANSWER_TIMEOUT_SECONDS, codex_session, git, nonce_marker,
    probe_with_nonce, read_pane, remove_session_marker_started_in,
    require_codex, require_system_install, require_tmux,
    require_user_install, run_codex_exec, session_marker_path,
    skip_when_setup_is_missing, submit_tui_prompt, wait_for_pane_text)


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
    sees the restriction.

    The probe submits one turn, because Codex runs SessionStart
    hooks only when a turn starts, never at TUI launch. Source:
    run_turn calls run_pending_session_start_hooks in
    codex-rs/core/src/session/turn.rs:412 at tag rust-v0.172.0
    of github.com/openai/codex.

    The TUI shows the hook's systemMessage as a hook cell in the
    pane (codex-rs/tui/src/history_cell/hook_cell.rs).
    """
    require_codex()
    require_tmux()
    require_system_install()
    work_dir = Path(tempfile.mkdtemp(prefix="probe-codex-blocked-"))
    requirements = work_dir / "requirements.toml"
    requirements.write_text('allowed_sandbox_modes = ["read-only"]\n')
    try:
        with codex_session(
                work_dir=work_dir,
                env={"CODEX_REQUIREMENTS_TOML": requirements}
        ) as (pane, _):
            answer_one_tui_turn(pane)
            content = wait_for_pane_text(pane, "full access",
                                         HOOK_OUTPUT_TIMEOUT_SECONDS)
            assert content is not None, (
                "no blocked-feature warning naming full access "
                f"within {HOOK_OUTPUT_TIMEOUT_SECONDS}s:\n"
                f"{read_pane(pane)[-2000:]}")
    finally:
        remove_session_marker_started_in(work_dir)
        shutil.rmtree(work_dir, ignore_errors=True)


def test_should_write_no_marker_when_hooks_are_off():
    """With hooks off, no session marker is written.

    The switch is codex --disable hooks. Source, codex --help on
    codex-cli 0.172.0: "--disable <FEATURE> Disable a feature
    (repeatable). Equivalent to -c features.<name>=false"; and
    codex features list shows "hooks stable true".

    Codex v0.172.0 shows no hooks-blocked warning when hooks are
    off, so this probe checks only the marker (the missing
    warning is recorded as a gap).
    """
    require_codex()
    require_tmux()
    require_user_install()
    with codex_session("--disable", "hooks",
                       prefix="probe-codex-nohooks-") as (pane, work_dir):
        try:
            answer_one_tui_turn(pane)
            marker = require_session_marker_path(work_dir)
            assert not marker.exists(), (
                f"hooks ran with hooks off: {marker} was written")
        finally:
            remove_session_marker_started_in(work_dir)


def test_should_title_on_the_first_prompt_and_count_a_manual_compaction_immediately():
    require_codex()
    require_tmux()
    require_system_install()

    with codex_session(prefix="probe-codex-hooks-") as (pane, work_dir):
        try:
            name_before = read_window_name(pane)
            assert name_before == "codex"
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
            answer_one_tui_turn(pane)
            assert read_window_name(pane) == name_after

            submit_tui_prompt(pane, "/compact")
            compacted_title = wait_for_window_name_change(
                pane, name_after, TITLE_CHANGE_TIMEOUT_SECONDS)
            assert compacted_title == f"{name_after}[1]"
        finally:
            remove_session_marker_started_in(work_dir)


def test_should_signal_attention_while_a_codex_question_is_unanswered():
    require_codex()
    require_tmux()
    require_system_install()

    with codex_session(prefix="probe-codex-question-") as (pane, work_dir):
        try:
            subprocess.run(["tmux", "send-keys", "-t", pane, "BTab"], check=True)
            submit_tui_prompt(
                pane, "Use the request_user_input tool to ask which test to run, "
                "with two choices named Unit and Integration. Wait for the answer.",
            )
            content = wait_for_pane_text(pane, "Question 1/1 (1 unanswered)",
                                         TUI_ANSWER_TIMEOUT_SECONDS)
            assert content is not None, read_pane(pane)[-2000:]
            state = subprocess.check_output(
                ["tmux", "show-options", "-w", "-v", "-t", pane, "@claude_state"],
                text=True,
            ).strip()
            assert state == "notification"
        finally:
            remove_session_marker_started_in(work_dir)


def test_should_count_automatic_compaction_by_the_end_of_the_turn():
    require_codex()
    require_tmux()
    require_system_install()

    with codex_session("-c", "model_auto_compact_token_limit=2000",
                       prefix="probe-codex-auto-compact-") as (pane, work_dir):
        try:
            answer_one_tui_turn(pane)
            answer_one_tui_turn(pane)
            title = read_window_name(pane)
            assert re.search(r"\[[1-9][0-9]*\]$", title), title
        finally:
            remove_session_marker_started_in(work_dir)

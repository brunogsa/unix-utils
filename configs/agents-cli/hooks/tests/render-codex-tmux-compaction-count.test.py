import importlib
import json
import os
import pty
import re
import shlex
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from uuid import uuid4

import pytest

HOOKS_DIR = Path(__file__).resolve().parent.parent
REPO_ROOT = HOOKS_DIR.parents[2]
HOOKS_CONFIG = HOOKS_DIR.parent / "codex" / "hooks.json"
TITLE_SCRIPT = HOOKS_DIR.parent / "scripts" / "tmux-window-title.py"
sys.path.insert(0, str(TITLE_SCRIPT.parent / "tests"))
sys.path.insert(0, str(TITLE_SCRIPT.parent))
OWNER_OPTION = importlib.import_module("tmux_window_title.pane").OWNER_OPTION
run_with_fresh_package = importlib.import_module("python_cli").run_with_fresh_package
SESSION_ID = "81f91d77-718a-4c06-98cd-ccbd0821aa95"


@pytest.fixture
def title_window(tmp_path, monkeypatch):
    if not shutil.which("tmux"):
        pytest.skip("The title script requires tmux.")

    socket_name = f"codex-compact-{uuid4().hex}"
    tmux = ["tmux", "-L", socket_name]
    subprocess.run(
        [*tmux, "-f", "/dev/null", "new-session", "-d", "-s", "test", "cat"],
        check=True,
    )
    try:
        tmux_env = subprocess.check_output(
            [*tmux, "display-message", "-p", "#{socket_path},#{pid},0"], text=True
        )
        pane = subprocess.check_output(
            [*tmux, "display-message", "-p", "#{pane_id}"], text=True
        ).strip()
        monkeypatch.setenv("TMUX", tmux_env.strip())
        monkeypatch.setenv("TMUX_PANE", pane)
        monkeypatch.setenv("TMPDIR", str(tmp_path))
        monkeypatch.delenv("CLAUDE_CODE_ENTRYPOINT", raising=False)
        monkeypatch.delenv("CODEX_TOOL_CALL_ID", raising=False)
        run_with_fresh_package("tmux_window_title", TITLE_SCRIPT, "--reset-counter").check_returncode()
        yield tmux
    finally:
        subprocess.run([*tmux, "kill-server"], capture_output=True, check=False)


def title_of(tmux):
    return subprocess.check_output(
        [*tmux, "display-message", "-p", "#{window_name}"], text=True
    ).strip()


def window_owner(tmux):
    return subprocess.check_output(
        [*tmux, "display-message", "-p", f"#{{{OWNER_OPTION}}}"], text=True
    ).strip()


@pytest.fixture
def orphaned_title(title_window):
    payload = {"hook_event_name": "SessionStart", "source": "startup", "session_id": SESSION_ID}
    subprocess.run(
        [sys.executable, str(HOOKS_DIR / "post-tmux-title-reminder.py"), "--codex"],
        input=json.dumps(payload), text=True, capture_output=True, check=True, timeout=15,
    )
    run_with_fresh_package("tmux_window_title", TITLE_SCRIPT, "sync-orders").check_returncode()
    subprocess.run([*title_window, "set-option", "-wu", OWNER_OPTION], check=True)
    return title_window


def registered_commands(*, event, match):
    registrations = json.loads(HOOKS_CONFIG.read_text())["hooks"].get(event, [])
    for registration in registrations:
        matcher = registration.get("matcher")
        if matcher and not re.search(matcher, match):
            continue
        for hook in registration["hooks"]:
            command = shlex.split(hook["command"])
            command[1] = str(REPO_ROOT / command[1].removeprefix("~/unix-utils/"))
            yield command


def finish_compaction(*, trigger, agent_id=None, env=None, event="PostCompact", session_id="parent-session"):
    payload = {"hook_event_name": event, "trigger": trigger, "session_id": session_id}
    if agent_id:
        payload["agent_id"] = agent_id
    for command in registered_commands(event=event, match=trigger):
        result = subprocess.run(
            command, input=json.dumps(payload), capture_output=True, text=True,
            env=env, check=True, timeout=15,
        )
        assert result.stdout == ""


@pytest.mark.parametrize("trigger", ["manual", "auto"])
def test_successful_compactions_update_the_count_and_keep_the_existing_tail(title_window, trigger):
    run_with_fresh_package("tmux_window_title", TITLE_SCRIPT, "sync-orders").check_returncode()

    finish_compaction(trigger=trigger)
    assert title_of(title_window) == "sync-orders[1]"

    run_with_fresh_package("tmux_window_title", TITLE_SCRIPT, "order-tests").check_returncode()
    finish_compaction(trigger=trigger)
    assert title_of(title_window) == "sync-orders/order-tests[2]"


def test_simultaneous_main_and_subagent_compactions_keep_every_increment(title_window):
    run_with_fresh_package("tmux_window_title", TITLE_SCRIPT, "sync-orders").check_returncode()
    finish_compaction(trigger="auto", agent_id="worker-before-root")
    assert title_of(title_window) == "sync-orders[0+1]"

    with ThreadPoolExecutor(max_workers=4) as executor:
        compactions = [
            executor.submit(finish_compaction, trigger="auto", agent_id=agent_id)
            for agent_id in (None, "worker-one", "worker-two", None)
        ]
        for compaction in compactions:
            compaction.result()

    assert title_of(title_window) == "sync-orders[2+3]"


@pytest.mark.parametrize("first_agent, first_title, final_title", [
    (None, "sync-orders[1]", "sync-orders[2+1]"),
    ("worker", "sync-orders[0+1]", "sync-orders[1+2]"),
])
def test_matching_codex_session_recovers_lost_ownership_and_counts_each_event_once(
    orphaned_title, first_agent, first_title, final_title,
):
    finish_compaction(trigger="auto", session_id=SESSION_ID, agent_id=first_agent)
    assert window_owner(orphaned_title) == os.environ["TMUX_PANE"]
    assert title_of(orphaned_title) == first_title

    finish_compaction(trigger="manual", session_id=SESSION_ID)
    finish_compaction(trigger="auto", session_id=SESSION_ID, agent_id="worker")
    assert title_of(orphaned_title) == final_title


def test_other_sessions_and_nested_or_headless_commands_cannot_claim_an_orphaned_title(orphaned_title):
    finish_compaction(trigger="auto", session_id="7bf26844-8978-4bc3-8c75-c7e293d1ab75")
    for extra in ({"CODEX_TOOL_CALL_ID": "exec-98b3c1"}, {"CLAUDE_CODE_ENTRYPOINT": "sdk-cli"}):
        finish_compaction(trigger="auto", session_id=SESSION_ID, env={**os.environ, **extra})

    assert (window_owner(orphaned_title), title_of(orphaned_title)) == ("", "sync-orders")


def test_old_pane_state_cannot_reclaim_a_different_window_title(orphaned_title):
    subprocess.run([*orphaned_title, "rename-window", "invoices[4+2]"], check=True)
    finish_compaction(trigger="auto", session_id=SESSION_ID)
    assert (window_owner(orphaned_title), title_of(orphaned_title)) == ("", "invoices[4+2]")


def test_session_end_prevents_a_late_compaction_from_reclaiming_the_window(orphaned_title):
    finish_compaction(trigger="auto", session_id=SESSION_ID)
    run_with_fresh_package(
        "tmux_window_title", TITLE_SCRIPT, "--release-owner",
        stdin=json.dumps({"hook_event_name": "SessionEnd", "reason": "other", "session_id": SESSION_ID}),
    ).check_returncode()
    finish_compaction(trigger="auto", session_id=SESSION_ID)
    assert (window_owner(orphaned_title), title_of(orphaned_title)) == ("", "sync-orders[1]")


def test_a_previous_session_cannot_bump_or_release_the_current_sessions_title(orphaned_title):
    finish_compaction(trigger="auto", session_id=SESSION_ID)
    previous = "19a131a7-e30f-4d8e-8aca-d12668e73d1d"
    finish_compaction(trigger="auto", session_id=previous)
    run_with_fresh_package(
        "tmux_window_title", TITLE_SCRIPT, "--release-owner",
        stdin=json.dumps({"hook_event_name": "SessionEnd", "reason": "other", "session_id": previous}),
    ).check_returncode()
    assert window_owner(orphaned_title) == os.environ["TMUX_PANE"]
    assert title_of(orphaned_title) == "sync-orders[1]"


def test_late_codex_hooks_leave_the_same_panes_new_claude_title_and_owner_alone(orphaned_title):
    claude_session = "e370112b-0194-49bd-b366-486320ce3d9b"
    start = json.dumps({"hook_event_name": "SessionStart", "source": "startup", "session_id": claude_session})
    subprocess.run(
        [sys.executable, str(HOOKS_DIR / "post-tmux-title-reminder.py")],
        input=start, text=True, capture_output=True, check=True, timeout=15,
    )
    run_with_fresh_package("tmux_window_title", TITLE_SCRIPT, "--reset-counter", stdin=start).check_returncode()
    run_with_fresh_package("tmux_window_title", TITLE_SCRIPT, "billing").check_returncode()
    finish_compaction(trigger="auto", session_id=SESSION_ID)
    run_with_fresh_package(
        "tmux_window_title", TITLE_SCRIPT, "--release-owner",
        stdin=json.dumps({"hook_event_name": "SessionEnd", "reason": "other", "session_id": SESSION_ID}),
    ).check_returncode()
    assert (window_owner(orphaned_title), title_of(orphaned_title)) == (os.environ["TMUX_PANE"], "billing")
    run_with_fresh_package("tmux_window_title", TITLE_SCRIPT, "--bump-counter").check_returncode()
    run_with_fresh_package(
        "tmux_window_title", TITLE_SCRIPT, "--release-owner",
        stdin=json.dumps({"hook_event_name": "SessionEnd", "reason": "other", "session_id": claude_session}),
    ).check_returncode()
    assert (window_owner(orphaned_title), title_of(orphaned_title)) == ("", "billing[1]")


def test_recovery_cannot_displace_another_owner_even_when_the_title_still_matches(orphaned_title):
    secondary = subprocess.check_output(
        [*orphaned_title, "split-window", "-d", "-P", "-F", "#{pane_id}", "cat"], text=True
    ).strip()
    subprocess.run([*orphaned_title, "set-option", "-w", OWNER_OPTION, secondary], check=True)
    finish_compaction(trigger="auto", session_id=SESSION_ID)
    assert (window_owner(orphaned_title), title_of(orphaned_title)) == (secondary, "sync-orders")


@pytest.mark.parametrize("reset_first", [True, False], ids=["reset-first", "claim-first"])
def test_new_session_rejects_old_compactions_between_its_start_hooks(orphaned_title, reset_first):
    finish_compaction(trigger="auto", session_id=SESSION_ID)
    new_session = "f1eb3653-f679-4250-8107-cfb3b163de9c"
    payload = json.dumps({"hook_event_name": "SessionStart", "source": "startup", "session_id": new_session})
    commands = list(registered_commands(event="SessionStart", match="startup"))
    reset, = [command for command in commands if "--reset-counter" in command]
    claim, = [command for command in commands if Path(command[1]).name == "post-tmux-title-reminder.py"]
    first, second = (reset, claim) if reset_first else (claim, reset)

    subprocess.run(first, input=payload, text=True, capture_output=True, check=True, timeout=15)
    before_stale_bump = title_of(orphaned_title)
    finish_compaction(trigger="auto", session_id=SESSION_ID)
    assert title_of(orphaned_title) == before_stale_bump
    subprocess.run(second, input=payload, text=True, capture_output=True, check=True, timeout=15)
    assert title_of(orphaned_title) == "sync-orders"
    finish_compaction(trigger="auto", session_id=new_session)
    assert title_of(orphaned_title) == "sync-orders[1]"


def test_bare_reset_does_not_wait_for_input_from_a_terminal(title_window):
    run_with_fresh_package("tmux_window_title", TITLE_SCRIPT, "billing").check_returncode()
    finish_compaction(trigger="auto")
    master, terminal = pty.openpty()
    try:
        subprocess.run(
            [sys.executable, str(TITLE_SCRIPT), "--reset-counter"],
            stdin=terminal, capture_output=True, check=True, timeout=5,
        )
    finally:
        os.close(master)
        os.close(terminal)
    assert title_of(title_window) == "billing"


def test_parent_compactions_keep_the_title_and_count_after_a_nested_codex_run(title_window):
    tool_env = {**os.environ, "CODEX_TOOL_CALL_ID": "exec-98b3c1"}
    run_with_fresh_package(
        "tmux_window_title", TITLE_SCRIPT, "sync-orders", env=tool_env,
    ).check_returncode()
    finish_compaction(trigger="auto")
    assert title_of(title_window) == "sync-orders[1]"

    run_with_fresh_package(
        "tmux_window_title", TITLE_SCRIPT, "tests", env=tool_env,
    ).check_returncode()
    assert title_of(title_window) == "sync-orders/tests[1]"

    run_with_fresh_package(
        "tmux_window_title", TITLE_SCRIPT, "--reset-counter", env=tool_env,
        stdin=json.dumps({"hook_event_name": "SessionStart", "source": "startup", "session_id": "nested-session"}),
    ).check_returncode()
    run_with_fresh_package(
        "tmux_window_title", TITLE_SCRIPT, "--release-owner", env=tool_env,
        stdin=json.dumps({"hook_event_name": "SessionEnd", "reason": "other", "session_id": "nested-session"}),
    ).check_returncode()
    title_after_nested_run = title_of(title_window)

    finish_compaction(trigger="auto")
    title_after_parent_compaction = title_of(title_window)
    finish_compaction(trigger="auto", agent_id="parent-worker")

    assert (title_after_nested_run, title_after_parent_compaction, title_of(title_window)) == (
        "sync-orders/tests[1]", "sync-orders/tests[2]", "sync-orders/tests[2+1]",
    )


def test_a_nested_codex_session_cannot_request_a_title_or_add_compactions(title_window):
    run_with_fresh_package("tmux_window_title", TITLE_SCRIPT, "sync-orders").check_returncode()
    finish_compaction(trigger="auto")
    assert title_of(title_window) == "sync-orders[1]"

    nested_env = {**os.environ, "CODEX_TOOL_CALL_ID": "exec-98b3c1"}
    reminder = subprocess.run(
        [sys.executable, str(HOOKS_DIR / "post-tmux-title-reminder.py"), "--codex"],
        input=json.dumps({"hook_event_name": "SessionStart", "source": "startup", "session_id": "nested-session"}),
        env=nested_env, capture_output=True, text=True, check=True, timeout=15,
    )
    finish_compaction(trigger="manual", env=nested_env, session_id="nested-session")
    title_after_nested_main = title_of(title_window)
    finish_compaction(trigger="auto", agent_id="nested-worker", env=nested_env, session_id="nested-session")

    assert (reminder.stdout, title_after_nested_main, title_of(title_window)) == (
        "", "sync-orders[1]", "sync-orders[1]",
    )


def test_only_success_in_the_owning_pane_changes_a_leading_dot_title(title_window):
    subprocess.run([*title_window, "rename-window", ".orders"], check=True)
    run_with_fresh_package("tmux_window_title", TITLE_SCRIPT, "ignored").check_returncode()
    finish_compaction(trigger="auto", event="PreCompact")
    finish_compaction(trigger="auto", env={**os.environ, "TMUX_PANE": "%999999"})
    tmux_socket = os.environ["TMUX"].rsplit(",", maxsplit=2)[0]
    finish_compaction(trigger="auto", env={**os.environ, "TMUX": f"{tmux_socket},0,0"})
    secondary_pane = subprocess.check_output(
        [*title_window, "split-window", "-d", "-P", "-F", "#{pane_id}", "cat"], text=True
    ).strip()
    finish_compaction(trigger="auto", env={**os.environ, "TMUX_PANE": secondary_pane})
    assert title_of(title_window) == ".orders"

    finish_compaction(trigger="manual")
    assert title_of(title_window) == ".orders[1]"

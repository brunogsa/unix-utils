import importlib
import json
import os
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
run_with_fresh_package = importlib.import_module("python_cli").run_with_fresh_package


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


def finish_compaction(*, trigger, agent_id=None, env=None, event="PostCompact", session_id="parent-session"):
    payload = {"hook_event_name": event, "trigger": trigger, "session_id": session_id}
    if agent_id:
        payload["agent_id"] = agent_id
    registrations = json.loads(HOOKS_CONFIG.read_text())["hooks"].get(event, [])
    for registration in registrations:
        matcher = registration.get("matcher")
        if matcher and not re.search(matcher, trigger):
            continue
        for hook in registration["hooks"]:
            command = shlex.split(hook["command"])
            command[1] = str(REPO_ROOT / command[1].removeprefix("~/unix-utils/"))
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

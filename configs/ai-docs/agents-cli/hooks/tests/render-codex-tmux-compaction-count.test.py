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
REPO_ROOT = HOOKS_DIR.parents[3]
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
        run_with_fresh_package("tmux_window_title", TITLE_SCRIPT, "--reset-counter").check_returncode()
        yield tmux
    finally:
        subprocess.run([*tmux, "kill-server"], capture_output=True, check=False)


def title_of(tmux):
    return subprocess.check_output(
        [*tmux, "display-message", "-p", "#{window_name}"], text=True
    ).strip()


def finish_compaction(*, trigger, agent_id=None, env=None, event="PostCompact"):
    payload = {"hook_event_name": event, "trigger": trigger, "session_id": "parent-session"}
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

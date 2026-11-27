"""pytest suite for open_codex_window in codex_probe_helpers.py.

Only the tmux call is faked: the fake records the argv the
helper would hand to tmux, so each case reads back the command
line the probe window would run.
"""

import subprocess

import pytest

import codex_probe_helpers

PANE_ID = "%7"


def window_command(monkeypatch, tmp_path, **kwargs):
    """Return the command tmux runs in the new window."""
    calls = []

    def fake_run(argv, **_):
        calls.append(argv)
        return subprocess.CompletedProcess(argv, 0, stdout=f"{PANE_ID}\n")

    monkeypatch.setattr(codex_probe_helpers.subprocess, "run", fake_run)
    pane = codex_probe_helpers.open_codex_window(tmp_path, **kwargs)
    assert pane == PANE_ID
    argv = calls[0]
    return argv[argv.index(str(tmp_path)) + 1:]


def test_should_launch_codex_without_the_shared_daemon(monkeypatch, tmp_path):
    command = window_command(monkeypatch, tmp_path)

    assert command == ["codex", "--no-daemon"]


def test_should_keep_the_caller_codex_args_after_the_no_daemon_flag(
    monkeypatch, tmp_path
):
    command = window_command(
        monkeypatch, tmp_path, extra_args=("resume", "--last")
    )

    assert command == ["codex", "--no-daemon", "resume", "--last"]


def test_should_leave_another_command_untouched(monkeypatch, tmp_path):
    command = window_command(
        monkeypatch, tmp_path, extra_args=("--model", "opus"),
        command="claude",
    )

    assert command == ["claude", "--model", "opus"]


def fake_tmux(monkeypatch, listed_panes, sleeps, pane_text=""):
    """Fake tmux and record each sleep.

    list-panes names listed_panes, capture-pane prints
    pane_text, and send-keys prints nothing.
    """

    def fake_run(argv, **_):
        if argv[1] == "list-panes":
            listing = "".join(f"{pane}\n" for pane in listed_panes)
            return subprocess.CompletedProcess(argv, 0, stdout=listing)
        if argv[1] == "capture-pane":
            return subprocess.CompletedProcess(argv, 0, stdout=pane_text)
        return subprocess.CompletedProcess(argv, 0, stdout="")

    monkeypatch.setattr(codex_probe_helpers.subprocess, "run", fake_run)
    monkeypatch.setattr(codex_probe_helpers.time, "sleep", sleeps.append)


def test_should_find_a_listed_pane(monkeypatch):
    fake_tmux(monkeypatch, [PANE_ID, "%8"], [])

    assert codex_probe_helpers.pane_exists(PANE_ID)


def test_should_not_find_a_pane_tmux_no_longer_lists(monkeypatch):
    fake_tmux(monkeypatch, ["%8"], [])

    assert not codex_probe_helpers.pane_exists(PANE_ID)


def test_should_not_match_a_pane_id_that_only_starts_the_same(monkeypatch):
    fake_tmux(monkeypatch, ["%70"], [])

    assert not codex_probe_helpers.pane_exists(PANE_ID)


def test_should_raise_pane_gone_at_once_when_waiting_on_a_dead_pane(
    monkeypatch
):
    sleeps = []
    fake_tmux(monkeypatch, [], sleeps, pane_text="the text")

    with pytest.raises(codex_probe_helpers.PaneGoneError, match="pane gone"):
        codex_probe_helpers.wait_for_pane_text(PANE_ID, "the text", 600)

    assert sleeps == []


def test_should_raise_pane_gone_at_once_when_waiting_on_a_dead_handoff_window(
    monkeypatch
):
    sleeps = []
    fake_tmux(monkeypatch, [], sleeps)

    with pytest.raises(codex_probe_helpers.PaneGoneError, match="pane gone"):
        codex_probe_helpers.wait_for_handoff_text(PANE_ID, "x", 600)

    assert sleeps == []


def test_should_return_the_pane_when_a_live_pane_shows_the_text(monkeypatch):
    fake_tmux(monkeypatch, [PANE_ID], [], pane_text="the text")

    content = codex_probe_helpers.wait_for_pane_text(
        PANE_ID, "the text", 600
    )

    assert content == "the text"

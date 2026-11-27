"""pytest suite for open_codex_window in codex_probe_helpers.py.

Only the tmux call is faked: the fake records the argv the
helper would hand to tmux, so each case reads back the command
line the probe window would run.
"""

import subprocess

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

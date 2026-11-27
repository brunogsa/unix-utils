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


CLAUDE_TRUST_DIALOG = """\
────────────────────────────────────────────────
 Accessing workspace:

 /private/tmp/probe-phase1-claude-k3j2

 Quick safety check: Is this a project you created or one you trust?

 ❯ 1. Yes, I trust this folder
   2. No, exit

 Enter to confirm · Esc to cancel
"""

CLAUDE_COMPOSER = """\
────────────────────────────────────────────────
❯
────────────────────────────────────────────────
  [Max] Opus 5.5 medium opus · Ctx 12.4k 6% · $0.04
"""


def fake_claude_tmux(monkeypatch, pane_texts, sent_keys):
    """Fake tmux for a Claude window whose screen changes.

    Each capture-pane prints the next of pane_texts, holding on
    the last one; each send-keys key lands in sent_keys.
    """
    screens = iter(pane_texts)
    last_screen = [pane_texts[0]]

    def fake_run(argv, **_):
        if argv[1] == "new-window":
            return subprocess.CompletedProcess(argv, 0, stdout=f"{PANE_ID}\n")
        if argv[1] == "list-panes":
            return subprocess.CompletedProcess(argv, 0, stdout=f"{PANE_ID}\n")
        if argv[1] == "capture-pane":
            last_screen[0] = next(screens, last_screen[0])
            return subprocess.CompletedProcess(argv, 0, stdout=last_screen[0])
        if argv[1] == "send-keys":
            sent_keys.append(argv[-1])
        return subprocess.CompletedProcess(argv, 0, stdout="")

    monkeypatch.setattr(codex_probe_helpers.subprocess, "run", fake_run)
    monkeypatch.setattr(codex_probe_helpers.time, "sleep", lambda _: None)


def test_should_trust_the_folder_before_handing_over_a_claude_session(
    monkeypatch, tmp_path
):
    sent_keys = []
    fake_claude_tmux(
        monkeypatch, [CLAUDE_TRUST_DIALOG, CLAUDE_COMPOSER], sent_keys
    )

    with codex_probe_helpers.claude_session(work_dir=tmp_path) as (pane, _):
        keys_before_first_prompt = list(sent_keys)

    assert pane == PANE_ID
    assert keys_before_first_prompt == ["Down", "Enter"]


def test_should_fail_a_claude_session_whose_composer_never_shows(
    monkeypatch, tmp_path
):
    fake_claude_tmux(monkeypatch, [CLAUDE_TRUST_DIALOG], [])
    monkeypatch.setattr(
        codex_probe_helpers, "CLAUDE_COMPOSER_TIMEOUT_SECONDS", 0
    )

    with pytest.raises(AssertionError, match="composer never showed"):
        with codex_probe_helpers.claude_session(work_dir=tmp_path):
            pass


@pytest.mark.parametrize(
    ("footer", "tokens"),
    [
        ("opus · Ctx 36.2k 10% · $0.59", 36200),
        ("opus · Ctx 1.2M 80% · $9.10", 1200000),
        ("opus · Ctx 512 1% · $0.01", 512),
    ],
)
def test_should_read_the_context_tokens_from_the_hud_footer(footer, tokens):
    assert codex_probe_helpers.parse_ctx_tokens(footer) == tokens


def test_should_read_no_context_tokens_from_a_footer_without_a_ctx_item():
    footer = "gpt-6.2-astra high gpt-6.2-astra\n7d 12% ▓░│░░░░░░░ in 4d"

    assert codex_probe_helpers.parse_ctx_tokens(footer) is None


def test_should_read_no_context_tokens_when_the_ctx_item_holds_only_a_percent():
    assert codex_probe_helpers.parse_ctx_tokens("opus · Ctx 10% · $0.59") is None

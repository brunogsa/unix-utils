"""Unit tests for the phase-1 live probe's turn driver.

tmux is faked through the module's own read_pane and
submit_tui_prompt, so these tests never start Codex. The probes
directory is on sys.path through probes/conftest.py.
"""

import pytest

import probe_codex_phase1 as probe

PANE = "%42"
MARKER = "DONE_1a2b3c4d"
TIMEOUT_SECONDS = 300


def fake_tmux(monkeypatch, scrollback):
    monkeypatch.setattr(probe, "submit_tui_prompt", lambda pane, prompt: None)
    monkeypatch.setattr(probe, "read_pane",
                        lambda pane, full_history=False: scrollback)


def never_shows(pane, marker, timeout):
    return None


def test_should_say_the_pane_was_blank_when_a_turn_times_out_on_an_all_whitespace_pane(
        monkeypatch):
    fake_tmux(monkeypatch, "   \n\n" + " " * 120 + "\n\t\n")
    monkeypatch.setattr(probe, "wait_for_pane_text", never_shows)

    with pytest.raises(pytest.fail.Exception) as failure:
        probe.drive(PANE, "Say hello.", MARKER, TIMEOUT_SECONDS)

    assert "pane was blank" in str(failure.value)


CODEX_MODEL_PICKER = """\
  Select Model and Effort
› 1. gpt-6.2-astra (current)  Latest frontier agentic coding model.
  2. gpt-6.2-astra-mini       Smaller, faster and cheaper.

  Press enter to confirm or esc to go back
"""

CODEX_COMPOSER = """\
• (_')> Hello.

› Ask Codex to do anything

  ← for agents · ? for shortcuts
"""


def fake_codex_screens(monkeypatch, screens, sent_keys):
    """Fake tmux for a Codex pane whose screen changes.

    Each read_pane returns the next of screens, holding on the
    last one; each send-keys key lands in sent_keys.
    """
    remaining_screens = iter(screens)
    last_screen = [screens[0]]

    def fake_read_pane(pane, full_history=False):
        last_screen[0] = next(remaining_screens, last_screen[0])
        return last_screen[0]

    def fake_run(argv, **_):
        sent_keys.append(argv[-1])

    monkeypatch.setattr(probe, "read_pane", fake_read_pane)
    monkeypatch.setattr(probe.subprocess, "run", fake_run)
    monkeypatch.setattr(probe.time, "sleep", lambda _: None)


def test_should_keep_pressing_escape_until_codexs_composer_shows_again(
        monkeypatch):
    sent_keys = []
    fake_codex_screens(
        monkeypatch, [CODEX_MODEL_PICKER, CODEX_COMPOSER], sent_keys)

    probe.escape_to_codex_composer(PANE)

    assert sent_keys == ["Escape", "Escape"]


def test_should_fail_naming_the_pane_when_codexs_composer_never_shows_after_escape(
        monkeypatch):
    sent_keys = []
    fake_codex_screens(monkeypatch, [CODEX_MODEL_PICKER], sent_keys)

    with pytest.raises(pytest.fail.Exception) as failure:
        probe.escape_to_codex_composer(PANE)

    assert len(sent_keys) == probe.COMPOSER_ESCAPE_ATTEMPTS
    assert f"composer never showed in pane {PANE}" in str(failure.value)
    assert "Select Model and Effort" in str(failure.value)

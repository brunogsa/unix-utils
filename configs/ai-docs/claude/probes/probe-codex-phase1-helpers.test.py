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

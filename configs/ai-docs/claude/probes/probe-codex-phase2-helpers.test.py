"""Unit tests for the phase-2 and session-hook probe helpers.

These tests never start Codex or tmux: each helper takes text or
paths, and the session cases build a fake rollout folder under
tmp_path. The probes directory is on sys.path through
probes/conftest.py.
"""

import re

import probe_codex_phase2 as phase2


# Hand-off probe.

def test_should_ask_for_a_handoff_marker_the_echoed_prompt_never_shows():
    prompt, marker = phase2.handoff_prompt()

    assert re.fullmatch(r"HANDOFF_[0-9a-f]{8}", marker)
    assert marker not in prompt


def test_should_name_both_halves_of_the_handoff_marker_in_the_prompt():
    prompt, marker = phase2.handoff_prompt()
    word, nonce = marker.split("_")

    assert word in prompt
    assert nonce in prompt

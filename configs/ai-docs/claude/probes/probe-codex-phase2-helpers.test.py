"""Unit tests for the phase-2 and session-hook probe helpers.

These tests never start Codex or tmux: each helper takes text or
paths, and the session cases build a fake rollout folder under
tmp_path. The probes directory is on sys.path through
probes/conftest.py.
"""

import json
import os
import re

import probe_codex_phase2 as phase2
import probe_codex_session_hooks as hooks

# Footer lines as the provider rendered them live on 2026-11-28.
FOOTER_LINE_1 = ("GPT-6.2-Astra high gpt-6.2-astra · Ctx 37.9k 11% · "
                 "~$0.25 · ⏱ 0h")
FOOTER_LINE_2 = "5h n/a · 7d 19% ▓▓░│░░░░░░ in 4d 15hr 32m"
PRE_TURN_LINE_1 = "GPT-6.2-Astra high gpt-6.2-astra · ⏱ 0h"

PROBE_SESSION_ID = "019ac1d2-7e4f-7b31-9c2a-5d8e4f1a2b3c"
FOREIGN_SESSION_ID = "019ac1d3-0a1b-7c42-8d3e-6f9a0b1c2d4e"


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


# Session-hook probes.

def write_rollout(sessions_root, name, *, session_id, cwd, mtime):
    day_dir = sessions_root / "2026" / "11" / "28"
    day_dir.mkdir(parents=True, exist_ok=True)
    rollout = day_dir / f"rollout-{name}.jsonl"
    meta = {"type": "session_meta",
            "payload": {"session_id": session_id, "cwd": str(cwd)}}
    rollout.write_text(json.dumps(meta) + "\n")
    os.utime(rollout, (mtime, mtime))


def test_should_point_at_the_probe_sessions_own_marker_when_a_foreign_session_started_later(
        tmp_path):
    sessions_root = tmp_path / "sessions"
    marker_dir = tmp_path / "session-start"
    work_dir = tmp_path / "probe-codex-hooks-a1b2"
    work_dir.mkdir()
    write_rollout(sessions_root, "probe", session_id=PROBE_SESSION_ID,
                  cwd=work_dir, mtime=1_764_300_000)
    write_rollout(sessions_root, "foreign", session_id=FOREIGN_SESSION_ID,
                  cwd=tmp_path / "elsewhere", mtime=1_764_300_060)

    marker = hooks.session_marker_path(
        work_dir, marker_dir=marker_dir, sessions_root=sessions_root)

    assert marker == marker_dir / f"{PROBE_SESSION_ID}.ok"


def test_should_find_no_marker_when_no_codex_session_ran_in_the_work_dir(
        tmp_path):
    sessions_root = tmp_path / "sessions"
    write_rollout(sessions_root, "foreign", session_id=FOREIGN_SESSION_ID,
                  cwd=tmp_path / "elsewhere", mtime=1_764_300_060)

    marker = hooks.session_marker_path(
        tmp_path / "probe-codex-nohooks-c3d4",
        marker_dir=tmp_path / "session-start", sessions_root=sessions_root)

    assert marker is None


# Weekly usage probe.

def test_should_read_the_latest_footer_line_1_when_the_pane_holds_two_footers():
    earlier_line_1 = ("GPT-6.2-Astra high gpt-6.2-astra · Ctx 12.4k 4% · "
                      "~$0.08 · ⏱ 0h")
    pane_text = "\n".join([
        "› Print the word TURN and the text 5e6f7a8b joined by ...",
        f"  {earlier_line_1}", f"  {FOOTER_LINE_2}",
        "• TURN_5e6f7a8b",
        f"  {FOOTER_LINE_1}", f"  {FOOTER_LINE_2}", ""])

    assert phase2.read_footer_line_1(pane_text) == FOOTER_LINE_1


def test_should_read_footer_line_1_before_the_first_turn_reports_context_use():
    pane_text = f"› \n  {PRE_TURN_LINE_1}\n  {FOOTER_LINE_2}\n"

    assert phase2.read_footer_line_1(pane_text) == PRE_TURN_LINE_1


def test_should_read_no_footer_line_1_when_the_weekly_line_is_missing():
    pane_text = f"› \n  {FOOTER_LINE_1}\n  Working (3s • esc to interrupt)\n"

    assert phase2.read_footer_line_1(pane_text) is None


def test_should_read_no_footer_line_1_when_the_weekly_line_tops_the_pane():
    assert phase2.read_footer_line_1(f"{FOOTER_LINE_2}\n") is None

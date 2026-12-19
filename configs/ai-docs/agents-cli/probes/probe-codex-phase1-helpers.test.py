"""Unit tests for the phase-1 live probe's turn driver.

tmux is faked through the module's own read_pane and
submit_tui_prompt, so these tests never start Codex. The probes
directory is on sys.path through probes/conftest.py.
"""

import json
from contextlib import nullcontext
from functools import partial
from unittest.mock import Mock, patch
from uuid import UUID

import pytest

import probe_codex_phase1 as probe
from codex_probe_helpers import advisor_policy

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


@pytest.fixture
def offline_gap_probe(monkeypatch, tmp_path):
    thread_id = "019b3c52-7e1a-7d44-8f0b-2c6a91d4e5f3"
    home = tmp_path / "home"
    work_dir = tmp_path / "checkout"
    work_dir.mkdir()
    sessions = home / ".codex" / "sessions"
    sessions.mkdir(parents=True)
    rollout = sessions / "rollout-2026-12-18T14-20-00.jsonl"
    record = {"type": "session_meta", "payload": {"id": thread_id.upper(), "cwd": str(work_dir)}}
    rollout.write_text(json.dumps(record) + '\n{"type":"turn_context","payload":{}}\n', encoding="utf-8")
    tasklist = home / ".codex" / "tasks" / thread_id / "tasklist.md"
    tasklist.parent.mkdir(parents=True)

    start_session = Mock(return_value=nullcontext((PANE, work_dir)))
    send_prompt = Mock()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setattr(probe, "require_codex", Mock())
    monkeypatch.setattr(probe, "require_tmux", Mock())
    monkeypatch.setattr(probe, "require_user_install", Mock())
    monkeypatch.setattr(probe.uuid, "uuid4", lambda: UUID("131e3e6c-b2fd-44c4-8880-9003f2acb07a"))
    monkeypatch.setattr(probe, "codex_session", start_session)
    monkeypatch.setattr(probe, "ask", send_prompt)
    monkeypatch.setattr(probe, "find_codex_rollout", partial(probe.find_codex_rollout, sessions_root=sessions))
    return tasklist, start_session, send_prompt


def test_should_confirm_the_matching_gap_in_the_sessions_durable_tasklist(offline_gap_probe):
    tasklist, start_session, send_prompt = offline_gap_probe
    tasklist.write_text("### 1. [#1][Harness][Recommended] probe_gap_131e3e6c\n", encoding="utf-8")

    path_type = type(tasklist)
    with patch.object(path_type, "read_text", autospec=True, side_effect=path_type.read_text) as read_text:
        probe.test_should_file_one_harness_gap_in_the_durable_tasklist()

    read_text.assert_any_call(tasklist)
    start_session.assert_called_once_with("-c", "check_for_update_on_startup=false")
    send_prompt.assert_called_once()
    pane, prompt = send_prompt.call_args.args
    assert pane == PANE
    assert "probe_gap_131e3e6c" in prompt
    assert prompt.endswith("Only record the entry.")
    assert send_prompt.call_args.kwargs["timeout"] == 45


@pytest.mark.parametrize("headings", [
    pytest.param("### 1. [#1][Task] probe_gap_131e3e6c\n", id="wrong-category"),
    pytest.param("### 1. [#1][Harness][Recommended] Repair the status display\n", id="wrong-gap"),
    pytest.param(
        "### 1. [#1][Harness][Recommended] probe_gap_131e3e6c\n"
        "### 2. [#2][Harness][Recommended] probe_gap_131e3e6c\n",
        id="duplicate-gap",
    ),
])
def test_should_reject_a_tasklist_without_exactly_one_matching_harness_gap(offline_gap_probe, headings):
    tasklist, _, _ = offline_gap_probe
    tasklist.write_text(headings, encoding="utf-8")

    with pytest.raises(AssertionError) as failure:
        probe.test_should_file_one_harness_gap_in_the_durable_tasklist()

    assert isinstance(failure.value.args[0], list)


STATUS_PANEL = """\
  Model:               GPT-6.2 Astra (reasoning high, summaries auto)
  Context window:      86% left (36.2K used / 258K)
  Weekly limit:        [█████████████████░░░] 84% left
"""


@pytest.fixture
def offline_hud_probe(monkeypatch, tmp_path):
    config = tmp_path / "config.toml"
    config.write_text("model_auto_compact_token_limit = 200000\n", encoding="utf-8")
    monkeypatch.setattr(probe.statusline_server, "CODEX_SYSTEM_CONFIG_PATH", config)
    monkeypatch.setattr(probe, "require_codex", Mock())
    monkeypatch.setattr(probe, "require_tmux", Mock())
    monkeypatch.setattr(probe, "require_system_install", Mock())
    monkeypatch.setattr(probe, "codex_session", Mock(return_value=nullcontext((PANE, tmp_path))))
    monkeypatch.setattr(probe, "submit_tui_prompt", Mock())
    monkeypatch.setattr(probe, "wait_for_pane_text", lambda pane, marker, timeout: marker)

    def run(advisor_enabled, advisor_label, displayed_progress):
        monkeypatch.setattr(advisor_policy, "ADVISOR_ENABLED", advisor_enabled)
        footer = (f"GPT-6.2 Astra high {advisor_label} · Ctx 36.2k {displayed_progress}% · ~$0.14 · ⏱ 0h\n"
                  "7d 16% ▓▓░│░░░░░░ in 4d 20hr 34m\n")
        screens = [footer, STATUS_PANEL + footer, STATUS_PANEL + footer]
        monkeypatch.setattr(probe, "read_pane", Mock(side_effect=screens))
        probe.test_should_show_status_details_in_the_hud_with_progress_to_the_shared_compaction_limit()

    return run


@pytest.mark.parametrize(("advisor_enabled", "advisor_label"), [(True, "on"), (False, "off")])
def test_should_accept_hud_progress_against_the_compaction_limit_and_advisor_policy(
        offline_hud_probe, advisor_enabled, advisor_label):
    offline_hud_probe(advisor_enabled, advisor_label, displayed_progress=18)


def test_should_reject_hud_progress_against_the_full_context_window(offline_hud_probe):
    with pytest.raises((AssertionError, AttributeError)) as failure:
        offline_hud_probe(False, "off", displayed_progress=14)

    assert failure.type is AssertionError
    assert "18.1" in str(failure.value)


def test_should_reject_hud_progress_more_than_one_percentage_point_from_expected(offline_hud_probe):
    with pytest.raises(AssertionError) as failure:
        offline_hud_probe(False, "off", displayed_progress=20)

    assert "18.1" in str(failure.value)

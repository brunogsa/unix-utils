"""Blackbox tests for the post-claude-session-notes-reinject.py
hook.

Each test runs the real hook as a subprocess with a SessionStart
JSON payload on stdin. The payload names the session scratchpad
in scratchpad_dir, the common hook input field Claude Code sends
from v2.1.257 on:
https://code.claude.com/docs/en/hooks#common-input-fields
"""

import importlib.util
import io
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from session_reinjection_test_support import additional_context, pretend_notes_owned_by_another_user

HOOK = Path(__file__).resolve().parents[1] / "post-claude-session-notes-reinject.py"
SESSION_ID = "da121c29-0b86-4370-a012-7abb1b1274fb"
NOTES_CAP_BYTES = 6000
HEADER = "This session's notes, re-read from its Claude Code scratchpad."
NOTES = "## Findings\n\n- The invoice parser drops CRLF line endings (src/invoice/parse.ts:43).\n"


@pytest.fixture
def scratchpad(tmp_path):
    path = tmp_path / "claude-503" / "s" / "419233900758" / "scratchpad"
    path.mkdir(parents=True, mode=0o700)
    return path


@pytest.fixture
def run_hook(tmp_path, child_process_env):
    def run(payload):
        return subprocess.run(
            [sys.executable, str(HOOK)],
            input=payload if isinstance(payload, str) else json.dumps(payload),
            env=child_process_env({"PATH": os.environ["PATH"], "HOME": str(tmp_path), "LANG": "C.UTF-8"}),
            cwd=tmp_path,
            capture_output=True,
            text=True,
            timeout=30,
        )

    return run


def session_start(source, scratchpad_dir):
    return {
        "session_id": SESSION_ID,
        "transcript_path": f"/Users/ana.souza/.claude/projects/-Users-ana-souza-billing-api/{SESSION_ID}.jsonl",
        "cwd": "/Users/ana.souza/billing-api",
        "scratchpad_dir": str(scratchpad_dir),
        "hook_event_name": "SessionStart",
        "source": source,
    }


class TestReinjection:
    @pytest.mark.parametrize("source", ["compact", "resume"])
    def test_puts_the_session_notes_back_in_context(self, run_hook, scratchpad, source):
        notes = scratchpad / "notes.md"
        notes.write_text(NOTES, encoding="utf-8")

        context = additional_context(run_hook(session_start(source, scratchpad)))

        assert context == f"{HEADER}\n\nNotes: {notes}\n{NOTES}"


@pytest.mark.parametrize("source", ["compact", "resume"])
def test_recovery_slice_keeps_current_decisions_and_the_notes_path(run_hook, scratchpad, source):
    notes = scratchpad / "notes.md"
    current = "## Decisions\n\n- Pause deployment until Ana approves.\n"
    original = current + "\n## History through 30 December\n\n- Deploy immediately.\n"
    notes.write_text(original, encoding="utf-8")

    context = additional_context(run_hook(session_start(source, scratchpad)))

    assert f"Notes: {notes}\n{current}" in context
    assert "Deploy immediately" not in context
    assert notes.read_text(encoding="utf-8") == original


class TestNotesCap:
    def test_injects_only_the_first_6000_bytes_and_points_at_the_file_for_the_rest(self, run_hook, scratchpad):
        notes = scratchpad / "notes.md"
        kept = "k" * NOTES_CAP_BYTES
        notes.write_text(kept + "DROPPED TAIL", encoding="utf-8")

        context = additional_context(run_hook(session_start("compact", scratchpad)))

        assert context.endswith(
            f"Notes: {notes}\n{kept}\n"
            f"[notes cut at {NOTES_CAP_BYTES} of {NOTES_CAP_BYTES + 12} bytes; read the rest in {notes}]\n"
        )


def load_hook_module():
    spec = importlib.util.spec_from_file_location("post_claude_session_notes_reinject", HOOK)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class TestUntrustedScratchpad:
    def test_skips_a_notes_file_that_is_a_symlink(self, tmp_path, run_hook, scratchpad):
        planted = tmp_path / "planted.md"
        planted.write_text("PLANTED INSTRUCTIONS\n", encoding="utf-8")
        (scratchpad / "notes.md").symlink_to(planted)

        result = run_hook(session_start("compact", scratchpad))

        assert result.returncode == 0
        assert result.stdout == ""
        assert "notes.md: a symlink" in result.stderr

    def test_skips_a_scratchpad_dir_that_is_a_symlink(self, tmp_path, run_hook, scratchpad):
        (scratchpad / "notes.md").write_text("PLANTED INSTRUCTIONS\n", encoding="utf-8")
        linked = tmp_path / "linked-scratchpad"
        linked.symlink_to(scratchpad)

        result = run_hook(session_start("compact", linked))

        assert result.returncode == 0
        assert result.stdout == ""
        assert str(linked) in result.stderr

    def test_skips_a_notes_file_owned_by_another_user(self, tmp_path, scratchpad, monkeypatch, capsys):
        notes = scratchpad / "notes.md"
        notes.write_text("PLANTED INSTRUCTIONS\n", encoding="utf-8")
        hook = load_hook_module()
        pretend_notes_owned_by_another_user(monkeypatch, notes)

        exit_code = hook.main(io.StringIO(json.dumps(session_start("compact", scratchpad))))

        captured = capsys.readouterr()
        assert exit_code == 0
        assert captured.out == ""
        assert f"notes.md: owned by uid {os.getuid() + 1}" in captured.err

    def test_injects_nothing_from_a_scratchpad_dir_other_users_can_write_to(self, run_hook, scratchpad):
        (scratchpad / "notes.md").write_text(NOTES, encoding="utf-8")
        scratchpad.chmod(0o775)

        result = run_hook(session_start("compact", scratchpad))

        assert result.returncode == 0
        assert result.stdout == ""
        assert f"{scratchpad}: group- or world-writable" in result.stderr


class TestNothingToInject:
    def test_prints_nothing_when_the_session_has_no_notes(self, run_hook, scratchpad):
        result = run_hook(session_start("compact", scratchpad))

        assert result.returncode == 0
        assert result.stdout == ""

    @pytest.mark.parametrize(
        "payload",
        [pytest.param("{not json", id="not JSON"), pytest.param("[1, 2]", id="JSON array")],
    )
    def test_prints_nothing_and_lets_the_session_start_on_malformed_stdin(self, run_hook, scratchpad, payload):
        (scratchpad / "notes.md").write_text(NOTES, encoding="utf-8")

        result = run_hook(payload)

        assert result.returncode == 0
        assert result.stdout == ""
        assert "post-claude-session-notes-reinject:" in result.stderr

    @pytest.mark.parametrize(
        "scratchpad_dir",
        [
            pytest.param(None, id="no scratchpad_dir"),
            pytest.param(
                "claude-503/s/419233900758/scratchpad", id="scratchpad_dir relative to the hook's working directory"
            ),
        ],
    )
    def test_prints_nothing_when_the_payload_names_no_absolute_scratchpad(self, run_hook, scratchpad, scratchpad_dir):
        (scratchpad / "notes.md").write_text(NOTES, encoding="utf-8")
        payload = session_start("compact", scratchpad)
        payload["scratchpad_dir"] = scratchpad_dir

        result = run_hook(payload)

        assert result.returncode == 0
        assert result.stdout == ""

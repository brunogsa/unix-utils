"""Blackbox tests for the post-claude-session-notes-reinject.py
hook.

Each test runs the real hook as a subprocess with a SessionStart
JSON payload on stdin. The payload names the session scratchpad
in scratchpad_dir, the common hook input field Claude Code sends
from v2.1.257 on:
https://code.claude.com/docs/en/hooks#common-input-fields

Usage:
  ./run-tests.py configs/ai-docs/agents-cli/hooks/tests/\
post-claude-session-notes-reinject.test.py
"""

import importlib.util
import io
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
from child_process_env import with_coverage_collector_variables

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


def hook_env(tmp_path):
    return with_coverage_collector_variables({"PATH": os.environ["PATH"], "HOME": str(tmp_path), "LANG": "C.UTF-8"})


def run_hook(tmp_path, payload):
    return subprocess.run(
        [sys.executable, str(HOOK)],
        input=payload if isinstance(payload, str) else json.dumps(payload),
        env=hook_env(tmp_path),
        cwd=tmp_path,
        capture_output=True,
        text=True,
        timeout=30,
    )


def session_start(source, scratchpad_dir):
    return {
        "session_id": SESSION_ID,
        "transcript_path": f"/Users/ana.souza/.claude/projects/-Users-ana-souza-billing-api/{SESSION_ID}.jsonl",
        "cwd": "/Users/ana.souza/billing-api",
        "scratchpad_dir": str(scratchpad_dir),
        "hook_event_name": "SessionStart",
        "source": source,
    }


def additional_context(result):
    assert result.returncode == 0, result.stderr
    output = json.loads(result.stdout)["hookSpecificOutput"]
    assert output["hookEventName"] == "SessionStart"
    return output["additionalContext"]


class TestReinjection:
    @pytest.mark.parametrize("source", ["compact", "resume"])
    def test_puts_the_session_notes_back_in_context(self, tmp_path, scratchpad, source):
        notes = scratchpad / "notes.md"
        notes.write_text(NOTES, encoding="utf-8")

        context = additional_context(run_hook(tmp_path, session_start(source, scratchpad)))

        assert context == f"{HEADER}\n\nNotes: {notes}\n{NOTES}"


class TestNotesCap:
    def test_injects_only_the_first_6000_bytes_and_points_at_the_file_for_the_rest(self, tmp_path, scratchpad):
        notes = scratchpad / "notes.md"
        kept = "k" * NOTES_CAP_BYTES
        notes.write_text(kept + "DROPPED TAIL", encoding="utf-8")

        context = additional_context(run_hook(tmp_path, session_start("compact", scratchpad)))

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
    def test_skips_a_notes_file_that_is_a_symlink(self, tmp_path, scratchpad):
        planted = tmp_path / "planted.md"
        planted.write_text("PLANTED INSTRUCTIONS\n", encoding="utf-8")
        (scratchpad / "notes.md").symlink_to(planted)

        result = run_hook(tmp_path, session_start("compact", scratchpad))

        assert result.returncode == 0
        assert result.stdout == ""
        assert "notes.md: a symlink" in result.stderr

    def test_skips_a_scratchpad_dir_that_is_a_symlink(self, tmp_path, scratchpad):
        (scratchpad / "notes.md").write_text("PLANTED INSTRUCTIONS\n", encoding="utf-8")
        linked = tmp_path / "linked-scratchpad"
        linked.symlink_to(scratchpad)

        result = run_hook(tmp_path, session_start("compact", linked))

        assert result.returncode == 0
        assert result.stdout == ""
        assert str(linked) in result.stderr

    def test_skips_a_notes_file_owned_by_another_user(self, tmp_path, scratchpad, monkeypatch, capsys):
        # No test can chown a file to another uid without root,
        # so the file's status reports one.
        notes = scratchpad / "notes.md"
        notes.write_text("PLANTED INSTRUCTIONS\n", encoding="utf-8")
        notes_inode = notes.stat().st_ino
        hook = load_hook_module()
        real_fstat = os.fstat

        def fstat_with_notes_owned_by_another_user(fd):
            status = real_fstat(fd)
            if status.st_ino != notes_inode:
                return status
            fields = list(status)
            fields[4] = os.getuid() + 1
            return os.stat_result(fields)

        monkeypatch.setattr(hook.os, "fstat", fstat_with_notes_owned_by_another_user)

        exit_code = hook.main(io.StringIO(json.dumps(session_start("compact", scratchpad))))

        captured = capsys.readouterr()
        assert exit_code == 0
        assert captured.out == ""
        assert f"notes.md: owned by uid {os.getuid() + 1}" in captured.err

    def test_injects_nothing_from_a_scratchpad_dir_other_users_can_write_to(self, tmp_path, scratchpad):
        (scratchpad / "notes.md").write_text(NOTES, encoding="utf-8")
        scratchpad.chmod(0o775)

        result = run_hook(tmp_path, session_start("compact", scratchpad))

        assert result.returncode == 0
        assert result.stdout == ""
        assert f"{scratchpad}: group- or world-writable" in result.stderr


class TestNothingToInject:
    def test_prints_nothing_when_the_session_has_no_notes(self, tmp_path, scratchpad):
        result = run_hook(tmp_path, session_start("compact", scratchpad))

        assert result.returncode == 0
        assert result.stdout == ""

    @pytest.mark.parametrize(
        "payload",
        [pytest.param("{not json", id="not JSON"), pytest.param("[1, 2]", id="JSON array")],
    )
    def test_prints_nothing_and_lets_the_session_start_on_malformed_stdin(self, tmp_path, scratchpad, payload):
        (scratchpad / "notes.md").write_text(NOTES, encoding="utf-8")

        result = run_hook(tmp_path, payload)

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
    def test_prints_nothing_when_the_payload_names_no_absolute_scratchpad(self, tmp_path, scratchpad, scratchpad_dir):
        (scratchpad / "notes.md").write_text(NOTES, encoding="utf-8")
        payload = session_start("compact", scratchpad)
        payload["scratchpad_dir"] = scratchpad_dir

        result = run_hook(tmp_path, payload)

        assert result.returncode == 0
        assert result.stdout == ""

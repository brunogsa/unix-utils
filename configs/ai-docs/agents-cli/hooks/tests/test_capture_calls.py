from importlib import import_module
from pathlib import Path

import pytest


@pytest.fixture
def capture_calls(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1]))
    return import_module("lib.tdd_commit_evidence.capture_calls")


@pytest.fixture
def trusted_script(tmp_path, monkeypatch, capture_calls):
    script = tmp_path / "scripts" / "capture-tdd-evidence.py"
    stamp = tmp_path / "hooks" / "lib" / "tdd_evidence_stamp.py"
    monkeypatch.setattr(capture_calls, "CAPTURE_SCRIPTS", (script,))
    monkeypatch.setattr(capture_calls, "is_committed_unchanged", lambda path: path in {script, stamp})
    return str(script)


@pytest.mark.parametrize(("command", "expected"), [
    ("cd /tmp", ["cd", "/tmp"]),
    ("cd /tmp && script -- true", ["script", "--", "true"]),
    ("echo first | cat", None),
    ("script -- 'test two' a:b", ["script", "--", "test two", "a:b"]),
])
def test_extracts_words_only_after_an_optional_directory_change(capture_calls, command, expected):
    assert capture_calls.get_capture_words(command) == expected


@pytest.mark.parametrize(("command", "is_chained"), [
    ("'/tmp/two words/capture-tdd-evidence.py'|cat", True),
    ("capture-tdd-evidence.py\necho done", True),
    ("capture-tdd-evidence.py+|cat", False),
    ("echo 'unfinished", False),
    ("echo ok && capture-tdd-evidence.py", True),
    ("true && capture-tdd-evidence.py", True),
    ("cd /tmp && capture-tdd-evidence.py", False),
    ("cd /tmp && capture-tdd-evidence.py|cat", True),
    ("echo capture-tdd-evidence.py|cat", False),
    ("python3 capture-tdd-evidence.py | cat", True),
    ("capture-tdd-evidence.py | cat", True),
    ("capture-tdd-evidence.py", False),
])
def test_reports_capture_executables_in_shell_chains(capture_calls, command, is_chained):
    assert capture_calls.runs_capture_in_pipe_or_chain(command) is is_chained


def test_accepts_only_a_committed_capture_script_with_committed_stamp(capture_calls, trusted_script, monkeypatch):
    assert capture_calls.is_trusted_capture_script(trusted_script)
    assert not capture_calls.is_trusted_capture_script("capture-tdd-evidence.py")
    monkeypatch.setattr(capture_calls, "is_committed_unchanged", lambda path: path == Path(trusted_script))
    assert not capture_calls.is_trusted_capture_script(trusted_script)


def test_rejects_shell_expansion_next_to_trusted_capture(capture_calls, trusted_script):
    assert capture_calls.is_lone_capture_call(f"{trusted_script} -- 'pytest'")
    assert not capture_calls.is_lone_capture_call(f"{trusted_script} $(echo forged)")
    assert not capture_calls.is_lone_capture_call(f"{trusted_script} $HOME")


def test_hides_capture_notes_before_child_arguments(capture_calls, trusted_script):
    command = f"{trusted_script} --label parser --note 'free text' --reason 'why' -- 'pytest --note child'"
    expected = f"{trusted_script} --label parser --note '' --reason '' -- 'pytest --note child'"
    assert capture_calls.hide_capture_free_text(command) == expected


def test_empty_result_parts_leave_the_final_stamp_intact(capture_calls):
    digest = "a" * 64
    block = {"content": [{"text": f"evidence-stamp: RED {digest}"}, {}]}
    assert capture_calls.get_final_stamp(capture_calls.get_result_text(block)) == ("RED", digest)


def test_ignores_transcript_records_without_messages(capture_calls):
    assert list(capture_calls.iter_content_blocks([{}])) == []


@pytest.mark.parametrize(("record_type", "tool", "is_capture"), [
    ("assistant", "Bash", True),
    ("assistant", "Read", False),
    ("user", "Bash", False),
])
def test_recognizes_only_assistant_bash_capture_calls(capture_calls, trusted_script, record_type, tool, is_capture):
    block = {"name": tool, "input": {"command": trusted_script}}
    assert capture_calls.is_capture_call_block(record_type, block) is is_capture


def test_ordinary_bash_command_is_not_a_capture(capture_calls):
    assert not capture_calls.is_capture_call_block("assistant", {"name": "Bash", "input": {"command": "echo ok"}})


@pytest.mark.parametrize("backgrounded", [False, True])
def test_guides_background_captures_to_rerun_in_foreground(capture_calls, trusted_script, backgrounded):
    block = {"name": "Bash", "input": {"command": trusted_script, "run_in_background": backgrounded}}
    records = [{"type": "assistant", "message": {"content": [block]}}]
    assert capture_calls.has_backgrounded_capture_call(records) is backgrounded
    guidance = capture_calls.get_capture_guidance(records, "claude")
    assert ("rerun that capture in the foreground" in guidance) is backgrounded


@pytest.mark.parametrize(("vendor", "needs_polling"), [("claude", False), ("codex", True)])
def test_guidance_includes_polling_instructions_for_codex(capture_calls, vendor, needs_polling):
    assert ("tools.write_stdin" in capture_calls.get_capture_guidance([], vendor)) is needs_polling


def test_foreground_claude_guidance_contains_only_capture_instructions(capture_calls):
    assert capture_calls.get_capture_guidance([], "claude") == capture_calls.CAPTURE_GUIDANCE


def test_blank_output_has_no_evidence_stamp(capture_calls):
    assert capture_calls.get_final_stamp("  ") is None


def test_unmatched_tool_result_creates_no_capture_window(capture_calls):
    records = [{"type": "user", "message": {"content": [{"tool_use_id": "unmatched", "content": "ok"}]}}]
    assert capture_calls.get_capture_windows(records) == {}


@pytest.mark.parametrize(("command", "expected"), [
    ("script --log /tmp/red -- child --log /tmp/child", "/tmp/red"),
    ("script --log /tmp/red", "/tmp/red"),
    ("script --log=/tmp/red -- child", "/tmp/red"),
    ("script --log /tmp/first --log=/tmp/last -- child", "/tmp/last"),
    ("script -- child --log /tmp/child", None),
])
def test_reads_last_log_option_before_child_command(capture_calls, command, expected):
    assert capture_calls.get_raw_log_path(command) == expected


@pytest.mark.parametrize(("command", "expected"), [
    ("script", None),
    ("script -- 'test two' a:b", ("", "test two", "a:b")),
    ("cd /tmp && script -- true", ("cd /tmp", "true")),
    ("cd /tmp && script -- 'true && true'", ("cd /tmp", "true && true")),
    ("  cd /tmp && script -- true", ("cd /tmp", "true")),
])
def test_captured_run_preserves_directory_and_child_arguments(capture_calls, command, expected):
    assert capture_calls.get_captured_run(command) == expected

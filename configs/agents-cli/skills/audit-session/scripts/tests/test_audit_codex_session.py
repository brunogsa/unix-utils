import json
import os
import subprocess
import sys
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "audit-codex-session.py"
SESSION = "12345678-0000-4000-8000-000000000000"


def row(clock, event, **payload):
    return {"timestamp": f"2026-11-30T12:{clock}:00Z", "type": event, "payload": payload}


def write_rollout(home, thread, rows, *, parent=None, archived=False, torn=False):
    root = home / ("archived_sessions" if archived else "sessions/2026/11/30")
    root.mkdir(parents=True, exist_ok=True)
    source = "cli"
    if parent:
        source = {"subagent": {"thread_spawn": {"parent_thread_id": parent,
                                                "agent_role": "reviewer"}}}
    path = root / f"rollout-2026-11-30T12-00-00-{thread}.jsonl"
    metadata = row("00", "session_meta", id=thread, source=source)
    path.write_text("".join(json.dumps(event) + "\n" for event in [metadata, *rows])
                    + ('{"timestamp":' if torn else ""))


def usage(clock, *, turn, response_id):
    return row(clock, "token_usage_record", response_id=response_id, turn_id=turn,
               usage={"input_tokens": 90_000, "cached_input_tokens": 10_000,
                      "output_tokens": 10_000, "reasoning_output_tokens": 5_000,
                      "total_tokens": 100_000})


def audit(home, output, *args):
    env = {**os.environ, "CODEX_HOME": str(home), "CODEX_THREAD_ID": SESSION,
           "USAGE_AUDIT_CODEX_SKILLS": ""}
    return subprocess.run([sys.executable, str(SCRIPT), *args], cwd=output,
                          env=env, capture_output=True, text=True)


def test_current_codex_session_reports_priced_descendants_skills_time_and_last_update(tmp_path):
    home = tmp_path / "codex"
    write_rollout(home, SESSION, [
        row("00", "event_msg", type="task_started", turn_id="main"),
        row("00", "turn_context", turn_id="main", model="gpt-6.2-sol"),
        row("01", "event_msg", type="user_message"),
        row("01", "response_item", type="message", role="user",
            internal_chat_message_metadata_passthrough={
                "turn_id": "main", "content_item_kinds": [
                    "user_text", "skills.selected_skill_instructions"]},
            content=[{"type": "input_text", "text": "$audit-session"},
                     {"type": "input_text",
                      "text": "<skill>\n<name>audit-session</name>\n"
                              "<path>/skills/audit-session/SKILL.md</path>\n</skill>"}]),
        usage("02", turn="main", response_id="main-response"),
        row("10", "event_msg", type="task_complete", turn_id="main",
            last_agent_message="Verified <fixture> output."),
    ], torn=True)
    write_rollout(home, "child", [
        row("03", "event_msg", type="task_started", turn_id="agent"),
        row("03", "turn_context", turn_id="agent", model="gpt-6.2-sol"),
        usage("04", turn="agent", response_id="agent-response"),
        row("07", "event_msg", type="task_complete", turn_id="agent"),
    ], parent=SESSION, archived=True)
    write_rollout(home, "unrelated", [
        row("01", "turn_context", turn_id="extra", model="unrelated-model"),
        usage("02", turn="extra", response_id="outside"),
    ])

    result = audit(home, tmp_path)

    output = tmp_path / f"audit_session-{SESSION}.html"
    assert result.returncode == 0, result.stderr
    assert str(output) in result.stdout
    report = output.read_text()
    for text in ("Codex CLI", "Estimated cost", "<h2>Money</h2>", "<h2>Time</h2>",
                 "Work done", "Status", "Recommendations", "reviewer",
                 "Skill audit-session · $0.5220 estimated", "$0.52", "Main turn", "40.0%",
                 "Verified &lt;fixture&gt; output.", "partial final record"):
        assert text in report
    assert "unrelated-model" not in report
    assert "5m TTL" not in report


def test_audit_repair_unpriced_load(tmp_path):
    home = tmp_path / "codex"
    write_rollout(home, SESSION, [
        row("00", "event_msg", type="task_started", turn_id="previous"),
        row("00", "turn_context", turn_id="previous", model="gpt-6.2-sol"),
        usage("01", turn="previous", response_id="before-load"),
        row("01", "event_msg", type="task_complete", turn_id="previous"),
        row("02", "event_msg", type="task_started", turn_id="main"),
        row("02", "turn_context", turn_id="main", model="gpt-6.2-sol"),
        row("02", "event_msg", type="user_message"),
        row("02", "response_item", type="message", role="user",
            internal_chat_message_metadata_passthrough={
                "turn_id": "main", "content_item_kinds": [
                    "user_text", "skills.selected_skill_instructions"]},
            content=[{"type": "input_text", "text": "$audit-session"},
                     {"type": "input_text",
                      "text": "<skill>\n<name>audit-session</name>\n"
                              "<path>/skills/audit-session/SKILL.md</path>\n</skill>"}]),
        row("03", "event_msg", type="task_complete", turn_id="main"),
    ])

    result = audit(home, tmp_path)

    assert result.returncode == 0, result.stderr
    report = (tmp_path / f"audit_session-{SESSION}.html").read_text()
    assert "Skill audit-session" in report
    assert "1 observed load" in report
    assert "No skill loads" not in report


def test_explicit_archived_session_exposes_unpriced_usage_and_missing_id(tmp_path):
    home = tmp_path / "codex"
    write_rollout(home, "archived", [
        row("01", "turn_context", turn_id="old", model="unlisted-model"),
        usage("02", turn="old", response_id="old-response"),
    ], archived=True)

    result = audit(home, tmp_path, "archived")
    assert result.returncode == 0, result.stderr
    assert "unlisted-model (100,000 tokens)" in (
        tmp_path / "audit_session-archived.html").read_text()

    missing = audit(home, tmp_path, "missing")
    assert missing.returncode == 3
    assert "missing" in missing.stderr
    assert not (tmp_path / "audit_session-missing.html").exists()


def test_auditing_a_subagent_by_id_uses_it_as_the_main_thread(tmp_path):
    home = tmp_path / "codex"
    write_rollout(home, "child", [
        row("01", "turn_context", turn_id="child-turn", model="gpt-6.2-sol"),
        usage("02", turn="child-turn", response_id="child-response"),
    ], parent=SESSION)

    result = audit(home, tmp_path, "child")

    assert result.returncode == 0, result.stderr
    report = (tmp_path / "audit_session-child.html").read_text()
    assert "$0.26 (100%)" in report
    assert "0 recorded subagent threads" in report

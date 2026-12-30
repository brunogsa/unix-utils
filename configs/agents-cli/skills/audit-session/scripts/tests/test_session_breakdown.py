import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_audit_codex_session import SESSION, row, usage, write_rollout
from test_session_timeline import _human_record, _make_session, _tool_result_record, _tool_use_record, _turn_duration_record

SCRIPT = Path(__file__).resolve().parents[1] / "session-breakdown.py"


def breakdown(home, client, *args):
    env = {**os.environ, "HOME": str(home), "CODEX_HOME": str(home / ".codex")}
    result = subprocess.run([sys.executable, str(SCRIPT), client, SESSION, *args],
                            cwd=home, env=env, capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip(), "Expected a session breakdown on stdout"
    return json.loads(result.stdout)


@pytest.mark.parametrize(("since", "seconds", "compactions", "tokens"), [
    ("2026-11-30T12:03:00Z", 420, 1, 100000),
    ("5m", 300, 1, 100000),
    ("last-compaction", 240, 1, 100000),
    ("last-goal-resume", 120, 0, 0),
])
def test_codex_breakdown_uses_the_selected_window_and_merges_clipped_descendants(
    tmp_path, since, seconds, compactions, tokens
):
    home = tmp_path / ".codex"
    write_rollout(home, SESSION, [
        row("00", "event_msg", type="task_started", turn_id="main"),
        row("01", "compacted"),
        row("02", "event_msg", type="thread_goal_updated", goal={"status": "active"}),
        usage("02", turn="main", response_id="early"),
        row("06", "compacted"),
        row("07", "event_msg", type="thread_goal_updated", goal={"status": "paused"}),
        usage("07", turn="main", response_id="late"),
        row("08", "event_msg", type="thread_goal_updated", goal={"status": "active"}),
        row("09", "event_msg", type="thread_goal_updated", goal={"status": "active"}),
        row("09", "token_usage_record", response_id="empty", turn_id="main", usage={"total_tokens": 0}),
        row("10", "event_msg", type="task_complete", turn_id="main"),
    ])
    write_rollout(home, "child", [
        row("01", "event_msg", type="task_started", turn_id="review"),
        row("09", "event_msg", type="task_complete", turn_id="review"),
    ], parent=SESSION)
    write_rollout(home, "grandchild", [
        row("08", "event_msg", type="task_started", turn_id="check"),
        row("12", "event_msg", type="task_complete", turn_id="check"),
    ], parent="child", archived=True)

    report = breakdown(tmp_path, "codex", "--since", since)

    assert report["wall_seconds"] == seconds
    assert report["overlap_seconds"] == seconds
    assert report["compactions"] == compactions
    assert report["total_tokens"] == tokens


def goal_update(clock, status, *, thread=SESSION):
    goal = dict(status=status, threadId=thread, createdAt=1796040000, objective="Check the parser")
    return row(clock, "event_msg", type="thread_goal_updated", goal=goal)


def goal_command(timestamp, status, *, role="user", kind="user.goal"):
    text = ('<codex_internal_context source="user_goal">\n'
            f'User set goal status: "{status}".\n'
            '</codex_internal_context>')
    message = row("00", "response_item", type="message", role=role,
                  internal_chat_message_metadata_passthrough={"content_item_kinds": [kind]},
                  content=[{"type": "input_text", "text": text}])
    return {**message, "timestamp": timestamp}


def test_last_explicit_goal_resume_supersedes_a_legacy_resume(tmp_path):
    write_rollout(tmp_path / ".codex", SESSION, [
        row("00", "event_msg", type="task_started", turn_id="main"),
        goal_update("01", "paused"),
        goal_update("02", "active"),
        goal_command("2026-11-30T12:03:59.996Z", "active"),
        goal_update("04", "active"),
        goal_update("05", "active"),
        goal_command("2026-11-30T12:05:59.996Z", "active", kind="user_text"),
        goal_update("06", "active"),
        goal_command("2026-11-30T12:06:59.996Z", "active", role="assistant"),
        goal_update("07", "active"),
        row("10", "event_msg", type="task_complete", turn_id="main"),
    ])

    report = breakdown(tmp_path, "codex", "--since", "last-goal-resume")

    assert report["wall_seconds"] == 360
    assert report["window_start_utc"] == "2026-11-30T12:04:00.000Z"
    assert report["window_end_utc"] == "2026-11-30T12:10:00.000Z"


def test_next_pause_clips_resumed_main_and_worker_activity(tmp_path):
    home = tmp_path / ".codex"
    other = "12345678-0000-4000-8000-000000000001"
    capacity = "CAPACITY machine_offer=6 task_allowance=3 granted_workers=2 lock_wait_ms=0 capacity_wait_ms=1500"
    write_rollout(home, SESSION, [
        row("00", "event_msg", type="task_started", turn_id="main"),
        goal_update("01", "paused"),
        goal_update("02", "active"),
        usage("03", turn="main", response_id="resumed"),
        row("04", "response_item", type="function_call", name="exec_command", call_id="tests",
            arguments=json.dumps({"cmd": "pytest"})),
        goal_command("2026-11-30T12:07:59.996Z", "paused"),
        goal_update("08", "paused"),
        row("09", "response_item", type="function_call_output", call_id="tests", output=capacity),
        goal_update("10", "paused", thread=other),
        goal_update("11", "active", thread=other),
        usage("12", turn="main", response_id="later"),
        row("13", "event_msg", type="task_complete", turn_id="main"),
    ])
    write_rollout(home, "child", [
        row("05", "event_msg", type="task_started", turn_id="review"),
        usage("06", turn="review", response_id="reviewing"),
        usage("09", turn="review", response_id="after-pause"),
        row("10", "event_msg", type="task_complete", turn_id="review"),
    ], parent=SESSION)

    report = breakdown(tmp_path, "codex", "--since", "last-goal-resume")

    assert report["wall_seconds"] == 360
    assert report["window_start_utc"] == "2026-11-30T12:02:00.000Z"
    assert report["window_end_utc"] == "2026-11-30T12:08:00.000Z"
    assert report["overlap_seconds"] == 180
    assert report["total_tokens"] == 200_000
    assert report["phase_seconds"]["verification"] == 240
    assert report["capacity"] is None


def test_claude_breakdown_clips_subagents_at_compaction_and_marks_missing_usage(tmp_path):
    _make_session(tmp_path / ".claude/projects", SESSION, [
        _human_record(1000),
        {"type": "system", "subtype": "compact_boundary", "timestamp": "1970-01-01T00:17:00Z"},
        _turn_duration_record(1060, 60000),
    ], {"agent-review.jsonl": [_human_record(1010), _turn_duration_record(1040, 30000)]})

    report = breakdown(tmp_path, "claude", "--since", "last-compaction")

    assert report["wall_seconds"] == 40
    assert report["overlap_seconds"] == 20
    assert report["compactions"] == 1
    assert report["total_tokens"] is None
    assert report["capacity"] is None
    assert report["review_yield"] is None


def test_breakdown_ranks_repeated_work_and_measures_phases_and_worker_contention(tmp_path):
    capacity = "CAPACITY machine_offer=6 task_allowance=3 granted_workers=2 lock_wait_ms=0 capacity_wait_ms=1500"
    calls = [
        (1000, 1002, "git worktree add checkout"),
        (1002, 1005, "python3 migrate.py"),
        (1005, 1011, "python3 run-tests.py parser.test.py"),
        (1011, 1015, "python3 run-tests.py parser.test.py"),
        (1015, 1016, "git status"),
        (1016, 1018, "git status"),
        (1018, 1026, "sleep 8"),
        (1026, 1029, "git commit --fixup HEAD"),
    ]
    records = [_human_record(1000)]
    for index, (start, end, command) in enumerate(calls):
        records.append(_tool_use_record(start, str(index), "Bash", command))
        result = _tool_result_record(end, str(index))
        if index == 2:
            result["message"]["content"][0]["content"] = capacity
        records.append(result)
    records.append(_turn_duration_record(1030, 30000))
    _make_session(tmp_path / ".claude/projects", SESSION, records)

    report = breakdown(tmp_path, "claude")

    phases = report["phase_seconds"]
    assert phases["setup"] == 2
    assert phases["execution"] == 3
    assert phases["verification"] == 10
    assert phases["repair"] == 3
    assert phases["waits"] == 8
    assert report["capacity"] == dict(machine_offer=6, task_allowance=3, granted_workers=2,
                                      lock_wait_ms=0, capacity_wait_ms=1500)
    assert report["Bottlenecks"][0]["seconds"] == 10
    assert report["Unnecessary"][0]["seconds"] == 8
    assert [item["seconds"] for item in report["Duplicates"]] == [4, 2]


def test_breakdown_reports_review_time_and_findings_by_round_and_revision(tmp_path):
    write_rollout(tmp_path / ".codex", SESSION, [
        row("00", "event_msg", type="task_started", turn_id="main"),
        row("10", "event_msg", type="task_complete", turn_id="main"),
    ])
    reviews = tmp_path / "review.json"
    rounds = [
        dict(round=1, revision="abc1234", confirmed=3, rejected=2, regressions=1, resolutions=0, elapsed_seconds=70),
        dict(round=2, revision="def5678", confirmed=0, rejected=1, regressions=0, resolutions=3, elapsed_seconds=20),
    ]
    reviews.write_text(json.dumps(rounds))

    report = breakdown(tmp_path, "codex", "--review-yield", str(reviews))

    assert report["review_yield"] == rounds
    assert report["phase_seconds"]["review"] is None
    assert report["phase_seconds"]["waits"] is None


def test_audit_repair_overlapping_reviews(tmp_path):
    write_rollout(tmp_path / ".codex", SESSION, [
        row("00", "event_msg", type="task_started", turn_id="main"),
        row("01", "response_item", type="function_call", name="exec_command", call_id="first",
            arguments=json.dumps({"cmd": "review parser"})),
        row("03", "response_item", type="function_call", name="exec_command", call_id="second",
            arguments=json.dumps({"cmd": "review renderer"})),
        row("05", "response_item", type="function_call_output", call_id="first", output="ok"),
        row("06", "response_item", type="function_call_output", call_id="second", output="ok"),
        row("10", "event_msg", type="task_complete", turn_id="main"),
    ])
    reviews = tmp_path / "review.json"
    rounds = [dict(round=1, revision="abc1234", confirmed=1, rejected=0, regressions=0,
                   resolutions=0, elapsed_seconds=70)]
    reviews.write_text(json.dumps(rounds))

    report = breakdown(tmp_path, "codex", "--review-yield", str(reviews))

    assert report["review_yield"] == rounds
    assert report["phase_seconds"]["review"] == 300
    assert report["Bottlenecks"] == [{"label": "review", "seconds": 300}]


@pytest.mark.parametrize("prefix", ["", "Output:\n"], ids=["bare", "prefixed"])
def test_codex_native_capacity(tmp_path, prefix):
    capacity = "CAPACITY machine_offer=6 task_allowance=3 granted_workers=2 lock_wait_ms=0 capacity_wait_ms=1500"
    write_rollout(tmp_path / ".codex", SESSION, [
        row("00", "event_msg", type="task_started", turn_id="main"),
        row("01", "response_item", type="custom_tool_call", name="exec", call_id="tests",
            input='text(await tools.exec_command({cmd:"python3 run-tests.py parser.test.py"}))'),
        row("02", "response_item", type="custom_tool_call_output", call_id="tests",
            output=[{"type": "input_text", "text": prefix + capacity}]),
        row("03", "event_msg", type="task_complete", turn_id="main"),
    ])

    report = breakdown(tmp_path, "codex")

    assert report["capacity"] == dict(machine_offer=6, task_allowance=3, granted_workers=2,
                                      lock_wait_ms=0, capacity_wait_ms=1500)


@pytest.mark.parametrize("client", ["claude", "codex"])
def test_audit_repair_structured_capacity(tmp_path, client):
    output = [{"type": "text", "text": "CAPACITY machine_offer=6 task_allowance=3 granted_workers=2 "
                                       "lock_wait_ms=0 capacity_wait_ms=1500"}]
    if client == "claude":
        result = _tool_result_record(1002, "tests")
        result["message"]["content"][0]["content"] = output
        _make_session(tmp_path / ".claude/projects", SESSION, [
            _human_record(1000),
            _tool_use_record(1001, "tests", "Bash", "python3 run-tests.py parser.test.py"),
            result,
            _turn_duration_record(1003, 3000),
        ])
    else:
        write_rollout(tmp_path / ".codex", SESSION, [
            row("00", "event_msg", type="task_started", turn_id="main"),
            row("01", "response_item", type="function_call", name="exec_command", call_id="tests",
                arguments=json.dumps({"cmd": "python3 run-tests.py parser.test.py"})),
            row("02", "response_item", type="function_call_output", call_id="tests", output=output),
            row("03", "event_msg", type="task_complete", turn_id="main"),
        ])

    report = breakdown(tmp_path, client)

    assert report["capacity"] == dict(machine_offer=6, task_allowance=3, granted_workers=2,
                                      lock_wait_ms=0, capacity_wait_ms=1500)

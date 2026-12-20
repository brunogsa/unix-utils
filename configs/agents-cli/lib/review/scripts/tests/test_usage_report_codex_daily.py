import json
import os
import runpy
import sqlite3
import sys
from datetime import datetime
from importlib import import_module
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SCRIPTS))
CodexLayoutError = import_module("usage_report_codex").CodexLayoutError
codex_days = import_module("usage_report_codex_daily").codex_days
skill_events_by_thread = import_module("usage_report_codex_daily").skill_events_by_thread
rollouts = import_module("usage_report_codex_rollouts")
projection_messages = rollouts.projection_messages
read_rollout = rollouts.read_rollout
scan_rollouts = rollouts.scan_rollouts
explicit_skill_loads = import_module("usage_report_codex_skills").explicit_skill_loads

DAY = "2026-11-29"
NEXT = "2026-11-30"


def record(time, kind, **payload):
    return {"timestamp": time, "type": kind, "payload": payload}


def response(time, response_id, *, total, cumulative):
    return record(time, "token_usage_record", response_id=response_id, turn_id="turn",
                  usage=token_values(total), thread_token_usage=token_values(cumulative))


def token_values(total):
    return {"input_tokens": total * 9, "output_tokens": total,
            "cached_input_tokens": total * 2, "reasoning_output_tokens": total,
            "total_tokens": total * 10}


def write_rollout(root, name, rows):
    root.mkdir(parents=True, exist_ok=True)
    path = root / f"rollout-{name}.jsonl"
    path.write_text("".join(json.dumps(row) + "\n" for row in rows))
    return path


def read_days(sessions, skills=None):
    bounds = {}
    for day, following in ((DAY, NEXT), (NEXT, "2026-12-01")):
        bounds[day] = (datetime.fromisoformat(day).timestamp(),
                       datetime.fromisoformat(following).timestamp())
    rows, errors = codex_days(sessions_root=sessions, bounds=bounds, top_n=3,
                              skills_path=skills)
    assert not errors
    return rows


def test_counts_each_response_once_across_midnight_and_excludes_inherited_agent_usage(tmp_path):
    sessions = tmp_path / "sessions"
    start = DAY + "T23:58:00"
    before_midnight = DAY + "T23:59:00"
    after_midnight = NEXT + "T00:01:00"
    duplicate = response(before_midnight, "first", total=13, cumulative=13)
    write_rollout(sessions, "main", [
        record("2026-11-28T22:00:00", "session_meta", id="main"),
        record(start, "event_msg", type="task_started", turn_id="turn"),
        record(start, "turn_context", turn_id="turn", model="gpt-6.2-sol"),
        record(start, "event_msg", type="user_message"),
        duplicate, duplicate,
        record(before_midnight, "event_msg", type="token_count",
               info={"last_token_usage": token_values(13)}),
        response(after_midnight, "second", total=29, cumulative=42),
        record(after_midnight, "event_msg", type="turn_aborted", turn_id="turn",
               reason="interrupted"),
    ])
    write_rollout(tmp_path / "archived_sessions", "agent", [
        record(before_midnight, "session_meta", id="agent",
               source={"subagent": {"thread_spawn": {"parent_thread_id": "main",
                                                      "agent_role": "reviewer"}}},
               subagent_history_start_ordinal=3),
        duplicate,
        record(before_midnight, "turn_context", turn_id="turn", model="gpt-6.2-sol"),
        response(after_midnight, "child", total=17, cumulative=17),
    ])
    rows = read_days(sessions)
    assert rows[DAY]["tokens"]["total_tokens"] == 130
    after = rows[NEXT]
    assert after["tokens"]["total_tokens"] == 460
    assert after["validation"]["status"] == "ok"
    assert after["session_count"] == 1
    assert after["by_subagent_type"]["reviewer"]["runs"] == 1
    assert after["subagent_cost"] > 0
    assert after["kpis"]["interruptions"] == 1
    assert after["kpis"]["session_hours"] == 1 / 60


def test_marks_unknown_models_unpriced_and_recovers_human_counts_from_local_projection(tmp_path):
    sessions = tmp_path / "sessions"
    start = DAY + "T13:00:00"
    write_rollout(sessions, "modern", [
        record("2026-11-28T22:00:00", "session_meta", id="main"),
        record(start, "turn_context", turn_id="turn", model="unlisted-model"),
        response(start, "first", total=17, cumulative=17),
        response(start, "second", total=31, cumulative=50),
    ])
    start_epoch = datetime.fromisoformat(start).timestamp()
    with sqlite3.connect(tmp_path / "thread_history_1.sqlite") as db:
        db.execute("CREATE TABLE thread_items (thread_id, created_at_ms, item_type)")
        db.executemany("INSERT INTO thread_items VALUES (?, ?, ?)", [
            ("main", int(start_epoch * 1000), "userMessage"),
            ("main", int(start_epoch * 1000) + 1000, "agentMessage"),
        ])
    assert projection_messages(sessions) == ({"main": [start_epoch]}, None)

    row = read_days(sessions)[DAY]
    assert row["unpriced_tokens"] == {"unlisted-model": 480}
    assert row["pricing_complete"] is False
    assert row["validation"]["status"] == "drift"
    assert row["message_coverage"] == "complete"
    assert row["kpis"]["user_messages"] == 1
    assert row["skill_coverage"] == "unavailable"


def test_attributes_a_local_skill_export_to_matching_turns_only(tmp_path):
    sessions = tmp_path / "sessions"
    start = DAY + "T13:00:00"
    write_rollout(sessions, "main", [
        record("2026-11-28T22:00:00", "session_meta", id="main"),
        record(start, "turn_context", turn_id="turn", model="gpt-6.2-sol"),
        record(start, "event_msg", type="user_message"),
        response(start, "first", total=19, cumulative=19),
        response(start, "second", total=23, cumulative=42),
    ])
    manifest = tmp_path / "manifest.json"
    manifest.write_text(json.dumps({"from": DAY + "T00:00:00",
                                    "until": NEXT + "T12:00:00", "files": ["logs.json"]}))
    attrs = {"conversation.id": "main", "turn.id": "turn", "skill.name": "usage-audit",
             "skill.invocation_type": "explicit"}
    epoch = datetime.fromisoformat(start).timestamp()
    event = {"eventName": "codex.skill_invocation", "timeUnixNano": str(int(epoch * 1e9)),
             "attributes": [{"key": k, "value": {"stringValue": v}} for k, v in attrs.items()]}
    (tmp_path / "logs.json").write_text(json.dumps({
        "resourceLogs": [{"scopeLogs": [{"logRecords": [event, event]}]}]}))
    rows = read_days(sessions, manifest)
    row = rows[DAY]
    assert row["skill_coverage"] == "complete"
    assert rows[NEXT]["skill_coverage"] == "partial"
    assert row["by_skill"]["usage-audit"]["invocations"] == 1
    assert row["by_skill_marginal"]["usage-audit"]["dedicated_cost"] == row["total"]


def test_recovers_explicit_skill_loads_from_tagged_rollout_items(tmp_path):
    sessions = tmp_path / "sessions"
    start = DAY + "T13:00:00"
    content = [{"type": "input_text", "text":
                "<skill>\n<name>usage-audit</name>\n<path>/skills/usage-audit/SKILL.md</path>\n</skill>"}]
    ordinary_prompt = {"type": "input_text", "text": "Summarize today's usage."}
    tagged = record(DAY + "T13:00:01", "response_item", type="message", role="user",
                    content=[ordinary_prompt, *content],
                    internal_chat_message_metadata_passthrough={
                        "turn_id": "turn",
                        "content_item_kinds": ["text", "skills.selected_skill_instructions"]})
    untagged = record(start, "response_item", type="message", role="user", content=content)
    assert list(explicit_skill_loads(tagged["payload"])) == [("turn", "usage-audit")]
    assert list(explicit_skill_loads(untagged["payload"])) == []

    write_rollout(sessions, "main", [
        record("2026-11-28T22:00:00", "session_meta", id="main"),
        record(start, "turn_context", turn_id="turn", model="gpt-6.2-sol"),
        untagged,
        response(start, "first", total=19, cumulative=19),
        tagged, tagged,
        response(DAY + "T13:00:02", "second", total=23, cumulative=42),
    ])
    row = read_days(sessions)[DAY]
    assert row["skill_coverage"] == "partial"
    assert row["by_skill"]["usage-audit"]["invocations"] == 1
    assert row["by_skill_marginal"]["usage-audit"]["dedicated_cost"] == row["total"]


def test_counts_an_explicit_skill_load_on_a_turn_without_usage(tmp_path):
    sessions = tmp_path / "sessions"
    start = DAY + "T13:00:00"
    content = [{"type": "input_text", "text":
                "<skill>\n<name>review</name>\n<path>/skills/review/SKILL.md</path>\n</skill>"}]
    write_rollout(sessions, "main", [
        record(start, "session_meta", id="main"),
        record(start, "turn_context", turn_id="turn", model="gpt-6.2-sol"),
        response(start, "priced", total=19, cumulative=19),
        record(start, "response_item", type="message", role="user", content=content,
               internal_chat_message_metadata_passthrough={
                   "turn_id": "no-usage", "content_item_kinds": ["skills.selected_skill_instructions"],
               }),
    ])

    row = read_days(sessions)[DAY]

    assert row["total"] > 0
    assert row["by_skill"]["review"]["invocations"] == 1
    assert row["by_skill"]["review"]["cost"] == 0
    assert row["by_skill_marginal"]["review"]["mixed_cost_estimate"] == 0


def test_does_not_attribute_mistyped_or_incomplete_skill_instructions(tmp_path):
    sessions = tmp_path / "sessions"
    start = DAY + "T13:00:00"
    instruction = "<skill>\n<name>usage-audit</name>\n<path>/skills/usage-audit/SKILL.md</path>\n"
    content = [
        {"type": "output_text", "text": instruction + "</skill>"},
        {"type": "input_text", "text": instruction},
    ]
    write_rollout(sessions, "main", [
        record(start, "session_meta", id="main"),
        record(start, "turn_context", turn_id="turn", model="gpt-6.2-sol"),
        record(start, "response_item", type="message", role="user", content=content,
               internal_chat_message_metadata_passthrough={
                   "turn_id": "turn",
                   "content_item_kinds": ["skills.selected_skill_instructions"] * len(content),
               }),
        response(start, "first", total=19, cumulative=19),
    ])

    assert "usage-audit" not in read_days(sessions)[DAY]["by_skill"]


def test_attributes_a_direct_shell_skill_read_only_with_parseable_arguments(tmp_path):
    sessions = tmp_path / "sessions"
    start = DAY + "T13:00:00"
    read = DAY + "T13:01:00"
    output = "---\nname: review\ndescription: Review code\n---\n"
    write_rollout(sessions, "main", [
        record(start, "session_meta", id="main"),
        record(start, "turn_context", turn_id="turn", model="gpt-6.2-sol"),
        record(start, "response_item", type="function_call", name="exec_command",
               call_id="invalid-json", arguments='{"cmd":'),
        record(start, "response_item", type="function_call_output", call_id="invalid-json", output=output),
        record(start, "response_item", type="custom_tool_call", name="exec", call_id="invalid-escape",
               input=r'text(await tools.exec_command({cmd:"cat skills/review/SKILL.md\q"}))'),
        record(start, "response_item", type="custom_tool_call_output", call_id="invalid-escape", output=output),
        response(start, "before-read", total=19, cumulative=19),
        record(read, "response_item", type="function_call", name="exec_command", call_id="read",
               arguments=json.dumps({"cmd": "cat skills/review/SKILL.md"})),
        record(read, "response_item", type="function_call_output", call_id="read", output=output),
        response(read, "after-read", total=31, cumulative=50),
    ])

    attribution = read_days(sessions)[DAY]["by_skill"]["review"]
    assert attribution["invocations"] == 1
    assert attribution["cost"] == 0.000750


def test_attributes_only_usage_after_a_confirmed_skill_read_in_the_same_turn(tmp_path):
    sessions = tmp_path / "sessions"
    start = DAY + "T13:00:00"
    read = DAY + "T13:01:00"
    after = DAY + "T13:02:00"
    path = "skills/review/SKILL.md"
    frontmatter = "---\nname: review\ndescription: Review code\n---\n"
    write_rollout(sessions, "main", [
        record("2026-11-28T22:00:00", "session_meta", id="main"),
        record(start, "turn_context", turn_id="turn", model="gpt-6.2-sol"),
        record(start, "response_item", type="custom_tool_call", name="exec", call_id="search",
               input=f'text(await tools.exec_command({{cmd:"rg name {path}"}}))'),
        record(start, "response_item", type="custom_tool_call_output", call_id="search",
               output=[{"type": "input_text", "text": frontmatter}]),
        response(start, "before-read", total=19, cumulative=19),
        record(read, "response_item", type="custom_tool_call", name="exec", call_id="failed",
               input=f'text(await tools.exec_command({{cmd:"cat {path}"}}))'),
        record(read, "response_item", type="custom_tool_call_output", call_id="failed",
               output=[{"type": "input_text", "text":
                        json.dumps({"exit_code": 1, "output": frontmatter})}]),
        response(read, "after-failure", total=23, cumulative=42),
        record(after, "response_item", type="custom_tool_call", name="exec", call_id="read",
               input=f'const r=await tools.exec_command({{cmd:"sed -n \'1,80p\' {path}"}}); text(r)'),
        record(after, "response_item", type="custom_tool_call_output", call_id="read",
               output=[{"type": "input_text", "text":
                        json.dumps({"exit_code": 0, "output": frontmatter})}]),
        response(after, "after-read", total=31, cumulative=73),
    ])
    row = read_days(sessions)[DAY]
    assert row["skill_coverage"] == "partial"
    assert row["by_skill"]["review"]["invocations"] == 1
    assert row["by_skill"]["review"]["cost"] == 0.000750


def test_tracks_unpriced_tokens_by_subagent_role(tmp_path):
    sessions = tmp_path / "sessions"
    start = DAY + "T13:00:00"
    write_rollout(sessions, "agent", [
        record("2026-11-28T22:00:00", "session_meta", id="agent", agent_role="reviewer"),
        record(start, "turn_context", turn_id="turn", model="unlisted-model"),
        response(start, "first", total=19, cumulative=19),
    ])
    row = read_days(sessions)[DAY]
    assert row["by_subagent_type"]["reviewer"]["unpriced_tokens"] == 190


@pytest.mark.parametrize(("day", "following", "adjacent"), [
    (DAY, NEXT, NEXT),
    (NEXT, "2026-12-01", DAY),
])
def test_skill_export_covers_exact_day_bounds_without_covering_an_adjacent_day(
    tmp_path, day, following, adjacent,
):
    manifest = tmp_path / "manifest.json"
    manifest.write_text(json.dumps({
        "from": day + "T00:00:00", "until": following + "T00:00:00", "files": [],
    }))

    rows = read_days(tmp_path / "sessions", manifest)

    assert rows[day]["skill_coverage"] == "complete"
    assert rows[adjacent]["skill_coverage"] == "unavailable"


def test_groups_accumulated_cost_by_model_and_the_root_rollouts_repository(tmp_path):
    sessions = tmp_path / "sessions"
    start = DAY + "T13:00:00"
    write_rollout(sessions, "root", [
        record(start, "session_meta", id="root", cwd="/workspace/unix-utils"),
        record(start, "turn_context", turn_id="turn", model="gpt-6.2-sol"),
        response(start, "first", total=13, cumulative=13),
        response(start, "second", total=17, cumulative=30),
    ])
    write_rollout(sessions, "child", [
        record(start, "session_meta", id="child", cwd="/workspace/project",
               source={"subagent": {"thread_spawn": {"parent_thread_id": "root",
                                                      "agent_role": "reviewer"}}}),
        record(start, "turn_context", turn_id="turn", model="gpt-6.2-sol"),
        response(start, "child-response", total=19, cumulative=19),
    ])
    write_rollout(sessions, "unpriced", [
        record(start, "session_meta", id="unpriced", cwd="/workspace/project"),
        record(start, "turn_context", turn_id="turn", model="unlisted-model"),
        response(start, "unpriced-response", total=23, cumulative=23),
    ])

    row = read_days(sessions)[DAY]
    assert row["by_model"] == {"gpt-6.2-sol": pytest.approx(row["total"]),
                              "unlisted-model": 0}
    assert row["by_repo_class"]["tooling"]["cost"] == pytest.approx(row["total"])
    assert row["by_repo_class"]["work"]["cost"] == 0
    assert row["by_subagent_type"]["reviewer"].get("unpriced_tokens", 0) == 0


def test_reports_skill_attribution_on_both_sides_of_midnight(tmp_path):
    sessions = tmp_path / "sessions"
    start = DAY + "T23:59:00"
    after_midnight = NEXT + "T00:01:00"
    instruction = "<skill>\n<name>review</name>\n<path>/skills/review/SKILL.md</path>\n</skill>\n"
    write_rollout(sessions, "main", [
        record(start, "session_meta", id="main"),
        record(start, "turn_context", turn_id="turn", model="gpt-6.2-sol"),
        record(start, "response_item", type="message", role="user",
               content=[{"type": "input_text", "text": instruction},
                        {"type": "input_text", "text": "Copied instructions\n</skill>"}],
               internal_chat_message_metadata_passthrough={
                   "turn_id": "turn", "content_item_kinds": ["skills.selected_skill_instructions"] * 2,
               }),
        response(after_midnight, "after-midnight", total=19, cumulative=19),
    ])

    rows = read_days(sessions)
    for day in (DAY, NEXT):
        assert rows[day]["skill_coverage"] == "partial"
    assert rows[DAY]["by_skill"]["review"]["invocations"] == 1
    assert rows[DAY]["by_skill"]["review"]["cost"] == 0
    assert rows[DAY]["by_skill_marginal"]["review"]["dedicated_cost"] == 0
    assert rows[NEXT]["by_skill"]["review"]["invocations"] == 0
    assert rows[NEXT]["by_skill"]["review"]["cost"] == round(rows[NEXT]["total"], 6)


def test_attributes_a_batched_skill_read_with_a_nested_tool_result(tmp_path):
    sessions = tmp_path / "sessions"
    start = DAY + "T13:00:00"
    script = (
        r'text(await tools.exec_command({cmd:"cat skills/ignored/SKILL.md\q"})); '
        'text(await tools.exec_command({cmd:"true && cat skills/review/SKILL.md"}))'
    )
    frontmatter = "---\nname: review\ndescription: Review code\n---\n"
    output = "{unparseable}\n" + json.dumps({"value": frontmatter})
    write_rollout(sessions, "main", [
        record(start, "session_meta", id="main"),
        record(start, "turn_context", turn_id="turn", model="gpt-6.2-sol"),
        record(start, "response_item", type="custom_tool_call", name="exec",
               call_id="batch", input=script),
        record(start, "response_item", type="custom_tool_call_output",
               call_id="batch", output=output),
        response(start, "after-read", total=19, cumulative=19),
    ])

    row = read_days(sessions)[DAY]
    assert row["by_skill"]["review"]["invocations"] == 1
    assert row["by_skill"]["review"]["cost"] == round(row["total"], 6)


def test_unrelated_otlp_record_without_attributes_does_not_break_skill_coverage(tmp_path):
    manifest = tmp_path / "manifest.json"
    manifest.write_text(json.dumps({
        "from": DAY + "T00:00:00", "until": NEXT + "T00:00:00", "files": ["logs.json"],
    }))
    (tmp_path / "logs.json").write_text(json.dumps({
        "resourceLogs": [{"scopeLogs": [{"logRecords": [
            {"eventName": "codex.turn.started"},
        ]}]}],
    }))

    assert read_days(tmp_path / "sessions", manifest)[DAY]["skill_coverage"] == "complete"


@pytest.fixture
def rollout_with_partial_tail(tmp_path):
    start = DAY + "T13:00:00"
    path = write_rollout(tmp_path, "partial", [
        record(start, "session_meta", id="main"),
        response(start, "completed", total=19, cumulative=19),
    ])
    with path.open("a") as stream:
        stream.write('{"timestamp":')
    return path


def test_rejects_an_incomplete_rollout_tail_by_default(rollout_with_partial_tail):
    with pytest.raises(CodexLayoutError) as error:
        read_rollout(rollout_with_partial_tail)

    assert str(error.value) == (
        f"unknown Codex rollout layout in {rollout_with_partial_tail}: last rollout record is incomplete"
    )


def test_live_rollout_preserves_complete_usage_before_an_incomplete_tail(rollout_with_partial_tail):
    rollout = read_rollout(rollout_with_partial_tail, allow_incomplete_tail=True)

    assert rollout.has_incomplete_tail
    assert [usage.tokens["total_tokens"] for usage in rollout.usage] == [190]


@pytest.mark.parametrize(("first_line", "reason"), [
    ("", "rollout is empty"),
    ("{}\n", "line is not a {timestamp, type, payload} object"),
])
def test_invalid_rollout_header_reports_the_file_and_reason(tmp_path, first_line, reason):
    path = tmp_path / "rollout-invalid.jsonl"
    path.write_text(first_line)

    with pytest.raises(CodexLayoutError) as error:
        read_rollout(path)

    assert str(error.value) == f"unknown Codex rollout layout in {path}: {reason}"


@pytest.mark.parametrize(("kind", "payload", "reason"), [
    ("event_msg", {"type": "token_count", "info": {"last_token_usage": {}}},
     "usage requires total_tokens"),
    ("token_usage_record", {"response_id": "call", "usage": {}},
     "usage requires total_tokens"),
    ("token_usage_record", {"response_id": "call", "usage": token_values(1), "thread_token_usage": {}},
     "usage requires total_tokens"),
    ("token_usage_record", {"usage": token_values(1)}, "token usage requires a response id"),
])
def test_invalid_usage_records_report_the_file_and_reason(tmp_path, kind, payload, reason):
    start = DAY + "T13:00:00"
    path = write_rollout(tmp_path, "invalid", [
        record(start, "session_meta", id="main"),
        record(start, kind, **payload),
    ])

    with pytest.raises(CodexLayoutError) as error:
        read_rollout(path)

    assert str(error.value) == f"unknown Codex rollout layout in {path}: {reason}"


def test_keeps_a_child_without_a_role_in_subagent_totals(tmp_path):
    sessions = tmp_path / "sessions"
    start = DAY + "T13:00:00"
    write_rollout(sessions, "child", [
        record(start, "session_meta", id="child",
               source={"subagent": {"thread_spawn": {"parent_thread_id": "main"}}}),
        record(start, "turn_context", turn_id="turn", model="unlisted-model"),
        response(start, "child-response", total=17, cumulative=17),
    ])

    row = read_days(sessions)[DAY]
    assert row["by_subagent_type"]["unknown"]["unpriced_tokens"] == 170


def test_uses_explicit_ordinals_to_exclude_inherited_usage(tmp_path):
    start = DAY + "T13:00:00"
    path = write_rollout(tmp_path, "child", [
        record(start, "session_meta", id="child", subagent_history_start_ordinal=8),
        response(start, "inherited", total=13, cumulative=13) | {"ordinal": 7},
        response(start, "child-response", total=17, cumulative=17) | {"ordinal": 8},
    ])

    assert [usage.tokens["total_tokens"] for usage in read_rollout(path).usage] == [170]


def test_retains_compaction_timestamps_and_usage_before_a_turn_starts(tmp_path):
    start = DAY + "T13:00:00"
    compacted = DAY + "T13:14:37"
    path = write_rollout(tmp_path, "history", [
        record(start, "session_meta", id="main", subagent_history_start_ordinal=None),
        record(start, "token_usage_record", response_id="first", usage=token_values(13)) | {"ordinal": 1},
        record(compacted, "compacted"),
    ])

    rollout = read_rollout(path)

    assert [(usage.turn, usage.tokens["total_tokens"]) for usage in rollout.usage] == [(None, 130)]
    assert rollout.compactions == [datetime.fromisoformat(compacted).timestamp()]


def test_deduplicates_replayed_legacy_usage_with_the_same_cumulative_counters(tmp_path):
    start = DAY + "T13:00:00"
    replayed = record(start, "event_msg", type="token_count", info={
        "last_token_usage": token_values(13), "total_token_usage": token_values(13),
    })
    path = write_rollout(tmp_path, "legacy", [
        record(start, "session_meta", id="main"),
        record(start, "event_msg", type="task_started", turn_id="legacy-turn"),
        record(start, "turn_context", model="gpt-6.2-sol"),
        replayed, replayed,
        record(start, "event_msg", type="token_count", info={
            "last_token_usage": token_values(29), "total_token_usage": token_values(42),
        }),
    ])

    assert [(usage.turn, usage.model, usage.tokens["total_tokens"])
            for usage in read_rollout(path).usage] == [
        ("legacy-turn", "gpt-6.2-sol", 130),
        ("legacy-turn", "gpt-6.2-sol", 290),
    ]


def test_recovers_first_legacy_usage_when_cumulative_counters_are_malformed(tmp_path):
    start = DAY + "T13:00:00"
    path = write_rollout(tmp_path, "legacy", [
        record(start, "session_meta", id="main"),
        record(start, "event_msg", type="token_count", info={
            "last_token_usage": token_values(13), "total_token_usage": "",
        }),
    ])

    assert [usage.tokens["total_tokens"] for usage in read_rollout(path).usage] == [130]


def test_merges_local_and_exported_explicit_skill_events_in_the_same_schema():
    rollout = rollouts.Rollout("main", None, None, "/repo", 10)
    rollout.explicit_skills[("local-turn", "review")] = 10
    rollout.skill_reads[("local-turn", "testing-review")] = 11
    exported = {"main": [("export-turn", "review", "explicit", 20)]}

    assert skill_events_by_thread({"main": rollout}, (20, 21, exported)) == {
        "main": [
            ("export-turn", "review", "explicit", 20),
            ("local-turn", "review", "explicit", 10),
            ("local-turn", "testing-review", "read", 11),
        ],
    }


def test_usage_prefers_its_explicit_turn_and_defaults_to_the_active_turn(tmp_path):
    start = DAY + "T13:00:00"
    path = write_rollout(tmp_path, "modern", [
        record(start, "session_meta", id="main"),
        record(start, "turn_context", turn_id="turn", model="gpt-6.2-sol"),
        record(start, "turn_context", turn_id="active-turn", model="gpt-6.2-astra"),
        response(start, "explicit", total=13, cumulative=13),
        record(start, "token_usage_record", response_id="implicit",
               usage=token_values(17), thread_token_usage=token_values(30)),
    ])

    assert [(usage.turn, usage.model) for usage in read_rollout(path).usage] == [
        ("turn", "gpt-6.2-sol"), ("active-turn", "gpt-6.2-astra"),
    ]


def test_reports_cumulative_counter_drift_after_a_later_check_passes(tmp_path):
    sessions = tmp_path / "sessions"
    start = DAY + "T13:00:00"
    write_rollout(sessions, "main", [
        record(start, "session_meta", id="main"),
        record(start, "turn_context", turn_id="turn", model="gpt-6.2-sol"),
        response(start, "first", total=13, cumulative=13),
        response(start, "mismatch", total=17, cumulative=31),
        response(start, "match", total=19, cumulative=50),
    ])

    assert read_days(sessions)[DAY]["validation"] == {
        "status": "drift", "checked": 2, "drift": 1,
    }


def test_counts_experiment_markers_from_assistant_text_only(tmp_path):
    sessions = tmp_path / "sessions"
    start = DAY + "T13:00:00"
    write_rollout(sessions, "main", [
        record(start, "session_meta", id="main"),
        record(start, "turn_context", turn_id="turn", model="gpt-6.2-sol"),
        record(start, "response_item", type="message", role="user", content=[
            {"type": "input_text", "text": "[ABTest] experiment=review-method arm=B pr=24"},
        ]),
        record(start, "response_item", type="message", role="assistant", content=[
            {"type": "output_text", "text": "[ABTest] experiment=review-method arm=A pr=24"},
        ]),
        response(start, "trial", total=13, cumulative=13),
    ])

    experiment = read_days(sessions)[DAY]["ab_tests"]["review-method"]
    assert set(experiment) == {"A"}
    assert experiment["A"]["trials"] == 1


def test_retains_usage_from_a_rollout_modified_at_the_cutoff(tmp_path):
    sessions = tmp_path / "sessions"
    start = DAY + "T13:00:00"
    path = write_rollout(sessions, "main", [
        record(start, "session_meta", id="main"),
        response(start, "first", total=13, cumulative=13),
    ])
    cutoff = int(datetime.fromisoformat(start).timestamp())
    os.utime(path, (cutoff, cutoff))

    rollouts, first_day, problems, _ = scan_rollouts(sessions, cutoff)

    assert not problems
    assert first_day == DAY
    assert [usage.tokens["total_tokens"] for usage in rollouts["main"].usage] == [130]


def test_scan_preserves_archive_start_and_continues_after_a_corrupt_rollout(tmp_path, monkeypatch):
    sessions = tmp_path / "sessions"
    start = DAY + "T13:00:00"
    archive_day = "2026-11-27"
    cutoff = int(datetime.fromisoformat(start).timestamp())
    stale = write_rollout(sessions, "stale", [
        record(archive_day + "T18:00:00", "session_meta", id="stale"),
    ])
    broken = write_rollout(sessions, "a-invalid", [record(start, "session_meta", id="broken"), {}])
    current = write_rollout(sessions, "z-current", [
        record(start, "session_meta", id="main"),
        response(start, "first", total=13, cumulative=13),
    ])
    archive = write_rollout(tmp_path / "archived_sessions", "old", [
        record(archive_day + "T17:00:00", "session_meta", id="archive"),
    ])
    os.utime(stale, (cutoff - 1, cutoff - 1))
    os.utime(broken, (cutoff, cutoff))
    os.utime(current, (cutoff, cutoff))
    os.utime(archive, (cutoff - 1, cutoff - 1))
    paths_by_root = {sessions: [stale, broken, current], archive.parent: [archive]}
    monkeypatch.setattr(rollouts, "iter_rollout_paths", paths_by_root.__getitem__)

    found, first_day, problems, projection_error = scan_rollouts(sessions, cutoff)

    assert set(found) == {"main"}
    assert [usage.tokens["total_tokens"] for usage in found["main"].usage] == [130]
    assert first_day == archive_day
    assert problems == [f"unknown Codex rollout layout in {broken}: line is not a {{timestamp, type, payload}} object"]
    assert projection_error is None


def test_closed_day_command_records_codex_only_and_preserves_it_after_pruning(tmp_path, monkeypatch):
    day = "2026-11-27"
    start = day + "T13:00:00"
    sessions = tmp_path / "sessions"
    write_rollout(sessions, "codex-only", [
        record("2026-11-26T22:00:00", "session_meta", id="main"),
        record(start, "turn_context", turn_id="turn", model="gpt-6.2-sol"),
        record(start, "event_msg", type="user_message"),
        response(start, "first", total=19, cumulative=19),
        response(start, "second", total=23, cumulative=42),
    ])
    checkout_scripts = SCRIPTS.parent if SCRIPTS.name == "mutants" else SCRIPTS
    usage_scripts = checkout_scripts.parents[2] / "skills" / "usage-audit" / "scripts"
    with monkeypatch.context() as cli_imports:
        cli_imports.setattr(sys, "path", sys.path.copy())
        entry = runpy.run_path(str(usage_scripts / "claude-usage-report.py"))["main"]
    globals_ = entry.__globals__
    output = tmp_path / "snapshots"
    monkeypatch.setitem(globals_, "TRANSCRIPTS_ROOT", str(tmp_path / "no-claude"))
    monkeypatch.setitem(globals_, "CODEX_SESSIONS_ROOT", str(sessions))
    monkeypatch.setitem(globals_, "SNAPSHOTS_DIR", str(output))
    monkeypatch.setattr(sys, "argv", ["claude-usage-report.py", "--day", day])
    entry()
    snapshot = output / f"{day}.json"
    original = json.loads(snapshot.read_text())
    assert original["coverage"] == "unretained"
    assert original["codex"]["tokens"]["total_tokens"] == 420
    (sessions / "rollout-codex-only.jsonl").unlink()
    entry()
    assert json.loads(snapshot.read_text())["codex"] == original["codex"]

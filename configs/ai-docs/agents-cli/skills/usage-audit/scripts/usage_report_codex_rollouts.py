import os
import sqlite3
import sys
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path

from usage_report_codex import CodexLayoutError, iter_rollout_paths, parse_rollout_line
from usage_report_codex_skills import explicit_skill_loads, skill_read_output, skill_read_targets
from usage_report_core import local_day
from usage_report_scan import note_ab_markers

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "scripts"))
from codex_subagents import parse_rollout_metadata

TOKEN_FIELDS = ("input_tokens", "cached_input_tokens", "cache_write_input_tokens",
                "output_tokens", "reasoning_output_tokens", "total_tokens")


@dataclass
class Usage:
    epoch: float
    turn: str | None
    model: str | None
    tier: str | None
    cache_ttl: str | None
    tokens: dict
    effort: str | None


@dataclass
class Rollout:
    thread: str
    parent: str | None
    role: str | None
    cwd: str | None
    spawned: float
    activity: list = field(default_factory=list)
    starts: dict = field(default_factory=dict)
    intervals: list = field(default_factory=list)
    usage: list = field(default_factory=list)
    messages: list = field(default_factory=list)
    interruptions: list = field(default_factory=list)
    compactions: list = field(default_factory=list)
    validation: dict = field(default_factory=dict)
    ab_markers: dict = field(default_factory=dict)
    explicit_skills: dict = field(default_factory=dict)
    skill_reads: dict = field(default_factory=dict)
    has_message_source: bool = False
    last_completed_summary: str | None = None
    has_incomplete_tail: bool = False


def token_fields(path, data):
    if not isinstance(data, dict) or type(data.get("total_tokens")) is not int:
        raise CodexLayoutError(path, "usage requires total_tokens")
    fields = {key: data.get(key, 0) for key in TOKEN_FIELDS}
    if any(type(value) is not int or value < 0 for value in fields.values()):
        raise CodexLayoutError(path, "usage counters must be nonnegative integers")
    return fields


def record_turn_activity(rollout, *, epoch, payload):
    kind = payload.get("type")
    turn = payload.get("turn_id")
    if kind in ("task_started", "turn_started"):
        rollout.starts[turn] = epoch
    if kind in ("task_complete", "turn_complete", "turn_aborted"):
        start = rollout.starts.pop(turn, None)
        if start is not None:
            rollout.intervals.append((start, epoch, turn))
    if kind in ("task_complete", "turn_complete"):
        summary = payload.get("last_agent_message")
        if isinstance(summary, str) and summary.strip():
            rollout.last_completed_summary = summary
    if kind == "user_message":
        rollout.messages.append(epoch)
        rollout.has_message_source = True
    if kind == "turn_aborted" and payload.get("reason") == "interrupted":
        rollout.interruptions.append(epoch)


def read_rollout(path, *, allow_incomplete_tail=False):
    rollout = None
    contexts = {}
    current_turn = None
    modern_turns = set()
    modern, legacy = {}, []
    prior_modern = None
    prior_legacy = None
    pending_skill_reads = {}
    with open(path) as stream:
        for index, line in enumerate(stream, 1):
            if not line.endswith("\n"):
                if allow_incomplete_tail and rollout is not None:
                    rollout.has_incomplete_tail = True
                    break
                raise CodexLayoutError(path, "last rollout record is incomplete")
            epoch, record = parse_rollout_line(path, line)
            payload, kind = record["payload"], record["type"]
            if rollout is None:
                if kind != "session_meta":
                    raise CodexLayoutError(path, "first record must be session_meta")
                meta = parse_rollout_metadata(record)
                if not meta.thread_id or meta.created_epoch is None:
                    raise CodexLayoutError(path, "session_meta requires an id and timestamp")
                child_role = "unknown" if isinstance(payload.get("source"), dict) and (
                    "subagent" in payload["source"]) else None
                rollout = Rollout(meta.thread_id, meta.parent_thread_id,
                                  meta.agent_role or child_role, payload.get("cwd"),
                                  meta.created_epoch)
                continue
            if record.get("ordinal", index) < (meta.history_start_ordinal or 1):
                continue
            rollout.activity.append(epoch)
            if kind == "turn_context":
                current_turn = payload.get("turn_id") or current_turn
                contexts[current_turn] = payload
            elif kind == "compacted":
                rollout.compactions.append(epoch)
            elif kind == "response_item" and payload.get("role") == "assistant":
                for content in payload.get("content", []):
                    if isinstance(content, dict) and isinstance(content.get("text"), str):
                        note_ab_markers(rollout.ab_markers.setdefault(local_day(epoch), {}),
                                        content["text"])
            elif kind == "response_item":
                for skill in explicit_skill_loads(payload):
                    rollout.explicit_skills.setdefault(skill, epoch)
                call_id = payload.get("call_id")
                if current_turn and call_id and payload.get("type") in ("custom_tool_call", "function_call"):
                    targets = skill_read_targets(payload)
                    if targets:
                        pending_skill_reads[call_id] = current_turn, targets
                elif (payload.get("type") in ("custom_tool_call_output", "function_call_output")
                      and call_id in pending_skill_reads):
                    turn, targets = pending_skill_reads.pop(call_id)
                    for name in targets.intersection(skill_read_output(payload.get("output"))):
                        rollout.skill_reads.setdefault((turn, name), epoch)
            elif kind == "event_msg":
                if payload.get("type") in ("task_started", "turn_started"):
                    current_turn = payload.get("turn_id") or current_turn
                record_turn_activity(rollout, epoch=epoch, payload=payload)
                info = payload.get("info") if payload.get("type") == "token_count" else None
                if isinstance(info, dict):
                    cumulative = info.get("total_token_usage")
                    if cumulative is None or cumulative != prior_legacy:
                        tokens = token_fields(path, info.get("last_token_usage"))
                        legacy.append((epoch, current_turn, tokens))
                    prior_legacy = cumulative
            elif kind == "token_usage_record":
                response = payload.get("response_id")
                if not response:
                    raise CodexLayoutError(path, "token usage requires a response id")
                if response in modern:
                    continue
                turn = payload.get("turn_id") or current_turn
                modern_turns.add(turn)
                tokens = token_fields(path, payload.get("usage"))
                modern[response] = (epoch, turn, tokens)
                cumulative = payload.get("thread_token_usage")
                if isinstance(cumulative, dict):
                    current = token_fields(path, cumulative)
                    if prior_modern is not None:
                        counts = rollout.validation.setdefault(local_day(epoch), [0, 0])
                        counts[0] += 1
                        counts[1] += any(current[key] - prior_modern[key] != tokens[key]
                                         for key in TOKEN_FIELDS)
                    prior_modern = current
    if rollout is None:
        raise CodexLayoutError(path, "rollout is empty")
    responses = list(modern.values()) + [row for row in legacy if row[1] not in modern_turns]
    for epoch, turn, tokens in sorted(responses, key=lambda row: row[0]):
        context = contexts.get(turn, {})
        rollout.usage.append(Usage(epoch, turn, context.get("model"),
                                   context.get("service_tier"),
                                   context.get("prompt_cache_retention"), tokens,
                                   context.get("effort")))
    return rollout


def projection_messages(sessions_root):
    """Read human messages from Codex's local projection."""
    projection = Path(sessions_root).parent / "thread_history_1.sqlite"
    if not projection.is_file():
        return {}, None
    messages = defaultdict(list)
    try:
        with sqlite3.connect(f"{projection.as_uri()}?mode=ro", uri=True) as db:
            for thread, created in db.execute(
                "SELECT thread_id, created_at_ms FROM thread_items "
                "WHERE item_type = 'userMessage'"
            ):
                messages[thread].append(created / 1000)
    except sqlite3.Error as error:
        return {}, f"{projection.name}: {error}"
    return messages, None


def scan_rollouts(sessions_root, since_epoch):
    sessions = Path(sessions_root)
    paths = list(iter_rollout_paths(sessions))
    paths.extend(iter_rollout_paths(sessions.parent / "archived_sessions"))
    retained_from = None
    rollouts = {}
    problems = []
    messages, projection_error = projection_messages(sessions)
    for path in paths:
        try:
            modified = os.path.getmtime(path)
            if modified < since_epoch:
                day = archived_start_day(path)
                if day:
                    retained_from = min(day, retained_from or day)
                continue
            rollout = read_rollout(path)
        except (OSError, CodexLayoutError) as error:
            problems.append(str(error))
            continue
        day = local_day(rollout.spawned)
        retained_from = min(day, retained_from or day)
        if not rollout.has_message_source and not rollout.role:
            rollout.messages = messages.get(rollout.thread, [])
            rollout.has_message_source = rollout.thread in messages
        previous = rollouts.get(rollout.thread)
        if previous is None or len(rollout.activity) > len(previous.activity):
            rollouts[rollout.thread] = rollout
    return rollouts, retained_from, problems, projection_error


def archived_start_day(path):
    with open(path) as stream:
        line = stream.readline()
    try:
        epoch, record = parse_rollout_line(path, line)
    except CodexLayoutError:
        return None
    return local_day(epoch) if record["type"] == "session_meta" else None

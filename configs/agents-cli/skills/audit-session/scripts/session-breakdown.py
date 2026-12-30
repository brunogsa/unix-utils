import argparse
import hashlib
import json
import math
import os
import re
import runpy
import sys
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from audit_time import merge_intervals
from session_transcripts import require_session
from usage_report_core import billing_id, cache_writes, iter_records, iter_text_payloads, parse_ts

SCRIPTS = Path(__file__).resolve().parent
CODEX = runpy.run_path(str(SCRIPTS / "audit-codex-session.py"))
from usage_report_codex import CodexLayoutError, parse_rollout_line
from usage_report_codex_rollouts import RolloutReader

PHASES = {
    "inspection": r"\bgit\s+(?:status|show|diff|log)\b",
    "waits": r"^\s*(?:sleep|wait)\b",
    "repair": r"--(?:fixup|amend)\b|git\s+revert\b",
    "verification": r"\b(?:run-tests\.py|pytest|pyright|ruff|make test|npm test|cargo test|go test)\b",
    "setup": r"\bgit\s+(?:worktree add|clone)\b|\b(?:npm ci|pip install)\b",
    "review": r"\b(?:reviewer|quality-gate|review)\b",
}
CAPACITY = re.compile(
    r"(?m)^CAPACITY machine_offer=(\d+) task_allowance=(\d+) granted_workers=(\d+) "
    r"lock_wait_ms=(\d+) capacity_wait_ms=(\d+)\b"
)
REVIEW_FIELDS = ("round", "confirmed", "rejected", "regressions", "resolutions")


def tool_phase(*, name, data):
    if name in ("wait", "wait_agent", "wait_agent_v2"):
        return "waits"
    if name in ("spawn_agent", "Agent", "Task"):
        role = data.get("agent_type") or data.get("subagent_type")
        return "review" if "review" in str(role) else "execution"
    command = data.get("command") or data.get("cmd") or data.get("input") or name
    for label, pattern in PHASES.items():
        if re.search(pattern, str(command)):
            return label
    return "execution"


@dataclass
class Trace:
    start: float
    end: float
    turns: list = field(default_factory=list)
    compactions: list = field(default_factory=list)
    resumes: list = field(default_factory=list)
    pauses: list = field(default_factory=list)
    tokens: list = field(default_factory=list)
    calls: list = field(default_factory=list)
    capacity: list = field(default_factory=list)
    pending: dict = field(default_factory=dict)

    def begin(self, *, epoch, key, name, data):
        phase = tool_phase(name=name, data=data)
        signature = hashlib.sha256(json.dumps([name, data], sort_keys=True).encode()).digest()
        self.pending[key] = epoch, phase, signature

    def finish(self, *, epoch, key, output):
        call = self.pending.pop(key, None)
        if call and epoch >= call[0]:
            self.calls.append((*call, epoch))
        fields = ("machine_offer", "task_allowance", "granted_workers", "lock_wait_ms", "capacity_wait_ms")
        for text in iter_text_payloads(output):
            for match in CAPACITY.finditer(text.replace("\\n", "\n")):
                self.capacity.append((epoch, dict(zip(fields, map(int, match.groups())))))


def codex_output(output):
    if not isinstance(output, list):
        return output
    blocks = []
    for block in output:
        match block:
            case {"type": "input_text", "text": str(text)}:
                blocks.append({"type": "text", "text": text})
            case _:
                blocks.append(block)
    return blocks


def codex_tool(trace, *, epoch, item):
    kind = item.get("type")
    key = item.get("call_id")
    if kind in ("function_call_output", "custom_tool_call_output"):
        trace.finish(epoch=epoch, key=key, output=codex_output(item.get("output")))
    elif kind in ("function_call", "custom_tool_call"):
        data = item.get("input", {})
        if kind == "function_call":
            try:
                data = json.loads(item.get("arguments") or "{}")
            except (ValueError, TypeError):
                data = item.get("arguments")
        trace.begin(epoch=epoch, key=key, name=item.get("name"),
                    data=data if isinstance(data, dict) else {"input": data})


def user_resume(item):
    match item:
        case {
            "type": "message",
            "role": "user",
            "internal_chat_message_metadata_passthrough": {"content_item_kinds": ["user.goal"]},
            "content": [{"type": "input_text", "text": str(text)}],
        }:
            return re.fullmatch(
                r'\s*<codex_internal_context source="user_goal">\s*'
                r'User set goal status: "active"\.\s*</codex_internal_context>\s*',
                text,
            ) is not None
    return False


class AuditReader(RolloutReader):
    def __init__(self, *, path, record):
        super().__init__(path=path, record=record)
        self.trace = Trace(self.rollout.spawned, self.rollout.spawned)
        self.goal = {}
        self.resume_requested = False

    def add_record(self, *, epoch, record):
        super().add_record(epoch=epoch, record=record)
        payload = record["payload"]
        if record["type"] == "response_item":
            codex_tool(self.trace, epoch=epoch, item=payload)
        elif record["type"] == "event_msg" and payload.get("type") == "thread_goal_updated":
            self.update_goal(epoch=epoch, goal=payload.get("goal") or {})
        self.resume_requested = record["type"] == "response_item" and user_resume(payload)

    def update_goal(self, *, epoch, goal):
        if goal.get("threadId", self.rollout.thread) != self.rollout.thread:
            return
        same_goal = self.goal.get("createdAt") == goal.get("createdAt")
        was_paused = same_goal and self.goal.get("status") == "paused"
        if goal.get("status") == "active" and (self.resume_requested or was_paused):
            self.trace.resumes.append(epoch)
        elif goal.get("status") == "paused" and same_goal:
            self.trace.pauses.append(epoch)
        self.goal = goal


def codex_trace(path):
    with path.open() as stream:
        _, metadata = parse_rollout_line(path, next(stream, ""))
        reader = AuditReader(path=path, record=metadata)
        reader.read_records(stream=stream, allow_incomplete_tail=True)
    rollout = reader.finish()
    trace = reader.trace
    trace.start = min(rollout.activity, default=rollout.spawned)
    trace.end = max(rollout.activity, default=rollout.spawned)
    trace.turns = CODEX["recorded_turns"](rollout)
    trace.compactions = rollout.compactions
    trace.tokens = [(usage.epoch, usage.tokens["total_tokens"]) for usage in rollout.usage]
    return trace


def claude_tools(trace, *, epoch, content):
    if not isinstance(content, list):
        return
    for item in content:
        if not isinstance(item, dict):
            continue
        if item.get("type") == "tool_use":
            trace.begin(epoch=epoch, key=item.get("id"), name=item.get("name"), data=item.get("input") or {})
        elif item.get("type") == "tool_result":
            trace.finish(epoch=epoch, key=item.get("tool_use_id"), output=item.get("content"))


def claude_trace(path):
    trace = Trace(float("inf"), float("-inf"))
    responses = {}
    for record in iter_records(path):
        epoch = parse_ts(record.get("timestamp"))
        if epoch is None:
            continue
        trace.start = min(trace.start, epoch)
        trace.end = max(trace.end, epoch)
        subtype = record.get("subtype")
        if subtype == "compact_boundary":
            trace.compactions.append(epoch)
        elif subtype == "turn_duration":
            trace.turns.append((epoch - record["durationMs"] / 1000, epoch))
        message = record.get("message") or {}
        claude_tools(trace, epoch=epoch, content=message.get("content"))
        usage = message.get("usage")
        if record.get("type") == "assistant" and usage:
            tokens = usage.get("input_tokens", 0) + usage.get("output_tokens", 0)
            tokens += usage.get("cache_read_input_tokens", 0) + sum(cache_writes(usage))
            responses[billing_id(record, message) or epoch] = (epoch, tokens)
    if trace.start > trace.end:
        raise ValueError("No timestamped Claude events")
    trace.tokens = list(responses.values())
    if not trace.turns:
        trace.turns.append((trace.start, trace.end))
    return trace


def session(*, client, sid):
    if Path(sid).name != sid or sid in ("", ".", ".."):
        raise ValueError("Expected a session ID")
    if client == "claude":
        root, children = require_session(Path.home() / ".claude/projects", sid)
        return claude_trace(root), map(claude_trace, children)
    home = Path(os.environ.get("CODEX_HOME") or "~/.codex").expanduser()
    paths = CODEX["session_paths"](home=home, sid=sid)
    if not paths:
        raise ValueError("Codex session not found")
    root, children = paths
    return codex_trace(root), map(codex_trace, children)


def window_start(root, *, since):
    if not since:
        return root.start
    markers = {"last-compaction": root.compactions, "last-goal-resume": root.resumes}
    if since in markers:
        if not markers[since]:
            raise ValueError(f"No {since} in this session")
        return max(markers[since])
    duration = re.fullmatch(r"(\d+)([smhd])", since)
    if duration:
        scale = {"s": 1, "m": 60, "h": 3600, "d": 86400}
        return max(root.start, root.end - int(duration[1]) * scale[duration[2]])
    epoch = parse_ts(since)
    if epoch is None or epoch > root.end:
        raise ValueError("Invalid window start or timestamp after the session")
    return max(root.start, epoch)


def review_rounds(path):
    if not path:
        return None
    rows = json.loads(path.read_text())
    if not isinstance(rows, list):
        raise ValueError("Expected a JSON array of review rounds")
    rounds = []
    for row in rows:
        if not isinstance(row, dict) or not re.fullmatch(r"[a-fA-F0-9]{7,64}", str(row.get("revision"))):
            raise ValueError("Expected a review revision hash")
        if any(type(row.get(key)) is not int or row[key] < 0 for key in REVIEW_FIELDS):
            raise ValueError("Expected nonnegative review counts and seconds")
        duration = row.get("elapsed_seconds")
        if duration is not None and (type(duration) not in (int, float) or not math.isfinite(duration) or duration < 0):
            raise ValueError("Expected nonnegative review seconds or null")
        rounds.append({key: row.get(key) for key in (*REVIEW_FIELDS, "revision", "elapsed_seconds")})
    return rounds


def clipped(spans, *, start, end):
    return [(max(left, start), min(right, end)) for left, right in spans if left < end and right > start]


def seconds(spans):
    return round(sum(right - left for left, right in merge_intervals(spans)), 3)


def ranked(spans_by_label):
    rows = [{"label": label, "seconds": seconds(spans)} for label, spans in spans_by_label.items()]
    return sorted(rows, key=lambda row: -row["seconds"])[:10]


def work_summary(calls, *, start, end):
    phases = defaultdict(list)
    repeated = defaultdict(list)
    seen = {}
    for left, phase, signature, right in sorted(calls):
        span = max(start, left), min(end, right)
        if span[0] >= span[1]:
            continue
        phases[phase].append(span)
        if signature in seen:
            repeated[seen[signature]].append(span)
        else:
            seen[signature] = f"{phase} call {len(seen) + 1}"
    durations = {phase: seconds(phases[phase]) if phase in phases else None for phase in (*PHASES, "execution")}
    waits = {"explicit waits": phases["waits"]} if "waits" in phases else {}
    return {
        "phase_seconds": durations,
        "Bottlenecks": ranked(phases),
        "Unnecessary": ranked(waits),
        "Duplicates": ranked(repeated),
    }


def utc_timestamp(epoch):
    return datetime.fromtimestamp(epoch, tz=timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def breakdown(*, root, children, since, reviews):
    start = window_start(root, since=since)
    end = root.end
    if since == "last-goal-resume":
        end = min((pause for pause in root.pauses if pause > start), default=end)
    children = [child for child in children if child.start <= end and child.end >= start]
    traces = [root, *children]
    spans = [span for child in children for span in child.turns]
    tokens = [count for trace in traces for epoch, count in trace.tokens if start <= epoch <= end]
    capacity = [(epoch, data) for trace in traces for epoch, data in trace.capacity if start <= epoch <= end]
    calls = (call for trace in traces for call in trace.calls)
    report = work_summary(calls, start=start, end=end)
    report.update({
        "window_start_utc": utc_timestamp(start),
        "window_end_utc": utc_timestamp(end),
        "wall_seconds": end - start,
        "overlap_seconds": seconds(clipped(spans, start=start, end=end)),
        "compactions": sum(start <= epoch <= end for trace in traces for epoch in trace.compactions),
        "total_tokens": sum(tokens) if tokens else None,
        "capacity": max(capacity, key=lambda item: item[0])[1] if capacity else None,
        "review_yield": reviews,
        "review_scope": "external" if reviews is not None else None,
    })
    return report


def main():
    parser = argparse.ArgumentParser(description="Print a session time and usage breakdown as JSON.")
    parser.add_argument("client", choices=("codex", "claude"))
    parser.add_argument("sid")
    parser.add_argument("--since", help="ISO timestamp, duration (5m), last-compaction or last-goal-resume")
    parser.add_argument("--review-yield", type=Path, help="External JSON array of review rounds")
    args = parser.parse_args()
    try:
        root, children = session(client=args.client, sid=args.sid)
        report = breakdown(root=root, children=children, since=args.since, reviews=review_rounds(args.review_yield))
    except (ValueError, OSError, CodexLayoutError) as error:
        print(error, file=sys.stderr)
        return 1
    print(json.dumps(report))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

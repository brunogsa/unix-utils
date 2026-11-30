#!/usr/bin/env python3
# check-stale-subagents.py - Report subagents that stopped
# writing their transcript, or ran past the 32-minute limit.
#
# Usage: check-stale-subagents.py --hook < hook-payload.json
#   check-stale-subagents.py --session-start < payload.json
#   check-stale-subagents.py --watch --subagents-dir <dir>
#     --session-id <id>
#
# stdin: --hook - a UserPromptSubmit/PostToolUse payload;
#   --session-start - a SessionStart payload.
#
# stdout: --hook - breach lines and the start-the-watcher
#   line (UserPromptSubmit), or the same lines inside
#   hookSpecificOutput JSON (PostToolUse); --session-start -
#   nothing; --watch - new breaches plus the re-arm command.
#
# exit: 0 always for --hook and --session-start, so an error
#   never fails the turn (it goes to stderr); --watch 0 on
#   report, 2 on bad arguments.

import argparse
import json
import os
import re
import shlex
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import NamedTuple, Optional

STUCK_AFTER = timedelta(minutes=16)
LONG_AFTER = timedelta(minutes=32)
ARM_REPEAT_AFTER = timedelta(minutes=2)
REPORT_CAP = 10
DEFAULT_POLL_SECONDS = 60

# Claude Code ends an interrupted run with one of these user
# texts: the second when the user rejected a pending tool call.
INTERRUPT_TEXTS = frozenset({"[Request interrupted by user]",
                             "[Request interrupted by user for tool use]"})

# The stop reasons of an assistant turn that ended the run on
# its own, rather than to wait for a tool result.
FINAL_STOP_REASONS = frozenset({"end_turn", "stop_sequence"})
NO_UNFINISHED_LINE = "no unfinished subagents left"
DEFAULT_STATE_ROOT = Path.home() / ".claude/state/stale-subagents"
PROCESS_START_FILE = "process-start"
ARM_REQUESTED_FILE = "arm-requested"
UTC_TIME_FORMAT = "%Y-%m-%dT%H:%M:%SZ"
TAIL_CHUNK_BYTES = 64 * 1024
FIRST_LINES_SCANNED = 20

# Only tests set these three, to pin the clock, the state folder
# and the watch period.
NOW_VARIABLE = "STALE_SUBAGENTS_NOW"
STATE_DIR_VARIABLE = "STALE_SUBAGENTS_STATE_DIR"
POLL_SECONDS_VARIABLE = "STALE_SUBAGENTS_POLL_SECONDS"
FINISHED_CACHE_FILE = "finished-metas.json"


class Agent(NamedTuple):
    agent_id: str
    meta: dict
    meta_path: Path
    transcript: Path


class Session(NamedTuple):
    session_id: str
    subagents_dir: Path
    state_dir: Optional[Path]


def current_time():
    pinned = os.environ.get(NOW_VARIABLE)
    if pinned is None:
        return datetime.now(timezone.utc)
    return parse_utc_stamp(pinned)


def parse_utc_stamp(text):
    return datetime.strptime(text, UTC_TIME_FORMAT).replace(tzinfo=timezone.utc)


def modified_at(path):
    return datetime.fromtimestamp(path.stat().st_mtime, timezone.utc)


def parse_record(raw_line):
    try:
        record = json.loads(raw_line)
    except ValueError:
        return None
    return record if isinstance(record, dict) else None


def read_meta(meta_path):
    try:
        meta = json.loads(meta_path.read_text())
    except (OSError, ValueError):
        return None
    return meta if isinstance(meta, dict) else None


def load_finished(state_dir):
    """{agent_id: [meta mtime in ns, parentAgentId]} for the
    agents a past call found finished."""
    try:
        cached = json.loads((state_dir / FINISHED_CACHE_FILE).read_text())
    except (OSError, ValueError):
        return {}
    return cached if isinstance(cached, dict) else {}


def save_finished(state_dir, finished):
    staging = state_dir / f"{FINISHED_CACHE_FILE}.tmp"
    try:
        state_dir.mkdir(parents=True, exist_ok=True)
        staging.write_text(json.dumps(finished))
        os.replace(staging, state_dir / FINISHED_CACHE_FILE)
    except OSError:
        pass


def meta_or_cached(meta_path, meta_mtime, entry):
    """The agent's meta: the cached finished stub while the
    meta file is unchanged, else the parsed file."""
    if isinstance(entry, list) and len(entry) == 2 and entry[0] == meta_mtime:
        return {"finished": True, "parentAgentId": entry[1]}
    return read_meta(meta_path)


def read_agents(subagents_dir, state_dir=None):
    """Every subagent with a readable meta and transcript.

    A finished agent's meta is parsed once per session: the
    cache keeps its parent id for as long as the meta file's
    mtime is unchanged, since a SendMessage resume rewrites
    meta.json and so drops the agent from the cache."""
    cached = {} if state_dir is None else load_finished(state_dir)
    finished = {}
    agents = {}
    for meta_path in subagents_dir.glob("agent-*.meta.json"):
        agent_id = meta_path.name[len("agent-"):-len(".meta.json")]
        transcript = subagents_dir / f"agent-{agent_id}.jsonl"
        if not transcript.is_file():
            continue
        try:
            meta_mtime = meta_path.stat().st_mtime_ns
        except OSError:
            continue
        meta = meta_or_cached(meta_path, meta_mtime, cached.get(agent_id))
        if meta is None:
            continue
        if meta.get("finished"):
            finished[agent_id] = [meta_mtime, meta.get("parentAgentId")]
        agents[agent_id] = Agent(agent_id, meta, meta_path, transcript)
    if state_dir is not None and finished != cached:
        save_finished(state_dir, finished)
    return agents


def parse_timestamp(text):
    return datetime.fromisoformat(text.replace("Z", "+00:00"))


def first_timestamp(transcript):
    with transcript.open("rb") as handle:
        for _ in range(FIRST_LINES_SCANNED):
            record = parse_record(handle.readline())
            if record and isinstance(record.get("timestamp"), str):
                return parse_timestamp(record["timestamp"])
    return None


def run_started(agent):
    """When the current run began: a SendMessage resume rewrites
    meta.json but keeps the first transcript line, so the later
    of the two marks the resume."""
    first_line = first_timestamp(agent.transcript)
    meta_written = modified_at(agent.meta_path)
    return meta_written if first_line is None else max(first_line, meta_written)


def last_parseable_record(data, is_whole_file):
    lines = data.splitlines()
    if not is_whole_file:
        lines = lines[1:]
    for raw_line in reversed(lines):
        record = parse_record(raw_line)
        if record is not None:
            return record
    return None


def last_record(transcript):
    """The last parseable line, read from the end because
    tool results make transcripts megabytes long."""
    size = transcript.stat().st_size
    chunk = TAIL_CHUNK_BYTES
    while True:
        start = max(0, size - chunk)
        with transcript.open("rb") as handle:
            handle.seek(start)
            record = last_parseable_record(handle.read(), start == 0)
        if record is not None or start == 0:
            return record
        chunk *= 4


def is_interrupted(agent):
    record = last_record(agent.transcript) or {}
    content = (record.get("message") or {}).get("content")
    if record.get("type") != "user" or not isinstance(content, list):
        return False
    return any(isinstance(part, dict) and part.get("text") in INTERRUPT_TEXTS
               for part in content)


def is_final_answer(agent):
    """The transcript ends in an assistant turn that stopped on
    its own: a run's last answer, which calls no tool.

    A text block written just before a tool call carries the
    tool_use stop reason, so it never reads as finished."""
    record = last_record(agent.transcript) or {}
    message = record.get("message") or {}
    content = message.get("content")
    if record.get("type") != "assistant" or not isinstance(content, list):
        return False
    calls_a_tool = any(isinstance(part, dict) and part.get("type") == "tool_use"
                       for part in content)
    return message.get("stop_reason") in FINAL_STOP_REASONS and not calls_a_tool


def children_by_parent(agents):
    children = {}
    for agent in agents.values():
        parent_id = agent.meta.get("parentAgentId")
        if parent_id:
            children.setdefault(parent_id, []).append(agent.agent_id)
    return children


def latest_write(agent_id, agents, children):
    """Newest transcript write of the agent or a descendant,
    since a parent sits silent while its children work."""
    newest = 0.0
    pending, seen = [agent_id], set()
    while pending:
        current = pending.pop()
        if current in seen or current not in agents:
            continue
        seen.add(current)
        newest = max(newest, agents[current].transcript.stat().st_mtime)
        pending.extend(children.get(current, []))
    return datetime.fromtimestamp(newest, timezone.utc)


def live_agents(subagents_dir, process_start, state_dir=None):
    """Unfinished, uninterrupted agents with their newest write.

    An agent silent since before this Claude Code process
    started is an orphan: its process exited and killed it
    without marking it finished or interrupted."""
    agents = read_agents(subagents_dir, state_dir) if subagents_dir.is_dir() else {}
    children = children_by_parent(agents)
    live = []
    for agent in agents.values():
        if agent.meta.get("finished"):
            continue
        newest = latest_write(agent.agent_id, agents, children)
        is_orphan = process_start is not None and newest < process_start
        if not is_orphan and not is_interrupted(agent) and not is_final_answer(agent):
            live.append((agent, newest))
    return live


def whole_minutes(duration):
    return int(duration.total_seconds() // 60)


def classify(idle, runtime):
    if idle >= STUCK_AFTER:
        return "stuck"
    if runtime >= LONG_AFTER:
        return "long"
    return None


def find_breaches(live, now):
    breaches = []
    for agent, newest in live:
        idle = max(now - newest, timedelta(0))
        runtime = max(now - run_started(agent), timedelta(0))
        kind = classify(idle, runtime)
        if kind is None:
            continue
        breaches.append({
            "agent_id": agent.agent_id, "agentType": agent.meta.get("agentType"),
            "description": agent.meta.get("description"), "kind": kind,
            "idle_min": whole_minutes(idle), "runtime_min": whole_minutes(runtime)})
    return breaches


def describe(breach):
    who = (f"subagent {breach['agent_id']} ({breach['agentType']}, "
           f"\"{breach['description']}\")")
    if breach["kind"] == "stuck":
        return (f"STUCK {who}: no transcript write from it or its children for "
                f"{breach['idle_min']} min (running {breach['runtime_min']} min) - "
                "stop it (TaskStop) and re-dispatch a smaller slice.")
    return (f"LONG-RUNNING {who}: running {breach['runtime_min']} min, last "
            f"transcript write {breach['idle_min']} min ago - 32-min soft limit: "
            "consider splitting its scope or check whether it is stuck.")


def shown_breaches(breaches):
    """The breaches one report lists: stuck before long-running,
    longest idle first, so the cap never hides a stuck agent
    behind long-running ones."""
    ordered = sorted(breaches, key=lambda b: (b["kind"] != "stuck", -b["idle_min"], b["agent_id"]))
    return ordered[:REPORT_CAP]


def report_lines(breaches):
    lines = [describe(breach) for breach in shown_breaches(breaches)]
    hidden = len(breaches) - REPORT_CAP
    if hidden > 0:
        lines.append(f"...and {hidden} more stuck/long subagents")
    return lines


def breach_key(breach):
    return f"{breach['agent_id']}:{breach['kind']}"


def session_state_dir(session_id):
    """The session's state folder, or None for an unusable id.

    Stripping path characters keeps a hostile id inside the
    state root, and a dots-only id would climb out as `..`."""
    key = re.sub(r"[^A-Za-z0-9._-]", "", str(session_id or ""))
    if not key.strip("."):
        return None
    return Path(os.environ.get(STATE_DIR_VARIABLE) or DEFAULT_STATE_ROOT) / key


def read_stamp(path):
    try:
        return parse_utc_stamp(path.read_text().strip())
    except (OSError, ValueError):
        return None


def write_stamp(path, moment):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(moment.strftime(UTC_TIME_FORMAT))


def process_start(state_dir):
    return None if state_dir is None else read_stamp(state_dir / PROCESS_START_FILE)


def load_reported(state_dir):
    try:
        return set(json.loads((state_dir / "reported.json").read_text()))
    except (OSError, ValueError, TypeError):
        return set()


def unreported(state_dir, breaches):
    reported = load_reported(state_dir)
    return [breach for breach in breaches if breach_key(breach) not in reported]


def mark_reported(state_dir, breaches):
    if not breaches:
        return
    reported = load_reported(state_dir) | {breach_key(b) for b in breaches}
    state_dir.mkdir(parents=True, exist_ok=True)
    staging = state_dir / "reported.json.tmp"
    staging.write_text(json.dumps(sorted(reported)))
    os.replace(staging, state_dir / "reported.json")


def pidfile(state_dir):
    return state_dir / "watcher.pid"


def is_watcher_alive(state_dir):
    try:
        pid = int(pidfile(state_dir).read_text().strip())
        os.kill(pid, 0)
    except (OSError, ValueError):
        return False
    return True


def watch_command(session):
    script = os.path.abspath(__file__)
    return (f"python3 {shlex.quote(script)} --watch --subagents-dir "
            f"{shlex.quote(str(session.subagents_dir))} "
            f"--session-id {shlex.quote(session.session_id)}")


def arm_lines(live, session, now):
    """The start-the-watcher line, at most once per 2 minutes
    while subagents run and no watcher does, so main is not
    told again on every tool call before it can start one."""
    if not live or session.state_dir is None or is_watcher_alive(session.state_dir):
        return []
    marker = session.state_dir / ARM_REQUESTED_FILE
    requested = read_stamp(marker)
    if requested is not None and now - requested < ARM_REPEAT_AFTER:
        return []
    write_stamp(marker, now)
    return ["No stale-subagent watcher runs for this session. Start it NOW as a "
            "Bash command with run_in_background: true, so its exit wakes you when "
            f"a subagent goes stuck or long-running: {watch_command(session)}"]


def prompt_output(session, now):
    live = live_agents(session.subagents_dir, process_start(session.state_dir),
                       session.state_dir)
    breaches = find_breaches(live, now)
    lines = report_lines(breaches)
    if session.state_dir is not None:
        mark_reported(session.state_dir, shown_breaches(breaches))
        lines += arm_lines(live, session, now)
    return "\n".join(lines) or None


def tool_output(session, now):
    if session.state_dir is None:
        return None
    live = live_agents(session.subagents_dir, process_start(session.state_dir),
                       session.state_dir)
    fresh = unreported(session.state_dir, find_breaches(live, now))
    mark_reported(session.state_dir, shown_breaches(fresh))
    lines = report_lines(fresh) + arm_lines(live, session, now)
    if not lines:
        return None
    return json.dumps({"hookSpecificOutput": {
        "hookEventName": "PostToolUse", "additionalContext": "\n".join(lines)}})


def hook_output(payload, now):
    if not isinstance(payload, dict) or payload.get("agent_id"):
        return None
    transcript_path = str(payload.get("transcript_path") or "")
    if not transcript_path:
        return None
    session = Session(
        session_id=str(payload.get("session_id")),
        subagents_dir=Path(re.sub(r"\.jsonl$", "", transcript_path)) / "subagents",
        state_dir=session_state_dir(payload.get("session_id")))
    event = payload.get("hook_event_name")
    if event == "UserPromptSubmit":
        return prompt_output(session, now)
    if event == "PostToolUse":
        return tool_output(session, now)
    return None


def run_hook():
    try:
        output = hook_output(json.loads(sys.stdin.read()), current_time())
    except Exception as error:
        print(f"stale subagent check skipped: {error}", file=sys.stderr)
        return 0
    if output:
        print(output)
    return 0


def record_process_start(payload, now):
    """Compaction re-fires SessionStart inside the same process,
    whose subagents are still alive, so it keeps the time the
    process really started."""
    if not isinstance(payload, dict) or payload.get("source") == "compact":
        return
    state_dir = session_state_dir(payload.get("session_id"))
    if state_dir is not None:
        write_stamp(state_dir / PROCESS_START_FILE, now)


def run_session_start():
    try:
        record_process_start(json.loads(sys.stdin.read()), current_time())
    except Exception as error:
        print(f"stale subagent session start skipped: {error}", file=sys.stderr)
    return 0


def watch_report(session):
    live = live_agents(session.subagents_dir, process_start(session.state_dir),
                       session.state_dir)
    fresh = unreported(session.state_dir, find_breaches(live, current_time()))
    if fresh:
        mark_reported(session.state_dir, shown_breaches(fresh))
        lines = report_lines(fresh)
        lines.append("Re-arm the watcher as a Bash command with run_in_background: "
                     f"true: {watch_command(session)}")
        return "\n".join(lines)
    if not live:
        return NO_UNFINISHED_LINE
    return None


def run_watch(subagents_dir, session_id):
    state_dir = session_state_dir(session_id)
    if state_dir is None:
        print(f"--session-id {session_id!r} names no usable state folder", file=sys.stderr)
        return 2
    session = Session(session_id, subagents_dir, state_dir)
    state_dir.mkdir(parents=True, exist_ok=True)
    pidfile(state_dir).write_text(str(os.getpid()))
    poll_seconds = float(os.environ.get(POLL_SECONDS_VARIABLE, DEFAULT_POLL_SECONDS))
    try:
        report = watch_report(session)
        while report is None:
            time.sleep(poll_seconds)
            report = watch_report(session)
    finally:
        pidfile(state_dir).unlink(missing_ok=True)
    print(report)
    return 0


def parse_arguments():
    parser = argparse.ArgumentParser(
        description="Report stuck or long-running subagents of one session.")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--hook", action="store_true",
                      help="read a hook payload on stdin (UserPromptSubmit, PostToolUse)")
    mode.add_argument("--session-start", action="store_true",
                      help="read a SessionStart payload on stdin and record the process start")
    mode.add_argument("--watch", action="store_true",
                      help="poll until a new breach appears or no subagent is left running")
    parser.add_argument("--subagents-dir", type=Path, help="--watch: the session's subagents folder")
    parser.add_argument("--session-id", help="--watch: the session id keying the dedupe state")
    arguments = parser.parse_args()
    if arguments.watch and not (arguments.subagents_dir and arguments.session_id):
        parser.error("--watch needs --subagents-dir and --session-id")
    return arguments


def main():
    arguments = parse_arguments()
    if arguments.hook:
        return run_hook()
    if arguments.session_start:
        return run_session_start()
    return run_watch(arguments.subagents_dir, arguments.session_id)


if __name__ == "__main__":
    sys.exit(main())

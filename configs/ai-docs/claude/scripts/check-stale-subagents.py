#!/usr/bin/env python3
# check-stale-subagents.py - Report subagents that stopped
# writing their transcript, or ran past the 32-minute limit.
#
# Usage: check-stale-subagents.py --hook < hook-payload.json
#   check-stale-subagents.py --watch --subagents-dir <dir>
#     --session-id <id>
#   check-stale-subagents.py --help
#
# stdin: --hook only - a UserPromptSubmit/PostToolUse payload.
#
# stdout: --hook - breach lines (UserPromptSubmit) or
#   hookSpecificOutput JSON (PostToolUse), else nothing;
#   --watch - new breaches plus the re-arm command, or
#   "no unfinished subagents left".
#
# exit: 0 always for --hook, so an error never fails the
#   turn (it goes to stderr); --watch 0 on report, 2 on bad
#   arguments.

import argparse
import json
import os
import re
import shlex
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import NamedTuple

STUCK_AFTER = timedelta(minutes=16)
LONG_AFTER = timedelta(minutes=32)
DEFAULT_POLL_SECONDS = 60
INTERRUPT_TEXT = "[Request interrupted by user]"
NO_UNFINISHED_LINE = "no unfinished subagents left"
DEFAULT_STATE_ROOT = Path.home() / ".claude/state/stale-subagents"
UTC_TIME_FORMAT = "%Y-%m-%dT%H:%M:%SZ"
TAIL_CHUNK_BYTES = 64 * 1024
FIRST_LINES_SCANNED = 20

# Only tests set these three, to pin the clock, the state folder
# and the watch period.
NOW_VARIABLE = "STALE_SUBAGENTS_NOW"
STATE_DIR_VARIABLE = "STALE_SUBAGENTS_STATE_DIR"
POLL_SECONDS_VARIABLE = "STALE_SUBAGENTS_POLL_SECONDS"


class Agent(NamedTuple):
    agent_id: str
    meta: dict
    transcript: Path


def current_time():
    pinned = os.environ.get(NOW_VARIABLE)
    if pinned is None:
        return datetime.now(timezone.utc)
    return datetime.strptime(pinned, UTC_TIME_FORMAT).replace(tzinfo=timezone.utc)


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


def read_agents(subagents_dir):
    """Every subagent with a readable meta and transcript."""
    agents = {}
    for meta_path in subagents_dir.glob("agent-*.meta.json"):
        agent_id = meta_path.name[len("agent-"):-len(".meta.json")]
        transcript = subagents_dir / f"agent-{agent_id}.jsonl"
        meta = read_meta(meta_path)
        if meta is not None and transcript.is_file():
            agents[agent_id] = Agent(agent_id, meta, transcript)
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
    return any(isinstance(part, dict) and part.get("text") == INTERRUPT_TEXT
               for part in content)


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


def whole_minutes(duration):
    return int(duration.total_seconds() // 60)


def classify(idle, runtime):
    if idle >= STUCK_AFTER:
        return "stuck"
    if runtime >= LONG_AFTER:
        return "long"
    return None


def find_breaches(subagents_dir, now):
    if not subagents_dir.is_dir():
        return []
    agents = read_agents(subagents_dir)
    children = children_by_parent(agents)
    breaches = []
    for agent in agents.values():
        if agent.meta.get("finished"):
            continue
        idle = max(now - latest_write(agent.agent_id, agents, children), timedelta(0))
        started = first_timestamp(agent.transcript) or now
        runtime = max(now - started, timedelta(0))
        kind = classify(idle, runtime)
        if kind is None or is_interrupted(agent):
            continue
        breaches.append({
            "agent_id": agent.agent_id, "agentType": agent.meta.get("agentType"),
            "description": agent.meta.get("description"), "kind": kind,
            "idle_min": whole_minutes(idle), "runtime_min": whole_minutes(runtime)})
    return breaches


def has_running_agents(subagents_dir):
    agents = read_agents(subagents_dir) if subagents_dir.is_dir() else {}
    return any(not agent.meta.get("finished") and not is_interrupted(agent)
               for agent in agents.values())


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


def load_reported(session_dir):
    try:
        return set(json.loads((session_dir / "reported.json").read_text()))
    except (OSError, ValueError, TypeError):
        return set()


def save_reported(session_dir, reported):
    session_dir.mkdir(parents=True, exist_ok=True)
    staging = session_dir / "reported.json.tmp"
    staging.write_text(json.dumps(sorted(reported)))
    os.replace(staging, session_dir / "reported.json")


def take_new_breaches(session_dir, breaches):
    """Breaches new to this session, now marked reported."""
    reported = load_reported(session_dir)
    fresh = [breach for breach in breaches if breach_key(breach) not in reported]
    if fresh:
        save_reported(session_dir, reported | {breach_key(b) for b in fresh})
    return fresh


def pidfile(session_dir):
    return session_dir / "watcher.pid"


def is_watcher_alive(session_dir):
    try:
        pid = int(pidfile(session_dir).read_text().strip())
        os.kill(pid, 0)
    except (OSError, ValueError):
        return False
    return True


def watch_command(subagents_dir, session_id):
    script = os.path.abspath(__file__)
    return (f"python3 {shlex.quote(script)} --watch --subagents-dir "
            f"{shlex.quote(str(subagents_dir))} --session-id {shlex.quote(session_id)}")


def arm_instruction(subagents_dir, session_id):
    return ("No stale-subagent watcher runs for this session. Start it NOW as a "
            "Bash command with run_in_background: true, so its exit wakes you when "
            "a subagent goes stuck or long-running: "
            f"{watch_command(subagents_dir, session_id)}")


def is_background_dispatch(payload):
    tool_input = payload.get("tool_input") or {}
    return payload.get("tool_name") == "Agent" and tool_input.get("run_in_background") is True


def prompt_output(subagents_dir, session_dir, now):
    breaches = find_breaches(subagents_dir, now)
    if not breaches:
        return None
    if session_dir is not None:
        take_new_breaches(session_dir, breaches)
    return "\n".join(describe(breach) for breach in breaches)


def tool_output(payload, subagents_dir, session_dir, now):
    if session_dir is None:
        return None
    lines = [describe(b) for b in take_new_breaches(session_dir, find_breaches(subagents_dir, now))]
    if is_background_dispatch(payload) and not is_watcher_alive(session_dir):
        lines.append(arm_instruction(subagents_dir, str(payload.get("session_id"))))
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
    subagents_dir = Path(re.sub(r"\.jsonl$", "", transcript_path)) / "subagents"
    session_dir = session_state_dir(payload.get("session_id"))
    event = payload.get("hook_event_name")
    if event == "UserPromptSubmit":
        return prompt_output(subagents_dir, session_dir, now)
    if event == "PostToolUse":
        return tool_output(payload, subagents_dir, session_dir, now)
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


def watch_report(subagents_dir, session_id, session_dir):
    fresh = take_new_breaches(session_dir, find_breaches(subagents_dir, current_time()))
    if fresh:
        lines = [describe(breach) for breach in fresh]
        lines.append("Re-arm the watcher as a Bash command with run_in_background: "
                     f"true: {watch_command(subagents_dir, session_id)}")
        return "\n".join(lines)
    if not has_running_agents(subagents_dir):
        return NO_UNFINISHED_LINE
    return None


def run_watch(subagents_dir, session_id):
    session_dir = session_state_dir(session_id)
    if session_dir is None:
        print(f"--session-id {session_id!r} names no usable state folder", file=sys.stderr)
        return 2
    session_dir.mkdir(parents=True, exist_ok=True)
    pidfile(session_dir).write_text(str(os.getpid()))
    poll_seconds = float(os.environ.get(POLL_SECONDS_VARIABLE, DEFAULT_POLL_SECONDS))
    try:
        report = watch_report(subagents_dir, session_id, session_dir)
        while report is None:
            time.sleep(poll_seconds)
            report = watch_report(subagents_dir, session_id, session_dir)
    finally:
        pidfile(session_dir).unlink(missing_ok=True)
    print(report)
    return 0


def parse_arguments():
    parser = argparse.ArgumentParser(
        description="Report stuck or long-running subagents of one session.")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--hook", action="store_true",
                      help="read a hook payload on stdin (UserPromptSubmit, PostToolUse)")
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
    return run_watch(arguments.subagents_dir, arguments.session_id)


if __name__ == "__main__":
    sys.exit(main())

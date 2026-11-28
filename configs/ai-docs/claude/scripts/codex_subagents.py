"""Count a Codex session's running subagent threads from the
rollout files Codex writes under ~/.codex/sessions.

Codex writes one rollout per thread, named
sessions/YYYY/MM/DD/rollout-<timestamp>-<thread id>.jsonl, in
local-time day folders. A subagent's first line is its
session_meta, whose payload.source.subagent.thread_spawn names
the parent thread.

The status-line server calls this inside a 0.7 s widget budget,
so it reads only each rollout's first line and the tail window,
never a whole file.
"""
import json
import os
import re
from datetime import date, datetime, timedelta

THREAD_ID_PATTERN = re.compile(r"[0-9a-fA-F-]+")

# A real session_meta line inlines the base instructions, about
# 28 KB; a first line past this cap is no rollout this reads.
FIRST_LINE_MAX_BYTES = 1024 * 1024

# Codex closes a turn with one small event_msg line, so the last
# turn event sits well inside this window of the file's end.
TAIL_WINDOW_BYTES = 64 * 1024

# The turn events real rollouts carry: across the 219 rollouts
# written 2026-11-20..28, 461 task_started, 403 task_complete
# and 53 turn_aborted, and no other turn-ending event type.
TURN_START_EVENT = "task_started"
TURN_END_EVENTS = frozenset({"task_complete", "turn_aborted"})
TURN_EVENTS = TURN_END_EVENTS | {TURN_START_EVENT}
EVENT_RECORD_MARK = b'"event_msg"'


def find_thread_rollout(sessions_root, thread_id):
    """The thread's rollout path, or None when none holds it."""
    if not THREAD_ID_PATTERN.fullmatch(thread_id):
        return None
    pattern = f"*/*/*/rollout-*-{thread_id}.jsonl"
    rollout_paths = sorted(sessions_root.glob(pattern))
    return rollout_paths[0] if rollout_paths else None


def read_first_record(rollout_path):
    """The rollout's first JSON record, or None without one."""
    with rollout_path.open("rb") as rollout:
        line = rollout.readline(FIRST_LINE_MAX_BYTES)
    try:
        record = json.loads(line)
    except ValueError:
        return None
    return record if isinstance(record, dict) else None


def read_start_epoch(rollout_path):
    """Epoch of the rollout's first line, or None without a
    usable timestamp."""
    record = read_first_record(rollout_path)
    if record is None:
        return None
    try:
        return datetime.fromisoformat(record["timestamp"]).timestamp()
    except (ValueError, KeyError, TypeError):
        return None


def read_parent_thread_id(first_record):
    """The thread that spawned this one, or None for a thread a
    person started."""
    source = first_record.get("payload", {}).get("source")
    if not isinstance(source, dict):
        return None
    thread_spawn = source.get("subagent", {}).get("thread_spawn", {})
    return thread_spawn.get("parent_thread_id")


def read_turn_event(line):
    """The line's turn event type, or None for other lines."""
    if EVENT_RECORD_MARK not in line:
        return None
    try:
        event_type = json.loads(line)["payload"]["type"]
    except (ValueError, KeyError, TypeError):
        return None
    return event_type if event_type in TURN_EVENTS else None


def read_tail_lines(rollout_path):
    """The whole lines inside the file's tail window.

    The window's first line may be cut off and a final line with
    no newline is still being written, so both are left out.
    """
    with rollout_path.open("rb") as rollout:
        size = rollout.seek(0, os.SEEK_END)
        window_start = max(0, size - TAIL_WINDOW_BYTES)
        rollout.seek(window_start)
        window = rollout.read()
    whole_lines = window.split(b"\n")[:-1]
    return whole_lines[1:] if window_start > 0 else whole_lines


def is_turn_running(rollout_path):
    """True unless the latest turn event ended the turn; a
    thread with no turn event yet has just started."""
    for line in reversed(read_tail_lines(rollout_path)):
        event_type = read_turn_event(line)
        if event_type is not None:
            return event_type == TURN_START_EVENT
    return True


def is_running_child(rollout_path, parent_thread_id):
    try:
        first_record = read_first_record(rollout_path)
        is_child = first_record is not None and (
            read_parent_thread_id(first_record) == parent_thread_id)
        return is_child and is_turn_running(rollout_path)
    except FileNotFoundError:
        return False


def read_folder_day(rollout_path):
    day_dir = rollout_path.parent
    month_dir = day_dir.parent
    return date(int(month_dir.parent.name), int(month_dir.name), int(day_dir.name))


def list_day_folders(parent_rollout, now_epoch):
    """The parent's day folder and each later one to today."""
    sessions_root = parent_rollout.parent.parent.parent.parent
    first_day = read_folder_day(parent_rollout)
    last_day = max(first_day, datetime.fromtimestamp(now_epoch).date())
    day_count = (last_day - first_day).days + 1
    days = [first_day + timedelta(days=offset) for offset in range(day_count)]
    return [sessions_root / f"{day:%Y}" / f"{day:%m}" / f"{day:%d}" for day in days]


def list_candidate_rollouts(parent_rollout, start_epoch, now_epoch):
    """Rollouts written since the parent began, in its folders.

    A child's rollout is created after its parent's, so older
    folders, and files last written before the parent began,
    cannot hold one.
    """
    candidates = []
    for day_dir in list_day_folders(parent_rollout, now_epoch):
        for path in day_dir.glob("rollout-*.jsonl"):
            if path != parent_rollout and is_written_since(path, start_epoch):
                candidates.append(path)
    return candidates


def is_written_since(rollout_path, start_epoch):
    # Archiving a thread moves its rollout out of sessions/, so
    # a file listed a moment ago may be gone.
    try:
        return rollout_path.stat().st_mtime >= start_epoch
    except FileNotFoundError:
        return False


def count_running_children(*, sessions_root, parent_thread_id, now_epoch):
    """How many subagents of the thread are mid-turn, or None
    when no rollout holds the thread or its start time."""
    parent_rollout = find_thread_rollout(sessions_root, parent_thread_id)
    if parent_rollout is None:
        return None
    try:
        start_epoch = read_start_epoch(parent_rollout)
    except FileNotFoundError:
        return None
    if start_epoch is None:
        return None
    candidates = list_candidate_rollouts(parent_rollout, start_epoch, now_epoch)
    return sum(1 for path in candidates if is_running_child(path, parent_thread_id))

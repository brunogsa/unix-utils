"""Read a Codex session's subagent activity and usage from the
rollout files Codex writes under ~/.codex/sessions.

Codex writes one rollout per thread, named
sessions/YYYY/MM/DD/rollout-<timestamp>-<thread id>.jsonl, in
local-time day folders. A subagent's first line is its
session_meta, whose payload.source.subagent.thread_spawn names
the parent thread.

The status-line server calls this inside a 0.7 s widget budget,
so activity reads the first line and a tail window, and usage
resumes at the last complete line scanned.
"""
import json
import os
import re
import threading
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from functools import lru_cache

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
    return parse_timestamp_epoch(record.get("timestamp")) if record is not None else None


def parse_timestamp_epoch(timestamp):
    try:
        return datetime.fromisoformat(timestamp).timestamp()
    except (ValueError, TypeError, OverflowError, OSError):
        return None


def read_thread_spawn(first_record):
    payload = first_record.get("payload")
    source = payload.get("source") if isinstance(payload, dict) else None
    subagent = source.get("subagent") if isinstance(source, dict) else None
    thread_spawn = subagent.get("thread_spawn") if isinstance(subagent, dict) else None
    return thread_spawn if isinstance(thread_spawn, dict) else {}


def read_agent_nickname(payload, *, thread_spawn):
    for nickname in (payload.get("agent_nickname"), thread_spawn.get("agent_nickname")):
        if isinstance(nickname, str) and nickname.strip():
            return " ".join(nickname.split())
    return None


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


def read_running_child(rollout_path, *, parent_thread_id):
    try:
        first_record = read_first_record(rollout_path)
        if first_record is None:
            return None
        thread_spawn = read_thread_spawn(first_record)
        if thread_spawn.get("parent_thread_id") != parent_thread_id:
            return None
        if not is_turn_running(rollout_path):
            return None
    except FileNotFoundError:
        return None
    payload = first_record["payload"]
    created = parse_timestamp_epoch(payload.get("timestamp"))
    if created is None:
        created = parse_timestamp_epoch(first_record.get("timestamp"))
    nickname = read_agent_nickname(payload, thread_spawn=thread_spawn)
    return created, nickname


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


def candidate_rollouts_for_thread(*, sessions_root, parent_thread_id, now_epoch):
    """Return None if the parent's start time is unavailable."""
    parent_rollout = find_thread_rollout(sessions_root, parent_thread_id)
    if parent_rollout is None:
        return None
    try:
        start_epoch = read_start_epoch(parent_rollout)
    except FileNotFoundError:
        return None
    if start_epoch is None:
        return None
    return list_candidate_rollouts(parent_rollout, start_epoch, now_epoch)


def running_child_nicknames(*, sessions_root, parent_thread_id, now_epoch):
    """Give each running direct child a slot, oldest first.

    A slot is None when Codex recorded no nickname. The list
    is None when the parent rollout or its start time is
    unavailable.
    """
    candidates = candidate_rollouts_for_thread(
        sessions_root=sessions_root, parent_thread_id=parent_thread_id, now_epoch=now_epoch,
    )
    if candidates is None:
        return None
    running = []
    for path in candidates:
        child = read_running_child(path, parent_thread_id=parent_thread_id)
        if child is not None:
            created, nickname = child
            sort_epoch = created if created is not None else float("inf")
            running.append((sort_epoch, path, nickname))
    return [nickname for _, _, nickname in sorted(running)]


def descendant_rollouts(candidates, *, parent_thread_id):
    children = defaultdict(list)
    for path in candidates:
        try:
            metadata = read_first_record(path)
            if metadata is None:
                continue
            parent_id = read_thread_spawn(metadata).get("parent_thread_id")
            if isinstance(parent_id, str):
                children[parent_id].append((path, metadata["payload"]))
        except (OSError, AttributeError, KeyError):
            continue

    remaining = [parent_thread_id]
    seen = {parent_thread_id}
    while remaining:
        for path, metadata in children[remaining.pop()]:
            thread_id = metadata.get("id")
            if isinstance(thread_id, str) and thread_id not in seen:
                seen.add(thread_id)
                remaining.append(thread_id)
                yield path, metadata


@dataclass
class RolloutUsage:
    offset: int = 0
    ordinal: int = 0
    model: str | None = None
    last_total: dict | None = None
    is_partial: bool = False
    token_counts_by_model: dict = field(default_factory=dict)

    def add_token_usage(self, info):
        if not isinstance(info, dict):
            return
        total = info.get("total_token_usage")
        if total is not None and total == self.last_total:
            return
        last = info["last_token_usage"]
        input_tokens = last["input_tokens"]
        cached_tokens = last["cached_input_tokens"]
        output_tokens = last["output_tokens"]
        old_input, old_cached, old_output = self.token_counts_by_model.get(self.model, (0, 0, 0))
        self.token_counts_by_model[self.model] = (
            old_input + input_tokens, old_cached + cached_tokens, old_output + output_tokens,
        )
        self.last_total = total

    def read_record(self, line):
        if b'"turn_context"' not in line and b'"token_count"' not in line:
            return
        record = json.loads(line)
        payload = record["payload"]
        if record["type"] == "turn_context":
            self.model = payload.get("model")
        elif record["type"] == "event_msg" and payload.get("type") == "token_count":
            self.add_token_usage(payload.get("info"))

    def read_appended_records(self, stream, *, start_ordinal):
        stream.seek(self.offset)
        while (line := stream.readline()).endswith(b"\n"):
            if self.ordinal >= start_ordinal:
                try:
                    self.read_record(line)
                except (AttributeError, KeyError, TypeError, ValueError):
                    self.is_partial = True
            self.ordinal += 1
            self.offset += len(line)


@lru_cache(maxsize=128)
def cached_rollout_usage(path, device, inode):
    return RolloutUsage()


USAGE_LOCK = threading.Lock()


def read_rollout_usage(path, *, start_ordinal):
    with path.open("rb") as stream:
        file = os.fstat(stream.fileno())
        usage = cached_rollout_usage(path, file.st_dev, file.st_ino)
        if file.st_size < usage.offset:
            cached_rollout_usage.cache_clear()
            usage = cached_rollout_usage(path, file.st_dev, file.st_ino)
        usage.read_appended_records(stream, start_ordinal=start_ordinal)
        counts = list(usage.token_counts_by_model.items())
        if usage.is_partial:
            counts.append(None)
        return counts


def descendant_token_counts(*, sessions_root, parent_thread_id, now_epoch):
    """Yield None for each rollout with missing usage."""
    candidates = candidate_rollouts_for_thread(
        sessions_root=sessions_root, parent_thread_id=parent_thread_id, now_epoch=now_epoch,
    )
    if candidates is None:
        return
    for path, metadata in descendant_rollouts(candidates, parent_thread_id=parent_thread_id):
        if not USAGE_LOCK.acquire(blocking=False):
            yield None
            continue
        try:
            # Codex writes copied history before this zero-based
            # rollout ordinal.
            start_ordinal = metadata.get("subagent_history_start_ordinal", 1)
            counts = read_rollout_usage(path, start_ordinal=start_ordinal)
        except (OSError, KeyError, TypeError, ValueError):
            counts = [None]
        finally:
            USAGE_LOCK.release()
        yield from counts

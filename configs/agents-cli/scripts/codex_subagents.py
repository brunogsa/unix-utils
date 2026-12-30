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
from functools import cached_property, lru_cache
from pathlib import Path

from codex_pricing import pricing_day, response_cost

THREAD_ID_PATTERN = re.compile(r"[0-9a-fA-F-]+")

# A real session_meta line inlines the base instructions, about
# 28 KB; a first line past this cap is no rollout this reads.
FIRST_LINE_MAX_BYTES = 1024 * 1024

# Codex closes a turn with one small event_msg line, so the last
# turn event sits well inside this window of the file's end.
TAIL_WINDOW_BYTES = 64 * 1024
PLAN_BLOCK_BYTES = 64 * 1024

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


@dataclass(frozen=True)
class RolloutMetadata:
    start_epoch: float | None
    created_epoch: float | None
    thread_id: str | None
    parent_thread_id: str | None
    agent_role: str | None
    history_start_ordinal: int | float | None


def rollout_revision(file):
    return (file.st_dev, file.st_ino, file.st_size, file.st_mtime_ns, file.st_ctime_ns)


def plan_type_from_record(line):
    if b'"plan_type"' not in line:
        return None
    try:
        record = json.loads(line)
        payload = record["payload"]
        if record["type"] != "event_msg" or payload["type"] != "token_count":
            return None
        plan_type = payload["rate_limits"]["plan_type"]
    except (KeyError, TypeError, ValueError):
        return None
    return plan_type if isinstance(plan_type, str) and plan_type else None


def latest_complete_lines(stream):
    size = stream.seek(0, os.SEEK_END)
    fragments = None
    while size:
        length = min(size, PLAN_BLOCK_BYTES)
        size -= length
        stream.seek(size)
        lines = stream.read(length).split(b"\n")
        for line in reversed(lines[1:]):
            if fragments is not None:
                fragments.append(line)
                yield b"".join(reversed(fragments))
            fragments = []
        if fragments is not None:
            fragments.append(lines[0])
    if fragments:
        yield b"".join(reversed(fragments))


@lru_cache(maxsize=16)
def cached_rollout_plan(path, *, revision):
    with path.open("rb") as stream:
        for line in latest_complete_lines(stream):
            plan = plan_type_from_record(line)
            if plan is not None:
                return plan
    return None


def read_rollout_metadata(rollout_path):
    return cached_rollout_metadata(rollout_path, revision=rollout_revision(rollout_path.stat()))


@lru_cache(maxsize=1)
def cached_rollout_metadata(rollout_path, *, revision):
    return load_rollout_metadata(rollout_path)


def load_rollout_metadata(rollout_path):
    with rollout_path.open("rb") as rollout:
        line = rollout.readline(FIRST_LINE_MAX_BYTES)
    try:
        record = json.loads(line)
    except ValueError:
        return None
    return parse_rollout_metadata(record) if isinstance(record, dict) else None


def read_start_epoch(rollout_path):
    """Epoch of the rollout's first line, or None without a
    usable timestamp."""
    metadata = read_rollout_metadata(rollout_path)
    return metadata.start_epoch if metadata is not None else None


def parse_timestamp_epoch(timestamp):
    try:
        return datetime.fromisoformat(timestamp).timestamp()
    except (ValueError, TypeError, OverflowError, OSError):
        return None


def read_thread_spawn(payload):
    source = payload.get("source")
    subagent = source.get("subagent") if isinstance(source, dict) else None
    thread_spawn = subagent.get("thread_spawn") if isinstance(subagent, dict) else None
    return thread_spawn if isinstance(thread_spawn, dict) else {}


def read_agent_role(payload, *, thread_spawn):
    for role in (payload.get("agent_role"), thread_spawn.get("agent_role")):
        if isinstance(role, str) and role.strip():
            return " ".join(role.split())
    return None


def parse_rollout_metadata(record):
    started = parse_timestamp_epoch(record.get("timestamp"))
    payload = record.get("payload")
    if not isinstance(payload, dict):
        payload = {}
    thread_spawn = read_thread_spawn(payload)
    created = parse_timestamp_epoch(payload.get("timestamp"))
    thread_id = payload.get("id")
    parent_id = thread_spawn.get("parent_thread_id")
    ordinal = payload.get("subagent_history_start_ordinal", 1)
    return RolloutMetadata(
        start_epoch=started,
        created_epoch=created if created is not None else started,
        thread_id=thread_id if isinstance(thread_id, str) else None,
        parent_thread_id=parent_id if isinstance(parent_id, str) else None,
        agent_role=read_agent_role(payload, thread_spawn=thread_spawn),
        history_start_ordinal=ordinal if isinstance(ordinal, (int, float)) else None,
    )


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


def read_running_child(entry, *, parent_thread_id):
    metadata = entry.metadata
    if metadata is None or metadata.parent_thread_id != parent_thread_id:
        return None
    try:
        if not entry.is_running:
            return None
    except FileNotFoundError:
        return None
    return metadata.created_epoch, metadata.agent_role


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


def list_candidate_rollouts(parent_rollout, *, now_epoch, start_epoch):
    """Rollouts written since the parent began, in its folders.

    A child's rollout is created after its parent's, so older
    folders, and files last written before the parent began,
    cannot hold one.
    """
    paths = (
        path for day_dir in list_day_folders(parent_rollout, now_epoch)
        for path in day_dir.glob("rollout-*.jsonl") if path != parent_rollout
    )
    return rollout_index(parent_rollout).refresh(paths, start_epoch=start_epoch)


@dataclass
class RolloutEntry:
    path: Path
    revision: tuple
    metadata: RolloutMetadata | None

    @cached_property
    def is_running(self):
        return is_turn_running(self.path)

    @cached_property
    def cost(self):
        if self.metadata is None or self.metadata.history_start_ordinal is None:
            return UNKNOWN_COST
        return cached_rollout_cost(
            self.path, revision=self.revision, start_ordinal=self.metadata.history_start_ordinal,
            usage_cache=cached_rollout_usage,
        )


def candidate_metadata(path, *, start_epoch, previous):
    # Archiving a thread moves its rollout out of sessions/, so
    # a file listed a moment ago may be gone.
    try:
        file = path.stat()
        if file.st_mtime < start_epoch:
            return None
        revision = rollout_revision(file)
        if previous is not None and previous.revision == revision:
            return previous
        return RolloutEntry(path, revision, load_rollout_metadata(path))
    except OSError:
        return None


@dataclass
class RolloutIndex:
    entries: dict = field(default_factory=dict)
    lock: threading.Lock = field(default_factory=threading.Lock)

    def refresh(self, paths, *, start_epoch):
        with self.lock:
            current = {}
            for path in paths:
                entry = candidate_metadata(path, start_epoch=start_epoch, previous=self.entries.get(path))
                if entry is not None:
                    current[path] = entry
            self.entries = current
            return current.copy()


@lru_cache(maxsize=2)
def rollout_index(folder_or_parent):
    return RolloutIndex()


def candidate_rollouts_for_thread(*, sessions_root, parent_thread_id, now_epoch, archive=None):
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
    entries = list_candidate_rollouts(parent_rollout, start_epoch=start_epoch, now_epoch=now_epoch)
    if archive is not None:
        archived = rollout_index(archive).refresh(archive.glob("rollout-*.jsonl"), start_epoch=start_epoch)
        entries.update(archived)
    return entries


def running_child_roles(*, sessions_root, parent_thread_id, now_epoch):
    """List running direct child roles, oldest first.

    An entry is None if Codex recorded no role. The list is
    None if the parent rollout or its start time is missing.
    """
    candidates = candidate_rollouts_for_thread(
        sessions_root=sessions_root, parent_thread_id=parent_thread_id, now_epoch=now_epoch,
    )
    if candidates is None:
        return None
    running = []
    for path, entry in candidates.items():
        child = read_running_child(entry, parent_thread_id=parent_thread_id)
        if child is not None:
            created, role = child
            sort_epoch = created if created is not None else float("inf")
            running.append((sort_epoch, path, role))
    return [role for _, _, role in sorted(running)]


def descendant_rollouts(candidates, *, parent_thread_id):
    records = {}
    for path in candidates:
        try:
            records[path] = read_rollout_metadata(path)
        except OSError:
            continue
    yield from descendants_by_metadata(records, parent_thread_id=parent_thread_id)


def descendants_by_metadata(records, *, parent_thread_id):
    children = defaultdict(list)
    for path, metadata in records.items():
        if metadata is not None and metadata.parent_thread_id is not None:
            children[metadata.parent_thread_id].append((path, metadata))

    remaining = [parent_thread_id]
    seen = {parent_thread_id}
    while remaining:
        for path, metadata in children[remaining.pop()]:
            thread_id = metadata.thread_id
            if thread_id is not None and thread_id not in seen:
                seen.add(thread_id)
                remaining.append(thread_id)
                yield path, metadata


THREAD_SETTINGS_EVENT = "thread_settings_applied"
TOKEN_COUNT_EVENT = "token_count"
TURN_CONTEXT_RECORD = "turn_context"
RESPONSE_USAGE_RECORD = "token_usage_record"
USAGE_RECORD_MARKS = tuple(
    json.dumps(kind).encode()
    for kind in (THREAD_SETTINGS_EVENT, TOKEN_COUNT_EVENT, TURN_CONTEXT_RECORD, RESPONSE_USAGE_RECORD)
)
PRICING_FIELDS = ("model", "service_tier", "prompt_cache_retention")
UNKNOWN_COST = (0.0, True, False)


@dataclass
class PriceTotal:
    usd: float = 0.0
    is_partial: bool = False
    has_usage: bool = False

    def add(self, usd):
        self.has_usage = True
        if usd is None:
            self.is_partial = True
        else:
            self.usd += usd


@dataclass
class TurnCost:
    responses: PriceTotal = field(default_factory=PriceTotal)
    legacy: PriceTotal = field(default_factory=PriceTotal)

    def total(self):
        # Rollouts can contain both response records and their
        # legacy token count events.
        return self.responses if self.responses.has_usage else self.legacy


@dataclass
class TurnPricing:
    explicit: dict
    settings: dict

    def context(self):
        return self.settings | self.explicit


def recorded_pricing_fields(payload):
    return {key: payload[key] for key in PRICING_FIELDS if payload.get(key) is not None}


def price_recorded_tokens(tokens, *, context, timestamp):
    if not isinstance(tokens, dict):
        return None
    pricing_tokens = {
        "input_tokens": tokens.get("input_tokens"),
        "cached_input_tokens": tokens.get("cached_input_tokens", 0),
        "cache_write_input_tokens": tokens.get("cache_write_input_tokens", 0),
        "output_tokens": tokens.get("output_tokens"),
    }
    if any(type(count) is not int or count < 0 for count in pricing_tokens.values()):
        return None
    epoch = parse_timestamp_epoch(timestamp)
    return response_cost(
        model=context.get("model"), tier=context.get("service_tier"),
        cache_ttl=context.get("prompt_cache_retention"), tokens=pricing_tokens,
        day=pricing_day(epoch) if epoch is not None else None,
    )


@dataclass
class RolloutUsage:
    offset: int = 0
    ordinal: int = 0
    current_turn: str | None = None
    last_legacy_total: dict | None = None
    has_invalid_records: bool = False
    thread_settings: dict = field(default_factory=dict)
    contexts: dict = field(default_factory=dict)
    response_ids: set = field(default_factory=set)
    costs: dict = field(default_factory=lambda: defaultdict(TurnCost))

    def pricing_context(self, turn):
        context = self.contexts.get(turn)
        return self.thread_settings if context is None else context.context()

    def add_legacy_usage(self, info, *, timestamp):
        if info is None:
            return
        total = info.get("total_token_usage")
        if total is not None and total == self.last_legacy_total:
            return
        self.last_legacy_total = total
        context = self.pricing_context(self.current_turn)
        usd = price_recorded_tokens(info.get("last_token_usage"), context=context, timestamp=timestamp)
        self.costs[self.current_turn].legacy.add(usd)

    def add_response_usage(self, payload, *, timestamp):
        response_id = payload["response_id"]
        if not isinstance(response_id, str) or not response_id:
            raise ValueError("response usage is missing its response ID")
        if response_id in self.response_ids:
            return
        self.response_ids.add(response_id)
        turn = payload.get("turn_id") or self.current_turn
        context = self.pricing_context(turn)
        usd = price_recorded_tokens(payload.get("usage"), context=context, timestamp=timestamp)
        self.costs[turn].responses.add(usd)

    def save_turn_context(self, payload):
        self.current_turn = payload.get("turn_id")
        self.contexts[self.current_turn] = TurnPricing(
            explicit=recorded_pricing_fields(payload), settings=self.thread_settings,
        )

    def save_thread_settings(self, payload):
        self.thread_settings = recorded_pricing_fields(payload["thread_settings"])
        current = self.contexts.get(self.current_turn)

        # Codex may write initial thread settings after the
        # first turn context.
        if current is not None and self.current_turn not in self.costs:
            current.settings = self.thread_settings

    def read_record(self, line, *, start_ordinal):
        if not any(mark in line for mark in USAGE_RECORD_MARKS):
            return
        record = json.loads(line)
        if record.get("ordinal", self.ordinal) < start_ordinal:
            return
        payload = record["payload"]
        match record["type"]:
            case "turn_context":
                self.save_turn_context(payload)
            case "token_usage_record":
                self.add_response_usage(payload, timestamp=record.get("timestamp"))
            case "event_msg":
                self.read_usage_event(payload, timestamp=record.get("timestamp"))

    def read_usage_event(self, payload, *, timestamp):
        match payload.get("type"):
            case "thread_settings_applied":
                self.save_thread_settings(payload)
            case "token_count":
                self.add_legacy_usage(payload.get("info"), timestamp=timestamp)

    def read_appended_records(self, stream, *, start_ordinal):
        stream.seek(self.offset)
        while (line := stream.readline()).endswith(b"\n"):
            try:
                self.read_record(line, start_ordinal=start_ordinal)
            except (AttributeError, KeyError, TypeError, ValueError):
                self.has_invalid_records = True
            self.ordinal += 1
            self.offset += len(line)

    def total(self):
        turn_totals = [turn.total() for turn in self.costs.values()]
        return (
            sum(turn.usd for turn in turn_totals),
            self.has_invalid_records or any(turn.is_partial for turn in turn_totals),
            any(turn.has_usage for turn in turn_totals),
        )


APPEND_CHECK_BYTES = 4096


def preceding_bytes(stream, *, offset):
    length = min(offset, APPEND_CHECK_BYTES)
    stream.seek(offset - length)
    return stream.read(length)


@dataclass
class CachedRolloutUsage:
    usage: RolloutUsage = field(default_factory=RolloutUsage)
    lock: threading.Lock = field(default_factory=threading.Lock)
    size: int = 0
    previous_tail: bytes = b""

    def read_cost(self, stream, *, start_ordinal):
        with self.lock:
            size = os.fstat(stream.fileno()).st_size
            if size <= self.size or self.previous_tail != preceding_bytes(stream, offset=self.usage.offset):
                self.usage = RolloutUsage()
            self.usage.read_appended_records(stream, start_ordinal=start_ordinal)
            self.size = size
            self.previous_tail = preceding_bytes(stream, offset=self.usage.offset)
            return self.usage.total()


@lru_cache(maxsize=128)
def cached_rollout_usage(_cache_key):
    return CachedRolloutUsage()


@lru_cache(maxsize=1)
def cached_parent_usage(_cache_key):
    return CachedRolloutUsage()


def rollout_cost_for_revision(path, *, revision, start_ordinal, usage_cache):
    with path.open("rb") as stream:
        file = os.fstat(stream.fileno())
        cache_key = (path, file.st_dev, file.st_ino, start_ordinal)
        cached = usage_cache(cache_key)
        return cached.read_cost(stream, start_ordinal=start_ordinal)


cached_rollout_cost = lru_cache(maxsize=1024)(rollout_cost_for_revision)
cached_parent_cost = lru_cache(maxsize=1)(rollout_cost_for_revision)


def read_rollout_usage(path, *, start_ordinal, usage_cache=cached_rollout_usage):
    """Return the known USD estimate, whether it is partial, and
    whether usage was recorded."""
    if start_ordinal is None:
        return UNKNOWN_COST
    try:
        read_cost = cached_parent_cost if usage_cache is cached_parent_usage else cached_rollout_cost
        return read_cost(
            path, revision=rollout_revision(path.stat()), start_ordinal=start_ordinal, usage_cache=usage_cache,
        )
    except OSError:
        return UNKNOWN_COST


def descendant_costs(*, sessions_root, parent_thread_id, now_epoch):
    candidates = candidate_rollouts_for_thread(
        sessions_root=sessions_root, parent_thread_id=parent_thread_id, now_epoch=now_epoch,
        archive=sessions_root.parent / "archived_sessions",
    )
    if candidates is None:
        return
    records = {path: entry.metadata for path, entry in candidates.items()}
    for path, _ in descendants_by_metadata(records, parent_thread_id=parent_thread_id):
        try:
            cost = candidates[path].cost
        except OSError:
            cost = UNKNOWN_COST
        yield cost

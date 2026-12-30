"""Tests for codex_subagents.py: counting a Codex session's
running child threads from its rollout files."""
import importlib.util
import json
import os
import time
from datetime import datetime
from pathlib import Path

import pytest

SCRIPTS_DIR = Path(__file__).resolve().parent.parent
MODULE_PATH = SCRIPTS_DIR / "codex_subagents.py"
SERVER_PATH = SCRIPTS_DIR / "run-codex-statusline-server.py"

PARENT_THREAD_ID = "01a222f6-927f-7030-bddd-4547492571a3"
OTHER_PARENT_THREAD_ID = "01a21e98-f94e-7a00-8caf-30078f99753c"
PARENT_START_ISO = "2026-11-27T16:22:08.676Z"
PARENT_START_EPOCH = datetime.fromisoformat(PARENT_START_ISO).timestamp()
ONE_HOUR = 3600
ONE_DAY = 24 * ONE_HOUR
NOW = PARENT_START_EPOCH + ONE_HOUR
PARENT_DAY = ("2026", "11", "27")

# Codex's first line inlines the base instructions, about 28 KB
# in a real rollout.
REAL_FIRST_LINE_PADDING = "x" * 28_000


def load_module(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise ImportError(f"cannot load {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def session_meta(thread_id, parent_thread_id=None):
    payload = {"id": thread_id, "base_instructions": REAL_FIRST_LINE_PADDING}
    if parent_thread_id is not None:
        payload["source"] = {"subagent": {"thread_spawn": {
            "parent_thread_id": parent_thread_id,
            "depth": 1,
            "agent_role": "direct-coder",
        }}}
    else:
        payload["source"] = "cli"
    return {"timestamp": PARENT_START_ISO, "type": "session_meta", "payload": payload}


def event(event_type):
    return {"timestamp": PARENT_START_ISO, "type": "event_msg", "payload": {"type": event_type}}


TOKEN_USAGE_RECORD = {"timestamp": PARENT_START_ISO, "type": "token_usage_record", "payload": {}}


def write_rollout(sessions_root, thread_id, records, day=PARENT_DAY, raw_tail=""):
    """A rollout named the way Codex names it, under
    sessions/YYYY/MM/DD/, one JSON record per line."""
    day_dir = sessions_root.joinpath(*day)
    day_dir.mkdir(parents=True, exist_ok=True)
    year, month, date = day
    path = day_dir / f"rollout-{year}-{month}-{date}T13-22-08-{thread_id}.jsonl"
    lines = "".join(json.dumps(record) + "\n" for record in records)
    path.write_text(lines + raw_tail)
    return path


def child_thread_id(number):
    return f"01a222f6-ca22-7752-8c38-{number:012d}"


@pytest.fixture
def subagents(monkeypatch):
    monkeypatch.syspath_prepend(str(SCRIPTS_DIR))
    return load_module(MODULE_PATH, "codex_subagents")


@pytest.fixture
def sessions_root(tmp_path):
    root = tmp_path / "sessions"
    write_rollout(root, PARENT_THREAD_ID, [session_meta(PARENT_THREAD_ID), event("task_started")])
    return root


def count(subagents, sessions_root, now_epoch=NOW):
    running = subagents.running_child_roles(
        sessions_root=sessions_root,
        parent_thread_id=PARENT_THREAD_ID,
        now_epoch=now_epoch,
    )
    return len(running) if running is not None else None


@pytest.mark.parametrize(
    ("tail_records", "raw_tail", "expected_running"),
    [
        pytest.param([event("task_started"), event("token_count")], "", 1,
                     id="running while its last turn started and has not ended"),
        pytest.param([], "", 1,
                     id="running while it holds only its session_meta"),
        pytest.param([event("task_started"), event("task_complete")], "", 0,
                     id="finished once its turn completed"),
        pytest.param([event("task_started"), event("turn_aborted")], "", 0,
                     id="finished once its turn was aborted"),
        pytest.param([event("task_started"), event("task_complete"), event("item_completed"),
                      TOKEN_USAGE_RECORD], "", 0,
                     id="finished when records trail the completed turn"),
        pytest.param([event("task_complete"), event("task_started")], "", 1,
                     id="running again once a new turn started after a completed one"),
        pytest.param([event("task_started")], '{"type":"event_msg","payload":{"type":"task_comp',
                     1, id="running while a turn end is still half written"),
    ],
)
def test_should_count_a_child_as_running_until_its_latest_turn_completes_or_is_aborted(
    subagents, sessions_root, tail_records, raw_tail, expected_running,
):
    records = [session_meta(child_thread_id(1), PARENT_THREAD_ID), *tail_records]
    write_rollout(sessions_root, child_thread_id(1), records, raw_tail=raw_tail)

    assert count(subagents, sessions_root) == expected_running


def test_should_not_count_running_threads_spawned_by_another_session_or_top_level_threads(
    subagents, sessions_root,
):
    write_rollout(sessions_root, child_thread_id(1),
                  [session_meta(child_thread_id(1), OTHER_PARENT_THREAD_ID), event("task_started")])
    write_rollout(sessions_root, child_thread_id(2),
                  [session_meta(child_thread_id(2)), event("task_started")])
    write_rollout(sessions_root, child_thread_id(3),
                  [session_meta(child_thread_id(3), PARENT_THREAD_ID), event("task_started")])

    assert count(subagents, sessions_root) == 1


def test_should_open_an_unchanged_unrelated_rollout_once_for_activity_and_cost(
    subagents, sessions_root, monkeypatch,
):
    unrelated_rollout = write_rollout(
        sessions_root, child_thread_id(1),
        [session_meta(child_thread_id(1), OTHER_PARENT_THREAD_ID)],
    )
    original_open = Path.open
    metadata_reads = []

    def watch_open(path, *args, **kwargs):
        if path == unrelated_rollout:
            metadata_reads.append(path)
        return original_open(path, *args, **kwargs)

    monkeypatch.setattr(Path, "open", watch_open)

    assert count(subagents, sessions_root) == 0
    assert list(subagents.descendant_costs(
        sessions_root=sessions_root, parent_thread_id=PARENT_THREAD_ID, now_epoch=NOW,
    )) == []
    assert len(metadata_reads) == 1


def cost_context(model, *, turn_id=None, tier=None, cache_ttl=None):
    return {"type": "turn_context", "timestamp": PARENT_START_ISO, "payload": {
        "turn_id": turn_id, "model": model, "service_tier": tier,
        "prompt_cache_retention": cache_ttl,
    }}


def recorded_usage(turn_id, response_id, *, tokens):
    return {"type": "token_usage_record", "timestamp": PARENT_START_ISO, "payload": {
        "turn_id": turn_id, "response_id": response_id, "usage": tokens,
    }}


def legacy_usage(tokens, *, total=None):
    return {"type": "event_msg", "timestamp": PARENT_START_ISO, "payload": {
        "type": "token_count", "info": {"last_token_usage": tokens, "total_token_usage": total},
    }}


def test_should_price_only_the_subagents_own_responses_once_at_the_recorded_tier(
    subagents, sessions_root,
):
    thread_id = child_thread_id(1)
    metadata = session_meta(thread_id, PARENT_THREAD_ID)
    metadata["payload"]["subagent_history_start_ordinal"] = 3
    copied_tokens = {"input_tokens": 80_019, "cached_input_tokens": 535, "output_tokens": 271}
    tokens = {
        "input_tokens": 301_124, "cached_input_tokens": 101_013,
        "cache_write_input_tokens": 21_003, "output_tokens": 377,
    }
    usage = recorded_usage("child-turn", "resp_child", tokens=tokens)
    settings = {"type": "event_msg", "payload": {
        "type": "thread_settings_applied",
        "thread_settings": {"model": "gpt-6.2-sol", "service_tier": "priority"},
    }}
    rollout = write_rollout(sessions_root, thread_id, [
        metadata, cost_context("gpt-6.2-astra", turn_id="parent-turn"),
        recorded_usage("parent-turn", "resp_parent", tokens=copied_tokens),
        settings, cost_context("gpt-6.2-sol", turn_id="child-turn", cache_ttl="30m"),
        usage, legacy_usage(tokens, total=tokens), usage,
    ])

    assert subagents.read_rollout_usage(rollout, start_ordinal=3) == (
        pytest.approx(1.6946092), False, True,
    )


def test_should_keep_legacy_turn_cost_when_a_later_turn_records_responses(
    subagents, sessions_root,
):
    legacy_tokens = {"input_tokens": 123_456, "cached_input_tokens": 21_234, "output_tokens": 513}
    modern_tokens = {"input_tokens": 95_244, "cached_input_tokens": 81_877, "output_tokens": 209}
    rollout = write_rollout(sessions_root, child_thread_id(2), [
        session_meta(child_thread_id(2), PARENT_THREAD_ID),
        cost_context("gpt-6.2-astra"),
        legacy_usage(legacy_tokens, total=legacy_tokens),
        legacy_usage(legacy_tokens, total=legacy_tokens),
        cost_context("gpt-6.2-sol", turn_id="resumed-turn"),
        recorded_usage("resumed-turn", "resp_resumed", tokens=modern_tokens),
    ])

    assert subagents.read_rollout_usage(rollout, start_ordinal=1) == (
        pytest.approx(0.8838013), False, True,
    )


def test_should_charge_a_completed_append_once_and_replace_costs_after_a_same_size_rewrite(
    subagents, sessions_root,
):
    context = cost_context("gpt-6.2-sol", turn_id="turn")
    first = {"input_tokens": 51_099, "cached_input_tokens": 37_128, "output_tokens": 341}
    second = {"input_tokens": 95_244, "cached_input_tokens": 81_877, "output_tokens": 209}
    usage = recorded_usage("turn", "response", tokens=first)
    rollout = write_rollout(sessions_root, child_thread_id(7), [context], raw_tail=json.dumps(usage))
    assert subagents.read_rollout_usage(rollout, start_ordinal=0) == (0, False, False)

    with rollout.open("a") as stream:
        stream.write("\n" + json.dumps(usage) + "\n")
    assert subagents.read_rollout_usage(rollout, start_ordinal=0) == (pytest.approx(0.0350648), False, True)

    before = rollout.stat()
    replacement = recorded_usage("turn", "response", tokens=second)
    write_rollout(sessions_root, child_thread_id(7), [context, replacement, replacement])
    os.utime(rollout, (NOW, NOW))
    assert rollout.stat().st_ino == before.st_ino
    assert rollout.stat().st_size == before.st_size
    assert subagents.read_rollout_usage(rollout, start_ordinal=0) == (pytest.approx(0.0370117), False, True)


def test_should_count_an_appended_response_after_its_rollout_record_is_complete(
    subagents, sessions_root,
):
    tokens = {"input_tokens": 51_099, "cached_input_tokens": 37_128, "output_tokens": 341}
    context = cost_context("gpt-6.2-sol", turn_id="active-turn")
    usage = recorded_usage("active-turn", "resp_active", tokens=tokens)
    pending = json.dumps(usage)
    rollout = write_rollout(sessions_root, child_thread_id(3), [context], raw_tail=pending[:-1])

    assert subagents.read_rollout_usage(rollout, start_ordinal=0) == (0, False, False)

    with rollout.open("a") as stream:
        stream.write(pending[-1:] + "\n")

    assert subagents.read_rollout_usage(rollout, start_ordinal=0) == (
        pytest.approx(0.0350648), False, True,
    )


def test_should_reuse_unchanged_costs_after_more_than_128_rollouts_are_read(
    subagents, sessions_root, monkeypatch,
):
    tokens = {"input_tokens": 51_099, "cached_input_tokens": 37_128, "output_tokens": 341}
    context = cost_context("gpt-6.2-sol", turn_id="turn")
    usage = recorded_usage("turn", "response", tokens=tokens)
    rollouts = [
        write_rollout(sessions_root, child_thread_id(number), [context, usage])
        for number in range(129)
    ]
    for rollout in rollouts:
        subagents.read_rollout_usage(rollout, start_ordinal=0)

    parsed = []
    read_appended_records = subagents.RolloutUsage.read_appended_records

    def record_parse(usage, stream, *, start_ordinal):
        parsed.append(Path(stream.name))
        read_appended_records(usage, stream, start_ordinal=start_ordinal)

    monkeypatch.setattr(subagents.RolloutUsage, "read_appended_records", record_parse)
    updated = rollouts[-1]
    with updated.open("a") as stream:
        stream.write(json.dumps(recorded_usage("turn", "later-response", tokens=tokens)) + "\n")

    costs = [subagents.read_rollout_usage(path, start_ordinal=0) for path in rollouts]

    assert costs == [(pytest.approx(0.0350648), False, True)] * 128 + [
        (pytest.approx(0.0701296), False, True),
    ]
    assert parsed == [updated]


def test_should_reuse_unchanged_parent_usage_after_pricing_1024_descendants(
    subagents, sessions_root, monkeypatch,
):
    context = cost_context("gpt-6.2-sol", turn_id="turn")
    parent_usage = recorded_usage("turn", "parent", tokens={
        "input_tokens": 95_244, "cached_input_tokens": 81_877, "output_tokens": 209,
    })
    parent = write_rollout(sessions_root, PARENT_THREAD_ID, [
        session_meta(PARENT_THREAD_ID), context, parent_usage,
    ])
    child_usage = recorded_usage("turn", "child", tokens={
        "input_tokens": 51_099, "cached_input_tokens": 37_128, "output_tokens": 341,
    })
    for number in range(1024):
        child_id = child_thread_id(number)
        write_rollout(sessions_root, child_id, [
            session_meta(child_id, PARENT_THREAD_ID), context, child_usage,
        ])

    parent_parses = []
    read_appended_records = subagents.RolloutUsage.read_appended_records

    def record_parse(usage, stream, *, start_ordinal):
        if Path(stream.name) == parent:
            parent_parses.append(stream.name)
        read_appended_records(usage, stream, start_ordinal=start_ordinal)

    monkeypatch.setattr(subagents.RolloutUsage, "read_appended_records", record_parse)
    for _ in range(2):
        assert subagents.read_rollout_usage(
            parent, start_ordinal=0, usage_cache=subagents.cached_parent_usage,
        ) == (pytest.approx(0.0370117), False, True)
        costs = list(subagents.descendant_costs(
            sessions_root=sessions_root, parent_thread_id=PARENT_THREAD_ID, now_epoch=NOW,
        ))
        assert costs == [(pytest.approx(0.0350648), False, True)] * 1024

    assert parent_parses == [str(parent)]


def test_should_retry_an_unchanged_child_cost_on_the_next_poll_after_a_read_error(
    subagents, sessions_root, monkeypatch,
):
    child_id = child_thread_id(7)
    child = write_rollout(sessions_root, child_id, [
        session_meta(child_id, PARENT_THREAD_ID), cost_context("gpt-6.2-sol", turn_id="turn"),
        recorded_usage("turn", "child", tokens={
            "input_tokens": 51_099, "cached_input_tokens": 37_128, "output_tokens": 341,
        }),
    ])
    session = dict(sessions_root=sessions_root, parent_thread_id=PARENT_THREAD_ID, now_epoch=NOW)
    assert subagents.running_child_roles(**session) == ["direct-coder"]
    original_open = Path.open

    def fail_child_read(path, *args, **kwargs):
        if path == child:
            raise OSError("temporary child rollout read failure")
        return original_open(path, *args, **kwargs)

    with monkeypatch.context() as patch:
        patch.setattr(Path, "open", fail_child_read)
        assert list(subagents.descendant_costs(**session)) == [subagents.UNKNOWN_COST]

    assert list(subagents.descendant_costs(**session)) == [(pytest.approx(0.0350648), False, True)]


def test_should_flag_an_unknown_response_price_and_preserve_the_known_cost(
    subagents, sessions_root,
):
    tokens = {"input_tokens": 51_099, "cached_input_tokens": 37_128, "output_tokens": 341}
    rollout = write_rollout(sessions_root, child_thread_id(4), [
        cost_context("gpt-6.2-sol", turn_id="known-turn"),
        recorded_usage("known-turn", "resp_known", tokens=tokens),
        cost_context("unpriced-model", turn_id="unknown-turn"),
        recorded_usage("unknown-turn", "resp_unknown", tokens=tokens),
    ])

    assert subagents.read_rollout_usage(rollout, start_ordinal=0) == (
        pytest.approx(0.0350648), True, True,
    )


def test_should_use_settings_recorded_after_the_turn_context_when_the_tier_is_omitted(
    subagents, sessions_root,
):
    tokens = {"input_tokens": 51_099, "cached_input_tokens": 37_128, "output_tokens": 341}
    settings = {"type": "event_msg", "payload": {
        "type": "thread_settings_applied",
        "thread_settings": {"model": "gpt-6.2-sol", "service_tier": "priority"},
    }}
    rollout = write_rollout(sessions_root, child_thread_id(7), [
        session_meta(child_thread_id(7), PARENT_THREAD_ID),
        cost_context("gpt-6.2-sol", turn_id="first-turn"), settings,
        recorded_usage("first-turn", "resp_first", tokens=tokens),
    ])

    assert subagents.read_rollout_usage(rollout, start_ordinal=1) == (
        pytest.approx(0.0701296), False, True,
    )


def test_should_retain_the_cost_of_an_archived_subagent_and_its_own_subagent(
    subagents, sessions_root,
):
    child_id = child_thread_id(5)
    grandchild_id = child_thread_id(6)
    child_tokens = {"input_tokens": 51_099, "cached_input_tokens": 37_128, "output_tokens": 341}
    grandchild_tokens = {"input_tokens": 95_244, "cached_input_tokens": 81_877, "output_tokens": 209}
    child = write_rollout(sessions_root, child_id, [
        session_meta(child_id, PARENT_THREAD_ID),
        cost_context("gpt-6.2-sol", turn_id="child-turn"),
        recorded_usage("child-turn", "resp_child", tokens=child_tokens),
    ])
    write_rollout(sessions_root, grandchild_id, [
        session_meta(grandchild_id, child_id),
        cost_context("gpt-6.2-sol", turn_id="grandchild-turn"),
        recorded_usage("grandchild-turn", "resp_grandchild", tokens=grandchild_tokens),
    ])
    archive = sessions_root.parent / "archived_sessions"
    archive.mkdir()
    child.rename(archive / child.name)

    costs = list(subagents.descendant_costs(
        sessions_root=sessions_root, parent_thread_id=PARENT_THREAD_ID, now_epoch=NOW,
    ))

    assert sorted(costs) == [
        (pytest.approx(0.0350648), False, True), (pytest.approx(0.0370117), False, True),
    ]


def test_should_share_large_history_reads_and_refresh_running_roles_and_descendant_costs(
    subagents, sessions_root, monkeypatch,
):
    unrelated = set()
    for number in range(1025):
        thread_id = child_thread_id(number)
        metadata = session_meta(thread_id)
        del metadata["payload"]["base_instructions"]
        unrelated.add(write_rollout(sessions_root, thread_id, [metadata]))

    child_id = child_thread_id(2001)
    grandchild_id = child_thread_id(2002)
    context = cost_context("gpt-6.2-sol", turn_id="turn")
    usage = recorded_usage("turn", "first", tokens={
        "input_tokens": 51_099, "cached_input_tokens": 37_128, "output_tokens": 341,
    })
    child = write_rollout(sessions_root, child_id, [
        session_meta(child_id, PARENT_THREAD_ID), context, usage, event("task_started"),
    ])
    grandchild = write_rollout(sessions_root, grandchild_id, [
        session_meta(grandchild_id, child_id), context, usage, event("task_started"),
    ])
    original_open = Path.open
    opened = []

    def watch_open(path, *args, **kwargs):
        if path in unrelated:
            opened.append(path)
        return original_open(path, *args, **kwargs)

    monkeypatch.setattr(Path, "open", watch_open)
    session = dict(sessions_root=sessions_root, parent_thread_id=PARENT_THREAD_ID, now_epoch=NOW)

    def check_history(roles, prices):
        assert subagents.running_child_roles(**session) == roles
        costs = sorted(subagents.descendant_costs(**session))
        assert costs == [(pytest.approx(price), False, True) for price in prices]

    check_history(["direct-coder"], [0.0350648, 0.0350648])
    cold_opens = len(opened)
    opened.clear()
    check_history(["direct-coder"], [0.0350648, 0.0350648])
    with child.open("a") as stream:
        stream.write(json.dumps(event("task_complete")) + "\n")
        stream.write(json.dumps(recorded_usage("turn", "second", tokens=usage["payload"]["usage"])) + "\n")
    check_history([], [0.0350648, 0.0701296])
    archive = sessions_root.parent / "archived_sessions"
    archive.mkdir()
    child.rename(archive / child.name)
    check_history([], [0.0350648, 0.0701296])
    grandchild.unlink()
    check_history([], [0.0701296])
    assert cold_opens <= len(unrelated)
    assert opened == []


def test_should_count_a_rollout_as_its_metadata_becomes_readable_and_changes(
    subagents, sessions_root,
):
    thread_id = child_thread_id(1)
    metadata = json.dumps(session_meta(thread_id, PARENT_THREAD_ID))
    rollout = write_rollout(sessions_root, thread_id, [], raw_tail=metadata[:-2])
    assert count(subagents, sessions_root) == 0

    with rollout.open("a") as stream:
        stream.write(metadata[-2:] + "\n")
    assert count(subagents, sessions_root) == 1

    replacement = rollout.with_suffix(".tmp")
    replacement.write_text(json.dumps(session_meta(thread_id, OTHER_PARENT_THREAD_ID)) + "\n")
    replacement.replace(rollout)
    assert count(subagents, sessions_root) == 0


def test_should_skip_a_child_rollout_last_written_before_the_parent_session_began(
    subagents, sessions_root,
):
    stale_child = write_rollout(
        sessions_root, child_thread_id(1),
        [session_meta(child_thread_id(1), PARENT_THREAD_ID), event("task_started")])
    before_parent_start = PARENT_START_EPOCH - ONE_HOUR
    os.utime(stale_child, (before_parent_start, before_parent_start))

    assert count(subagents, sessions_root) == 0


def test_should_skip_a_child_rollout_in_a_day_folder_older_than_the_parent_session(
    subagents, sessions_root,
):
    write_rollout(sessions_root, child_thread_id(1),
                  [session_meta(child_thread_id(1), PARENT_THREAD_ID), event("task_started")],
                  day=("2026", "11", "26"))

    assert count(subagents, sessions_root) == 0


def test_should_count_a_child_spawned_in_a_day_folder_after_midnight_of_the_parent_session(
    subagents, sessions_root,
):
    write_rollout(sessions_root, child_thread_id(1),
                  [session_meta(child_thread_id(1), PARENT_THREAD_ID), event("task_started")],
                  day=("2026", "11", "28"))

    assert count(subagents, sessions_root, now_epoch=NOW + ONE_DAY) == 1


def test_should_still_count_running_children_when_another_rollout_vanishes_mid_scan(
    subagents, sessions_root,
):
    write_rollout(sessions_root, child_thread_id(1),
                  [session_meta(child_thread_id(1), PARENT_THREAD_ID), event("task_started")])
    vanished = sessions_root.joinpath(*PARENT_DAY) / f"rollout-x-{child_thread_id(2)}.jsonl"
    vanished.symlink_to(sessions_root / "archived" / vanished.name)

    assert count(subagents, sessions_root) == 1


def test_should_report_no_count_when_the_parent_rollout_vanishes_mid_scan(subagents, tmp_path):
    root = tmp_path / "sessions"
    day_dir = root.joinpath(*PARENT_DAY)
    day_dir.mkdir(parents=True)
    parent = day_dir / f"rollout-2026-11-27T13-22-08-{PARENT_THREAD_ID}.jsonl"
    parent.symlink_to(tmp_path / "archived" / parent.name)

    assert count(subagents, root) is None


def test_should_report_no_count_when_no_rollout_holds_the_parent_thread_id(subagents, tmp_path):
    empty_root = tmp_path / "sessions"
    empty_root.mkdir()

    assert count(subagents, empty_root) is None


# A whole-file read of either sparse rollout takes seconds; a
# seek to its tail takes microseconds.
SPARSE_ROLLOUT_BYTES = 768 * 1024 * 1024
REALISTIC_ROLLOUT_COUNT = 31
REALISTIC_BODY_RECORDS = 400


def write_sparse_child(sessions_root, number):
    path = write_rollout(sessions_root, child_thread_id(number),
                         [session_meta(child_thread_id(number), PARENT_THREAD_ID)])
    with path.open("r+b") as rollout:
        rollout.truncate(SPARSE_ROLLOUT_BYTES)
    with path.open("ab") as rollout:
        rollout.write(b"\n" + json.dumps(event("task_started")).encode() + b"\n")


def write_realistic_rollouts(sessions_root):
    """31 rollouts like a real day's folder: unrelated threads,
    finished children and stale files, each body 400 records."""
    body = [event("item_completed")] * REALISTIC_BODY_RECORDS
    for number in range(10, 10 + REALISTIC_ROLLOUT_COUNT):
        kind = number % 3
        parent = PARENT_THREAD_ID if kind else OTHER_PARENT_THREAD_ID
        last = event("task_complete") if kind == 1 else event("task_started")
        path = write_rollout(sessions_root, child_thread_id(number),
                             [session_meta(child_thread_id(number), parent), *body, last])
        if kind == 2:
            stale = PARENT_START_EPOCH - ONE_HOUR
            os.utime(path, (stale, stale))


def test_should_count_running_children_among_huge_rollouts_well_inside_the_widget_deadline(
    subagents, sessions_root,
):
    write_realistic_rollouts(sessions_root)
    write_sparse_child(sessions_root, 1)
    write_sparse_child(sessions_root, 2)
    widget_deadline = load_module(SERVER_PATH, "statusline_server").WIDGET_DEADLINE_SECONDS

    started = time.monotonic()
    running = count(subagents, sessions_root)
    elapsed = time.monotonic() - started

    assert running == 2
    assert elapsed < widget_deadline / 2

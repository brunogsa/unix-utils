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
def subagents():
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
    assert list(subagents.descendant_token_counts(
        sessions_root=sessions_root, parent_thread_id=PARENT_THREAD_ID, now_epoch=NOW,
    )) == []
    assert len(metadata_reads) == 1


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

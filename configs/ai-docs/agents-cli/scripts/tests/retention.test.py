"""Tests for the shared retention rule, scripts/retention.py.

A runtime file last written more than RETENTION_DAYS ago is
deleted when its owning skill prunes its folder. Fixtures are
throwaway folders under tmp_path laid out like the skills
tree; no live folder is read.

Usage:
  ./run-tests.py <this file>
"""

import importlib.util
import json
import os
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

RETENTION_PATH = Path(__file__).resolve().parent.parent / "retention.py"
PRUNE_RUNTIME_PATH = Path(__file__).resolve().parent.parent / "prune-runtime.py"
SETTINGS_PATH = Path(__file__).resolve().parents[2] / "settings.json"

NOW = datetime(2026, 11, 23, 12, 0, 0, tzinfo=timezone.utc)
SECONDS_PER_DAY = 86400


def load_retention():
    spec = importlib.util.spec_from_file_location("retention", RETENTION_PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def write_file_aged(folder, name, days_old):
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / name
    path.write_text("runtime data\n")
    written_at = NOW.timestamp() - days_old * SECONDS_PER_DAY
    os.utime(path, (written_at, written_at))
    return path


def test_deletes_a_watch_state_file_and_a_task_review_lock_last_written_46_days_ago_when_their_owning_skills_run(tmp_path):
    retention = load_retention()
    watch_folder = tmp_path / "watch-pr" / "state"
    review_folder = tmp_path / "review" / "locks"
    stale_watch_state = write_file_aged(watch_folder, "pr-101.json", days_old=46)
    stale_review_lock = write_file_aged(review_folder, "task-7.lock", days_old=46)
    fresh_watch_clone_marker = write_file_aged(watch_folder, "pr-100-clone.json", days_old=45)

    retention.prune_older_than(watch_folder, now=NOW)
    retention.prune_older_than(review_folder, now=NOW)

    assert not stale_watch_state.exists()
    assert not stale_review_lock.exists()
    assert fresh_watch_clone_marker.exists()


def test_pruning_the_watch_folder_leaves_the_review_pointers_folder_untouched_even_with_files_60_days_old(tmp_path):
    retention = load_retention()
    pointers_folder = tmp_path / "usage-audit" / "review-pointers"
    watch_folder = tmp_path / "watch-pr" / "state"
    pointers_file = write_file_aged(pointers_folder, "pointers.jsonl", days_old=60)
    timestamp_file = write_file_aged(pointers_folder, "last-success.json", days_old=60)
    secret_id_material = write_file_aged(pointers_folder, "hmac-secret", days_old=60)
    stale_watch_state = write_file_aged(watch_folder, "pr-101.json", days_old=60)

    retention.prune_older_than(watch_folder, now=NOW)

    assert not stale_watch_state.exists()
    assert pointers_file.exists()
    assert timestamp_file.exists()
    assert secret_id_material.exists()


def test_pruning_the_review_locks_folder_leaves_the_run_values_folder_untouched_even_with_a_file_60_days_old(tmp_path):
    retention = load_retention()
    run_values_folder = tmp_path / "improve-from-user" / "run-values"
    review_folder = tmp_path / "review" / "locks"
    open_pr_run_values = write_file_aged(run_values_folder, "pr-101.json", days_old=60)
    stale_review_lock = write_file_aged(review_folder, "task-7.lock", days_old=60)

    retention.prune_older_than(review_folder, now=NOW)

    assert not stale_review_lock.exists()
    assert open_pr_run_values.exists()


def test_holds_settings_cleanup_period_days_equal_to_the_retention_period():
    retention = load_retention()

    settings = json.loads(SETTINGS_PATH.read_text())

    assert settings["cleanupPeriodDays"] == retention.RETENTION_DAYS


def write_clone_aged(folder, name, days_old, newest_file_days_old=None):
    """A clone is a directory holding one file. The directory
    gets days_old; the file gets newest_file_days_old, or
    days_old when that is not given."""
    clone = folder / name
    file_days_old = days_old if newest_file_days_old is None else newest_file_days_old
    write_file_aged(clone, "README.md", file_days_old)
    written_at = NOW.timestamp() - days_old * SECONDS_PER_DAY
    os.utime(clone, (written_at, written_at))
    return clone


def test_keeps_a_watch_clone_last_written_45_days_ago_when_watch_pr_runs(tmp_path):
    retention = load_retention()
    clones_folder = tmp_path / "watch-pr" / "clones"
    watch_clone = write_clone_aged(clones_folder, "pr-100-clone", days_old=45)

    retention.prune_older_than(clones_folder, now=NOW)

    assert watch_clone.is_dir()
    assert (watch_clone / "README.md").exists()


def test_deletes_a_watch_clone_whole_when_its_newest_file_was_written_60_days_ago(tmp_path):
    retention = load_retention()
    clones_folder = tmp_path / "watch-pr" / "clones"
    stale_clone = write_clone_aged(clones_folder, "pr-101-clone", days_old=60)

    retention.prune_older_than(clones_folder, now=NOW)

    assert not stale_clone.exists()


def test_keeps_a_clone_directory_last_written_50_days_ago_that_holds_a_file_written_yesterday(tmp_path):
    retention = load_retention()
    clones_folder = tmp_path / "watch-pr" / "clones"
    active_clone = write_clone_aged(clones_folder, "pr-100-clone", days_old=50, newest_file_days_old=1)

    retention.prune_older_than(clones_folder, now=NOW)

    assert (active_clone / "README.md").exists()


def age(path, days_old):
    written_at = NOW.timestamp() - days_old * SECONDS_PER_DAY
    os.utime(path, (written_at, written_at), follow_symlinks=False)


def test_never_deletes_the_target_of_a_symlink_inside_a_pruned_folder_that_points_outside_it(tmp_path):
    retention = load_retention()
    clones_folder = tmp_path / "watch-pr" / "clones"
    outside_file = write_file_aged(tmp_path / "outside", "keep-me.json", days_old=90)
    outside_dir = outside_file.parent
    age(outside_dir, 90)
    stale_clone = write_clone_aged(clones_folder, "pr-101-clone", days_old=60)
    folder_link = clones_folder / "link-to-outside-dir"
    folder_link.symlink_to(outside_dir, target_is_directory=True)
    age(folder_link, 90)
    nested_dir_link = stale_clone / "nested-link-to-dir"
    nested_file_link = stale_clone / "nested-link-to-file"
    nested_dir_link.symlink_to(outside_dir, target_is_directory=True)
    nested_file_link.symlink_to(outside_file)
    age(nested_dir_link, 60)
    age(nested_file_link, 60)
    age(stale_clone, 60)

    retention.prune_older_than(clones_folder, now=NOW)

    assert not stale_clone.exists()
    assert folder_link.is_symlink()
    assert outside_file.read_text() == "runtime data\n"


def test_reports_a_file_it_cannot_delete_and_still_finishes_the_owning_skills_run(tmp_path, monkeypatch):
    retention = load_retention()
    state_folder = tmp_path / "watch-pr" / "state"
    stuck_state = write_file_aged(state_folder, "pr-101.json", days_old=60)
    later_state = write_file_aged(state_folder, "pr-102.json", days_old=60)
    real_remove = os.remove

    def remove_failing_for_pr_101(path, *args, **kwargs):
        if os.path.basename(path) == "pr-101.json":
            raise PermissionError(13, "Permission denied", path)
        real_remove(path, *args, **kwargs)

    monkeypatch.setattr(os, "remove", remove_failing_for_pr_101)

    failures = retention.prune_older_than(state_folder, now=NOW)

    assert [path for path, _error in failures] == [str(stuck_state)]
    assert stuck_state.exists()
    assert not later_state.exists()


def test_prunes_every_folder_passed_to_prune_runtime_py(tmp_path):
    watch_folder = tmp_path / "watch-pr" / "state"
    review_folder = tmp_path / "review" / "locks"
    missing_folder = tmp_path / "never-created"
    stale_watch_state = write_file_aged(watch_folder, "pr-101.json", days_old=60)
    stale_review_lock = write_file_aged(review_folder, "task-7.lock", days_old=60)
    fresh_review_lock = write_file_aged(review_folder, "task-8.lock", days_old=1)

    result = subprocess.run(
        [sys.executable, str(PRUNE_RUNTIME_PATH), str(watch_folder), str(missing_folder), str(review_folder)],
        capture_output=True,
        text=True,
    )

    assert result.returncode == 0
    assert f"no such folder: {missing_folder}" in result.stderr
    assert not stale_watch_state.exists()
    assert not stale_review_lock.exists()
    assert fresh_review_lock.exists()


def test_exits_1_with_the_usage_line_on_stderr_when_prune_runtime_py_gets_no_folder():
    result = subprocess.run(
        [sys.executable, str(PRUNE_RUNTIME_PATH)],
        capture_output=True,
        text=True,
    )

    assert result.returncode == 1
    assert "usage: prune-runtime.py" in result.stderr


def test_exits_0_from_prune_runtime_py_and_names_the_file_on_stderr_when_a_delete_fails(tmp_path):
    state_folder = tmp_path / "watch-pr" / "state"
    stuck_state = write_file_aged(state_folder, "pr-101.json", days_old=60)
    state_folder.chmod(0o500)

    try:
        result = subprocess.run(
            [sys.executable, str(PRUNE_RUNTIME_PATH), str(state_folder)],
            capture_output=True,
            text=True,
        )
    finally:
        state_folder.chmod(0o700)

    assert result.returncode == 0
    assert str(stuck_state) in result.stderr
    assert stuck_state.exists()

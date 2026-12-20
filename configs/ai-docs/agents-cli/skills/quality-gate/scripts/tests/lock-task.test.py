"""Blackbox CLI tests for lock-task.py.

Every lock store lives under a tmp dir this file creates, so no
case ever touches a real lock folder.

Usage:
  ./run-tests.py <this file>
"""

import importlib
import json
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "lock-task.py"
sys.path.insert(0, str(SCRIPT.parents[3] / "scripts" / "tests"))
run_python_cli = importlib.import_module("python_cli").run_python_cli

# Seconds-since-epoch the cases pin as "now", so heartbeat age
# is exact and no case depends on the wall clock.
NOW = 1_800_000_000
STALE_AFTER_SECONDS = 30 * 60

# Concurrent takers launched at one shared start instant.
CONCURRENT_RUNS = 8
START_DELAY_SECONDS = 1.5

# Child launcher: sleeps until a shared start instant, then
# runs the script as the CLI would, so every taker reaches its
# flock together, not one finishing before the next starts.
LAUNCHER = (
    "import runpy, sys, time\n"
    "start = float(sys.argv.pop(1))\n"
    "time.sleep(max(0.0, start - time.time()))\n"
    "sys.argv = sys.argv[1:]\n"
    "runpy.run_path(sys.argv[0], run_name='__main__')\n"
)


def lock_args(verb, store, item, owner, now=NOW):
    return [
        verb,
        "--store", str(store),
        "--item", item,
        "--owner", owner,
        "--now", str(now),
    ]


def run_lock(verb, store, item, owner, now=NOW):
    return run_python_cli(SCRIPT, *lock_args(verb, store, item, owner, now))


class LockTaskTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.store = Path(temp.name) / "task-review-locks"

    def test_should_make_each_item_be_converted_by_at_most_one_run_when_two_runs_drain_the_same_task_list(self):
        first = run_lock("take", self.store, "12", "run-a")
        second = run_lock("take", self.store, "12", "run-b")

        self.assertEqual(first.returncode, 0, first.stderr)
        self.assertEqual(second.returncode, 1, second.stderr)
        held = json.loads((self.store / "12.json").read_text())
        self.assertEqual(held["owner"], "run-a")

    def test_should_let_a_run_lock_a_different_item_while_another_run_holds_the_first(self):
        run_lock("take", self.store, "12", "run-a")
        other_item = run_lock("take", self.store, "13", "run-b")

        self.assertEqual(other_item.returncode, 0, other_item.stderr)

    def test_should_make_the_next_run_treat_the_lock_as_released_and_convert_the_item_if_a_run_that_locked_an_item_ends_in_review_fail(self):
        run_lock("take", self.store, "12", "run-a")

        # The failed run gives its lock back before it ends.
        released = run_lock("release", self.store, "12", "run-a")
        next_run = run_lock("take", self.store, "12", "run-b")

        self.assertEqual(released.returncode, 0, released.stderr)
        self.assertEqual(next_run.returncode, 0, next_run.stderr)
        held = json.loads((self.store / "12.json").read_text())
        self.assertEqual(held["owner"], "run-b")

    def test_should_treat_a_lock_whose_heartbeat_is_30_minutes_old_as_released(self):
        run_lock("take", self.store, "12", "run-a", now=NOW)
        later = NOW + STALE_AFTER_SECONDS

        next_run = run_lock("take", self.store, "12", "run-b", now=later)

        self.assertEqual(next_run.returncode, 0, next_run.stderr)

    def test_should_keep_a_lock_whose_heartbeat_is_one_second_short_of_30_minutes_old(self):
        run_lock("take", self.store, "12", "run-a", now=NOW)
        later = NOW + STALE_AFTER_SECONDS - 1

        next_run = run_lock("take", self.store, "12", "run-b", now=later)

        self.assertEqual(next_run.returncode, 1, next_run.stderr)

    def test_should_report_the_lost_lock_and_leave_the_lock_with_its_new_owner_if_a_lock_s_owner_wakes_from_a_laptop_sleep_longer_than_30_minutes_and_finds_its_lock_taken(self):
        run_lock("take", self.store, "12", "run-a", now=NOW)
        woke_at = NOW + STALE_AFTER_SECONDS + 60
        run_lock("take", self.store, "12", "run-b", now=woke_at)

        recheck = run_lock("check", self.store, "12", "run-a", now=woke_at)

        self.assertEqual(recheck.returncode, 3, recheck.stderr)
        self.assertIn("lost lock: #12", recheck.stderr)
        held = json.loads((self.store / "12.json").read_text())
        self.assertEqual(held, {"item": "12", "owner": "run-b", "heartbeat": woke_at})

    def test_should_not_report_a_lost_lock_when_the_lock_expired_and_nobody_took_it(self):
        run_lock("take", self.store, "12", "run-a", now=NOW)
        woke_at = NOW + STALE_AFTER_SECONDS + 60

        recheck = run_lock("check", self.store, "12", "run-a", now=woke_at)

        self.assertEqual(recheck.returncode, 1, recheck.stderr)
        self.assertNotIn("lost lock", recheck.stderr)

    def test_should_keep_a_lock_alive_past_30_minutes_when_its_owner_renews_the_heartbeat(self):
        run_lock("take", self.store, "12", "run-a", now=NOW)
        renewed_at = NOW + STALE_AFTER_SECONDS - 1
        beat = run_lock("beat", self.store, "12", "run-a", now=renewed_at)
        later = renewed_at + STALE_AFTER_SECONDS - 1

        next_run = run_lock("take", self.store, "12", "run-b", now=later)

        self.assertEqual(beat.returncode, 0, beat.stderr)
        self.assertEqual(next_run.returncode, 1, next_run.stderr)

    def test_should_let_exactly_one_of_them_win_the_lock_and_convert_the_item_when_two_runs_lock_the_same_drain_scope_item_in_the_same_instant(self):
        start = time.time() + START_DELAY_SECONDS
        children = [
            subprocess.Popen(
                [
                    sys.executable, "-c", LAUNCHER, str(start), str(SCRIPT),
                    *lock_args("take", self.store, "12", f"run-{number}"),
                ],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
            )
            for number in range(CONCURRENT_RUNS)
        ]
        results = [(child.communicate(), child.returncode) for child in children]

        codes = sorted(code for _, code in results)
        self.assertEqual(codes, [0] + [1] * (CONCURRENT_RUNS - 1), results)
        winner = f"run-{[code for _, code in results].index(0)}"
        held = json.loads((self.store / "12.json").read_text())
        self.assertEqual(held["owner"], winner)

    def test_should_refuse_an_item_name_that_points_outside_the_lock_store(self):
        result = run_lock("take", self.store, "../x", "run-a")

        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertFalse((self.store.parent / "x.json").exists())

    def test_should_keep_another_run_s_lock_when_a_run_that_does_not_own_it_releases_it(self):
        run_lock("take", self.store, "12", "run-a")

        result = run_lock("release", self.store, "12", "run-b")

        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertEqual(json.loads((self.store / "12.json").read_text())["owner"], "run-a")

    def test_should_not_renew_another_run_s_lock_when_a_run_that_does_not_own_it_beats(self):
        run_lock("take", self.store, "12", "run-a", now=NOW)

        result = run_lock("beat", self.store, "12", "run-b", now=NOW + 60)

        self.assertEqual(result.returncode, 1, result.stderr)
        held = json.loads((self.store / "12.json").read_text())
        self.assertEqual((held["owner"], held["heartbeat"]), ("run-a", NOW))

    def test_should_exit_2_naming_the_file_when_the_lock_file_is_corrupt(self):
        self.store.mkdir(parents=True)
        corrupt = self.store / "12.json"
        corrupt.write_text("not json")

        result = run_lock("check", self.store, "12", "run-a")

        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertIn(str(corrupt), result.stderr)


if __name__ == "__main__":
    unittest.main()

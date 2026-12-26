import json
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier

import pytest


SCRIPT = Path(__file__).resolve().parents[1] / "worktree-lifecycle.py"
LIMIT = 128


def git(repo, *args):
    return subprocess.check_output(["git", "-C", repo, *args], text=True).strip()


def repository(path):
    path.mkdir()
    git(path, "init", "-q", "--template=", "-b", "main")
    git(path, "config", "user.name", "Alice")
    git(path, "config", "user.email", "alice@example.org")
    git(path, "commit", "--allow-empty", "-qm", "initial")
    return path.resolve()


@pytest.fixture
def repo(tmp_path, monkeypatch):
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", os.devnull)
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    return repository(tmp_path / "project")


def caller_checkout(repo):
    caller = repo.parent / "caller"
    git(repo, "worktree", "add", "-q", "--detach", caller)
    return caller


def reserve(repo, item, count=1, run="spring"):
    result = subprocess.run(
        [
            sys.executable, SCRIPT, "reserve", "--run", run, "--item", item,
            "--helpers", str(count - 1),
        ],
        cwd=repo, text=True, capture_output=True, timeout=30,
    )
    return result.returncode, json.loads(result.stdout)


def outcome(response):
    code, reply = response
    return code, reply.get("status"), len(set(reply.get("slots", [])))


def test_only_one_of_two_simultaneous_full_repository_requests_wins_across_linked_checkouts(repo):
    caller = caller_checkout(repo)
    start = Barrier(2)

    def contend(root):
        start.wait(timeout=10)
        return reserve(root, "reports", LIMIT, run=root.name)

    with ThreadPoolExecutor(max_workers=2) as pool:
        responses = list(pool.map(contend, [repo, caller]))

    assert sorted(map(outcome, responses)) == [(0, "queued", 0), (0, "reserved", LIMIT)]


def test_queue_the_whole_task_and_verifier_request_and_leave_the_last_slot_available(repo):
    pending = reserve(repo, "batch", LIMIT - 1)
    pair = reserve(repo, "invoices", 2)
    smaller = reserve(repo, "smaller")
    overflow = reserve(repo, "overflow")

    assert list(map(outcome, [pending, pair, smaller, overflow])) == [
        (0, "reserved", LIMIT - 1),
        (0, "queued", 0),
        (0, "reserved", 1),
        (0, "queued", 0),
    ]


def test_retry_from_a_linked_checkout_reuses_the_same_slots_and_counts_the_group_once(repo):
    caller = caller_checkout(repo)
    initial = reserve(repo, "payments", 2)
    resumed = reserve(caller, "payments", 2)
    remaining = reserve(repo, "reports", LIMIT - 2)
    overflow = reserve(caller, "orders")

    assert list(map(outcome, [initial, resumed, remaining, overflow])) == [
        (0, "reserved", 2),
        (0, "reserved", 2),
        (0, "reserved", LIMIT - 2),
        (0, "queued", 0),
    ]
    assert initial[1]["slots"] == resumed[1]["slots"]
    assert set(initial[1]["slots"]).isdisjoint(remaining[1]["slots"])


def test_independent_repositories_each_have_128_slots_excluding_caller_checkouts(repo):
    caller = caller_checkout(repo)
    other = repository(repo.parent / "other")
    registrations = git(repo, "worktree", "list", "--porcelain")
    first = reserve(repo, "batch", LIMIT)
    overflow = reserve(caller, "overflow")
    independent = reserve(other, "batch", LIMIT)

    assert list(map(outcome, [first, overflow, independent])) == [
        (0, "reserved", LIMIT),
        (0, "queued", 0),
        (0, "reserved", LIMIT),
    ]
    assert git(repo, "worktree", "list", "--porcelain") == registrations

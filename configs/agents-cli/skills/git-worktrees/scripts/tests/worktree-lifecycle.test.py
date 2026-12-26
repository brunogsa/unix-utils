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


def slots(repo, item, count=1, run="spring"):
    code, reply = reserve(repo, item, count, run)
    assert (code, reply.get("status")) == (0, "reserved"), reply
    return reply["slots"]


def create(repo, item, slot, *options, run="spring", base=None, branch=None):
    if base is None:
        base = git(repo, "rev-parse", "HEAD")
    mode = [] if "--detach" in options else ["--branch", branch or item]
    result = subprocess.run(
        [
            sys.executable, SCRIPT, "create", "--run", run, "--item", item,
            "--slot", slot, "--base", base, *mode, *options,
        ],
        cwd=repo, text=True, capture_output=True, timeout=30,
    )
    return result.returncode, json.loads(result.stdout)


def ready(response, expected):
    code, reply = response
    assert (code, reply.get("status"), reply.get("path")) == (0, "ready", str(expected)), reply
    return expected


def checkout(repo, item, *options, run="spring"):
    slot, = slots(repo, item, run=run)
    response = create(repo, item, slot, *options, run=run)
    return ready(response, repo / ".worktrees" / f"{run}-{item}"), slot


def assert_refused(response, path, branch):
    code, reply = response
    assert (code, reply.get("status")) == (1, "refused"), reply
    assert reply.get("path") == str(path)
    assert reply.get("branch") == branch
    assert reply.get("reason", "").strip()


def test_count_a_reservation_and_its_checkout_as_one_slot_through_creation_and_resume(repo):
    slots(repo, "existing", LIMIT - 2)
    slot, = slots(repo, "accounts")
    path = repo / ".worktrees/spring-accounts"
    first = create(repo, "accounts", slot)
    resumed = create(repo, "accounts", slot)
    last = reserve(repo, "last")
    overflow = reserve(repo, "overflow")

    ready(first, path)
    ready(resumed, path)
    assert slots(repo, "accounts") == [slot]
    assert outcome(last) == (0, "reserved", 1)
    assert outcome(overflow) == (0, "queued", 0)


def test_grant_the_last_slot_once_across_main_and_linked_checkouts_with_an_active_task(repo):
    caller = caller_checkout(repo)
    slots(repo, "batch", LIMIT - 2)
    slot, = slots(repo, "audit")
    active = create(repo, "audit", slot)
    start = Barrier(2)

    def contend(root):
        start.wait(timeout=10)
        return reserve(root, "reports", run=root.name)

    with ThreadPoolExecutor(max_workers=2) as pool:
        responses = list(pool.map(contend, [repo, caller]))

    ready(active, repo / ".worktrees/spring-audit")
    assert sorted(map(outcome, responses)) == [(0, "queued", 0), (0, "reserved", 1)]
    assert outcome(reserve(repo, "extra")) == (0, "queued", 0)


def test_queue_request_129_without_deleting_retained_pr_and_task_checkouts_or_pending_requests(repo):
    pr_slot, = slots(repo, "billing")
    task_slot, = slots(repo, "receipts")
    pr = create(repo, "billing", pr_slot, "--kind", "pr")
    task = create(repo, "receipts", task_slot)
    pending = reserve(repo, "pending", LIMIT - 2)
    registrations = git(repo, "worktree", "list", "--porcelain")
    overflow = reserve(repo, "extra", run="summer")

    ready(pr, repo / ".worktrees/spring-billing")
    ready(task, repo / ".worktrees/spring-receipts")
    assert outcome(pending) == (0, "reserved", LIMIT - 2)
    assert outcome(overflow) == (0, "queued", 0)
    assert git(repo, "worktree", "list", "--porcelain") == registrations
    assert reserve(repo, "pending", LIMIT - 2) == pending


def test_reserve_the_last_two_slots_together_for_a_task_and_its_detached_verifier(repo):
    slots(repo, "batch", LIMIT - 2)
    task, verifier = slots(repo, "payments", 2)
    primary = create(repo, "payments", task)
    overflow = reserve(repo, "extra")
    verification = create(repo, "payments", verifier, "--detach")
    resumed = create(repo, "payments", verifier, "--detach")

    path = ready(primary, repo / ".worktrees/spring-payments")
    assert outcome(overflow) == (0, "queued", 0)
    code, reply = verification
    assert (code, reply.get("status")) == (0, "ready")
    helper = Path(reply["path"])
    assert helper.parent == path.parent and helper != path
    ready(resumed, helper)
    assert git(helper, "branch", "--show-current") == ""
    assert git(helper, "rev-parse", "HEAD") == git(repo, "rev-parse", "HEAD")
    assert git(path, "branch", "--show-current") == "payments"
    assert outcome(reserve(repo, "extra")) == (0, "queued", 0)


def test_create_siblings_on_different_verified_bases_under_main_even_from_a_linked_checkout(repo):
    caller = caller_checkout(repo)
    git(repo, "commit", "--allow-empty", "-qm", "new base")
    (caller / "notes").write_bytes(b"caller work")
    (repo / "notes").write_bytes(b"primary work")
    for root, item in [(caller, "older"), (repo, "newer")]:
        slot, = slots(root, item)
        response = create(root, item, slot, branch=f"features/{item}")
        path = ready(response, repo / ".worktrees" / f"spring-{item}")
        assert git(path, "rev-parse", "HEAD") == git(root, "rev-parse", "HEAD")
        assert git(path, "branch", "--show-current") == f"features/{item}"
        assert not (path / "notes").exists()
    assert (caller / "notes").read_bytes() == b"caller work"
    assert (repo / "notes").read_bytes() == b"primary work"


def test_simultaneous_replays_from_primary_and_linked_callers_share_one_checkout_and_preserve_indexes(repo):
    primary = repo.rename(repo.parent / "primary with spaces")
    caller = caller_checkout(primary)
    (primary / "notes").write_bytes(b"untracked")
    (caller / "draft").write_bytes(b"staged")
    git(caller, "add", "draft")
    (caller / "draft").write_bytes(b"edited after staging")
    base = git(primary, "rev-parse", "HEAD")
    slot, = slots(primary, "orders")
    start = Barrier(2)

    def replay(root):
        start.wait(timeout=10)
        return create(root, "orders", slot, base=base, branch="topic/orders")

    with ThreadPoolExecutor(max_workers=2) as pool:
        responses = list(pool.map(replay, [primary, caller]))

    path = primary / ".worktrees/spring-orders"
    for response in responses:
        ready(response, path)
    assert git(path, "rev-parse", "HEAD") == base
    assert git(path, "branch", "--show-current") == "topic/orders"
    assert git(primary, "worktree", "list", "--porcelain").count("worktree ") == 3
    assert git(primary, "status", "--porcelain") == "?? notes"
    assert (primary / "notes").read_bytes() == b"untracked"
    assert git(caller, "show", ":draft") == "staged"
    assert (caller / "draft").read_bytes() == b"edited after staging"


def test_exclude_the_directory_locally_once_and_preserve_unrelated_exclusions(repo):
    exclusion = repo / ".git/info/exclude"
    exclusion.parent.mkdir(exist_ok=True)
    exclusion.write_bytes(b"notes/\n*.cache")
    tax, = slots(repo, "tax")
    audit, = slots(repo, "audit")
    first = create(repo, "tax", tax)
    second = create(repo, "audit", audit)
    ready(first, repo / ".worktrees/spring-tax")
    ready(second, repo / ".worktrees/spring-audit")
    assert exclusion.read_bytes().splitlines() == [b"notes/", b"*.cache", b"/.worktrees/"]
    assert git(repo, "check-ignore", ".worktrees/probe") == ".worktrees/probe"
    assert not (repo / ".gitignore").exists()


def test_provision_required_dependencies_from_outside_the_directory_without_copying_secrets(repo):
    (repo / "node_modules").mkdir()
    (repo / "node_modules/package").write_bytes(b"trusted")
    (repo / ".env").write_bytes(b"private")
    (repo / ".gitignore").write_text("node_modules/\n.env*\n")
    path, _ = checkout(repo, "orders", "--require", "node_modules")
    assert (path / "node_modules/package").read_bytes() == b"trusted"
    assert not (path / ".env").exists()
    assert (repo / ".env").read_bytes() == b"private"


@pytest.fixture
def sibling(repo):
    sibling = repo / ".worktrees/spring-admin"
    sibling.parent.mkdir()
    git(repo, "worktree", "add", "-q", "--detach", sibling)
    (sibling / ".env.local").write_bytes(b"private")
    (sibling / "node_modules").mkdir()
    (sibling / "node_modules/package").write_bytes(b"sibling")
    (repo / ".gitignore").write_text("node_modules/\n.env*\n")
    return sibling


def test_skip_environment_files_and_ignored_directories_in_sibling_worktrees_during_setup(repo, sibling):
    (repo / "node_modules").mkdir()
    (repo / "node_modules/package").write_bytes(b"primary")
    slot, = slots(sibling, "orders")
    response = create(sibling, "orders", slot, "--require", "node_modules")
    path = ready(response, repo / ".worktrees/spring-orders")
    assert (path / "node_modules/package").read_bytes() == b"primary"
    assert not (path / ".env.local").exists()
    assert not (path / ".worktrees").exists()


def test_refuse_a_required_dependency_redirected_into_another_checkout(repo, sibling):
    source = sibling / "node_modules"
    (repo / "node_modules").symlink_to(source, target_is_directory=True)
    slot, = slots(repo, "orders")
    before = git(repo, "show-ref")
    reply = create(repo, "orders", slot, "--require", "node_modules")
    path = repo / ".worktrees/spring-orders"
    assert_refused(reply, path, "orders")
    assert not (path / "node_modules").is_symlink()
    assert (source / "package").read_bytes() == b"sibling"
    assert git(repo, "show-ref") == before


@pytest.mark.parametrize("run,item,branch", [
    ("spring-sale", "orders", "topic/orders"),
    ("spring", "sale-orders", "topic/refunds"),
])
def test_refuse_another_owner_at_the_same_path_or_a_retry_on_another_branch(repo, run, item, branch):
    caller = caller_checkout(repo)
    original, = slots(repo, "sale-orders")
    first = create(repo, "sale-orders", original, branch="topic/orders")
    path = repo / ".worktrees/spring-sale-orders"
    slot, = slots(caller, item, run=run)
    refs = git(repo, "show-ref")
    registrations = git(repo, "worktree", "list", "--porcelain")
    response = create(caller, item, slot, run=run, branch=branch)
    assert_refused(response, path, branch)
    ready(first, path)
    assert git(repo, "show-ref") == refs
    assert git(repo, "worktree", "list", "--porcelain") == registrations
    assert git(path, "branch", "--show-current") == "topic/orders"
    assert slots(repo, "sale-orders") == [original]


def test_refuse_a_required_dependency_that_escapes_the_primary_checkout(repo):
    caller = caller_checkout(repo)
    (caller / "package").write_bytes(b"caller dependency")
    slot, = slots(repo, "orders")
    refs = git(repo, "show-ref")
    registrations = git(repo, "worktree", "list", "--porcelain")
    response = create(repo, "orders", slot, "--require", "../caller/package")
    path = repo / ".worktrees/spring-orders"
    assert_refused(response, path, "orders")
    assert git(repo, "show-ref") == refs
    assert git(repo, "worktree", "list", "--porcelain") == registrations
    assert not path.exists()
    assert (caller / "package").read_bytes() == b"caller dependency"


@pytest.mark.parametrize("invalid", ["unknown-slot", "wrong-run", "wrong-item", "missing-base"])
def test_refuse_unowned_slots_and_unverified_bases_before_creating_a_branch(repo, invalid):
    slot, = slots(repo, "orders")
    base = git(repo, "rev-parse", "HEAD")
    run = "summer" if invalid == "wrong-run" else "spring"
    item = "returns" if invalid == "wrong-item" else "orders"
    if invalid == "unknown-slot":
        slot = "0" * len(slot)
    if invalid == "missing-base":
        base = "0" * len(base)
    refs = git(repo, "show-ref")
    reply = create(repo, item, slot, run=run, base=base, branch="orders")
    path = repo / ".worktrees" / f"{run}-{item}"
    assert_refused(reply, path, "orders")
    assert git(repo, "show-ref") == refs
    assert not path.exists()


@pytest.mark.parametrize("collision", ["directory", "symlink", "parent-symlink", "branch", "caller"])
def test_reject_collisions_and_symlink_substitutions_without_touching_targets(repo, collision):
    parent = repo / ".worktrees"
    path = parent / "spring-cart"
    target = repo.parent / "personal"
    target.mkdir()
    (target / "notes").write_bytes(b"important")
    if collision == "parent-symlink":
        parent.symlink_to(target, target_is_directory=True)
    elif collision == "branch":
        git(repo, "branch", "cart")
    elif collision == "directory":
        path.mkdir(parents=True)
        (path / "notes").write_bytes(b"local")
    elif collision == "caller":
        git(repo, "worktree", "add", "-q", "-b", "cart", path)
        (path / "notes").write_bytes(b"local")
    else:
        parent.mkdir()
        path.symlink_to(target, target_is_directory=True)
    refs = git(repo, "show-ref")
    registrations = git(repo, "worktree", "list", "--porcelain")
    slot, = slots(repo, "cart")
    result = create(repo, "cart", slot)
    assert_refused(result, path, "cart")
    assert git(repo, "show-ref") == refs
    assert git(repo, "worktree", "list", "--porcelain") == registrations
    assert list(target.iterdir()) == [target / "notes"]
    assert (target / "notes").read_bytes() == b"important"
    if collision in ("directory", "caller"):
        assert (path / "notes").read_bytes() == b"local"


@pytest.mark.parametrize("run,item", [("../outside", "orders"), ("spring", "../../outside")])
def test_reject_traversal_in_run_and_item_names(repo, run, item):
    slot, = slots(repo, "orders")
    refs = git(repo, "show-ref")
    response = create(repo, item, slot, run=run, branch="orders")
    assert_refused(response, repo / ".worktrees" / f"{run}-{item}", "orders")
    assert git(repo, "show-ref") == refs
    assert not (repo / ".worktrees").exists()


@pytest.mark.parametrize("failure", ["unwritable", "conflict"])
def test_refuse_creation_when_exclusion_fails_or_a_conflicting_rule_exposes_the_worktrees(repo, failure):
    exclusion = repo / ".git/info/exclude"
    exclusion.parent.mkdir(exist_ok=True)
    if failure == "unwritable":
        exclusion.mkdir()
    else:
        (repo / ".gitignore").write_text("!/.worktrees/\n!/.worktrees/**\n")
    slot, = slots(repo, "cart")
    before = git(repo, "show-ref")
    result = create(repo, "cart", slot)
    path = repo / ".worktrees/spring-cart"
    assert_refused(result, path, "cart")
    assert not path.exists()
    assert git(repo, "show-ref") == before


def lifecycle(repo, action, item, slot, *options, run="spring"):
    result = subprocess.run(
        [sys.executable, SCRIPT, action, "--run", run, "--item", item, "--slot", slot, *options],
        cwd=repo, text=True, capture_output=True, timeout=30,
    )
    return result.returncode, json.loads(result.stdout)


def test_inspect_a_disposable_checkout_from_another_linked_checkout(repo):
    caller = caller_checkout(repo)
    path, slot = checkout(repo, "orders")
    response = lifecycle(caller, "inspect", "orders", slot)
    ready(response, path)
    _, reply = response
    assert reply["disposable"] is True
    assert reply["branch"] == "orders"
    assert reply["base"] == git(repo, "rev-parse", "HEAD")


def replace_checkout(path):
    original = path.rename(path.parent / "original")
    path.mkdir()
    (path / ".git").write_bytes((original / ".git").read_bytes())
    (path / "notes").write_bytes(b"valuable")


def damage_record(record, change):
    if change == "missing":
        record.unlink()
    elif change == "corrupt":
        record.write_text("{")
    elif change == "redirected":
        target = record.rename(record.with_suffix(".backup"))
        record.symlink_to(target)
    else:
        owners = json.loads(record.read_text())
        owner = owners[0] if isinstance(owners, list) else owners
        owner["run"] = "winter"
        record.write_text(json.dumps(owners))


@pytest.mark.parametrize("change", ["owner", "missing", "corrupt", "redirected"])
@pytest.mark.parametrize("file", ["capacity", "checkout"])
def test_inspect_refuses_missing_corrupt_redirected_or_reassigned_ownership_records(repo, file, change):
    path, slot = checkout(repo, "orders")
    name = "worktree-capacity.json" if file == "capacity" else f"worktree-{slot}.json"
    record = repo / ".git" / name
    damage_record(record, change)
    refs = git(repo, "show-ref")
    before = record.read_bytes() if record.exists() else None
    response = lifecycle(repo, "inspect", "orders", slot)
    assert_refused(response, path, "orders")
    assert git(repo, "show-ref") == refs
    assert (record.read_bytes() if record.exists() else None) == before


@pytest.mark.parametrize("change", ["path", "registration", "missing-link", "branch", "base", "identity", "disposable"])
def test_inspect_refuses_a_changed_checkout_or_starting_revision_and_requires_disposable_ownership(repo, change):
    path, slot = checkout(repo, "orders")
    state = repo / ".git" / f"worktree-{slot}.json"
    if change == "path":
        git(repo, "worktree", "move", path, repo.parent / "moved")
    elif change == "missing-link":
        (path / ".git").unlink()
    elif change == "registration":
        registration = Path(git(path, "rev-parse", "--absolute-git-dir"))
        moved = registration.rename(registration.with_name("other"))
        (path / ".git").write_text(f"gitdir: {moved}\n")
        assert git(path, "branch", "--show-current") == "orders"
    elif change == "branch":
        git(path, "branch", "-m", "renamed")
    elif change == "identity":
        replace_checkout(path)
    else:
        record = json.loads(state.read_text())
        if change == "base":
            git(repo, "commit", "--allow-empty", "-qm", "other base")
            record["base"] = git(repo, "rev-parse", "HEAD")
        else:
            record["disposable"] = False
        state.write_text(json.dumps(record))
    refs = git(repo, "show-ref")
    registrations = git(repo, "worktree", "list", "--porcelain")
    response = lifecycle(repo, "inspect", "orders", slot)
    assert_refused(response, path, "orders")
    assert git(repo, "show-ref") == refs
    assert git(repo, "worktree", "list", "--porcelain") == registrations


def test_refuse_to_reset_capacity_when_a_managed_checkout_survives_the_lost_ledger(repo):
    path, slot = checkout(repo, "orders")
    ledger = repo / ".git/worktree-capacity.json"
    ledger.unlink()
    state = repo / ".git" / f"worktree-{slot}.json"
    before = state.read_bytes()
    response = reserve(repo, "batch", LIMIT)
    assert outcome(response) == (1, "refused", 0)
    assert not ledger.exists()
    assert state.read_bytes() == before
    assert git(path, "branch", "--show-current") == "orders"


@pytest.fixture
def interrupted(repo):
    slots(repo, "batch", LIMIT - 1)
    slot, = slots(repo, "reports")
    hook = repo / ".git/hooks/post-checkout"
    hook.parent.mkdir(exist_ok=True)
    hook.write_text("#!/bin/sh\nexit 1\n")
    hook.chmod(0o755)
    base = git(repo, "rev-parse", "HEAD")
    failed = create(repo, "reports", slot)
    hook.unlink()
    path = repo / ".worktrees/spring-reports"
    assert_refused(failed, path, "reports")
    assert git(path, "rev-parse", "HEAD") == base
    return path, slot


def test_keep_an_interrupted_creation_reserved_until_its_owner_recovers_the_checkout(repo, interrupted):
    path, slot = interrupted
    foreign = lifecycle(repo, "reconcile", "reports", slot, run="summer")
    waiting = reserve(repo, "extra")
    recovered = lifecycle(repo, "reconcile", "reports", slot)
    assert outcome(foreign)[:2] == (1, "refused")
    assert outcome(waiting) == (0, "queued", 0)
    ready(recovered, path)
    assert outcome(reserve(repo, "extra")) == (0, "queued", 0)


def test_keep_a_substituted_directory_with_copied_git_metadata_reserved_after_interruption(repo, interrupted):
    path, slot = interrupted
    replace_checkout(path)
    refs = git(repo, "show-ref")
    response = lifecycle(repo, "reconcile", "reports", slot)
    assert_refused(response, path, "reports")
    assert (path / "notes").read_bytes() == b"valuable"
    assert git(repo, "show-ref") == refs
    assert outcome(reserve(repo, "extra")) == (0, "queued", 0)


def test_leave_caller_checkouts_and_other_runs_intact_regardless_of_age(repo):
    caller = caller_checkout(repo)
    path, slot = checkout(repo, "orders", run="winter")
    for root in (caller, path):
        (root / "notes").write_bytes(b"valuable")
        os.utime(root, (1, 1))
    registrations = git(repo, "worktree", "list", "--porcelain")
    response = lifecycle(repo, "reconcile", "orders", slot)
    assert outcome(response)[:2] == (1, "refused")
    assert git(repo, "worktree", "list", "--porcelain") == registrations
    for root in (caller, path):
        assert (root / "notes").read_bytes() == b"valuable"


@pytest.mark.parametrize("remaining", ["registration", "directory"])
def test_require_both_the_checkout_and_git_registration_to_be_absent_before_release(repo, remaining):
    slots(repo, "batch", LIMIT - 1)
    path, slot = checkout(repo, "audit", "--detach")
    if remaining == "registration":
        path.rename(repo.parent / "moved")
    else:
        git(repo, "worktree", "remove", path)
        path.mkdir()
        (path / "notes").write_bytes(b"valuable")
    response = lifecycle(repo, "reconcile", "audit", slot)
    assert_refused(response, path, None)
    assert outcome(reserve(repo, "next")) == (0, "queued", 0)
    if remaining == "directory":
        assert (path / "notes").read_bytes() == b"valuable"


def test_grant_exactly_one_waiter_the_last_slot_after_verified_removal_even_on_replay(repo):
    caller = caller_checkout(repo)
    slots(repo, "batch", LIMIT - 1)
    path, slot = checkout(repo, "audit", "--detach")
    assert outcome(reserve(repo, "next")) == (0, "queued", 0)
    git(repo, "worktree", "remove", path)
    released = lifecycle(repo, "reconcile", "audit", slot)
    start = Barrier(2)

    def contend(root):
        start.wait(timeout=10)
        return reserve(root, "next", run=root.name)

    with ThreadPoolExecutor(max_workers=2) as pool:
        responses = list(pool.map(contend, [repo, caller]))

    assert outcome(released)[:2] == (0, "released")
    assert sorted(map(outcome, responses)) == [(0, "queued", 0), (0, "reserved", 1)]
    lifecycle(caller, "reconcile", "audit", slot)
    assert outcome(reserve(repo, "extra")) == (0, "queued", 0)


def test_return_an_unused_reservation_after_confirming_absence(repo):
    slots(repo, "batch", LIMIT - 1)
    slot, = slots(repo, "audit")
    response = lifecycle(repo, "reconcile", "audit", slot)
    assert outcome(response)[:2] == (0, "released")
    assert outcome(reserve(repo, "next")) == (0, "reserved", 1)
    assert outcome(reserve(repo, "extra")) == (0, "queued", 0)


def test_reuse_a_verified_vacant_helper_slot_for_sequential_checks_without_releasing_it(repo):
    slots(repo, "batch", LIMIT - 2)
    task, helper = slots(repo, "audit", 2)
    primary = ready(create(repo, "audit", task), repo / ".worktrees/spring-audit")
    first = create(repo, "audit", helper, "--detach")
    path = Path(first[1]["path"])
    ready(first, path)
    git(repo, "worktree", "remove", path)
    response = lifecycle(repo, "reconcile", "audit", helper, "--reuse")
    assert outcome(response)[:2] == (0, "vacant")
    assert outcome(reserve(repo, "extra")) == (0, "queued", 0)
    git(repo, "commit", "--allow-empty", "-qm", "second check")
    ready(create(repo, "audit", helper, "--detach"), path)
    assert git(path, "rev-parse", "HEAD") == git(repo, "rev-parse", "HEAD")
    assert git(path, "branch", "--show-current") == ""
    assert git(primary, "branch", "--show-current") == "audit"
    assert slots(repo, "audit", 2) == [task, helper]
    assert outcome(reserve(repo, "extra")) == (0, "queued", 0)

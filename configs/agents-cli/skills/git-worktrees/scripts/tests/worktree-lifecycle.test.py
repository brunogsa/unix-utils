import hashlib
import json
import os
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from threading import Barrier

import pytest


SCRIPT = Path(__file__).resolve().parents[1] / "worktree-lifecycle.py"
LIMIT = 64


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


def test_independent_repositories_each_have_64_slots_excluding_caller_checkouts(repo):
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


@dataclass(frozen=True)
class Reservation:
    item: str
    slot: str
    run: str = "spring"


def create(repo, reservation, *options, base=None, branch=None):
    if base is None:
        base = git(repo, "rev-parse", "HEAD")
    mode = [] if "--detach" in options else ["--branch", branch or reservation.item]
    return lifecycle(repo, "create", reservation, "--base", base, *mode, *options)


def ready(response, expected):
    code, reply = response
    assert (code, reply.get("status"), reply.get("path")) == (0, "ready", str(expected)), reply
    return expected


def checkout(repo, item, *options, run="spring"):
    slot, = slots(repo, item, run=run)
    response = create(repo, Reservation(item, slot, run), *options)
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
    first = create(repo, Reservation("accounts", slot))
    resumed = create(repo, Reservation("accounts", slot))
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
    active = create(repo, Reservation("audit", slot))
    start = Barrier(2)

    def contend(root):
        start.wait(timeout=10)
        return reserve(root, "reports", run=root.name)

    with ThreadPoolExecutor(max_workers=2) as pool:
        responses = list(pool.map(contend, [repo, caller]))

    ready(active, repo / ".worktrees/spring-audit")
    assert sorted(map(outcome, responses)) == [(0, "queued", 0), (0, "reserved", 1)]
    assert outcome(reserve(repo, "extra")) == (0, "queued", 0)


def test_queue_request_65_without_deleting_retained_pr_and_task_checkouts_or_pending_requests(repo):
    pr_slot, = slots(repo, "billing")
    task_slot, = slots(repo, "receipts")
    pr = create(repo, Reservation("billing", pr_slot), "--kind", "pr")
    task = create(repo, Reservation("receipts", task_slot))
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
    primary = create(repo, Reservation("payments", task))
    overflow = reserve(repo, "extra")
    verification = create(repo, Reservation("payments", verifier), "--detach")
    resumed = create(repo, Reservation("payments", verifier), "--detach")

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
        response = create(root, Reservation(item, slot), branch=f"features/{item}")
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
        return create(root, Reservation("orders", slot), base=base, branch="topic/orders")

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
    first = create(repo, Reservation("tax", tax))
    second = create(repo, Reservation("audit", audit))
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
    response = create(sibling, Reservation("orders", slot), "--require", "node_modules")
    path = ready(response, repo / ".worktrees/spring-orders")
    assert (path / "node_modules/package").read_bytes() == b"primary"
    assert not (path / ".env.local").exists()
    assert not (path / ".worktrees").exists()


@pytest.mark.parametrize("caller", ["primary", "linked"])
@pytest.mark.parametrize("target", ["file", "chained-directory"])
def test_refuse_setup_when_a_nested_dependency_link_reaches_a_sibling_checkout(repo, sibling, caller, target):
    root = repo if caller == "primary" else sibling
    package = repo / "node_modules/@store/admin"
    package.mkdir(parents=True)
    if target == "file":
        (package / "index.js").symlink_to(sibling / "node_modules/package")
    else:
        (repo / "current").symlink_to(sibling)
        (package / "library").symlink_to(repo / "current/node_modules")
    slot, = slots(root, "orders")
    before = git(repo, "show-ref")
    registrations = git(repo, "worktree", "list", "--porcelain")
    files = checkout_bytes(package)

    response = create(root, Reservation("orders", slot), "--require", "node_modules")

    path = repo / ".worktrees/spring-orders"
    assert_refused(response, path, "orders")
    assert not path.exists()
    assert checkout_bytes(package) == files
    assert (sibling / "node_modules/package").read_bytes() == b"sibling"
    assert git(repo, "show-ref") == before
    assert git(repo, "worktree", "list", "--porcelain") == registrations
    assert slots(root, "orders") == [slot]


@pytest.mark.parametrize("action", ["retry", "inspect"])
def test_recheck_nested_dependency_links_before_reusing_a_ready_checkout_and_preserve_its_slot(repo, sibling, action):
    commands = repo / "node_modules/.bin"
    commands.mkdir(parents=True)
    (commands.parent / "package").write_bytes(b"primary")
    command = commands / "compile"
    command.symlink_to("../package")
    path, slot = checkout(repo, "orders", "--require", "node_modules")
    assert (path / "node_modules/.bin/compile").read_bytes() == b"primary"
    command.unlink()
    command.symlink_to(sibling / "node_modules/package")
    before = checkout_bytes(path)
    refs = git(repo, "show-ref")

    if action == "retry":
        response = create(repo, Reservation("orders", slot), "--require", "node_modules")
    else:
        response = lifecycle(sibling, "inspect", Reservation("orders", slot))

    assert_refused(response, path, "orders")
    assert checkout_bytes(path) == before
    assert command.readlink() == sibling / "node_modules/package"
    assert (sibling / "node_modules/package").read_bytes() == b"sibling"
    assert git(repo, "show-ref") == refs
    assert slots(repo, "orders") == [slot]


def test_refuse_a_required_dependency_redirected_into_another_checkout(repo, sibling):
    source = sibling / "node_modules"
    (repo / "node_modules").symlink_to(source, target_is_directory=True)
    slot, = slots(repo, "orders")
    before = git(repo, "show-ref")
    reply = create(repo, Reservation("orders", slot), "--require", "node_modules")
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
    first = create(repo, Reservation("sale-orders", original), branch="topic/orders")
    path = repo / ".worktrees/spring-sale-orders"
    slot, = slots(caller, item, run=run)
    refs = git(repo, "show-ref")
    registrations = git(repo, "worktree", "list", "--porcelain")
    response = create(caller, Reservation(item, slot, run), branch=branch)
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
    response = create(repo, Reservation("orders", slot), "--require", "../caller/package")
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
    reply = create(repo, Reservation(item, slot, run), base=base, branch="orders")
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
    result = create(repo, Reservation("cart", slot))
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
    response = create(repo, Reservation(item, slot, run), branch="orders")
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
    result = create(repo, Reservation("cart", slot))
    path = repo / ".worktrees/spring-cart"
    assert_refused(result, path, "cart")
    assert not path.exists()
    assert git(repo, "show-ref") == before


def lifecycle(repo, action, reservation, *options):
    result = subprocess.run(
        [
            sys.executable, SCRIPT, action, "--run", reservation.run, "--item", reservation.item,
            "--slot", reservation.slot, *options,
        ],
        cwd=repo, text=True, capture_output=True, timeout=30,
    )
    return result.returncode, json.loads(result.stdout)


def test_inspect_a_disposable_checkout_from_another_linked_checkout(repo):
    caller = caller_checkout(repo)
    path, slot = checkout(repo, "orders")
    response = lifecycle(caller, "inspect", Reservation("orders", slot))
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
    response = lifecycle(repo, "inspect", Reservation("orders", slot))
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
    response = lifecycle(repo, "inspect", Reservation("orders", slot))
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


def interrupt_creation(repo, *options):
    slots(repo, "batch", LIMIT - 1)
    slot, = slots(repo, "reports")
    hook = repo / ".git/hooks/post-checkout"
    hook.parent.mkdir(exist_ok=True)
    hook.write_text("#!/bin/sh\nexit 1\n")
    hook.chmod(0o755)
    base = git(repo, "rev-parse", "HEAD")
    failed = create(repo, Reservation("reports", slot), *options)
    hook.unlink()
    path = repo / ".worktrees/spring-reports"
    assert_refused(failed, path, None if options else "reports")
    assert git(path, "rev-parse", "HEAD") == base
    return path, slot


@pytest.fixture
def interrupted(repo):
    return interrupt_creation(repo)


@pytest.mark.parametrize("options", [(), ("--detach",)], ids=["attached", "detached"])
@pytest.mark.parametrize("retry", ["release", "reuse", "create"])
def test_a_moved_interrupted_checkout_keeps_its_only_slot_and_registration(repo, options, retry):
    path, slot = interrupt_creation(repo, *options)
    moved = repo.parent / "moved"
    git(repo, "worktree", "move", path, moved)
    (moved / "draft").write_bytes(b"local work")
    branch = git(moved, "branch", "--show-current") or None
    registrations = git(repo, "worktree", "list", "--porcelain")
    if retry == "create":
        response = create(repo, Reservation("reports", slot), *options)
    else:
        reuse = ("--reuse",) if retry == "reuse" else ()
        response = lifecycle(repo, "reconcile", Reservation("reports", slot), *reuse)
    assert_refused(response, path, branch)
    assert (moved / "draft").read_bytes() == b"local work"
    assert git(repo, "worktree", "list", "--porcelain") == registrations
    assert not os.path.lexists(path)
    assert slots(repo, "reports") == [slot]
    assert outcome(reserve(repo, "extra")) == (0, "queued", 0)


def test_release_an_interrupted_checkout_after_git_removes_it(repo, interrupted):
    path, slot = interrupted
    git(repo, "worktree", "remove", path)
    assert outcome(lifecycle(repo, "reconcile", Reservation("reports", slot)))[:2] == (0, "released")
    slots(repo, "waiting")
    assert outcome(reserve(repo, "extra")) == (0, "queued", 0)


def test_keep_an_interrupted_creation_reserved_until_its_owner_recovers_the_checkout(repo, interrupted):
    path, slot = interrupted
    foreign = lifecycle(repo, "reconcile", Reservation("reports", slot, "summer"))
    waiting = reserve(repo, "extra")
    recovered = lifecycle(repo, "reconcile", Reservation("reports", slot))
    assert outcome(foreign)[:2] == (1, "refused")
    assert outcome(waiting) == (0, "queued", 0)
    ready(recovered, path)
    assert outcome(reserve(repo, "extra")) == (0, "queued", 0)


def test_keep_a_substituted_directory_with_copied_git_metadata_reserved_after_interruption(repo, interrupted):
    path, slot = interrupted
    replace_checkout(path)
    refs = git(repo, "show-ref")
    response = lifecycle(repo, "reconcile", Reservation("reports", slot))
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
    response = lifecycle(repo, "reconcile", Reservation("orders", slot))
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
    response = lifecycle(repo, "reconcile", Reservation("audit", slot))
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
    released = lifecycle(repo, "reconcile", Reservation("audit", slot))
    start = Barrier(2)

    def contend(root):
        start.wait(timeout=10)
        return reserve(root, "next", run=root.name)

    with ThreadPoolExecutor(max_workers=2) as pool:
        responses = list(pool.map(contend, [repo, caller]))

    assert outcome(released)[:2] == (0, "released")
    assert sorted(map(outcome, responses)) == [(0, "queued", 0), (0, "reserved", 1)]
    lifecycle(caller, "reconcile", Reservation("audit", slot))
    assert outcome(reserve(repo, "extra")) == (0, "queued", 0)


def legacy_ledger(repo, count):
    ledger = repo / ".git/worktree-capacity.json"
    tokens = [f"{index:032x}" for index in range(count)]
    ledger.write_text(json.dumps([
        {"run": "spring", "item": "batch", "slots": tokens[:63]},
        {"run": "spring", "item": "audit", "slots": tokens[63:]},
    ]))
    return ledger, tokens


class TestSharedCapacity:
    def test_queue_the_65th_reservation_without_evicting_active_work(self, repo):
        linked = caller_checkout(repo)
        reserved = reserve(repo, "batch", 64)
        assert outcome(reserved) == (0, "reserved", 64)
        ledger = repo / ".git/worktree-capacity.json"
        before = ledger.read_bytes()
        assert outcome(reserve(linked, "next", run="summer")) == (0, "queued", 0)
        assert ledger.read_bytes() == before
        assert reserve(linked, "batch", 64) == reserved

    @pytest.mark.parametrize("count", [65, 128])
    def test_drain_legacy_reservations_before_granting_new_slots(self, repo, count):
        ledger, tokens = legacy_ledger(repo, count)
        assert reserve(repo, "batch", 63)[1]["slots"] == tokens[:63]
        for token in reversed(tokens[63:]):
            before = ledger.read_bytes()
            assert outcome(reserve(repo, "next")) == (0, "queued", 0)
            assert ledger.read_bytes() == before
            assert outcome(lifecycle(repo, "reconcile", Reservation("audit", token)))[:2] == (0, "released")
        assert outcome(reserve(repo, "next")) == (0, "reserved", 1)
        assert reserve(repo, "batch", 63)[1]["slots"] == tokens[:63]


@pytest.mark.parametrize("count", [129, 130])
def test_refuse_ledgers_above_the_previous_128_slot_limit(repo, count):
    ledger, _ = legacy_ledger(repo, count)
    before = ledger.read_bytes()
    assert outcome(reserve(repo, "batch", 63)) == (1, "refused", 0)
    assert ledger.read_bytes() == before


def test_refuse_duplicate_legacy_slots_before_releasing_other_reservations(repo):
    ledger, tokens = legacy_ledger(repo, 128)
    ledger.write_text(ledger.read_text().replace(tokens[0], tokens[1]))
    before = ledger.read_bytes()
    assert outcome(lifecycle(repo, "reconcile", Reservation("audit", tokens[-1])))[:2] == (1, "refused")
    assert ledger.read_bytes() == before


def test_return_an_unused_reservation_after_confirming_absence(repo):
    slots(repo, "batch", LIMIT - 1)
    slot, = slots(repo, "audit")
    response = lifecycle(repo, "reconcile", Reservation("audit", slot))
    assert outcome(response)[:2] == (0, "released")
    assert outcome(reserve(repo, "next")) == (0, "reserved", 1)
    assert outcome(reserve(repo, "extra")) == (0, "queued", 0)


def test_reuse_a_verified_vacant_helper_slot_for_sequential_checks_without_releasing_it(repo):
    slots(repo, "batch", LIMIT - 2)
    task, helper = slots(repo, "audit", 2)
    primary = ready(create(repo, Reservation("audit", task)), repo / ".worktrees/spring-audit")
    first = create(repo, Reservation("audit", helper), "--detach")
    path = Path(first[1]["path"])
    ready(first, path)
    git(repo, "worktree", "remove", path)
    response = lifecycle(repo, "reconcile", Reservation("audit", helper), "--reuse")
    assert outcome(response)[:2] == (0, "vacant")
    assert outcome(reserve(repo, "extra")) == (0, "queued", 0)
    git(repo, "commit", "--allow-empty", "-qm", "second check")
    ready(create(repo, Reservation("audit", helper), "--detach"), path)
    assert git(path, "rev-parse", "HEAD") == git(repo, "rev-parse", "HEAD")
    assert git(path, "branch", "--show-current") == ""
    assert git(primary, "branch", "--show-current") == "audit"
    assert slots(repo, "audit", 2) == [task, helper]
    assert outcome(reserve(repo, "extra")) == (0, "queued", 0)


@dataclass(frozen=True)
class Result:
    path: Path
    slot: str
    tip: str


def completed_work(repo, *options):
    path, slot = checkout(repo, "orders", *options)
    (path / "invoice").write_bytes(b"accepted")
    git(path, "add", "invoice")
    git(path, "commit", "-qm", "issue invoice")
    return Result(path, slot, git(path, "rev-parse", "HEAD"))


@pytest.fixture
def integrated(repo):
    result = completed_work(repo, "--destination", "main")
    git(repo, "merge", "--ff-only", result.tip)
    return result


def cleanup(repo, result, *options, stopped=True, run="spring"):
    confirmation = ["--stopped"] if stopped else []
    return lifecycle(
        repo, "cleanup", Reservation("orders", result.slot, run), "--accepted-tip", result.tip,
        *confirmation, *options,
    )


def assert_removed(repo, result, response, expected="released"):
    assert outcome(response)[:2] == (0, expected), response
    assert not os.path.lexists(result.path)
    assert f"worktree {result.path}" not in git(repo, "worktree", "list", "--porcelain").splitlines()


def checkout_bytes(path):
    entries = {}
    for root, directories, files in os.walk(path):
        for name in directories + files:
            entry = Path(root) / name
            if entry.is_symlink():
                entries[entry] = entry.readlink()
            elif entry.is_file():
                entries[entry] = entry.read_bytes()
    return entries


def assert_retained(repo, result, *options, branch: str | None = "orders", **kwargs):
    refs = git(repo, "show-ref")
    registrations = git(repo, "worktree", "list", "--porcelain")
    before = checkout_bytes(result.path)
    response = cleanup(repo, result, *options, **kwargs)
    assert_refused(response, result.path, branch)
    assert checkout_bytes(result.path) == before
    assert git(repo, "show-ref") == refs
    assert git(repo, "worktree", "list", "--porcelain") == registrations
    assert slots(repo, "orders") == [result.slot]


def test_keep_the_checkout_and_receipt_when_a_clean_filter_hides_a_same_length_edit(repo, generated):
    result, output = generated
    git(repo, "config", "filter.billing.clean", "sed 's/^personal$/accepted/'")
    (result.path / ".gitattributes").write_text("invoice filter=billing\n")
    git(result.path, "add", ".gitattributes")
    git(result.path, "commit", "-qm", "normalize invoice")
    result = Result(result.path, result.slot, git(result.path, "rev-parse", "HEAD"))
    git(repo, "merge", "--ff-only", result.tip)
    (result.path / "invoice").write_bytes(b"personal")
    assert git(result.path, "show", ":invoice") == "accepted"
    assert git(result.path, "status", "--porcelain") == ""
    receipt = repo / ".git" / f"worktree-{result.slot}.json"
    original = receipt.read_bytes()
    assert_retained(repo, result, "--output", output_receipt())
    assert receipt.read_bytes() == original
    assert output.read_bytes() == b"reproducible report"


@pytest.mark.parametrize("algorithm", ["sha1", "sha256"])
def test_remove_unchanged_binary_executable_and_dangling_link_with_special_names(repo, monkeypatch, algorithm):
    monkeypatch.setenv("GIT_DEFAULT_HASH", algorithm)
    repo = repository(repo.parent / algorithm)
    path, slot = checkout(repo, "orders", "--destination", "main")
    (path / "report\twith\nlines").write_bytes(b"\x00\xff\xfe")
    (path / "export").write_bytes(b"export orders")
    (path / "export").chmod(0o755)
    (path / "latest").symlink_to("missing target")
    git(path, "add", "--all")
    git(path, "commit", "-qm", "add export fixtures")
    result = Result(path, slot, git(path, "rev-parse", "HEAD"))
    git(repo, "merge", "--ff-only", result.tip)
    assert_removed(repo, result, cleanup(repo, result))


def test_keep_a_changed_link_when_git_caches_the_same_size_and_timestamp(repo):
    git(repo, "config", "core.trustctime", "false")
    git(repo, "config", "core.checkStat", "minimal")
    path, slot = checkout(repo, "orders", "--destination", "main")
    link = path / "latest"
    link.symlink_to("April")
    os.utime(link, (100, 100), follow_symlinks=False)
    git(path, "add", "latest")
    git(path, "commit", "-qm", "publish monthly report")
    result = Result(path, slot, git(path, "rev-parse", "HEAD"))
    git(repo, "merge", "--ff-only", result.tip)
    link.unlink()
    link.symlink_to("March")
    os.utime(link, (100, 100), follow_symlinks=False)
    assert git(path, "status", "--porcelain") == ""
    assert_retained(repo, result)


def test_keep_local_executable_permissions_when_git_ignores_mode_changes(repo, integrated):
    git(repo, "config", "core.fileMode", "false")
    invoice = integrated.path / "invoice"
    invoice.chmod(0o755)
    assert git(integrated.path, "status", "--porcelain") == ""
    assert_retained(repo, integrated)
    assert invoice.stat().st_mode & 0o100


def test_inspect_progress_only_at_the_pinned_descendant_and_keep_the_original_base(repo):
    result = completed_work(repo)
    assert_refused(lifecycle(repo, "inspect", Reservation("orders", result.slot)), result.path, "orders")
    response = lifecycle(repo, "inspect", Reservation("orders", result.slot), "--expected-tip", result.tip)
    ready(response, result.path)
    assert response[1]["base"] == git(repo, "rev-parse", "main")
    assert_refused(lifecycle(repo, "inspect", Reservation("orders", result.slot)), result.path, "orders")


@pytest.mark.parametrize("change", ["stale", "unrelated", "branch", "identity", "link", "abbreviated"])
def test_a_pinned_tip_still_requires_the_owned_checkout_and_original_history(repo, dependencies, change):
    result = completed_work(repo, *dependencies)
    path = result.path
    pin = result.tip
    if change == "stale":
        git(path, "commit", "--allow-empty", "-qm", "unobserved change")
    if change == "unrelated":
        pin = git(repo, "commit-tree", "HEAD^{tree}", "-m", "unrelated history")
        git(path, "update-ref", "HEAD", pin)
    if change == "branch":
        git(path, "switch", "-qc", "another")
    if change == "identity":
        replace_checkout(path)
    if change == "link":
        (path / "vendor").unlink()
    if change == "abbreviated":
        pin = pin[:12]
    response = lifecycle(repo, "inspect", Reservation("orders", result.slot), "--expected-tip", pin)
    assert_refused(response, path, "orders")


def test_retire_a_task_merged_in_a_separate_checkout_and_keep_both_indexes_and_edits(repo):
    primary = git(repo, "rev-parse", "main")
    integration, _ = checkout(repo, "feature", "--kind", "pr", "--destination", "origin/feature")
    result = completed_work(repo, "--destination", "feature")
    git(integration, "merge", "--no-ff", "-qm", "integrate orders", result.tip)
    merged = git(integration, "rev-parse", "HEAD")
    for root in (repo, integration):
        (root / "draft").write_text("staged")
        git(root, "add", "draft")
        (root / "draft").write_text("working edits")
    assert_removed(repo, result, cleanup(repo, result))
    assert git(repo, "branch", "--list", "orders") == ""
    for root, tip in ((repo, primary), (integration, merged)):
        assert git(root, "rev-parse", "HEAD") == tip
        assert git(root, "show", ":draft") == "staged"
        assert (root / "draft").read_text() == "working edits"


def test_remove_an_integrated_task_and_delete_only_its_temporary_branch_from_a_stale_caller(repo):
    caller = caller_checkout(repo)
    result = completed_work(repo, "--destination", "main")
    git(repo, "merge", "--ff-only", result.tip)
    git(repo, "commit", "--allow-empty", "-qm", "later integration")
    before = git(repo, "rev-parse", "main")
    assert git(caller, "rev-parse", "HEAD") != result.tip
    response = cleanup(caller, result)
    assert_removed(repo, result, response)
    assert git(repo, "branch", "--list", "orders") == ""
    assert git(repo, "rev-parse", "main") == before


@pytest.fixture
def dependencies(repo):
    (repo / ".git/info").mkdir(exist_ok=True)
    (repo / ".git/info/exclude").write_text("node_modules/\nvendor/\n.env*\n")
    for name in ("node_modules", "vendor"):
        (repo / name).mkdir()
        (repo / name / "package").write_text(name)
    return "--require", "node_modules", "--require", "vendor"


@pytest.fixture
def provisioned(repo, dependencies):
    result = completed_work(repo, "--destination", "main", *dependencies)
    git(repo, "merge", "--ff-only", result.tip)
    return result


def test_release_an_integrated_checkout_and_preserve_both_dependency_directories(repo, provisioned):
    for name in ("node_modules", "vendor"):
        assert (provisioned.path / name).readlink() == repo / name
    assert_removed(repo, provisioned, cleanup(repo, provisioned))
    assert git(repo, "branch", "--list", "orders") == ""
    assert git(repo, "rev-parse", "main") == provisioned.tip
    for name in ("node_modules", "vendor"):
        assert (repo / name / "package").read_text() == name


@pytest.mark.parametrize("change", ["same-target", "redirected", "missing", "directory", "new-source", "source-link"])
def test_inspection_and_cleanup_refuse_a_changed_dependency_even_at_the_original_path(repo, dependencies, change):
    path, slot = checkout(repo, "orders", "--destination", "main", *dependencies)
    source = repo / "vendor"
    link = path / "vendor"
    if change in ("new-source", "source-link"):
        original = source.rename(repo / "original")
        if change == "source-link":
            source.symlink_to(original)
        else:
            source.mkdir()
            (source / "package").write_bytes(b"replacement")
    else:
        link.rename(repo / "original-link")
        if change == "same-target":
            link.symlink_to(source)
        elif change == "redirected":
            link.symlink_to(repo / "node_modules")
        elif change == "directory":
            link.mkdir()
            (link / "private").write_bytes(b"local")
    before = checkout_bytes(path)
    sources = checkout_bytes(source)
    assert_refused(lifecycle(repo, "inspect", Reservation("orders", slot)), path, "orders")
    assert checkout_bytes(path) == before
    assert_retained(repo, Result(path, slot, git(path, "rev-parse", "HEAD")))
    assert checkout_bytes(source) == sources
    assert (repo / "node_modules/package").read_text() == "node_modules"


@pytest.mark.parametrize("blocker", ["ignored-secret", "foreign-link", "staged", "unstaged"])
def test_keep_every_required_link_when_other_local_work_blocks_removal(repo, provisioned, blocker):
    path = provisioned.path
    if blocker == "ignored-secret":
        (path / ".env.local").write_bytes(b"private")
    elif blocker == "foreign-link":
        (path / "another-package").symlink_to(repo / "vendor")
    else:
        (path / "invoice").write_bytes(b"draft")
        if blocker == "staged":
            git(path, "add", "invoice")
    links = [path / "node_modules", path / "vendor"]
    identities = [link.lstat().st_ino for link in links]
    assert_retained(repo, provisioned)
    assert [link.lstat().st_ino for link in links] == identities


def output_receipt(name="build/report", run="spring"):
    return json.dumps({
        "run": run, "path": name, "sha256": hashlib.sha256(b"reproducible report").hexdigest(),
    })


@pytest.fixture
def generated(repo):
    (repo / ".git/info").mkdir(exist_ok=True)
    (repo / ".git/info/exclude").write_text("build/\nignored/\n")
    result = completed_work(repo, "--destination", "main", "--expected-output", output_receipt())
    git(repo, "merge", "--ff-only", result.tip)
    output = result.path / "build/report"
    output.parent.mkdir()
    output.write_bytes(b"reproducible report")
    return result, output


def test_release_only_the_integrated_task_with_a_verified_output_while_its_sibling_writes(repo, generated):
    result, output = generated
    sibling, sibling_slot = checkout(repo, "billing")
    (sibling / "draft").write_bytes(b"in progress")
    slots(repo, "batch", LIMIT - 2)
    response = cleanup(repo, result, "--output", output_receipt())
    assert_removed(repo, result, response)
    assert (sibling / "draft").read_bytes() == b"in progress"
    assert slots(repo, "billing") == [sibling_slot]
    assert outcome(reserve(repo, "next")) == (0, "reserved", 1)
    assert outcome(reserve(repo, "overflow")) == (0, "queued", 0)


@pytest.mark.parametrize("change", ["unknown", "edited", "other-run", "nested-secret", "symlink"])
def test_keep_unverified_outputs_and_private_files_inside_ignored_directories(repo, generated, change):
    result, output = generated
    receipt = output_receipt(run="winter" if change == "other-run" else "spring")
    if change == "edited":
        output.write_bytes(b"user changes")
        receipt = json.dumps({**json.loads(receipt), "sha256": hashlib.sha256(output.read_bytes()).hexdigest()})
    if change == "nested-secret":
        (output.parent / ".env.local").write_bytes(b"private")
    target = repo.parent / "outside"
    if change == "symlink":
        output.rename(target)
        output.symlink_to(target)
    options = [] if change == "unknown" else ["--output", receipt]
    assert_retained(repo, result, *options)
    if change == "symlink":
        assert target.read_bytes() == b"reproducible report"


@pytest.mark.parametrize("name", ["build/report", "build/.env", "build/evidence.log", "build/notes"])
def test_a_matching_digest_supplied_at_cleanup_cannot_claim_a_previously_unknown_file(repo, integrated, name):
    with (repo / ".git/info/exclude").open("a") as rules:
        rules.write("build/\n")
    (integrated.path / "build").mkdir()
    (integrated.path / name).write_bytes(b"reproducible report")
    assert_retained(repo, integrated, "--output", output_receipt(name))


def local_publication(repo):
    result = completed_work(repo, "--kind", "pr", "--destination", "origin/orders")
    remote = repo.parent / "publication.git"
    git(repo, "clone", "-q", "--bare", "--no-local", repo, remote)
    git(repo, "remote", "add", "origin", remote)
    git(repo, "fetch", "-q", "origin")
    return result, remote


@pytest.fixture
def child_origin(repo):
    git(repo, "switch", "-qc", "orders")
    git(repo, "commit", "--allow-empty", "-qm", "published child")
    git(repo, "switch", "-q", "main")
    remote = repo.parent / "child.git"
    git(repo, "clone", "-q", "--bare", "--no-local", repo, remote)
    git(repo, "remote", "add", "origin", remote)
    git(repo, "fetch", "-q", "origin")
    return remote


def reserve_child(repo, *options, destination="origin/orders", kind="pr", base=None):
    slot, = slots(repo, "orders")
    return create(
        repo, Reservation("orders", slot), "--kind", kind, "--destination", destination,
        *options, base=base or git(repo, "rev-parse", "orders"),
    )


@pytest.mark.parametrize("behind", [False, True])
def test_reserve_an_idle_pr_at_its_local_tip_then_retire_only_the_checkout_after_publication(repo, child_origin, behind):
    published = git(child_origin, "rev-parse", "orders")
    if behind:
        git(repo, "update-ref", "refs/heads/orders", "main")
    start = git(repo, "rev-parse", "orders")
    path = repo / ".worktrees/spring-orders"
    ready(reserve_child(repo, "--existing-pr"), path)
    ready(reserve_child(repo, "--existing-pr"), path)
    assert git(path, "branch", "--show-current") == "orders"
    assert git(path, "rev-parse", "HEAD") == start
    git(path, "merge", "--ff-only", published)
    slot, = slots(repo, "orders")
    result = Result(path, slot, published)
    assert_removed(repo, result, cleanup(repo, result))
    for root in (repo, child_origin):
        assert git(root, "rev-parse", "refs/heads/orders") == published


def child_state(repo, remote):
    return (
        git(repo, "show-ref"), git(remote, "show-ref"), git(repo, "worktree", "list", "--porcelain"),
        checkout_bytes(repo / ".worktrees"), checkout_bytes(repo.parent / "caller"),
    )


@pytest.mark.parametrize("change", [
    "default", "occupied", "foreign-checkout", "diverged", "wrong-base", "stale-tracking",
    "stale-remote", "other-destination", "task", "detached", "offline", "missing-local",
])
def test_refuse_unsafe_pr_reuse_and_preserve_branches_and_working_files(repo, child_origin, change):
    path = repo / ".worktrees/spring-orders"
    options = [] if change == "default" else ["--existing-pr"]
    base = git(repo, "rev-parse", "orders")
    if change in ("occupied", "foreign-checkout"):
        caller = path if change == "foreign-checkout" else repo.parent / "caller"
        git(repo, "worktree", "add", "-q", caller, "orders")
        (caller / "notes").write_text("user edits")
    if change == "diverged":
        git(repo, "commit", "--allow-empty", "-qm", "independent work")
        base = git(repo, "rev-parse", "main")
        git(repo, "update-ref", "refs/heads/orders", base)
    if change == "wrong-base":
        base = git(repo, "rev-parse", "main")
    if change == "stale-tracking":
        git(repo, "update-ref", "refs/heads/orders", "main")
        git(repo, "update-ref", "refs/remotes/origin/orders", "main")
        base = git(repo, "rev-parse", "main")
    if change == "stale-remote":
        git(child_origin, "update-ref", "refs/heads/orders", "main")
    if change == "offline":
        git(repo, "remote", "set-url", "origin", repo.parent / "missing.git")
    if change == "missing-local":
        git(repo, "branch", "-D", "orders")
    if change == "detached":
        options.append("--detach")
    destination = "origin/main" if change == "other-destination" else "origin/orders"
    kind = "task" if change == "task" else "pr"
    before = child_state(repo, child_origin)
    response = reserve_child(repo, *options, destination=destination, kind=kind, base=base)
    assert_refused(response, path, None if change == "detached" else "orders")
    assert child_state(repo, child_origin) == before


def test_retry_rechecks_the_published_pr_before_dispatch_and_retains_the_checkout_on_drift(repo, child_origin):
    path = repo / ".worktrees/spring-orders"
    ready(reserve_child(repo, "--existing-pr"), path)
    git(child_origin, "update-ref", "refs/heads/orders", "main")
    before = child_state(repo, child_origin)
    assert_refused(reserve_child(repo, "--existing-pr"), path, "orders")
    assert child_state(repo, child_origin) == before


def test_remove_a_published_pr_checkout_and_keep_both_branches_at_the_accepted_commit(repo):
    result, remote = local_publication(repo)
    response = cleanup(repo, result)
    assert_removed(repo, result, response)
    for root in [repo, remote]:
        assert git(root, "rev-parse", "refs/heads/orders") == result.tip


@pytest.mark.parametrize("change", ["unpublished", "missing", "remote-moved", "local-moved", "local-missing", "offline"])
def test_preserve_the_pr_when_either_branch_cannot_be_verified_at_the_accepted_commit(repo, change):
    result, remote = local_publication(repo)
    if change == "unpublished":
        git(repo, "remote", "remove", "origin")
    if change == "missing":
        git(remote, "update-ref", "-d", "refs/heads/orders")
    if change == "remote-moved":
        git(remote, "update-ref", "refs/heads/orders", "main")
    if change == "local-moved":
        git(result.path, "commit", "--allow-empty", "-qm", "unpublished work")
    if change == "local-missing":
        git(repo, "update-ref", "-d", "refs/heads/orders")
    if change == "offline":
        git(repo, "remote", "set-url", "origin", repo.parent / "missing.git")
    remote_refs = git(remote, "show-ref")
    assert_retained(repo, result)
    assert git(remote, "show-ref") == remote_refs


@pytest.mark.parametrize("change", [
    "staged", "unstaged", "untracked", "ignored", "evidence", "assume-unchanged", "skip-worktree",
])
def test_preserve_local_changes_even_when_git_status_hides_them(repo, integrated, change):
    path = integrated.path
    if change in ("assume-unchanged", "skip-worktree"):
        git(path, "update-index", f"--{change}", "invoice")
        (path / "invoice").write_bytes(b"hidden edits")
        assert git(path, "status", "--porcelain", "--ignored", "--untracked-files=all") == ""
    elif change in ("staged", "unstaged"):
        (path / "invoice").write_bytes(b"local edits")
        if change == "staged":
            git(path, "add", "invoice")
    elif change == "untracked":
        (path / "notes").write_bytes(b"personal")
    else:
        with (repo / ".git/info/exclude").open("a") as rules:
            rules.write("ignored/\n")
        folder = path / "ignored/nested"
        folder.mkdir(parents=True)
        name = ".env.local" if change == "ignored" else "proof.log"
        (folder / name).write_bytes(b"private")
    assert_retained(repo, integrated)


@pytest.mark.parametrize("change", ["wrong-run", "replaced", "locked", "symlink", "index-lock", "foreign-record"])
def test_keep_an_uncertain_checkout_and_its_reservation(repo, integrated, change):
    path = integrated.path
    if change == "replaced":
        replace_checkout(path)
    if change == "locked":
        git(repo, "worktree", "lock", path)
    if change == "index-lock":
        registration = Path(git(path, "rev-parse", "--absolute-git-dir"))
        (registration / "index.lock").touch()
    if change == "foreign-record":
        damage_record(repo / ".git" / f"worktree-{integrated.slot}.json", "owner")
    original = repo.parent / "original"
    if change == "symlink":
        path.rename(original)
        path.symlink_to(original, target_is_directory=True)
    assert_retained(repo, integrated, run="summer" if change == "wrong-run" else "spring")
    if change == "symlink":
        assert path.readlink() == original


@pytest.mark.parametrize("change", ["missing", "unspecified", "merged-elsewhere", "unrelated-base", "conflict"])
def test_require_the_recorded_destination_and_an_unconflicted_task_based_on_the_reserved_commit(repo, change):
    destination = [] if change == "unspecified" else ["--destination", "main"]
    result = completed_work(repo, *destination)
    if change == "unspecified":
        git(repo, "merge", "--ff-only", result.tip)
    if change == "merged-elsewhere":
        git(repo, "switch", "-qc", "other")
        git(repo, "merge", "--ff-only", result.tip)
    if change == "unrelated-base":
        root = git(repo, "commit-tree", "orders^{tree}", "-m", "unrelated")
        git(repo, "update-ref", "refs/heads/orders", root)
        result = Result(result.path, result.slot, git(result.path, "rev-parse", "HEAD"))
        git(repo, "merge", "--allow-unrelated-histories", "-qm", "integrated", result.tip)
    if change == "conflict":
        (repo / "invoice").write_bytes(b"other invoice")
        git(repo, "add", "invoice")
        git(repo, "commit", "-qm", "conflicting invoice")
        git(repo, "merge", "-q", "-s", "ours", "-m", "integrate orders", result.tip)
        merged = subprocess.run(["git", "merge", "main^1"], cwd=result.path, capture_output=True)
        assert merged.returncode == 1 and git(result.path, "ls-files", "-u")
    assert_retained(repo, result)


@pytest.mark.parametrize("hold", ["unaccepted", "worker", "pause", "old-acceptance"])
def test_require_acceptance_of_the_current_tip_and_stopped_writers_before_cleanup(repo, integrated, hold):
    result = integrated
    if hold == "unaccepted":
        result = Result(result.path, result.slot, "")
    if hold == "old-acceptance":
        git(result.path, "commit", "--allow-empty", "-qm", "after acceptance")
        git(repo, "merge", "--ff-only", "orders")
    options = ["--paused"] if hold == "pause" else []
    assert_retained(repo, result, *options, stopped=hold != "worker")


@pytest.mark.parametrize("reuse", [True, False])
def test_retire_a_stopped_detached_verifier_only_at_its_recorded_tip_and_honor_slot_reuse(repo, reuse):
    slots(repo, "batch", LIMIT - 2)
    task, helper = slots(repo, "orders", 2)
    primary = ready(create(repo, Reservation("orders", task)), repo / ".worktrees/spring-orders")
    verification = create(repo, Reservation("orders", helper), "--detach")
    path = ready(verification, Path(verification[1]["path"]))
    result = Result(path, helper, git(path, "rev-parse", "HEAD"))
    options = ["--reuse"] if reuse else []
    response = cleanup(repo, result, *options)
    assert_removed(repo, result, response, "vacant" if reuse else "released")
    assert git(primary, "branch", "--show-current") == "orders"
    if reuse:
        assert slots(repo, "orders", 2) == [task, helper]
        assert outcome(reserve(repo, "next")) == (0, "queued", 0)
        ready(create(repo, Reservation("orders", helper), "--detach"), path)
    else:
        assert slots(repo, "orders") == [task]
        assert outcome(reserve(repo, "next")) == (0, "reserved", 1)


@pytest.mark.parametrize("change", ["unverified", "moved", "running"])
def test_keep_a_detached_checkout_when_the_recorded_result_or_stoppage_is_uncertain(repo, change):
    path, slot = checkout(repo, "orders", "--detach")
    if change == "moved":
        git(path, "commit", "--allow-empty", "-qm", "unexpected commit")
    tip = "" if change == "unverified" else git(path, "rev-parse", "HEAD")
    assert_retained(repo, Result(path, slot, tip), branch=None, stopped=change != "running")


def intercept_git(monkeypatch, result, script):
    wrapper = result.path.parent.parent.parent / "git"
    monkeypatch.setenv("REAL_GIT", shutil.which("git"))
    monkeypatch.setenv("CHECKOUT", str(result.path))
    wrapper.write_text(f'#!/bin/sh\nset -e\n{script}\nexec "$REAL_GIT" "$@"\n')
    wrapper.chmod(0o755)
    monkeypatch.setenv("PATH", str(wrapper.parent) + os.pathsep + os.environ["PATH"])
    return wrapper


def test_refuse_a_dependency_link_replaced_during_inventory_before_unlinking_either_link(repo, provisioned, monkeypatch):
    wrapper = intercept_git(monkeypatch, provisioned, """
case " $* " in
  *" ls-files "*)
    "$REAL_GIT" "$@"
    mv "$0" "$0.triggered"
    mv "$CHECKOUT/vendor" "$CHECKOUT/../../original-link"
    ln -s "$(readlink "$CHECKOUT/../../original-link")" "$CHECKOUT/vendor"
    exit 0 ;;
esac
""")
    response = cleanup(repo, provisioned)
    assert_refused(response, provisioned.path, "orders")
    assert wrapper.with_suffix(".triggered").exists()
    assert (provisioned.path / "vendor").readlink() == repo / "vendor"
    assert (provisioned.path / "vendor").lstat().st_ino != (repo / "original-link").lstat().st_ino
    assert (provisioned.path / "node_modules").readlink() == repo / "node_modules"
    assert git(repo, "rev-parse", "orders") == provisioned.tip


@pytest.mark.parametrize("replacement", [False, True], ids=["resume", "foreign-link"])
def test_resume_after_unlinking_dependencies_only_if_the_paths_stay_vacant(repo, provisioned, monkeypatch, replacement):
    wrapper = intercept_git(monkeypatch, provisioned, """
case " $* " in
  *" worktree remove "*)
    kill -KILL "$PPID"
    exit 1 ;;
esac
""")
    interrupted = subprocess.run(
        [sys.executable, SCRIPT, "cleanup", "--run", "spring", "--item", "orders",
         "--slot", provisioned.slot, "--accepted-tip", provisioned.tip, "--stopped"],
        cwd=repo, capture_output=True, timeout=30,
    )
    assert interrupted.returncode < 0, interrupted
    wrapper.unlink()
    for name in ("node_modules", "vendor"):
        assert not os.path.lexists(provisioned.path / name)
        assert (repo / name / "package").read_text() == name
    assert_retained(repo, provisioned, run="winter")
    if replacement:
        (provisioned.path / "vendor").symlink_to(repo / "vendor")
        assert_retained(repo, provisioned)
    else:
        assert_removed(repo, provisioned, cleanup(repo, provisioned))
        assert git(repo, "branch", "--list", "orders") == ""
    assert (repo / "vendor/package").read_text() == "vendor"


@pytest.mark.parametrize("mutation", ["path", "tip", "file"])
def test_recheck_identity_tip_and_contents_after_the_first_file_inventory(repo, integrated, monkeypatch, mutation):
    monkeypatch.setenv("MUTATION", mutation)
    wrapper = intercept_git(monkeypatch, integrated, """
case " $* " in
  *" ls-files "*)
    "$REAL_GIT" "$@"
    mv "$0" "$0.triggered"
    case "$MUTATION" in
      path)
        mv "$CHECKOUT" "$CHECKOUT.original"
        mkdir "$CHECKOUT"
        cp "$CHECKOUT.original/.git" "$CHECKOUT.original/invoice" "$CHECKOUT/"
        ;;
      tip) "$REAL_GIT" -C "$CHECKOUT" commit -q --allow-empty -m later ;;
      file) printf private > "$CHECKOUT/.env.local" ;;
    esac
    exit 0 ;;
esac
""")
    response = cleanup(repo, integrated)
    assert_refused(response, integrated.path, "orders")
    assert wrapper.with_suffix(".triggered").exists()
    assert (integrated.path / "invoice").read_bytes() == b"accepted"
    assert git(repo, "rev-parse", "orders") == git(integrated.path, "rev-parse", "HEAD")
    if mutation == "path":
        assert (integrated.path.with_suffix(".original") / "invoice").read_bytes() == b"accepted"
    if mutation == "file":
        assert (integrated.path / ".env.local").read_bytes() == b"private"
    if mutation == "tip":
        assert git(repo, "log", "-1", "--format=%s", "orders") == "later"


@pytest.mark.parametrize("point", ["before", "after"])
def test_resume_interrupted_removal_only_for_the_same_run_and_skip_completed_steps(repo, integrated, monkeypatch, point):
    slots(repo, "batch", LIMIT - 1)
    monkeypatch.setenv("INTERRUPTION", point)
    wrapper = intercept_git(monkeypatch, integrated, """
case " $* " in
  *" worktree remove "*)
    if [ "$INTERRUPTION" = after ]; then
        "$REAL_GIT" "$@"
    fi
    kill -KILL "$PPID"
    exit 1 ;;
esac
""")
    interrupted = subprocess.run(
        [sys.executable, SCRIPT, "cleanup", "--run", "spring", "--item", "orders",
         "--slot", integrated.slot, "--accepted-tip", integrated.tip, "--stopped"],
        cwd=repo, capture_output=True, timeout=30,
    )
    assert interrupted.returncode < 0, interrupted
    wrapper.unlink()
    assert integrated.path.exists() == (point == "before")
    assert git(repo, "rev-parse", "orders") == integrated.tip
    assert outcome(reserve(repo, "waiting")) == (0, "queued", 0)
    assert outcome(cleanup(repo, integrated, run="winter"))[:2] == (1, "refused")
    assert git(repo, "rev-parse", "orders") == integrated.tip
    assert_removed(repo, integrated, cleanup(repo, integrated))
    assert git(repo, "branch", "--list", "orders") == ""
    slots(repo, "waiting")
    before = git(repo, "show-ref")
    assert_removed(repo, integrated, cleanup(repo, integrated))
    assert git(repo, "show-ref") == before
    assert outcome(reserve(repo, "overflow")) == (0, "queued", 0)


@pytest.fixture
def deleted_branch_without_confirmation(repo, integrated, monkeypatch):
    wrapper = intercept_git(monkeypatch, integrated, """
case " $* " in
  *" branch -d "*|*" branch --delete "*)
    "$REAL_GIT" "$@"
    exit 1 ;;
esac
""")
    assert_refused(cleanup(repo, integrated), integrated.path, "orders")
    wrapper.unlink()
    assert git(repo, "branch", "--list", "orders") == ""
    assert not integrated.path.exists()
    return integrated


def test_retry_preserves_a_branch_recreated_at_the_same_tip_after_deletion(repo, deleted_branch_without_confirmation):
    result = deleted_branch_without_confirmation
    git(repo, "branch", "orders", result.tip)
    git(repo, "config", "branch.orders.description", "customer follow-up")
    assert_refused(cleanup(repo, result), result.path, "orders")
    assert git(repo, "rev-parse", "refs/heads/orders") == result.tip
    assert git(repo, "config", "branch.orders.description") == "customer follow-up"
    assert slots(repo, "orders") == [result.slot]


def test_retry_releases_the_slot_once_when_the_deleted_branch_stays_absent(repo, deleted_branch_without_confirmation):
    result = deleted_branch_without_confirmation
    slots(repo, "batch", LIMIT - 1)
    assert_removed(repo, result, cleanup(repo, result))
    slots(repo, "waiting")
    assert_removed(repo, result, cleanup(repo, result))
    assert git(repo, "branch", "--list", "orders") == ""
    assert outcome(reserve(repo, "extra")) == (0, "queued", 0)


def test_keep_the_branch_and_slot_when_unforced_removal_fails_then_reconcile_before_retry(repo, integrated, monkeypatch):
    slots(repo, "batch", LIMIT - 1)
    wrapper = intercept_git(monkeypatch, integrated, """
case " $* " in
  *" worktree remove "*) exit 1 ;;
esac
""")
    assert_retained(repo, integrated)
    assert outcome(reserve(repo, "waiting")) == (0, "queued", 0)
    wrapper.unlink()
    assert_removed(repo, integrated, cleanup(repo, integrated))
    assert git(repo, "branch", "--list", "orders") == ""
    assert outcome(reserve(repo, "waiting")) == (0, "reserved", 1)


@pytest.mark.parametrize("failure", ["branch-moved", "destination-rewound", "deletion-failed"])
def test_preserve_the_task_branch_if_refs_change_after_removal_or_safe_deletion_fails(repo, integrated, monkeypatch, failure):
    git(repo, "commit", "--allow-empty", "-qm", "later main")
    later = git(repo, "rev-parse", "main")
    monkeypatch.setenv("FAILURE", failure)
    intercept_git(monkeypatch, integrated, """
case " $* " in
  *" worktree remove "*)
    "$REAL_GIT" "$@"
    case "$FAILURE" in
      branch-moved) "$REAL_GIT" update-ref refs/heads/orders main ;;
      destination-rewound) "$REAL_GIT" update-ref refs/heads/main main~2 ;;
    esac
    exit 0 ;;
  *" branch -d "*|*" branch --delete "*) exit 1 ;;
esac
""")
    response = cleanup(repo, integrated)
    assert_refused(response, integrated.path, "orders")
    assert not integrated.path.exists()
    expected = later if failure == "branch-moved" else integrated.tip
    assert git(repo, "rev-parse", "refs/heads/orders") == expected
    assert slots(repo, "orders") == [integrated.slot]

from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, replace
import errno
import fcntl
from functools import partial
import json
import os
from pathlib import Path
import stat
import subprocess
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from supervision.checkpoint import Checkpoint, CheckpointError, Intent, Key, Outcome, Snapshot
from supervision.checkpoint import Need, PendingNeed, Unresolved
from supervision.decision import Action, Client, Owner


OWNER = Owner(Client.CODEX, "/work/shop", "session-3", "client-1", "publish-7")
CREATE = Intent("publish-orders", "shop/orders", "create-pr")
EDIT = Intent("publish-orders", "shop/orders", "update-body")
OTHER = Intent("publish-orders", "shop/inventory", "create-pr")
STEP = "orders-published"
CONTINUE = Key(Action.CONTINUE, STEP)


@pytest.fixture
def store(tmp_path):
    root = tmp_path / "private"
    root.mkdir(mode=0o700)
    return Checkpoint(root, OWNER)


@pytest.fixture
def evidence(store):
    receipt = store.root / "orders.receipt"
    receipt.write_text("private response secret")
    receipt.chmod(0o600)
    return receipt


def saved_record(store):
    records = list(store.root.rglob("*.json"))
    assert len(records) == 1
    return records[0]


def seed_history(*, store, snapshot):
    record = store.root / f"{store.owner.run}.json"
    lock = store.root / f"{store.owner.run}.lock"
    lock.touch(mode=0o600, exist_ok=False)
    record.touch(mode=0o600, exist_ok=False)
    data = {
        "schema": 1,
        "version": snapshot.version,
        "owner": asdict(snapshot.owner),
        "step": None,
        "pending": [asdict(intent) for intent in snapshot.pending],
        "spent_steps": [],
        "spent_operations": [],
        "outcomes": [],
    }
    record.write_text(json.dumps(data))
    return record, lock


@pytest.fixture
def initial_record(store):
    return seed_history(store=store, snapshot=Snapshot(OWNER, version=1))


@pytest.fixture
def pending_record(store):
    return seed_history(store=store, snapshot=Snapshot(OWNER, version=2, pending=frozenset({CREATE})))


def published(*, store, evidence):
    initial = store.start(is_new_run=True)
    pending = store.begin(intent=CREATE, expected_version=initial.version)
    return store.confirm(intent=CREATE, expected_version=pending.version, step=STEP, evidence=evidence)


def attempt_reservation(*, root, version):
    store = Checkpoint(root, OWNER)
    print("ready", flush=True)
    input()
    try:
        store.reserve(key=Key(Action.RETRY, CREATE.operation), expected_version=version)
    except CheckpointError:
        return "refused"
    return "reserved"


def test_admits_one_winner_across_concurrent_repeated_and_reordered_requests(store):
    initial = store.start(is_new_run=True)
    pending = store.begin(intent=CREATE, expected_version=initial.version)
    args = [sys.executable, __file__, str(store.root), str(pending.version)]
    with subprocess.Popen(args, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True) as first, \
            subprocess.Popen(args, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True) as second:
        for child in (first, second):
            assert child.stdout is not None
            assert child.stdout.readline().strip() == "ready"
        for child in (first, second):
            assert child.stdin is not None
            child.stdin.write("go\n")
            child.stdin.flush()
        results = [child.communicate(timeout=10)[0].strip() for child in (first, second)]
        assert first.returncode == second.returncode == 0
    assert sorted(results) == ["refused", "reserved"]
    current = store.read()
    assert current.version == pending.version + 1
    assert current.spent_operations == {(OWNER.run, CREATE.operation)}
    for version in (initial.version, pending.version, current.version):
        with pytest.raises(CheckpointError):
            store.reserve(key=Key(Action.RETRY, CREATE.operation), expected_version=version)
    assert store.read() == current


def test_preserves_spent_allowances_across_compaction_crashes_and_session_handoff(*, store, evidence):
    progress = published(store=store, evidence=evidence)
    continued = store.reserve(key=CONTINUE, expected_version=progress.version)
    pending = store.begin(intent=EDIT, expected_version=continued.version)
    retry = Key(Action.RETRY, EDIT.operation)
    reserved = store.reserve(key=retry, expected_version=pending.version)
    resumed = Checkpoint(store.root, OWNER).start(is_new_run=False)
    assert resumed.spent_steps == {(OWNER.run, STEP)}
    assert resumed.spent_operations == {(OWNER.run, EDIT.operation)}
    assert resumed == reserved
    successor = Checkpoint(store.root, replace(OWNER, session="session-4", instance="client-2"))
    transferred = successor.handoff(previous=OWNER, expected_version=resumed.version)
    assert transferred.owner == successor.owner
    assert transferred.version == resumed.version + 1
    assert transferred.pending == {EDIT}
    assert transferred.outcomes == resumed.outcomes
    assert transferred.spent_steps == resumed.spent_steps
    assert transferred.spent_operations == resumed.spent_operations
    for key in (CONTINUE, retry):
        with pytest.raises(CheckpointError):
            successor.reserve(key=key, expected_version=transferred.version)
    with pytest.raises(CheckpointError):
        store.begin(intent=OTHER, expected_version=transferred.version)
    assert successor.read() == transferred


def test_keeps_distinct_operations_and_verified_steps_independent(*, store, evidence):
    progress = published(store=store, evidence=evidence)
    continued = store.reserve(key=CONTINUE, expected_version=progress.version)
    editing = store.begin(intent=EDIT, expected_version=continued.version)
    reserved = store.reserve(key=Key(Action.RETRY, EDIT.operation), expected_version=editing.version)
    creating = store.begin(intent=OTHER, expected_version=reserved.version)
    retried = store.reserve(key=Key(Action.RETRY, OTHER.operation), expected_version=creating.version)
    inventory = store.root / "inventory.receipt"
    inventory.touch(mode=0o600)
    next_step = "inventory-published"
    verified = store.confirm(intent=OTHER, expected_version=retried.version, step=next_step, evidence=inventory)
    current = store.reserve(key=Key(Action.CONTINUE, next_step), expected_version=verified.version)
    assert current.pending == {EDIT}
    assert current.spent_operations == {(OWNER.run, EDIT.operation), (OWNER.run, OTHER.operation)}
    assert current.spent_steps == {(OWNER.run, STEP), (OWNER.run, next_step)}


def test_keeps_pending_actions_separate_from_verified_results_after_interruption(*, store, evidence):
    progress = published(store=store, evidence=evidence)
    pending = store.begin(intent=EDIT, expected_version=progress.version)
    resumed = Checkpoint(store.root, OWNER).read()
    assert resumed.pending == {EDIT}
    assert resumed.step == STEP
    assert resumed.version == pending.version
    assert resumed.outcomes == (Outcome(CREATE, STEP, evidence),)
    assert b"private response secret" not in saved_record(store).read_bytes()


def test_rejects_unsafe_paths_without_granting_work_or_touching_the_destination(*, store, tmp_path):
    outside = tmp_path / "outside"
    outside.mkdir(mode=0o700)
    alias = tmp_path / "alias"
    alias.symlink_to(outside)
    for root in (alias, alias / "runs", store.root / ".." / "outside"):
        with pytest.raises(CheckpointError):
            Checkpoint(root, OWNER).start(is_new_run=True)
    assert list(outside.iterdir()) == []


@pytest.mark.parametrize("client", [Client.CLAUDE, Client.CODEX])
def test_only_a_proven_new_run_can_initialize_a_private_record(*, store, client):
    run = Checkpoint(store.root, replace(OWNER, client=client))
    with pytest.raises(CheckpointError):
        run.start(is_new_run=False)
    with pytest.raises(CheckpointError):
        run.read()
    first = run.start(is_new_run=True)
    assert first.version == 1
    assert first.owner == run.owner
    assert first.step is None
    assert run.read() == first
    with pytest.raises(CheckpointError):
        run.start(is_new_run=True)
    assert saved_record(run) == run.root / f"{run.owner.run}.json"
    assert (run.root / f"{run.owner.run}.lock").is_file()
    for path in store.root.rglob("*"):
        assert stat.S_IMODE(path.stat().st_mode) & 0o077 == 0


def test_an_existing_private_record_accepts_the_first_intent(*, store, initial_record):
    assert store.read() == Snapshot(OWNER, version=1)
    updated = store.begin(intent=CREATE, expected_version=1)
    assert updated.pending == {CREATE}
    assert store.read() == updated


def test_an_existing_pending_intent_accepts_one_reservation(*, store, pending_record):
    assert store.read() == Snapshot(OWNER, version=2, pending=frozenset({CREATE}))
    updated = store.reserve(key=Key(Action.RETRY, CREATE.operation), expected_version=2)
    assert updated.spent_operations == {(OWNER.run, CREATE.operation)}
    assert store.read() == updated


@pytest.mark.parametrize("change", [
    {"client": Client.CLAUDE}, {"repository": "/work/other"}, {"session": "another"},
    {"instance": "client-2"}, {"run": "publish-8"},
])
def test_a_different_owner_cannot_read_or_update_the_original_record(*, store, change):
    first = store.start(is_new_run=True)
    stranger = Checkpoint(store.root, replace(OWNER, **change))
    with pytest.raises(CheckpointError):
        stranger.read()
    with pytest.raises(CheckpointError):
        stranger.begin(intent=CREATE, expected_version=first.version)
    assert store.read() == first


@pytest.mark.parametrize("change", [
    {"run": "../outside"}, {"run": "/absolute"}, {"session": "a/b"},
    {"instance": " "}, {"repository": "relative"}, {"session": "user\ntranscript"},
])
def test_invalid_ownership_cannot_create_state(*, store, change):
    with pytest.raises(CheckpointError):
        Checkpoint(store.root, replace(OWNER, **change)).start(is_new_run=True)
    assert list(store.root.iterdir()) == []


def test_independent_runs_do_not_share_allowances_or_history(*, store, evidence):
    progress = published(store=store, evidence=evidence)
    spent = store.reserve(key=CONTINUE, expected_version=progress.version)
    independent = Checkpoint(store.root, replace(OWNER, run="publish-8"))
    other = published(store=independent, evidence=evidence)
    assert independent.reserve(key=CONTINUE, expected_version=other.version).spent_steps == {("publish-8", STEP)}
    assert store.read() == spent


@pytest.mark.parametrize("change", [
    {"session": "another"}, {"instance": "unknown"}, {"run": "publish-8"},
    {"client": Client.CLAUDE}, {"repository": "/work/other"},
])
def test_handoff_must_prove_the_exact_previous_owner(*, store, change):
    first = store.start(is_new_run=True)
    successor = Checkpoint(store.root, replace(OWNER, session="session-5"))
    with pytest.raises(CheckpointError):
        successor.handoff(previous=replace(OWNER, **change), expected_version=first.version)
    assert store.read() == first


@pytest.mark.parametrize("change", [
    {"client": Client.CLAUDE}, {"repository": "/work/other"}, {"run": "publish-8"},
])
def test_handoff_cannot_move_history_to_a_different_scope(*, store, change):
    first = store.start(is_new_run=True)
    with pytest.raises(CheckpointError):
        Checkpoint(store.root, replace(OWNER, **change)).handoff(previous=OWNER, expected_version=first.version)
    assert store.read() == first


def test_a_stale_writer_cannot_confirm_reserve_or_transfer_after_a_new_intent(*, store, evidence):
    first = store.start(is_new_run=True)
    pending = store.begin(intent=CREATE, expected_version=first.version)
    newer = store.begin(intent=OTHER, expected_version=pending.version)
    with pytest.raises(CheckpointError):
        store.confirm(intent=CREATE, expected_version=pending.version, step=STEP, evidence=evidence)
    with pytest.raises(CheckpointError):
        store.reserve(key=Key(Action.RETRY, CREATE.operation), expected_version=pending.version)
    with pytest.raises(CheckpointError):
        Checkpoint(store.root, replace(OWNER, session="session-5")).handoff(previous=OWNER, expected_version=pending.version)
    assert store.read() == newer


@pytest.mark.parametrize("invalid", [True, 1.0, 0, -1, 2])
def test_requires_an_exact_integer_version_for_each_new_intent(*, store, invalid):
    first = store.start(is_new_run=True)
    with pytest.raises(CheckpointError):
        store.begin(intent=CREATE, expected_version=invalid)
    assert store.read() == first


@pytest.mark.parametrize("key", [
    Key(Action.CONTINUE, "never-verified"), Key(Action.RETRY, EDIT.operation),
    Key(Action.RETRY, CREATE.operation), Key(Action.REPORT, STEP),
])
def test_reservation_requires_a_current_verified_step_or_matching_pending_operation(*, store, evidence, key):
    verified = published(store=store, evidence=evidence)
    with pytest.raises(CheckpointError):
        store.reserve(key=key, expected_version=verified.version)
    assert store.read() == verified


def test_renaming_an_interrupted_retry_cannot_grant_a_retry_of_the_retry(store):
    first = store.start(is_new_run=True)
    pending = store.begin(intent=CREATE, expected_version=first.version)
    reserved = store.reserve(key=Key(Action.RETRY, CREATE.operation), expected_version=pending.version)
    renamed = replace(CREATE, original="retry-publish-orders")
    with pytest.raises(CheckpointError):
        store.begin(intent=renamed, expected_version=reserved.version)
    with pytest.raises(CheckpointError):
        store.reserve(key=Key(Action.RETRY, renamed.operation), expected_version=reserved.version)
    assert store.read() == reserved


def test_operation_identity_keeps_target_and_effect_boundaries_even_with_punctuation():
    original = Intent("publish", "shop:orders", "create")
    different = Intent("publish", "shop", "orders:create")
    assert original.operation != different.operation


@pytest.mark.parametrize("observed", [OTHER, EDIT, replace(CREATE, original="another-publication")])
def test_evidence_for_a_different_intent_cannot_advance_the_verified_step(*, store, evidence, observed):
    first = store.start(is_new_run=True)
    pending = store.begin(intent=CREATE, expected_version=first.version)
    with pytest.raises(CheckpointError):
        store.confirm(intent=observed, expected_version=pending.version, step=STEP, evidence=evidence)
    assert store.read() == pending


def test_a_replayed_receipt_cannot_advance_progress_twice(*, store, evidence):
    verified = published(store=store, evidence=evidence)
    with pytest.raises(CheckpointError):
        store.confirm(intent=CREATE, expected_version=verified.version, step="another-step", evidence=evidence)
    assert store.read() == verified


@pytest.mark.parametrize("reference", ["outside", "symlink", "missing", "directory", "shared"])
def test_requires_private_local_evidence_before_advancing_progress(*, store, tmp_path, reference):
    external = tmp_path / "external"
    external.touch(mode=0o600)
    link = store.root / "linked"
    link.symlink_to(external)
    shared = store.root / "shared"
    shared.touch()
    shared.chmod(0o644)
    paths = {"outside": external, "symlink": link, "missing": store.root / "absent",
             "directory": store.root, "shared": shared}
    first = store.start(is_new_run=True)
    pending = store.begin(intent=CREATE, expected_version=first.version)
    with pytest.raises(CheckpointError):
        store.confirm(intent=CREATE, expected_version=pending.version, step=STEP, evidence=paths[reference])
    assert store.read() == pending


@pytest.mark.parametrize("field", ["original", "target", "effect"])
def test_refuses_to_save_raw_payloads_in_operation_identifiers(*, store, field):
    first = store.start(is_new_run=True)
    payload = "user transcript\nAuthorization: private-token"
    with pytest.raises(CheckpointError):
        store.begin(intent=replace(CREATE, **{field: payload}), expected_version=first.version)
    assert payload.encode() not in saved_record(store).read_bytes()
    assert store.read() == first


@pytest.mark.parametrize("raw", [b"", b"{", b"\xff", b'{"schema":999}', b'{"schema":0}'])
def test_unreadable_or_unknown_records_are_preserved_for_reconciliation(*, store, initial_record, raw):
    record, _ = initial_record
    record.write_bytes(raw)
    with pytest.raises(CheckpointError):
        store.read()
    with pytest.raises(CheckpointError):
        store.start(is_new_run=True)
    with pytest.raises(CheckpointError):
        store.begin(intent=CREATE, expected_version=1)
    assert record.read_bytes() == raw


def test_missing_spent_history_cannot_restore_retry_authority(*, store, pending_record):
    record, _ = pending_record
    key = Key(Action.RETRY, CREATE.operation)
    spent = store.reserve(key=key, expected_version=2)
    data = json.loads(record.read_bytes())
    del data["spent_operations"]
    record.write_text(json.dumps(data))
    with pytest.raises(CheckpointError):
        store.reserve(key=key, expected_version=spent.version)
    assert json.loads(record.read_bytes()) == data


def test_a_complete_record_copied_from_another_run_grants_no_authority(*, store, tmp_path, initial_record):
    original, _ = initial_record
    private = tmp_path / "other"
    private.mkdir(mode=0o700)
    stranger = Checkpoint(private, replace(OWNER, run="other-run"))
    other_record, _ = seed_history(store=stranger, snapshot=Snapshot(stranger.owner, version=1))
    foreign = other_record.read_bytes()
    original.write_bytes(foreign)
    with pytest.raises(CheckpointError):
        store.read()
    with pytest.raises(CheckpointError):
        store.begin(intent=CREATE, expected_version=1)
    assert original.read_bytes() == foreign


def test_a_disappearing_checkpoint_cannot_be_reinitialized_on_resume(*, store, pending_record):
    record, _ = pending_record
    record.unlink()
    with pytest.raises(CheckpointError):
        store.start(is_new_run=False)
    with pytest.raises(CheckpointError):
        store.reserve(key=Key(Action.RETRY, CREATE.operation), expected_version=2)


@pytest.mark.parametrize("entry", ["record", "lock"])
def test_refuses_redirected_state_and_locks_without_changing_the_destination(
    *, store, tmp_path, entry, initial_record,
):
    record, lock = initial_record
    external = tmp_path / "outside"
    external.write_bytes(record.read_bytes())
    external.chmod(0o600)
    original = external.read_bytes()
    path = record if entry == "record" else lock
    path.unlink()
    path.symlink_to(external)
    with pytest.raises(CheckpointError):
        store.begin(intent=CREATE, expected_version=1)
    assert path.is_symlink()
    assert external.read_bytes() == original


@pytest.mark.parametrize("entry", ["directory", "record", "lock"])
def test_shared_files_and_directories_cannot_authorize_work(*, store, entry, initial_record):
    record, lock = initial_record
    paths = {"directory": store.root, "record": record, "lock": lock}
    paths[entry].chmod(0o755 if entry == "directory" else 0o644)
    with pytest.raises(CheckpointError):
        store.begin(intent=CREATE, expected_version=1)


def test_a_different_local_user_cannot_claim_existing_history(*, store, monkeypatch, initial_record):
    first = store.read()
    other_uid = os.getuid() + 1
    with monkeypatch.context() as patch:
        patch.setattr(os, "getuid", lambda: other_uid)
        patch.setattr(os, "geteuid", lambda: other_uid)
        with pytest.raises(CheckpointError):
            store.begin(intent=CREATE, expected_version=first.version)
    assert store.read() == first


def test_checkpoint_reads_reject_pipes_before_waiting_for_a_writer(*, store, pending_record):
    record, _ = pending_record
    record.unlink()
    os.mkfifo(record, mode=0o600)
    args = [sys.executable, __file__, str(store.root), "2"]
    blocked = subprocess.run(args, input="go\n", text=True, capture_output=True, timeout=5, check=True)
    assert blocked.stdout.splitlines() == ["ready", "refused"]


def test_a_busy_run_refuses_reservation_within_a_bound_and_leaves_other_runs_available(*, store, pending_record):
    _, lock = pending_record
    other = Checkpoint(store.root, replace(OWNER, run="publish-8"))
    with lock.open("rb") as held:
        fcntl.flock(held, fcntl.LOCK_EX | fcntl.LOCK_NB)
        independent = other.start(is_new_run=True)
        assert independent.owner == other.owner
        args = [sys.executable, __file__, str(store.root), "2"]
        blocked = subprocess.run(args, input="go\n", text=True, capture_output=True, timeout=5, check=True)
        assert blocked.stdout.splitlines() == ["ready", "refused"]
    assert store.read() == Snapshot(OWNER, version=2, pending=frozenset({CREATE}))


@pytest.mark.parametrize(("boundary", "error"), [
    ("replace", errno.ENOSPC), ("fsync", errno.EIO), ("open", errno.EACCES),
])
def test_failed_reservations_preserve_the_last_complete_record(*, store, monkeypatch, boundary, error):
    first = store.start(is_new_run=True)
    pending = store.begin(intent=CREATE, expected_version=first.version)
    key = Key(Action.RETRY, CREATE.operation)

    def fail(*args, **kwargs):
        raise OSError(error, os.strerror(error))

    with monkeypatch.context() as patch:
        patch.setattr(os, boundary, fail)
        with pytest.raises(CheckpointError):
            store.reserve(key=key, expected_version=pending.version)
    assert store.read() == pending
    assert store.reserve(key=key, expected_version=pending.version).spent_operations == {(OWNER.run, CREATE.operation)}


def test_a_failed_outcome_save_leaves_the_pending_retry_spent(*, store, monkeypatch, evidence):
    first = store.start(is_new_run=True)
    pending = store.begin(intent=CREATE, expected_version=first.version)
    key = Key(Action.RETRY, CREATE.operation)
    spent = store.reserve(key=key, expected_version=pending.version)

    def disk_full(*args, **kwargs):
        raise OSError(errno.ENOSPC, "no space for result")

    with monkeypatch.context() as patch:
        patch.setattr(os, "replace", disk_full)
        with pytest.raises(CheckpointError):
            store.confirm(intent=CREATE, expected_version=spent.version, step=STEP, evidence=evidence)
    assert store.read() == spent
    with pytest.raises(CheckpointError):
        store.reserve(key=key, expected_version=spent.version)


RETRY_EDIT = Key(Action.RETRY, EDIT.operation)


@pytest.fixture
def spent(store, evidence):
    progress = published(store=store, evidence=evidence)
    continued = store.reserve(key=CONTINUE, expected_version=progress.version)
    pending = store.begin(intent=EDIT, expected_version=continued.version)
    return store.reserve(key=RETRY_EDIT, expected_version=pending.version)


def snapshot_if_allowed(operation):
    try:
        return operation()
    except CheckpointError:
        return None


def inspect_and_attempt_change(*, store, mode, change):
    lock = store.root / f"{store.owner.run}.lock"
    with ThreadPoolExecutor(max_workers=1) as worker:
        with lock.open("rb") as held:
            fcntl.flock(held, mode | fcntl.LOCK_NB)
            observed = worker.submit(snapshot_if_allowed, store.read).result(timeout=5)
            changed = worker.submit(snapshot_if_allowed, change).result(timeout=5)
    return observed, changed


@pytest.mark.parametrize("mutation", [
    Checkpoint.begin, Checkpoint.reserve, Checkpoint.hold, Checkpoint.confirm, Checkpoint.handoff,
])
def test_readers_share_verified_progress_while_writers_require_exclusive_access(*, store, spent, mutation):
    current = store.begin(intent=OTHER, expected_version=spent.version)
    receipt = store.root / "inventory.receipt"
    receipt.touch(mode=0o600)
    successor = Checkpoint(store.root, replace(OWNER, session="session-4"))
    changes = {
        Checkpoint.begin: partial(store.begin, intent=replace(OTHER, target="shop/returns")),
        Checkpoint.reserve: partial(store.reserve, key=Key(Action.RETRY, OTHER.operation)),
        Checkpoint.hold: partial(store.hold, intent=EDIT, outcome=Unresolved.AMBIGUOUS, need=Need.READBACK),
        Checkpoint.confirm: partial(store.confirm, intent=OTHER, step="inventory", evidence=receipt),
        Checkpoint.handoff: partial(successor.handoff, previous=OWNER),
    }
    change = partial(changes[mutation], expected_version=current.version)
    shared = inspect_and_attempt_change(store=store, mode=fcntl.LOCK_SH, change=change)
    after_reader = snapshot_if_allowed(store.read)
    exclusive = inspect_and_attempt_change(store=store, mode=fcntl.LOCK_EX, change=change)
    after_writer = snapshot_if_allowed(store.read)
    released = snapshot_if_allowed(change)
    assert shared == (current, None)
    assert exclusive == (None, None)
    assert after_reader == after_writer == current
    assert released is not None
    assert released.version == current.version + 1
    assert released.spent_steps == spent.spent_steps
    charges = {(OWNER.run, OTHER.operation)} if mutation is Checkpoint.reserve else set()
    assert released.spent_operations == spent.spent_operations | charges
    assert Checkpoint(store.root, released.owner).read() == released


@pytest.mark.parametrize(("field", "key"), [("spent_steps", CONTINUE), ("spent_operations", RETRY_EDIT)])
@pytest.mark.parametrize("transfers", [0, 2])
def test_losing_one_spent_allowance_blocks_resume_and_duplicate_work_even_after_transfers(
    *, store, spent, field, key, transfers,
):
    current = spent
    for session in range(transfers):
        owner = replace(OWNER, session=f"successor-{session}")
        store = Checkpoint(store.root, owner)
        current = store.handoff(previous=current.owner, expected_version=current.version)
        assert store.read() == current
    record = saved_record(store)
    data = json.loads(record.read_bytes())
    assert data[field] == [[OWNER.run, key.value]]
    data[field].clear()
    damaged = json.dumps(data).encode()
    record.write_bytes(damaged)
    with pytest.raises(CheckpointError):
        store.start(is_new_run=False)
    with pytest.raises(CheckpointError):
        store.reserve(key=key, expected_version=current.version)
    assert record.read_bytes() == damaged


def case_alias(*, path, monkeypatch):
    alias = path.with_name(path.name.upper())
    if not alias.exists():
        original_open = os.open

        def open_on_case_insensitive_volume(name, *args, **kwargs):
            if name == alias.name:
                name = path.name
            return original_open(name, *args, **kwargs)

        monkeypatch.setattr(os, "open", open_on_case_insensitive_volume)
    return alias


@pytest.mark.parametrize("extension", ["json", "lock"])
def test_a_storage_alias_cannot_prove_its_own_operation(*, store, monkeypatch, extension):
    first = store.start(is_new_run=True)
    pending = store.begin(intent=CREATE, expected_version=first.version)
    alias = case_alias(path=store.root / f"{OWNER.run}.{extension}", monkeypatch=monkeypatch)
    with pytest.raises(CheckpointError):
        store.confirm(intent=CREATE, expected_version=pending.version, step=STEP, evidence=alias)
    assert store.read() == pending


def test_two_spellings_of_one_receipt_cannot_verify_independent_effects(*, store, evidence, monkeypatch):
    progress = published(store=store, evidence=evidence)
    pending = store.begin(intent=OTHER, expected_version=progress.version)
    alias = case_alias(path=evidence, monkeypatch=monkeypatch)
    with pytest.raises(CheckpointError):
        store.confirm(intent=OTHER, expected_version=pending.version, step="inventory-ready", evidence=alias)
    assert store.read() == pending


@pytest.mark.parametrize("reference", ["receipt", "json", "lock"])
def test_resume_rejects_an_outcome_reusing_an_existing_receipt_or_storage_alias(
    *, store, evidence, monkeypatch, reference,
):
    progress = published(store=store, evidence=evidence)
    pending = store.begin(intent=OTHER, expected_version=progress.version)
    inventory = store.root / "inventory.receipt"
    inventory.touch(mode=0o600)
    verified = store.confirm(intent=OTHER, expected_version=pending.version, step="inventory-ready", evidence=inventory)
    target = evidence if reference == "receipt" else store.root / f"{OWNER.run}.{reference}"
    alias = case_alias(path=target, monkeypatch=monkeypatch)
    record = saved_record(store)
    data = json.loads(record.read_bytes())
    data["outcomes"][-1]["evidence"] = str(alias)
    damaged = json.dumps(data).encode()
    record.write_bytes(damaged)
    with pytest.raises(CheckpointError):
        store.read()
    with pytest.raises(CheckpointError):
        store.reserve(key=Key(Action.CONTINUE, verified.step), expected_version=verified.version)
    assert record.read_bytes() == damaged


def fail_publication_sync(*, patch, record, previous):
    sync = os.fsync

    def fail_after_replacement(descriptor):
        if stat.S_ISDIR(os.fstat(descriptor).st_mode) and record.read_bytes() != previous:
            raise OSError(errno.EIO, "directory update unresolved")
        sync(descriptor)

    patch.setattr(os, "fsync", fail_after_replacement)


def failed_confirmation(*, store, spent, monkeypatch):
    receipt = store.root / "updated.receipt"
    receipt.touch(mode=0o600)
    record = saved_record(store)
    previous = record.read_bytes()
    with monkeypatch.context() as patch:
        fail_publication_sync(patch=patch, record=record, previous=previous)
        with pytest.raises(CheckpointError) as error:
            store.confirm(intent=EDIT, expected_version=spent.version, step="updated", evidence=receipt)
    cause = error.value.__cause__
    assert isinstance(cause, OSError)
    assert cause.errno == errno.EIO
    return previous


def test_directory_sync_failure_keeps_the_complete_previous_result(*, store, spent, monkeypatch):
    previous = failed_confirmation(store=store, spent=spent, monkeypatch=monkeypatch)
    files = [path for path in store.root.iterdir() if path.is_file()]
    assert any(path.read_bytes() == previous for path in files)


def test_an_unresolved_confirmation_cannot_fund_a_continuation_after_process_restart(*, store, spent, monkeypatch):
    failed_confirmation(store=store, spent=spent, monkeypatch=monkeypatch)
    check = """
import sys
from pathlib import Path
from supervision.tests.test_checkpoint import Action, Checkpoint, CheckpointError, Key, OWNER
store = Checkpoint(Path(sys.argv[1]), OWNER)
try:
    state = store.start(is_new_run=False)
    store.reserve(key=Key(Action.CONTINUE, state.step), expected_version=state.version)
except CheckpointError:
    print("held")
else:
    print("continued")
"""
    result = subprocess.run(
        [sys.executable, "-c", check, str(store.root)], cwd=Path(__file__).resolve().parents[2],
        capture_output=True, text=True, check=True, timeout=5,
    )
    assert result.stdout.strip() == "held"
    with pytest.raises(CheckpointError):
        store.start(is_new_run=False)
    with pytest.raises(CheckpointError):
        store.reserve(key=RETRY_EDIT, expected_version=spent.version)


def test_an_uncertain_retry_publication_cannot_restore_the_allowance(*, store, evidence, monkeypatch):
    progress = published(store=store, evidence=evidence)
    pending = store.begin(intent=EDIT, expected_version=progress.version)
    record = saved_record(store)
    previous = record.read_bytes()
    with monkeypatch.context() as patch:
        fail_publication_sync(patch=patch, record=record, previous=previous)
        with pytest.raises(CheckpointError) as error:
            store.reserve(key=RETRY_EDIT, expected_version=pending.version)
    cause = error.value.__cause__
    assert isinstance(cause, OSError)
    assert cause.errno == errno.EIO
    resumed = Checkpoint(store.root, OWNER)
    with pytest.raises(CheckpointError):
        resumed.start(is_new_run=False)
    for version in (pending.version, pending.version + 1):
        with pytest.raises(CheckpointError):
            resumed.reserve(key=RETRY_EDIT, expected_version=version)


def test_pending_needs_survive_restart_and_handoff_until_only_the_matching_result_is_verified(*, store, spent):
    pending = store.begin(intent=OTHER, expected_version=spent.version)
    blocked = store.hold(intent=EDIT, expected_version=pending.version,
                         outcome=Unresolved.EXHAUSTED, need=Need.USER_INPUT)
    uncertain = store.hold(intent=OTHER, expected_version=blocked.version,
                           outcome=Unresolved.AMBIGUOUS, need=Need.READBACK)
    resumed = Checkpoint(store.root, OWNER).start(is_new_run=False)
    decision = PendingNeed(EDIT, Unresolved.EXHAUSTED, Need.USER_INPUT)
    readback = PendingNeed(OTHER, Unresolved.AMBIGUOUS, Need.READBACK)
    assert set(resumed.needs) == {decision, readback}
    assert resumed == uncertain
    assert resumed.version == pending.version + 2
    assert resumed.pending == {EDIT, OTHER}
    assert resumed.step == STEP
    assert resumed.outcomes == spent.outcomes
    successor = Checkpoint(store.root, replace(OWNER, session="resumed"))
    inherited = successor.handoff(previous=OWNER, expected_version=resumed.version)
    assert inherited.needs == resumed.needs
    with pytest.raises(CheckpointError):
        successor.reserve(key=RETRY_EDIT, expected_version=inherited.version)
    receipt = store.root / "inventory.receipt"
    receipt.touch(mode=0o600)
    confirmed = successor.confirm(intent=OTHER, expected_version=inherited.version, step="inventory", evidence=receipt)
    assert successor.read() == confirmed
    assert confirmed.needs == (decision,)
    assert confirmed.pending == {EDIT}
    assert confirmed.spent_operations == spent.spent_operations


@pytest.mark.parametrize("change", [
    {"intent": OTHER}, {"intent": replace(EDIT, original="different")}, {"expected_version": 1},
    {"need": "user transcript secret"}, {"outcome": "private response payload"},
])
def test_an_unrelated_stale_or_sensitive_report_cannot_change_pending_work(*, store, spent, change):
    before = saved_record(store).read_bytes()
    report = dict(intent=EDIT, expected_version=spent.version, outcome=Unresolved.AMBIGUOUS, need=Need.READBACK)
    with pytest.raises(CheckpointError):
        store.hold(**{**report, **change})
    assert saved_record(store).read_bytes() == before
    assert store.read() == spent


@pytest.fixture
def reported(store, spent):
    pending = store.begin(intent=OTHER, expected_version=spent.version)
    first = store.hold(intent=EDIT, expected_version=pending.version,
                       outcome=Unresolved.AMBIGUOUS, need=Need.READBACK)
    inventory = store.hold(intent=OTHER, expected_version=first.version,
                           outcome=Unresolved.AMBIGUOUS, need=Need.READBACK)
    return store.hold(intent=EDIT, expected_version=inventory.version,
                      outcome=Unresolved.EXHAUSTED, need=Need.USER_INPUT)


def test_repeated_reports_keep_the_latest_need_for_each_item_until_its_own_confirmation(*, store, reported):
    resumed = Checkpoint(store.root, OWNER).read()
    decision = PendingNeed(EDIT, Unresolved.EXHAUSTED, Need.USER_INPUT)
    readback = PendingNeed(OTHER, Unresolved.AMBIGUOUS, Need.READBACK)
    assert resumed == reported
    assert resumed.reports == 3
    assert set(resumed.needs) == {decision, readback}
    receipt = store.root / "updated.receipt"
    receipt.touch(mode=0o600)
    confirmed = store.confirm(intent=EDIT, expected_version=resumed.version, step="updated", evidence=receipt)
    assert store.read() == confirmed
    assert confirmed.reports == 3
    assert confirmed.needs == (readback,)
    assert confirmed.pending == {OTHER}


def assert_read_rejects_and_preserves_record(*, store, record, data):
    damaged = json.dumps(data).encode()
    record.write_bytes(damaged)
    rejected = False
    try:
        store.read()
    except CheckpointError:
        rejected = True
    assert record.read_bytes() == damaged
    assert rejected


@pytest.mark.parametrize("missing", [EDIT, OTHER])
def test_an_unrelated_confirmation_cannot_account_for_a_missing_need_on_read(*, store, reported, missing):
    assert store.read() == reported
    record = saved_record(store)
    data = json.loads(record.read_bytes())
    data["needs"] = [item for item in data["needs"] if item["intent"] != asdict(missing)]
    assert_read_rejects_and_preserves_record(store=store, record=record, data=data)


def test_a_single_report_must_have_an_open_need_or_a_matching_confirmation_on_read(store):
    initial = store.start(is_new_run=True)
    pending = store.begin(intent=CREATE, expected_version=initial.version)
    held = store.hold(intent=CREATE, expected_version=pending.version,
                      outcome=Unresolved.AMBIGUOUS, need=Need.READBACK)
    assert store.read() == held
    record = saved_record(store)
    data = json.loads(record.read_bytes())
    assert data["reports"] == 1
    data["needs"].clear()
    assert_read_rejects_and_preserves_record(store=store, record=record, data=data)


if __name__ == "__main__":
    print(attempt_reservation(root=Path(sys.argv[1]), version=int(sys.argv[2])))

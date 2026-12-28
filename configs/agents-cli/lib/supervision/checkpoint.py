from contextlib import contextmanager, suppress
from dataclasses import asdict, dataclass, replace
from enum import Enum
import fcntl
import json
import os
from pathlib import Path
import re
import secrets
import stat
from typing import Iterator

from .decision import Action, Client, Owner


_SCHEMA = 1
_MAX_RECORD_BYTES = 1024 * 1024
_IDENTIFIER = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:@+-]{0,191}")
_READ_FLAGS = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
_CREATE_FLAGS = os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW


class CheckpointError(Exception):
    pass


@dataclass(frozen=True)
class Intent:
    original: str
    target: str
    effect: str

    @property
    def operation(self) -> str:
        return json.dumps([self.original, self.target, self.effect], separators=(",", ":"))


@dataclass(frozen=True)
class Key:
    action: Action
    value: str


@dataclass(frozen=True)
class Outcome:
    intent: Intent
    step: str
    evidence: Path


class Unresolved(str, Enum):
    AMBIGUOUS = "ambiguous"
    EXHAUSTED = "exhausted"


class Need(str, Enum):
    READBACK = "readback"
    USER_INPUT = "user_input"


@dataclass(frozen=True)
class PendingNeed:
    intent: Intent
    outcome: Unresolved
    need: Need


@dataclass(frozen=True)
class Snapshot:
    owner: Owner
    version: int = 0
    step: str | None = None
    spent_steps: frozenset[tuple[str, str]] = frozenset()
    spent_operations: frozenset[tuple[str, str]] = frozenset()
    pending: frozenset[Intent] = frozenset()
    outcomes: tuple[Outcome, ...] = ()
    needs: tuple[PendingNeed, ...] = ()
    handoffs: int = 0
    reports: int = 0
    reported_operations: tuple[str, ...] = ()


def _identifier(value: str) -> str:
    if not isinstance(value, str) or not _IDENTIFIER.fullmatch(value):
        raise CheckpointError("Expected a bounded identifier")
    return value


def _validate_owner(owner: Owner) -> None:
    if not isinstance(owner, Owner) or not isinstance(owner.client, Client):
        raise CheckpointError("Unknown checkpoint client")
    for value in (owner.session, owner.instance, owner.run):
        _identifier(value)
    repository = Path(owner.repository)
    if repository.anchor != "/" or str(repository) != owner.repository or ".." in repository.parts:
        raise CheckpointError("Expected an absolute repository path without traversal")
    if not owner.repository.isprintable():
        raise CheckpointError("Invalid repository path")


def _validate_intent(intent: Intent) -> None:
    _identifier(intent.original)
    _identifier(intent.effect)
    for component in intent.target.split("/"):
        _identifier(component)


def _validate_version(version: int) -> None:
    if type(version) is not int or version < 1:
        raise CheckpointError("Checkpoint version must be a positive integer")


def _reserve(*, snapshot: Snapshot, key: Key) -> Snapshot:
    if not isinstance(key.value, str):
        raise CheckpointError("Expected a verified step or operation identifier")
    charge = (snapshot.owner.run, key.value)
    if key.action is Action.CONTINUE and key.value == snapshot.step:
        if charge in snapshot.spent_steps:
            raise CheckpointError("Continuation already spent")
        return replace(snapshot, spent_steps=snapshot.spent_steps | {charge})
    blocked = {item.intent for item in snapshot.needs}
    pending = {intent.operation for intent in snapshot.pending - blocked}
    if key.action is Action.RETRY and key.value in pending:
        if charge in snapshot.spent_operations:
            raise CheckpointError("Retry already spent")
        return replace(snapshot, spent_operations=snapshot.spent_operations | {charge})
    raise CheckpointError("Reservation requires a current step or pending operation")


def _validate_history(snapshot: Snapshot) -> None:
    _validate_version(snapshot.version)
    last_step = snapshot.outcomes[-1].step if snapshot.outcomes else None
    if snapshot.step != last_step:
        raise CheckpointError("Current step must match the latest outcome")
    _validate_needs(snapshot)
    for outcome in snapshot.outcomes:
        _identifier(outcome.step)
    intents = [outcome.intent for outcome in snapshot.outcomes]
    intents.extend(snapshot.pending)
    for intent in intents:
        _validate_intent(intent)
    effects = {(intent.target, intent.effect) for intent in intents}
    if len(effects) != len(intents):
        raise CheckpointError("An effect already has a recorded intent")
    _validate_charges(snapshot=snapshot, intents=intents)


def _validate_needs(snapshot: Snapshot) -> None:
    blocked = {item.intent for item in snapshot.needs}
    if len(blocked) != len(snapshot.needs) or not blocked <= snapshot.pending:
        raise CheckpointError("Each need must identify a distinct pending intent")
    if type(snapshot.reports) is not int or snapshot.reports != len(snapshot.reported_operations):
        raise CheckpointError("Missing pending report history")
    reported = set(snapshot.reported_operations)
    required = {intent.operation for intent in blocked}
    confirmed = {item.intent.operation for item in snapshot.outcomes}
    if not required <= reported <= required | confirmed:
        raise CheckpointError("Each report must match an open need or a confirmed outcome")
    if type(snapshot.handoffs) is not int or snapshot.handoffs < 0:
        raise CheckpointError("Invalid handoff count")


def _validate_charges(*, snapshot: Snapshot, intents: list[Intent]) -> None:
    run = snapshot.owner.run
    steps = {(run, outcome.step) for outcome in snapshot.outcomes}
    operations = {(run, intent.operation) for intent in intents}
    if not snapshot.spent_steps <= steps or not snapshot.spent_operations <= operations:
        raise CheckpointError("Spent allowance has no corresponding step or operation")
    changes = len(intents) + len(snapshot.outcomes) + len(snapshot.spent_operations) + len(snapshot.spent_steps)
    if snapshot.version != 1 + changes + snapshot.handoffs + snapshot.reports:
        raise CheckpointError("Version must account for every recorded change")


def _record(snapshot: Snapshot) -> dict:
    record = {
        "schema": _SCHEMA,
        "version": snapshot.version,
        "owner": asdict(snapshot.owner),
        "step": snapshot.step,
        "spent_steps": sorted(snapshot.spent_steps),
        "spent_operations": sorted(snapshot.spent_operations),
        "pending": [asdict(intent) for intent in sorted(snapshot.pending, key=lambda item: item.operation)],
        "outcomes": [dict(intent=asdict(item.intent), step=item.step, evidence=str(item.evidence))
                     for item in snapshot.outcomes],
    }
    if snapshot.handoffs:
        record["handoffs"] = snapshot.handoffs
    if snapshot.reports:
        record["reports"] = snapshot.reports
        record["reported_operations"] = snapshot.reported_operations
        record["needs"] = [asdict(item) for item in snapshot.needs]
    return record


def _unique_fields(pairs: list) -> dict:
    fields = dict(pairs)
    if len(fields) != len(pairs):
        raise CheckpointError("Duplicate checkpoint fields")
    return fields


def _decode(*, raw: bytes, owner: Owner) -> Snapshot:
    data = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique_fields)
    if type(data["schema"]) is not int or data["schema"] != _SCHEMA:
        raise CheckpointError("Unsupported checkpoint schema")
    if data["owner"] != asdict(owner):
        raise CheckpointError("Checkpoint owner mismatch")
    snapshot = Snapshot(
        owner=owner,
        version=data["version"],
        handoffs=data.get("handoffs", 0),
        reports=data.get("reports", 0),
        reported_operations=tuple(data.get("reported_operations", [])),
        needs=tuple(PendingNeed(Intent(**item["intent"]), Unresolved(item["outcome"]), Need(item["need"]))
                    for item in data.get("needs", [])),
        step=data["step"],
        pending=frozenset(Intent(**item) for item in data["pending"]),
        spent_steps=frozenset(tuple(item) for item in data["spent_steps"]),
        spent_operations=frozenset(tuple(item) for item in data["spent_operations"]),
        outcomes=tuple(Outcome(Intent(**item["intent"]), item["step"], Path(item["evidence"]))
                       for item in data["outcomes"]),
    )
    _validate_history(snapshot)
    if data != json.loads(json.dumps(_record(snapshot))):
        raise CheckpointError("Incomplete or inconsistent checkpoint")
    return snapshot


def _require_private(status: os.stat_result) -> None:
    if status.st_uid != os.geteuid() or status.st_mode & 0o077:
        raise CheckpointError("Checkpoint storage must be private to its owner")


@contextmanager
def _private_root(root: Path) -> Iterator[int]:
    if root.anchor != "/" or ".." in root.parts:
        raise CheckpointError("Expected an absolute checkpoint directory without traversal")
    flags = _READ_FLAGS | os.O_DIRECTORY
    directory = os.open("/", flags)
    try:
        for component in root.parts[1:]:
            child = os.open(component, flags, dir_fd=directory)
            os.close(directory)
            directory = child
        _require_private(os.fstat(directory))
        yield directory
    finally:
        os.close(directory)


@contextmanager
def _private_file(*, directory: int | None, name: str, flags: int = _READ_FLAGS) -> Iterator[int]:
    descriptor = os.open(name, flags, 0o600, dir_fd=directory)
    try:
        status = os.fstat(descriptor)
        if not stat.S_ISREG(status.st_mode) or status.st_nlink != 1:
            raise CheckpointError("Expected a private regular file with one link")
        _require_private(status)
        yield descriptor
    finally:
        os.close(descriptor)


def _require_complete_publication(*, directory: int, run: str) -> None:
    try:
        os.stat(f"{run}.pending", dir_fd=directory, follow_symlinks=False)
    except FileNotFoundError:
        return
    raise CheckpointError("Interrupted publication requires reconciliation")


@contextmanager
def _locked(*, root: Path, owner: Owner, create: bool = False, mode: int = fcntl.LOCK_EX) -> Iterator[int]:
    try:
        _validate_owner(owner)
        with _private_root(root) as directory:
            flags = _READ_FLAGS | _CREATE_FLAGS if create else _READ_FLAGS
            with _private_file(directory=directory, name=f"{owner.run}.lock", flags=flags) as lock:
                fcntl.flock(lock, mode | fcntl.LOCK_NB)
                _require_complete_publication(directory=directory, run=owner.run)
                yield directory
    except (OSError, ValueError, KeyError, TypeError, AttributeError, RecursionError) as error:
        raise CheckpointError("Cannot verify or save checkpoint") from error


def _read_record(*, directory: int, owner: Owner) -> Snapshot:
    with _private_file(directory=directory, name=f"{owner.run}.json") as descriptor:
        with os.fdopen(descriptor, "rb", closefd=False) as stream:
            raw = stream.read(_MAX_RECORD_BYTES + 1)
    if len(raw) > _MAX_RECORD_BYTES:
        raise CheckpointError("Checkpoint exceeds the read limit")
    return _decode(raw=raw, owner=owner)


def _install(*, directory: int, run: str, temporary: str, create: bool) -> None:
    name = f"{run}.json"
    marker = f"{run}.pending"
    preserved = temporary if create else name
    os.link(preserved, marker, src_dir_fd=directory, dst_dir_fd=directory, follow_symlinks=False)
    try:
        os.fsync(directory)
        if create:
            os.link(temporary, name, src_dir_fd=directory, dst_dir_fd=directory, follow_symlinks=False)
            os.unlink(temporary, dir_fd=directory)
        else:
            os.replace(temporary, name, src_dir_fd=directory, dst_dir_fd=directory)
    except OSError:
        prior = os.stat(marker, dir_fd=directory, follow_symlinks=False)
        if not create and os.path.samestat(os.stat(name, dir_fd=directory, follow_symlinks=False), prior):
            os.unlink(marker, dir_fd=directory)
        raise
    os.fsync(directory)
    os.unlink(marker, dir_fd=directory)


def _publish(*, directory: int, snapshot: Snapshot, create: bool = False) -> None:
    _validate_history(snapshot)
    raw = json.dumps(_record(snapshot), sort_keys=True).encode()
    if len(raw) > _MAX_RECORD_BYTES:
        raise CheckpointError("Checkpoint exceeds the read limit")
    temporary = f".{secrets.token_hex(16)}.tmp"
    descriptor = os.open(temporary, os.O_WRONLY | _CREATE_FLAGS, 0o600, dir_fd=directory)
    try:
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
        _install(directory=directory, run=snapshot.owner.run, temporary=temporary, create=create)
    finally:
        with suppress(FileNotFoundError):
            os.unlink(temporary, dir_fd=directory)


@dataclass(frozen=True)
class Checkpoint:
    root: Path
    owner: Owner

    def start(self, *, is_new_run: bool) -> Snapshot:
        if is_new_run is False:
            return self.read()
        if is_new_run is not True:
            raise CheckpointError("A new run requires explicit proof")
        with _locked(root=self.root, owner=self.owner, create=True) as directory:
            initial = Snapshot(self.owner, version=1)
            _publish(directory=directory, snapshot=initial, create=True)
            return initial

    def read(self) -> Snapshot:
        with _locked(root=self.root, owner=self.owner, mode=fcntl.LOCK_SH) as directory:
            return self._load(directory=directory, owner=self.owner)

    def _load(self, *, directory: int, owner: Owner) -> Snapshot:
        current = _read_record(directory=directory, owner=owner)
        self._verify_receipts(directory=directory, outcomes=current.outcomes)
        return current

    def _verify_receipts(self, *, directory: int, outcomes: tuple[Outcome, ...]) -> None:
        identities = set()
        for outcome in outcomes:
            evidence = outcome.evidence
            is_storage = evidence.suffix.casefold() in {".json", ".lock", ".tmp", ".pending"}
            if evidence.parent != self.root or is_storage:
                raise CheckpointError("Expected a local receipt distinct from checkpoint storage")
            with _private_file(directory=directory, name=_identifier(evidence.name)) as descriptor:
                status = os.fstat(descriptor)
                identity = (status.st_dev, status.st_ino)
                if identity in identities:
                    raise CheckpointError("Receipt already recorded")
                identities.add(identity)

    @contextmanager
    def _update(self, *, owner: Owner, expected_version: int) -> Iterator[tuple[int, Snapshot]]:
        _validate_version(expected_version)
        with _locked(root=self.root, owner=owner) as directory:
            current = self._load(directory=directory, owner=owner)
            if current.version != expected_version:
                raise CheckpointError(f"Stale checkpoint for run {owner.run}")
            yield directory, replace(current, version=current.version + 1)

    def handoff(self, *, previous: Owner, expected_version: int) -> Snapshot:
        _validate_owner(self.owner)
        _validate_owner(previous)
        successor = replace(previous, session=self.owner.session, instance=self.owner.instance)
        if successor != self.owner or previous == self.owner:
            raise CheckpointError("Handoff requires a new session or instance within the same run")
        with self._update(owner=previous, expected_version=expected_version) as (directory, current):
            transferred = replace(current, owner=self.owner, handoffs=current.handoffs + 1)
            _publish(directory=directory, snapshot=transferred)
            return transferred

    def begin(self, *, intent: Intent, expected_version: int) -> Snapshot:
        with self._update(owner=self.owner, expected_version=expected_version) as (directory, current):
            _validate_intent(intent)
            if intent in current.pending:
                raise CheckpointError("Intent already pending")
            updated = replace(current, pending=current.pending | {intent})
            _publish(directory=directory, snapshot=updated)
            return updated

    def reserve(self, *, key: Key, expected_version: int) -> Snapshot:
        with self._update(owner=self.owner, expected_version=expected_version) as (directory, current):
            updated = _reserve(snapshot=current, key=key)
            _publish(directory=directory, snapshot=updated)
            return updated

    def hold(self, *, intent: Intent, expected_version: int, outcome: Unresolved, need: Need) -> Snapshot:
        with self._update(owner=self.owner, expected_version=expected_version) as (directory, current):
            if intent not in current.pending:
                raise CheckpointError("Unresolved outcome must match a pending intent")
            if not isinstance(outcome, Unresolved) or not isinstance(need, Need):
                raise CheckpointError("Expected a known outcome and need")
            others = tuple(item for item in current.needs if item.intent != intent)
            updated = replace(current, needs=others + (PendingNeed(intent, outcome, need),),
                              reports=current.reports + 1,
                              reported_operations=current.reported_operations + (intent.operation,))
            _publish(directory=directory, snapshot=updated)
            return updated

    def confirm(self, *, intent: Intent, expected_version: int, step: str, evidence: Path) -> Snapshot:
        with self._update(owner=self.owner, expected_version=expected_version) as (directory, current):
            if intent not in current.pending:
                raise CheckpointError("Outcome must match a pending intent")
            outcome = Outcome(intent=intent, step=_identifier(step), evidence=evidence)
            updated = replace(current, step=step, pending=current.pending - {intent},
                              needs=tuple(item for item in current.needs if item.intent != intent),
                              outcomes=current.outcomes + (outcome,))
            self._verify_receipts(directory=directory, outcomes=updated.outcomes)
            _publish(directory=directory, snapshot=updated)
            return updated

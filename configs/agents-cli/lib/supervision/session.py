from dataclasses import asdict, dataclass, replace
import fcntl
import json
import os
from pathlib import Path
import secrets

from .activation import STATE_ROOT, is_active
from .checkpoint import (
    Checkpoint, CheckpointError, Snapshot, _CREATE_FLAGS, _MAX_RECORD_BYTES, _identifier,
    _private_file, _private_root, _unique_fields, _validate_owner,
)
from .decision import Client, Owner
from .events import Owners


CURRENT = "current.json"
INVALID = (CheckpointError, OSError, ValueError, KeyError, TypeError, AttributeError, RecursionError)


def session_folder(client: Client, session: str) -> Path:
    return STATE_ROOT / "sessions" / client.value / _identifier(session)


def read_session_record(directory: int, name: str) -> dict:
    with _private_file(directory=directory, name=name) as descriptor:
        with os.fdopen(descriptor, "rb", closefd=False) as stream:
            raw = stream.read(_MAX_RECORD_BYTES + 1)
    if len(raw) > _MAX_RECORD_BYTES:
        raise ValueError("Session record exceeds the read limit")
    data = json.loads(raw.decode(), object_pairs_hook=_unique_fields)
    if not isinstance(data, dict):
        raise ValueError("Expected a session record")
    return data


def publish_session_record(directory: int, record: dict, *, name: str = CURRENT) -> None:
    temporary = secrets.token_hex(16)
    flags = os.O_WRONLY | _CREATE_FLAGS
    with _private_file(directory=directory, name=temporary, flags=flags) as descriptor:
        with os.fdopen(descriptor, "w", closefd=False) as stream:
            json.dump(record, stream)
            stream.flush()
            os.fsync(descriptor)
    os.replace(temporary, name, src_dir_fd=directory, dst_dir_fd=directory)
    os.fsync(directory)


@dataclass(frozen=True)
class Session:
    store: Checkpoint
    folder: Path
    current: dict

    @property
    def owner(self) -> Owner:
        return self.store.owner

    def read(self) -> Snapshot:
        snapshot = self.store.read()
        if snapshot.version != self.current["version"]:
            raise CheckpointError("stale_version")
        return snapshot

    def publish(self, snapshot: Snapshot) -> "Session":
        with _private_root(self.folder) as directory:
            fcntl.flock(directory, fcntl.LOCK_EX | fcntl.LOCK_NB)
            if self.current != _previous(directory):
                raise CheckpointError("session_changed")
            if snapshot != self.store.read() or not is_active():
                raise CheckpointError("approval_or_checkpoint_changed")
            record = self.current | {"version": snapshot.version}
            publish_session_record(directory, record)
            return replace(self, current=record)


def _previous(directory: int) -> dict | None:
    try:
        return read_session_record(directory, CURRENT)
    except FileNotFoundError:
        return None


def linked_session(client: Client, session: str) -> Session | None:
    folder = session_folder(client, session)
    try:
        with _private_root(folder) as directory:
            record = read_session_record(directory, CURRENT)
    except FileNotFoundError:
        return None
    owner = decode_owner(record["owner"])
    if owner.client != client or owner.session != session:
        raise CheckpointError("owner_mismatch")
    if type(record["version"]) is not int:
        raise CheckpointError("version_unknown")
    return Session(Checkpoint(STATE_ROOT / "checkpoints", owner), folder, record)


def decode_owner(data: dict) -> Owner:
    owner = Owner(**(data | {"client": Client(data["client"])}))
    _validate_owner(owner)
    return owner


def start_session(owners: Owners) -> Snapshot:
    owner = owners.original
    if owner is None:
        raise AttributeError("Cannot start a session without its original owner", name="client", obj=owner)
    folder = session_folder(owner.client, owner.session)
    with _private_root(STATE_ROOT):
        for parent in (folder.parent.parent, folder.parent, folder):
            parent.mkdir(mode=0o700, exist_ok=True)
            with _private_root(parent):
                pass
    store = Checkpoint(STATE_ROOT / "checkpoints", owner)
    state = owners.state
    if state is None:
        raise AttributeError("Cannot start a session without workflow state", name="goal", obj=state)
    record = dict(owner=asdict(owner), goal=state.goal, unit=owners.unit,
                  is_cancelled=state.is_cancelled)
    with _private_root(folder) as directory:
        fcntl.flock(directory, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if _previous(directory) is not None or not is_active():
            raise CheckpointError("session_unavailable")
        snapshot = store.start(is_new_run=True)
        publish_session_record(directory, record | {"version": snapshot.version})
        return snapshot

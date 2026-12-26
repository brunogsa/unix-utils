import fcntl
import json
import os
import re
import subprocess
from contextlib import contextmanager
from pathlib import Path
from uuid import uuid4

from quality_metrics.atomic_write import write_text_atomically


LIMIT = 128
STATE_FILE = "worktree-capacity.json"


def _valid_id(value):
    return isinstance(value, str) and re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9._-]*", value)


def unique_fields(pairs):
    fields = dict(pairs)
    if len(fields) != len(pairs):
        raise ValueError("Reservation fields must be unique")
    return fields


def _validate_record(record):
    if not isinstance(record, dict) or record.keys() != {"run", "item", "slots"}:
        raise ValueError("Each reservation requires run, item and slots")
    if not _valid_id(record["run"]) or not _valid_id(record["item"]):
        raise ValueError("Invalid reservation owner")
    slots = record["slots"]
    if not isinstance(slots, list) or not slots:
        raise ValueError("A reservation must own at least one slot")
    for token in slots:
        if not isinstance(token, str) or not re.fullmatch("[a-f0-9]{32}", token):
            raise ValueError("Invalid worktree slot token")


def _read_reservations(path):
    try:
        descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
    except FileNotFoundError:
        if any(re.fullmatch(r"worktree-[a-f0-9]{32}\.json", entry.name) for entry in path.parent.iterdir()):
            raise ValueError(f"{path} must account for existing worktree records")
        return {}
    with os.fdopen(descriptor, encoding="utf-8") as source:
        records = json.load(source, object_pairs_hook=unique_fields)
    if not isinstance(records, list):
        raise ValueError(f"{path} must contain a list of reservations")
    reservations = {}
    for record in records:
        _validate_record(record)
        reservations[record["run"], record["item"]] = record["slots"]
    tokens = [token for record in records for token in record["slots"]]
    if len(reservations) != len(records) or len(set(tokens)) != len(tokens):
        raise ValueError(f"{path} contains duplicate owners or slots")
    if len(tokens) > LIMIT:
        raise ValueError(f"{path} exceeds the {LIMIT} worktree limit")
    return reservations


def _save_reservations(path, *, reservations):
    records = [
        {"run": run, "item": item, "slots": slots}
        for (run, item), slots in reservations.items()
    ]
    write_text_atomically(path, json.dumps(records), temp_prefix=STATE_FILE)


def _reserve_locked(path, *, owner, count):
    reservations = _read_reservations(path)
    slots = reservations.get(owner)
    if slots is not None:
        if len(slots) != count:
            run, item = owner
            raise ValueError(f"{run}/{item} already reserved {len(slots)} slots")
        return {"status": "reserved", "slots": slots}
    occupied = sum(map(len, reservations.values()))
    if occupied + count > LIMIT:
        return {"status": "queued", "slots": []}
    slots = [uuid4().hex for _ in range(count)]
    reservations[owner] = slots
    _save_reservations(path, reservations=reservations)
    return {"status": "reserved", "slots": slots}


def capacity_path(repo: Path) -> Path:
    common_dir = subprocess.check_output(
        ["git", "rev-parse", "--path-format=absolute", "--git-common-dir"], cwd=repo, text=True,
    ).removesuffix("\n")
    return Path(common_dir).resolve() / STATE_FILE


@contextmanager
def locked_capacity(path):
    lock_flags = os.O_WRONLY | os.O_CREAT | os.O_NOFOLLOW
    with os.fdopen(os.open(path.with_suffix(".lock"), lock_flags, 0o600), "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        yield


def owned_slots(path, run, item):
    slots = _read_reservations(path).get((run, item))
    if slots is None:
        raise ValueError(f"No reservation for {run}/{item}")
    return slots


def release_slot(path, *, owner, slot, resume=False):
    reservations = _read_reservations(path)
    run, item = owner
    slots = reservations.get(owner, [])
    if resume and not any(slot in group for group in reservations.values()):
        return
    if slot not in slots:
        raise ValueError(f"{run}/{item} must own slot {slot}")
    if slot == slots[0] and len(slots) > 1:
        raise ValueError(f"{run}/{item} must return helper slots before releasing its primary slot")
    slots.remove(slot)
    if not slots:
        del reservations[owner]
    _save_reservations(path, reservations=reservations)


def reserve(repo: Path, run: str, item: str, helpers: int) -> dict:
    if not _valid_id(run) or not _valid_id(item):
        raise ValueError("Run and item IDs must start with a letter or digit and use only letters, digits, ., _ or -")
    if type(helpers) is not int or helpers < 0:
        raise ValueError("Helpers must be a nonnegative integer")
    path = capacity_path(repo)
    with locked_capacity(path):
        return _reserve_locked(path, owner=(run, item), count=helpers + 1)

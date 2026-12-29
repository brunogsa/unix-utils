import fcntl
import os
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from uuid import uuid4

from delivery_plan import Hold
from worktree_capacity import capacity_path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from machine.machine_capacity import worker_budget


@dataclass(frozen=True)
class Estimate:
    cpu: int
    memory_mib: int
    slot: str


def task_estimate(request, task):
    if "estimates" not in request:
        return None
    estimates = request["estimates"]
    if not isinstance(estimates, dict) or not isinstance(estimates.get(str(task)), dict):
        raise Hold(f"Task {task} requires a resource estimate")
    record = estimates[str(task)]
    for field in ("cpu", "memory_mib"):
        if type(record.get(field)) is not int or record[field] <= 0:
            raise Hold(f"Task {task} requires a positive integer {field}")
    if "slot" in record:
        slot = record["slot"]
        if not isinstance(slot, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,127}", slot):
            raise Hold(f"Task {task} requires a simple environment name")
    return Estimate(record["cpu"], record["memory_mib"], record.get("slot", ""))


def memory_budget(verdict):
    readings = dict(token.split("=", 1) for token in verdict.split() if "=" in token)
    available = readings.get("mem_avail_mb", "")
    floor = readings.get("min_mem_avail_mb", "2048")
    if not available.isdecimal() or not re.fullmatch(r"[0-9]+(?:\.[0-9]+)?", floor):
        raise Hold("Headroom requires available memory and a valid memory floor")
    return int(available) - float(floor)


def try_lock(path):
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_NOFOLLOW, 0o600)
    slot = os.fdopen(descriptor, "a")
    try:
        fcntl.flock(slot, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        slot.close()
        return None
    return slot


def claim_cpus(directory, count, leases):
    slots = {}
    for index in range(worker_budget()):
        slot = try_lock(directory / str(index))
        if slot is not None:
            slots[index] = leases.enter_context(slot).fileno()
        if len(slots) == count:
            return slots
    if count == 1:
        raise Hold("No free CPU slot")
    raise Hold(f"Need {count} free CPU slots")


def claim_environment(name, leases):
    path = capacity_path(Path.cwd()).with_name(f"heavy-{name}.lock")
    slot = try_lock(path)
    if slot is None:
        raise Hold(f"Environment {name} is in use")
    return leases.enter_context(slot).fileno()


def reserved_memory(directory):
    reserved = 0
    for path in directory.glob("memory-*"):
        match = re.fullmatch(r"memory-([0-9]+)-[a-f0-9]{32}", path.name)
        if not match:
            continue
        stale = try_lock(path)
        if stale is None:
            reserved += int(match[1])
        else:
            with stale:
                path.unlink()
    return reserved


def claim_memory(directory, amount, budget, leases):
    with (directory / "allocation").open("a") as allocation:
        fcntl.flock(allocation, fcntl.LOCK_EX)
        if reserved_memory(directory) + amount > budget:
            raise Hold(f"Insufficient memory for {amount} MiB above the headroom floor")
        path = directory / f"memory-{amount}-{uuid4().hex}"
        lease = leases.enter_context(path.open("x"))
        fcntl.flock(lease, fcntl.LOCK_EX)
        return lease.fileno()


def claim_resources(estimate, verdict, leases, workers):
    directory = Path.home() / ".unix-utils-pytest-slots"
    directory.mkdir(mode=0o700, exist_ok=True)
    if estimate is None:
        slots = {} if workers else claim_cpus(directory, 1, leases)
        return slots, tuple(slots.values())
    slots = claim_cpus(directory, estimate.cpu, leases)
    descriptors = list(slots.values())
    if estimate.slot:
        descriptors.append(claim_environment(estimate.slot, leases))
    memory = claim_memory(directory, estimate.memory_mib, memory_budget(verdict), leases)
    return slots, (*descriptors, memory)

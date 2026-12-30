import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

from delivery_plan import Hold
from worktree_capacity import capacity_path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from machine.machine_capacity import CpuRequest, admit, slot_directory, worker_budget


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


def environment_lock(name):
    try:
        return capacity_path(Path.cwd()).with_name(f"heavy-{name}.lock")
    except subprocess.CalledProcessError:
        if any((parent / ".git").exists() for parent in (Path.cwd(), *Path.cwd().parents)):
            raise
        return slot_directory() / f"heavy-{name}.lock"


def claim_resources(*, estimate, verdict, leases, workers, waits):
    if estimate and estimate.memory_mib > memory_budget(verdict):
        raise Hold(f"Insufficient memory for {estimate.memory_mib} MiB above the headroom floor")
    environment = None
    if estimate and estimate.slot:
        environment = environment_lock(estimate.slot)
    readings = dict(token.split("=", 1) for token in verdict.split() if "=" in token)
    budget = worker_budget()
    offer = min(budget, int(readings.get("machine_offer", budget)))
    count = estimate.cpu if estimate else (offer if workers in ("auto", "logical") else workers or 1)
    request = CpuRequest(count=count, offer=offer, partial=bool(workers and not estimate))
    return admit(leases=leases, request=request, waits=waits, environment=environment)

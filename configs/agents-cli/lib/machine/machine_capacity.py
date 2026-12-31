import fcntl
import os
import random
import re
import sys
import time
from contextlib import ExitStack
from dataclasses import dataclass
from pathlib import Path
from uuid import uuid4


def worker_limit(*, options, reserved):
    options = iter(options)
    for arg in options:
        if arg == "--maxprocesses":
            limit = next(options, "")
        elif arg.startswith("--maxprocesses="):
            limit = arg.partition("=")[2]
        else:
            continue
        maximum = int(limit)
        if maximum <= 0:
            raise ValueError("Expected a positive pytest worker limit")
        reserved = min(reserved, maximum)
    return reserved


def inherited_slots(claims):
    directory = Path.home() / ".unix-utils-pytest-slots"
    slots = {}
    for claim in claims.split(","):
        index, _, descriptor = claim.partition(":")
        fd = int(descriptor)
        if not re.fullmatch(r"0|[1-9][0-9]*", index) or fd < 3 or index in slots:
            raise ValueError("Expected distinct pytest slot descriptors")
        path = directory / index
        if not os.path.samestat(path.stat(), os.fstat(fd)):
            raise ValueError(f"Descriptor {fd} must own pytest slot {index}")
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        slots[index] = fd
    return tuple(slots.values())


def _optional_text(path):
    try:
        return path.read_text().strip()
    except FileNotFoundError:
        return None


def _unified_group(membership, *, controllers):
    group = None
    for line in membership.splitlines():
        hierarchy, names, path = line.split(":", 2)
        if controllers.intersection(names.split(",")):
            raise ValueError(f"Cannot measure legacy cgroup controllers {names}")
        if hierarchy == "0" and not names:
            group = path
    return group


def _cgroup_directories(proc_root, *, controllers):
    membership = _optional_text(proc_root / "self/cgroup")
    if not membership:
        return
    group = _unified_group(membership, controllers=controllers)
    if group is None:
        return
    for line in (proc_root / "self/mountinfo").read_text().splitlines():
        if " - cgroup2 " not in line:
            continue
        root, mount = [re.sub(r"\\([0-7]{3})", lambda m: chr(int(m[1], 8)), part)
                       for part in line.split()[3:5]]
        if not Path(group).is_relative_to(root):
            continue
        relative = Path(group).relative_to(root)
        directory = Path(mount) / relative
        if ".." in relative.parts or not directory.is_dir():
            continue
        while directory != Path(mount):
            yield directory
            directory = directory.parent
        yield directory
        return
    raise ValueError("Cannot locate the current cgroup")


def _nonnegative(text):
    if not text.isdecimal():
        raise ValueError(f"Expected a nonnegative cgroup reading, got {text!r}")
    return int(text)


def available_memory(host_bytes: int, proc_root: Path) -> int:
    for directory in _cgroup_directories(proc_root, controllers={"memory"}):
        maximum = _optional_text(directory / "memory.max")
        if maximum is None or maximum == "max":
            continue
        current = (directory / "memory.current").read_text().strip()
        remaining = _nonnegative(maximum) - _nonnegative(current)
        host_bytes = min(host_bytes, max(0, remaining))
    return host_bytes


def _placement_count(placement):
    total = 0
    previous = -1
    for entry in placement.split(","):
        first, _, last = entry.partition("-")
        start = _nonnegative(first)
        end = _nonnegative(last if "-" in entry else first)
        if start <= previous or end < start:
            raise ValueError(f"Expected ordered CPU ranges, got {placement}")
        total += end - start + 1
        previous = end
    return total


def _linux_cpus(cores):
    for directory in _cgroup_directories(Path("/proc"), controllers={"cpu", "cpuset"}):
        quota = _optional_text(directory / "cpu.max")
        if quota is not None:
            limit, period = quota.split()
            interval = _nonnegative(period)
            if interval == 0:
                raise ValueError("Expected a positive CPU quota period")
            if limit != "max":
                cores = min(cores, max(1, _nonnegative(limit) // interval))
        placement = _optional_text(directory / "cpuset.cpus.effective")
        if placement is not None:
            cores = min(cores, _placement_count(placement))
    return cores


def available_cpus() -> int:
    count = getattr(os, "process_cpu_count", os.cpu_count)
    cores = count() or 1
    affinity = getattr(os, "sched_getaffinity", None)
    if affinity:
        cores = min(cores, len(affinity(0)))
    if sys.platform.startswith("linux"):
        cores = _linux_cpus(cores)
    return cores


def worker_budget():
    cores = available_cpus()
    ceiling = max(0, cores - 2)
    if os.environ.get("UNIX_UTILS_AWAY") == "1":
        return ceiling
    return min(ceiling, cores * 3 // 4)


def try_lock(path):
    descriptor = os.open(path, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
    slot = os.fdopen(descriptor, "r+")
    try:
        fcntl.flock(slot, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        slot.close()
        return None
    return slot


class DecisionBusy(ValueError):
    pass


def slot_directory():
    if "UNIX_UTILS_WORKER_SLOTS" in os.environ and "UNIX_UTILS_WORKER_SLOT_DIR" in os.environ:
        return Path(os.environ["UNIX_UTILS_WORKER_SLOT_DIR"])
    directory = Path.home() / ".unix-utils-pytest-slots"
    directory.mkdir(mode=0o700, exist_ok=True)
    return directory


@dataclass
class WaitTimes:
    lock: float = 0
    capacity: float = 0

    def retry(self, reason, delay):
        slot_directory()
        start = time.monotonic()
        time.sleep(random.uniform(delay / 2, delay))
        elapsed = time.monotonic() - start
        if isinstance(reason, DecisionBusy):
            self.lock += elapsed
        else:
            self.capacity += elapsed

    def report(self, *, offer, allowance, granted):
        print(
            f"CAPACITY machine_offer={offer} task_allowance={allowance} granted_workers={granted}"
            f" lock_wait_ms={int(self.lock * 1000)} capacity_wait_ms={int(self.capacity * 1000)}",
            file=sys.stderr, flush=True,
        )


def slot_path(directory, index, depth):
    return directory / (f"{index}.{depth}" if depth else str(index))


def slot_environment(claims):
    return {"UNIX_UTILS_WORKER_SLOTS": claims, "UNIX_UTILS_WORKER_SLOT_DIR": str(slot_directory())}


def validated_slots(*, directory, claims):
    if not re.fullmatch(r"[0-9]+/[a-f0-9]{32}/[0-9]+(,[0-9]+)*", claims):
        raise ValueError("Invalid inherited CPU allowance")
    level, token, seats = claims.split("/")
    indices = [int(index) for index in seats.split(",")]
    if len(indices) != len(set(indices)):
        raise ValueError("Repeated CPU slot")
    depth = int(level)
    for index in indices:
        path = slot_path(directory, index, depth)
        if path.read_text() != token:
            raise ValueError("Stale CPU allowance")
        stale = try_lock(path)
        if stale is not None:
            stale.close()
            raise ValueError("Released CPU allowance")
    return indices, depth + 1


def task_slots(directory, offer):
    claims = os.environ.get("UNIX_UTILS_WORKER_SLOTS")
    if claims is None:
        return range(offer), 0
    indices, depth = validated_slots(directory=directory, claims=claims)
    return indices[:offer], depth


def reserve_slots(*, directory, indices, depth, count, leases):
    token = uuid4().hex
    slots = {}
    for index in indices:
        slot = try_lock(slot_path(directory, index, depth))
        if slot is None:
            continue
        leases.enter_context(slot)
        slot.seek(0)
        slot.write(token)
        slot.truncate()
        slot.flush()
        slots[index] = slot.fileno()
        if len(slots) == count:
            break
    return slots, f"{depth}/{token}/" + ",".join(map(str, slots))


@dataclass(frozen=True)
class CpuRequest:
    count: int
    offer: int
    partial: bool = False


def admit(*, leases, request, waits, environment=None):
    directory = slot_directory()
    count = request.count
    offer = request.offer
    if count < 1 or offer < 1:
        raise ValueError("Two logical CPUs must stay free")
    decision = try_lock(directory / "allocation")
    if decision is None:
        raise DecisionBusy("Capacity decision busy")
    with decision, ExitStack() as pending:
        indices, depth = task_slots(directory, offer)
        slots, claims = reserve_slots(
            directory=directory, indices=indices, depth=depth, count=count, leases=pending,
        )
        if not slots or (not request.partial and len(slots) < count):
            if count == 1:
                raise BlockingIOError("No free CPU slot")
            raise BlockingIOError(f"Need {count} free CPU slots")
        descriptors = list(slots.values())
        if environment:
            exclusive = try_lock(environment)
            if exclusive is None:
                raise BlockingIOError(f"Environment {environment.name} is in use")
            descriptors.append(pending.enter_context(exclusive).fileno())
        leases.enter_context(pending.pop_all())
    allowance = len(indices) if request.partial else min(count, len(indices))
    waits.report(offer=offer, allowance=allowance, granted=len(slots))
    return claims, tuple(descriptors)

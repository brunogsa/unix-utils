import fcntl
import os
import re
import sys
from pathlib import Path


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
    if os.environ.get("UNIX_UTILS_AWAY") == "1":
        return max(1, cores - 1)
    return max(1, cores * 3 // 4)

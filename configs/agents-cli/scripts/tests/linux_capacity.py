def nested_cgroup(root):
    proc = root / "proc/self"
    proc.mkdir(parents=True, exist_ok=True)
    mount = root / "cgroup"
    child = mount / "jobs/checks"
    child.mkdir(parents=True, exist_ok=True)
    (proc / "cgroup").write_text("0::/jobs/checks\n")
    (proc / "mountinfo").write_text(f"32 23 0:28 / {mount} rw - cgroup2 cgroup rw\n")
    return child


def linux_cpu_files(root, *, quota, placement, ancestor):
    child = nested_cgroup(root)
    (child / "cpu.max").write_text(quota)
    (child / "cpuset.cpus.effective").write_text(placement)
    (child.parent / "cpu.max").write_text(ancestor)
    (child.parent / "cpuset.cpus.effective").write_text("0-15")
    (child.parent.parent / "cpu.max").write_text("max 100000")
    (child.parent.parent / "cpuset.cpus.effective").write_text("0-15")


LINUX_FILE_READS = """
import builtins
import io
import os
import platform
import sys
from pathlib import Path

root = Path(os.environ["FIXTURE_LINUX"])
if (root / "proc/self/cgroup").exists():
    sys.platform = "linux"
    platform.system = lambda: "Linux"
original_open = io.open

def fixture_open(path, *args, **kwargs):
    if isinstance(path, (str, os.PathLike)):
        name = str(path)
        if name.startswith("/proc/self/") or name.startswith("/sys/fs/cgroup/"):
            path = root / name.lstrip("/")
    return original_open(path, *args, **kwargs)

io.open = builtins.open = fixture_open
"""

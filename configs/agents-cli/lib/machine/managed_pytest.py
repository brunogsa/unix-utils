import re
import shlex
import sys
from pathlib import Path

from .resource_admission import resource_estimate


RUNNER = Path("configs/agents-cli/run-tests.py")


def checkout_runner(*, command, path):
    executable = Path(command[0])
    if command[0] == sys.executable or re.fullmatch(r"python(?:[0-9]+(?:\.[0-9]+)?)?", executable.name):
        arguments = iter(command[1:])
        script = next(arguments, "")
        while script in ("-I", "-B", "-s", "-S", "-E", "-u", "--"):
            script = next(arguments, "")
        executable = Path(script)
    return (path / executable).resolve().parts[-3:] == RUNNER.parts


def parallel_count(options, *, default=None):
    options = iter(options)
    count = None
    for arg in options:
        if arg in ("-n", "--numprocesses"):
            count = next(options, "")
        elif arg.startswith("--numprocesses="):
            count = arg.partition("=")[2]
        elif arg.startswith("-n"):
            count = arg[2:]
    if count is None and default is not None:
        return default
    if count in ("logical", "auto"):
        return count
    if count and count.isdecimal():
        return int(count)
    raise ValueError("Specify -n0 for serial pytest or an explicit xdist worker count")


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


def task_cpu(snapshot, task):
    tasks = snapshot.get("tasks")
    estimates = snapshot.get("estimates")
    if not isinstance(tasks, dict) or not isinstance(tasks.get(task), dict):
        raise ValueError(f"Unknown task {task}")
    if not isinstance(estimates, dict) or not isinstance(estimates.get(task), dict):
        raise ValueError(f"Task {task} requires a resource estimate")
    return resource_estimate(estimates[task]).cpu


def limited_runner(*, command, estimated, addopts, default=None):
    if "--" not in command:
        command = [*command, "--"]
    start = command.index("--") + 1
    end = command.index("--", start) if "--" in command[start:] else len(command)
    options = [*shlex.split(addopts), *command[start:end]]
    requested = parallel_count(options if default else command[start:end], default=default)
    limit = worker_limit(options=options, reserved=estimated)
    launched = [*command[:end], f"--maxprocesses={limit}", *command[end:]]
    return launched, requested


def worker_request(*, requested, estimated):
    return f"requested_workers={requested} estimated_workers={estimated}"

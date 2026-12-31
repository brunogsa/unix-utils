import re
import runpy
import shlex
import sys
from pathlib import Path

from .machine_capacity import worker_limit
from .resource_admission import resource_estimate


RUNNER = Path("configs/agents-cli/run-tests.py")
PYTEST_CORE_FLAGS = "qvsxlVh"
XDIST_FLAGS = "df"


def python_operand(*, option, arguments):
    if option == "--check-hash-based-pycs":
        flag = option
    else:
        operand = re.match(r"-[^-WXmc]*([WXmc])(.*)", option, re.DOTALL)
        if not operand:
            return None, None
        flag, value = operand.groups()
        if value:
            return flag, value
    _, value = next(arguments, (None, ""))
    return flag, value


def python_target(command):
    if command[0] != sys.executable and not re.fullmatch(r"python(?:[0-9]+(?:\.[0-9]+)?)?", Path(command[0]).name):
        return 0, None
    arguments = enumerate(command[1:], start=1)
    for index, option in arguments:
        if option == "--":
            return index + 1, None
        if option == "-" or not option.startswith("-"):
            return index, None
        flag, value = python_operand(option=option, arguments=arguments)
        if flag == "c":
            break
        if flag == "m":
            return len(command), value
    return len(command), None


def checkout_runner(*, command, path):
    index, _ = python_target(command)
    if index == len(command):
        return False
    candidate = path / command[index]
    script = candidate.resolve()
    if candidate.parts[-3:] != RUNNER.parts and script.parts[-3:] != RUNNER.parts:
        return False
    if script != path.resolve() / RUNNER:
        raise ValueError(f"Run {RUNNER} from the assigned checkout at {path}")
    return True


def worker_options(options):
    for option in options:
        yield re.sub(rf"^-[{PYTEST_CORE_FLAGS}{XDIST_FLAGS}]+(?=n)", "-", option)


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


def task_cpu(snapshot, task):
    tasks = snapshot.get("tasks")
    estimates = snapshot.get("estimates")
    if not isinstance(tasks, dict) or not isinstance(tasks.get(task), dict):
        raise ValueError(f"Unknown task {task}")
    if not isinstance(estimates, dict) or not isinstance(estimates.get(task), dict):
        raise ValueError(f"Task {task} requires a resource estimate")
    return resource_estimate(estimates[task]).cpu


def pytest_flags(*, command, require_separator):
    index, _ = python_target(command)
    first = index + 1
    if "--" not in command[first:]:
        if require_separator:
            raise ValueError("Specify pytest worker options after the runner's -- separator")
        command = [*command, "--"]
    start = command.index("--", first) + 1
    end = command.index("--", start) if "--" in command[start:] else len(command)
    return command, start, end


def overridden_defaults(options):
    admission = runpy.run_path(str(Path(__file__).resolve().parents[2] / RUNNER.name))
    arguments = iter(options)
    addopts = ""
    for argument in arguments:
        option = re.sub(rf"^-[{PYTEST_CORE_FLAGS}]+(?=o)", "-", argument)
        override = admission["ini_override"](option, arguments=arguments)
        if override.startswith("addopts="):
            addopts = override.partition("=")[2]
    return shlex.split(addopts)


def limited_runner(*, command, estimated, addopts, default=None):
    command, start, end = pytest_flags(command=command, require_separator=default is None)
    options = [*shlex.split(addopts), *command[start:end]]
    effective = [*overridden_defaults(options), *options]
    requested = parallel_count(worker_options(effective if default else command[start:end]), default=default)
    limit = worker_limit(options=effective, reserved=estimated)
    launched = [*command[:end], f"--maxprocesses={limit}", *command[end:]]
    return launched, requested


def worker_request(*, requested, estimated):
    return f"requested_workers={requested} estimated_workers={estimated}"

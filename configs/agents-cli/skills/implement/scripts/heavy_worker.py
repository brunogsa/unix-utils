import os
import subprocess
import sys
from contextlib import ExitStack
from dataclasses import dataclass
from pathlib import Path

from assignment_checkout import verified_directory
from delivery_checkpoint import pause_checkpoint, read_records, run_directory
from delivery_plan import Hold, git, read_plan, ready_base
from heavy_capacity import task_estimate
from machine.headroom import NoCpuCapacity, probe_headroom
from machine.machine_capacity import WaitTimes, slot_environment, try_lock, worker_budget
from machine.resource_admission import claim_resources
from worker_recovery import held_changes, worker_attempt


def parallel_count(options):
    options = iter(options)
    count = ""
    for arg in options:
        if arg in ("-n", "--numprocesses"):
            count = next(options, "")
        elif arg.startswith("--numprocesses="):
            count = arg.partition("=")[2]
        elif arg.startswith("-n"):
            count = arg[2:]
    if count in ("logical", "auto"):
        return count
    if count.isdecimal():
        return int(count)
    raise Hold("Specify -n0 for serial pytest or an explicit xdist worker count")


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
            raise Hold("Expected a positive pytest worker limit")
        reserved = min(reserved, maximum)
    return reserved


def pytest_options_start(*, command, path):
    if command[:3] == [sys.executable, "-m", "pytest"]:
        return 3
    root = Path(__file__).resolve().parents[5]
    relative = (Path(__file__).resolve().parents[3] / "run-tests.py").relative_to(root)
    runner = relative if (root / relative).is_file() else Path("run-tests.py")
    if command[0] in (f"./{runner}", str(path / runner)):
        if "--" not in command:
            raise Hold("Specify pytest worker options after the runner's -- separator")
        return command.index("--") + 1
    return None


def pytest_invocation(*, command, path, estimate):
    start = pytest_options_start(command=command, path=path)
    if start is None:
        return None, command
    options = command[start:]
    if "--" in options:
        options = options[:options.index("--")]
    workers = parallel_count(options)
    if workers:
        maximum = worker_limit(options=options, reserved=estimate.cpu if estimate else worker_budget())
        if command[0] == sys.executable:
            runner = Path(__file__).with_name("reserved_pytest.py")
            command = [sys.executable, str(runner), str(maximum), *command[start:]]
    return workers, command


def requested_assignment(request, task):
    matches = [worker for worker in request["active"] if worker["task"] == task]
    if len(matches) != 1:
        raise Hold(f"Task {task} requires exactly one active assignment")
    return matches[0]


def verify_assignment(request, worker, plan):
    task = worker["task"]
    number = str(task)
    label = worker["pr"]
    record = request["prs"][label]
    if number in plan.done or number not in plan.changes[label].tasks:
        raise Hold(f"Task {task} requires an unfinished assignment")
    if worker["scope"] != request["tasks"][number] or worker["root_tip"] != request["tip"]:
        raise Hold(f"Task {task} scope or root tip changed")
    if worker["destination"] != record["branch"] or worker["item"] != f"{label}-task-{number}":
        raise Hold(f"Task {task} destination or reservation changed")
    if worker["owner"] != record["owner"] or worker["run"] != request["run"]:
        raise Hold(f"Task {task} ownership changed")
    others = [other for other in request["active"] if other is not worker]
    tips = ready_base(request, plan, label, number, others)
    if tips != worker["parent_tips"]:
        raise Hold(f"Task {task} parent tips changed")


def verify_launch(worker, plan, directory):
    checkpoint = pause_checkpoint(directory)
    if checkpoint.exists():
        raise Hold(checkpoint.read_text())
    records = read_records(directory)
    if not records and "attempt" not in worker:
        return
    label = worker["pr"]
    task = worker["task"]
    record = records[label]
    if label in held_changes(plan, records) or task not in record["active"]:
        raise Hold(f"{label} task {task} requires an active worker on a ready PR")
    saved = record["workers"][str(task)]
    if worker_attempt(worker) != worker_attempt(saved) or worker != {**saved, "tip": worker["tip"]}:
        raise Hold(f"{label} task {task} must match its recorded assignment and attempt")
    if saved["tip"] != worker["tip"]:
        git("merge-base", "--is-ancestor", saved["tip"], worker["tip"])


@dataclass(frozen=True)
class WorkerCommand:
    kind: str
    argv: list


def start_worker(*, request, task, invocation, leases, waits):
    worker = requested_assignment(request, task)
    estimate = task_estimate(request, task)
    path = verified_directory(worker)
    workers, command = pytest_invocation(command=invocation.argv, path=path, estimate=estimate)
    if invocation.kind != ("xdist" if workers else "cpu"):
        raise Hold("Worker kind must match the CPU or parallel pytest invocation")
    verdict = probe_headroom(request.get("timeout_seconds", 30))
    claims, descriptors = claim_resources(
        estimate=estimate, verdict=verdict, leases=leases, workers=workers, waits=waits,
    )
    environment = worker_environment(worker)
    environment.update(slot_environment(claims))
    directory = run_directory(request["run"])
    coordinator = try_lock(directory / "coordinator.lock")
    if coordinator is None:
        raise Hold("Run coordinator busy, retry with fresh headroom")
    with coordinator:
        plan = read_plan(request)
        verify_assignment(request, worker, plan)
        verify_launch(worker, plan, directory)
        path = verified_directory(worker)
        return subprocess.Popen(
            command, cwd=path, env=environment, pass_fds=descriptors,
            stdout=sys.stderr, stdin=subprocess.DEVNULL,
        )


def worker_environment(worker):
    environment = os.environ.copy()
    if worker["helpers"]:
        environment.update(
            HARNESS_WORKTREE_RUN=worker["run"], HARNESS_WORKTREE_ITEM=worker["item"],
            HARNESS_WORKTREE_SLOT=worker["helpers"][0],
        )
    return environment


def launch(request, task, kind, command, retry_policy):
    limit, delay = retry_policy
    reason = ValueError("No launch attempts available")
    waits = WaitTimes()
    for attempt in range(limit):
        if attempt:
            waits.retry(reason, delay)
        with ExitStack() as leases:
            try:
                child = start_worker(
                    request=request, task=task, invocation=WorkerCommand(kind, command), leases=leases, waits=waits,
                )
            except NoCpuCapacity as error:
                return {"status": "held", "exit": None, "reason": str(error)}
            except (ValueError, OSError, KeyError) as error:
                reason = error
                continue
            with child:
                return {"status": "finished", "exit": child.wait()}
    return {"status": "held", "exit": None, "reason": str(reason)}

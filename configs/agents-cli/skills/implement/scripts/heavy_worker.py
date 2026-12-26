import fcntl
import os
import subprocess
import sys
import time
from contextlib import nullcontext
from pathlib import Path

from assignment_checkout import verified_directory
from delivery_checkpoint import locked_run, pause_checkpoint, read_records
from delivery_plan import Hold, git, read_plan, ready_base
from machine_headroom import headroom_hold
from worker_recovery import held_changes, worker_attempt


def worker_budget():
    if hasattr(os, "process_cpu_count"):
        cores = os.process_cpu_count() or 1
    elif hasattr(os, "sched_getaffinity"):
        cores = len(os.sched_getaffinity(0)) or 1
    else:
        cores = os.cpu_count() or 1
    if os.environ.get("UNIX_UTILS_AWAY") == "1":
        return max(1, cores - 1)
    return max(1, cores * 3 // 4)


def claim_cpu():
    directory = Path.home() / ".unix-utils-pytest-slots"
    directory.mkdir(mode=0o700, exist_ok=True)
    for index in range(worker_budget()):
        slot = (directory / str(index)).open("a")
        try:
            fcntl.flock(slot, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            slot.close()
            continue
        return slot
    raise Hold("No free CPU slot")


def uses_xdist(command):
    if command[:3] != [sys.executable, "-m", "pytest"]:
        return False
    options = iter(command[3:])
    count = ""
    for arg in options:
        if arg == "--":
            break
        if arg in ("-n", "--numprocesses"):
            count = next(options, "")
        elif arg.startswith("--numprocesses="):
            count = arg.partition("=")[2]
        elif arg.startswith("-n"):
            count = arg[2:]
    return count in ("logical", "auto") or (count.isdecimal() and int(count) > 0)


def worker_lease(kind, command):
    if kind == "xdist" and uses_xdist(command):
        return nullcontext()
    if kind == "cpu" and not uses_xdist(command):
        return claim_cpu()
    raise Hold("Worker kind must match the CPU or parallel pytest invocation")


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


def run_worker(request, task, kind, command):
    worker = requested_assignment(request, task)
    with worker_lease(kind, command):
        verified_directory(worker)
        reason = headroom_hold(request.get("timeout_seconds", 30))
        if reason:
            raise Hold(reason)
        with locked_run(request["run"]) as directory:
            plan = read_plan(request)
            verify_assignment(request, worker, plan)
            verify_launch(worker, plan, directory)
            path = verified_directory(worker)
            child = subprocess.Popen(
                command, cwd=path, env=worker_environment(worker), stdout=sys.stderr, stdin=subprocess.DEVNULL,
            )
        with child:
            return {"status": "finished", "exit": child.wait()}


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
    for attempt in range(limit):
        if attempt:
            time.sleep(delay)
        try:
            return run_worker(request, task, kind, command)
        except (ValueError, OSError, KeyError) as error:
            reason = str(error)
    return {"status": "held", "exit": None, "reason": reason}

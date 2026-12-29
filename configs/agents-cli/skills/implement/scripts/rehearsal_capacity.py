import fcntl
import json
import subprocess
import sys
import time
from threading import Barrier
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from pathlib import Path

from delivery_plan import git, read_plan
from rehearsal_delivery import require
from rehearsal_fixture import (
    LIFE, LIFECYCLE, SCHEDULE, delivery_fixture, install_probe, registrations, repository, slots, write_sample, writer,
)


LIMIT = LIFE["LIMIT"]


def compete(repo, run, barrier):
    argv = [sys.executable, LIFECYCLE, "reserve", "--run", run, "--item", "orders", "--helpers", "0"]
    with subprocess.Popen(argv, cwd=repo, text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE) as process:
        start = time.monotonic_ns()
        barrier.wait(timeout=10)
        stdout, stderr = process.communicate(timeout=25)
    require(condition=process.returncode == 0, rule=f"Reservation failed for {run}: {stderr}")
    response = json.loads(stdout)
    return {"run": run, "root": repo.name, "pid": process.pid, "start_ns": start, "stop_ns": time.monotonic_ns(),
            "path": str(repo.parent / "primary" / ".worktrees" / f"{run}-orders"),
            "status": response["status"], "slots": response.get("slots", [])}


def launch(repo, pending, entry, events):
    if entry["run"] not in pending:
        return
    slot, = LIFE["slots"](repo, "orders", run=entry["run"])
    reservation = LIFE["Reservation"]("orders", slot, entry["run"])
    reply = LIFE["create"](repo, reservation, "--destination", "main")
    LIFE["ready"](reply, Path(entry["path"]))
    pending.remove(entry["run"])
    events.append(["start", entry["run"]])


def last_slot(root):
    root.mkdir()
    repo = LIFE["repository"](root / "primary")
    linked = root / "linked"
    git("worktree", "add", "-q", "--detach", linked, cwd=repo)
    before = LIFE["slots"](repo, "batch", LIMIT - 1)
    with (repo / ".git/worktree-capacity.lock").open("a") as lock, ThreadPoolExecutor(max_workers=2) as pool:
        fcntl.flock(lock, fcntl.LOCK_EX)
        barrier = Barrier(3)
        jobs = [pool.submit(compete, checkout, checkout.name, barrier) for checkout in (repo, linked)]
        barrier.wait(timeout=10)
        fcntl.flock(lock, fcntl.LOCK_UN)
        attempts = [job.result(timeout=30) for job in jobs]
    winner, waiter = sorted(attempts, key=lambda trial: len(trial["slots"]), reverse=True)
    pending = [entry["run"] for entry in attempts]
    events = []
    launch(repo, pending, winner, events)
    after = slots(repo)
    counts = [len(before), len(after)]
    result = {"before": before, "after": after, "attempts": attempts, "pending": pending.copy(),
              "registrations": registrations(repo)}
    tip = git("rev-parse", "HEAD", cwd=Path(winner["path"]))
    accepted = LIFE["Result"](Path(winner["path"]), winner["slots"][0], tip)
    code, reply = LIFE["cleanup"](repo, accepted, run=winner["run"])
    require(condition=code == 0, rule=f"Capacity cleanup failed: {reply}")
    events.append(["cleanup", reply["status"]])
    counts.append(len(slots(repo)))
    for _ in range(2):
        events.append(["ready", waiter["run"]])
        launch(repo, pending, waiter, events)
        counts.append(len(slots(repo)))
    return {**result, "events": events, "counts": counts, "pending_after": pending,
            "final_registrations": registrations(repo), "final_slots": slots(repo)}


def group(repo, name, count, run, recorded):
    code, reply = LIFE["reserve"](repo, name, count, run)
    require(condition=code == 0, rule=f"Invalid reservation {name}: {reply}")
    assigned = reply.get("slots", [])
    paths = []
    for index, slot in enumerate(assigned):
        if slot not in recorded:
            options = [] if index == 0 else ["--detach"]
            reservation = LIFE["Reservation"](name, slot, run)
            result, worker = LIFE["create"](repo, reservation, *options)
            require(condition=result == 0, rule=f"Worker {name} failed: {worker}")
            recorded[slot] = worker["path"]
        paths.append(recorded[slot])
    return {"status": reply["status"], "slots": assigned, "paths": paths}


def nested(root):
    repo = repository(root)
    caller = LIFE["caller_checkout"](repo)
    previous = slots(repo)
    LIFE["slots"](repo, "pending", LIMIT - 5)
    LIFE["checkout"](repo, "active")
    LIFE["checkout"](repo, "retained", "--kind", "pr", run="summer")
    LIFE["checkout"](repo, "detached", "--detach", run="summer")
    records = json.loads((repo / ".git/worktree-capacity.json").read_text())
    owners = {record["item"]: record["slots"] for record in records}
    recorded = {}
    return {"owners": owners, "caller_slots": previous, "runs": [record["run"] for record in records],
            "caller_paths": [str(repo), str(caller)], "triple": group(caller, "triple", 3, "fall", recorded),
            "pair": group(caller, "pair", 2, "fall", recorded), "retry": group(repo, "pair", 2, "fall", recorded),
            "overflow": group(repo, "overflow", 1, "winter", recorded), "final_slots": slots(repo)}


def probe_fixture(root):
    delivery = delivery_fixture(root)
    launcher = install_probe(delivery)
    launcher.rename(root / "fixture-machine")
    SCHEDULE["executable"](launcher, """#!/bin/sh
result=$("$HOME/../fixture-machine" "$@")
code=$?
printf '%s\\t%s\\n' "$code" "$result" >> "$HOME/samples"
echo "$result"
exit "$code"
""")
    delivery.describe({1: [1], 2: [2], 3: [3]}, parents={3: [2]})
    delivery.request["clients"] = 2
    delivery.publish(2)
    delivery.request["clients"] = 1
    first, = delivery.tick()["started"]
    delivery.request["clients"] = 2
    return delivery, Path(first["path"])


def pending_tasks(plan, assigned):
    tasks = {int(task) for change in plan.changes.values() for task in change.tasks}
    return sorted(tasks.difference(assigned, map(int, plan.done)))


def snapshot(delivery, process):
    require(condition=process.poll() is None, rule="Sibling process exited")
    plan = read_plan(delivery.request)
    assigned = sorted(worker["task"] for worker in delivery.request["active"])
    finished = {int(task): git("rev-parse", f"feature-{task}", cwd=delivery.repo) for task in plan.done}
    return {"active": [process.pid], "completed": finished, "assigned": assigned, "queued": pending_tasks(plan, assigned),
            "reservations": slots(delivery.repo)}


def probe(delivery, stage, reading, queued):
    delivery.headroom(reading)
    log = delivery.home / "samples"
    offset = log.stat().st_size
    record = {"clients": delivery.request["clients"]}
    if stage == "launch":
        record["argv"] = ["tick"]
        response = delivery.tick()
        starts = SCHEDULE["task_ids"](response)
        held = [entry.get("task") for entry in response["held"]]
        require(condition=held == queued, rule=f"Expected held tasks {queued}, received {held}")
        record["held"] = held
        reason = " ".join(entry["reason"] for entry in response["held"])
    else:
        command = [sys.executable, "-c", "from pathlib import Path; Path('started').touch()"]
        record["argv"] = ["heavy", "3", "cpu", "--", *command]
        response = delivery.heavy(3, *command)
        record["status"] = response["status"]
        starts = [3] if next(delivery.repo.rglob("started"), None) else []
        reason = response.get("reason", "")
    samples = log.read_text()[offset:].splitlines()
    record["cpu_slots_free"] = free_slots(delivery.home)
    if samples:
        code, reading = samples[-1].split("\t")
        record.update(stdout=reading, exit=int(code))
    return record, reason, starts, samples


def free_slots(home):
    with (home / ".unix-utils-pytest-slots/0").open("a") as slot:
        try:
            fcntl.flock(slot, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return 0
        return 1


@contextmanager
def reduce_capacity(delivery, resource):
    if resource == "clients":
        delivery.request["clients"] = 1
    with (delivery.home / ".unix-utils-pytest-slots/0").open("a") as slot:
        if resource == "budget":
            fcntl.flock(slot, fcntl.LOCK_EX)
        try:
            yield
        finally:
            delivery.request["clients"] = 2


def exercise_capacity(root, stage, resource, state):
    delivery, path = probe_fixture(root)
    (delivery.home / ".unix-utils-pytest-slots").mkdir(exist_ok=True)
    if stage == "heavy":
        task, = delivery.tick()["started"]
        require(condition=task["task"] == 3, rule="Heavy trial needs the dependent task")
    reading = SCHEDULE["NO_GO"] if state == "low" else SCHEDULE["UNKNOWN"]
    if resource in {"clients", "budget"}:
        reading = SCHEDULE["GO"]
    else:
        reading += f' reason="{resource} {state}"'
    with writer(path) as sibling:
        start = write_sample(sibling, path)
        before = snapshot(delivery, sibling)
        with reduce_capacity(delivery, resource):
            low, reason, premature, _ = probe(delivery, stage, reading, before["queued"])
            held = snapshot(delivery, sibling)
        events = ["held", "capacity"]
        restored, _, starts, _ = probe(delivery, stage, SCHEDULE["GO"], [])
        if starts:
            events.append("started")
        after = snapshot(delivery, sibling)
        stop = write_sample(sibling, path)
        return {"active_pid": sibling.pid, "sibling_writes": [start, stop], "probes": [low, restored],
                "changes": [resource], "events": events, "reason": reason, "starts_before_recovery": premature,
                "starts": starts, "before": before, "held": held, "after": after}


def persistent_shortage(root):
    delivery, path = probe_fixture(root)
    delivery.request["attempts"] = 20
    (delivery.home / ".unix-utils-pytest-slots").mkdir(exist_ok=True)
    with writer(path) as sibling:
        before = snapshot(delivery, sibling)
        low, reason, starts, samples = probe(delivery, "launch", SCHEDULE["NO_GO"], before["queued"])
        return {"attempts": len(samples), "readings": [row.split("\t")[1] for row in samples],
                "starts": starts, "held": low["held"], "diagnostic": reason,
                "before": before, "after": snapshot(delivery, sibling)}

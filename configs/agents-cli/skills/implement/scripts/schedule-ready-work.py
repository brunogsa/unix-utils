#!/usr/bin/env python3
import json
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from assignment_checkout import create_assignment, create_integration
from delivery_checkpoint import coordinate, save_record
from delivery_plan import Hold, read_plan, ready_base
from machine_headroom import headroom_hold
from task_integration import verify_integration, with_completed
from worker_recovery import held_changes, reuse_worker


def check_clients(request, mode, active):
    if type(request["clients"]) is not int or len(active) >= request["clients"]:
        raise Hold("No free client slot")
    if active and (mode == "native" or request.get("stacked_by_task")):
        raise Hold("Sequential stack already has a worker")


def queue(request, plan, started):
    active = request["active"] + started
    occupied = {str(worker["task"]) for worker in active}
    for label, change in plan.changes.items():
        for number in change.tasks:
            if number in plan.done or number in occupied:
                continue
            yield label, number


def dispatch(request, plan, started):
    held = []
    attempts = 0
    waiting = ""
    remaining = queue(request, plan, started)
    for label, number in remaining:
        try:
            active = request["active"] + started
            check_clients(request, plan.mode, active)
            parents = ready_base(request, plan, label, number, active)
            attempts += 1
            waiting = headroom_hold(request.get("timeout_seconds", 30))
            if waiting:
                raise Hold(waiting)
            started.append(create_assignment(request, label, number, parents))
        except (ValueError, OSError, KeyError) as error:
            held.append({"task": int(number), "reason": f"{label} task {number} held. {error}"})
            if waiting:
                held.extend({"task": int(task), "reason": waiting} for _, task in remaining)
                break
    return held, attempts, waiting


def retry_policy(request):
    attempts = request.get("attempts", 1)
    delay = request.get("retry_seconds", 1)
    timeout = request.get("timeout_seconds", 30)
    if type(attempts) is not int or not 1 <= attempts <= 20:
        raise Hold("Expected 1 to 20 attempts")
    if not 0 < delay <= 60 or not 0 < timeout <= 120:
        raise Hold("Expected bounded positive headroom retry and timeout intervals")
    return attempts, delay


def tick(request):
    limit, delay = retry_policy(request)
    started = []
    attempts = 0
    for attempt in range(limit):
        if attempt:
            time.sleep(delay)
        plan = read_plan(request)
        held, checks, waiting = dispatch(request, plan, started)
        attempts += checks
        if not waiting:
            break
    return {"mode": plan.mode, "started": started, "held": held, "attempts": attempts}


def heavy(request, task, kind, command):
    from heavy_worker import launch

    return launch(request, task, kind, command, retry_policy(request))


def eligible_tasks(request, plan):
    eligible = request.get("eligible")
    if not isinstance(eligible, dict) or not eligible:
        raise Hold("Dispatch requires eligible tasks by PR")
    for label, tasks in eligible.items():
        if label not in plan.changes or not isinstance(tasks, list) or not tasks:
            raise Hold(f"Expected eligible tasks for a planned PR. Received {label}")
        allowed = plan.changes[label].tasks
        if any(type(task) is not int or str(task) not in allowed for task in tasks):
            raise Hold(f"Every eligible task must belong to {label}")
    return eligible


def selected_tasks(request, plan, records):
    eligible = eligible_tasks(request, plan)
    held = held_changes(plan, records)
    occupied = {worker["task"] for worker in request["active"]}
    for label, change in plan.changes.items():
        if label in held:
            continue
        record = records.get(label, {})
        occupied.update(record.get("completed", []))
        occupied.update(record.get("pending", []))
        for number in change.tasks:
            selected = int(number) in eligible.get(label, [])
            if selected and int(number) not in occupied and number not in plan.done:
                yield label, number


def integration_record(request, label, number, parents, records):
    pr = request["prs"][label]
    if label in records:
        record = records[label]
        verify_integration(request, label, parents, record)
        return record
    return {
        "integration": create_integration(request, label, parents, number),
        "parent_tips": parents, "root_tip": request["tip"], "owner": pr["owner"],
        "active": [], "completed": [], "pending": [], "workers": {},
    }


def dispatch_selected(request, directory, result):
    plan = read_plan(request)
    records = result["prs"]
    workers = [record["workers"][str(task)] for record in records.values() for task in record["active"]]
    request = {**request, "active": request["active"] + workers}
    for label, number in selected_tasks(request, plan, records):
        try:
            active = request["active"] + result["started"]
            check_clients(request, plan.mode, active)
            current = with_completed(plan, records.get(label, {}))
            parents = ready_base(request, current, label, number, active)
            reason = headroom_hold(request.get("timeout_seconds", 30))
            if reason:
                raise Hold(reason)
            record = integration_record(request, label, number, parents, records)
            if label not in records:
                save_record(directory, label, record)
                records[label] = record
            if number in record["workers"]:
                worker = reuse_worker(record["workers"][number], request, number)
            else:
                worker = create_assignment(request, label, number, parents, integration=record["integration"])
        except (Hold, KeyError) as error:
            result["held"].append({"task": int(number), "reason": f"{label} task {number} held. {error}"})
            continue
        updated = {
            **record, "workers": {**record["workers"], number: worker},
            "active": [*record["active"], worker["task"]],
        }
        save_record(directory, label, updated)
        records[label] = updated
        result["started"].append(worker)
    if result["held"] and not records:
        raise Hold(result["held"][0]["reason"])


def print_help():
    print("""schedule-ready-work.py tick | coordinate | heavy TASK cpu|xdist -- COMMAND [ARG ...]

Run from the primary repository with a trusted coordinator JSON snapshot on stdin.
tick returns mode, started assignments, held tasks and headroom attempts.
coordinate accepts event.action dispatch with eligible task IDs by PR or status to read saved assignments.
finish records a task tip. prepare rebases it in plan order. integrate requires checks and independent PASS
on that candidate. resume accepts an approved descendant of the recorded integration tip.
publish returns one local handoff after final approval. confirm records the verified draft or its absence.
pause stops dispatch across the run. fail holds a local PR and descendants or stops the run for shared risks.
account confirms a worker stopped. retry clears a local failure and resume rechecks a paused run.
heavy runs an active task command and returns its status and exit code.
Exit 0 for a decision, 1 for invalid input.""")


def main(args):
    if args in (["-h"], ["--help"]):
        print_help()
        return 0
    try:
        request = json.load(sys.stdin)
        if args == ["tick"]:
            result = tick(request)
        elif args == ["coordinate"]:
            result = coordinate(request, dispatch_selected)
        elif len(args) >= 5 and args[0] == "heavy" and args[3] == "--":
            result = heavy(request, int(args[1]), args[2], args[4:])
        else:
            raise ValueError("Expected tick, coordinate or heavy TASK cpu|xdist -- COMMAND")
    except (ValueError, TypeError, OSError, KeyError, subprocess.SubprocessError) as error:
        print(error, file=sys.stderr)
        return 1
    print(json.dumps(result))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

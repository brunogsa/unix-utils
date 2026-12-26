#!/usr/bin/env python3
import json
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from assignment_checkout import create_assignment
from delivery_plan import Hold, read_plan, ready_base
from machine_headroom import headroom_hold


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


def coordinate(request):
    return {"started": [], "held": [], "prs": {}}


def print_help():
    print("""schedule-ready-work.py tick | heavy TASK cpu|xdist -- COMMAND [ARG ...]

Run from the primary repository with a trusted coordinator JSON snapshot on stdin.
tick returns mode, started assignments, held tasks and headroom attempts.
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
            result = coordinate(request)
        elif len(args) >= 5 and args[0] == "heavy" and args[3] == "--":
            result = heavy(request, int(args[1]), args[2], args[4:])
        else:
            raise ValueError("Expected tick or heavy TASK cpu|xdist -- COMMAND")
    except (ValueError, TypeError, OSError, KeyError, subprocess.SubprocessError) as error:
        print(error, file=sys.stderr)
        return 1
    print(json.dumps(result))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

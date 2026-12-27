from delivery_plan import Hold, git, read_plan, ready_base
from draft_publication import verify_open_draft
from machine_headroom import headroom_hold
from task_integration import (
    advance, clean_directory, require_next, transition, verify_approval, verify_eligible_tasks, verify_integration,
    verify_record, with_completed,
)


def eligible_tasks(request, plan):
    eligible = request.get("eligible")
    if not isinstance(eligible, dict) or not eligible:
        raise Hold("Dispatch requires eligible tasks by PR")
    for label, tasks in eligible.items():
        verify_eligible_tasks(plan, label, tasks)
    return eligible


def active_workers(request, records):
    workers = [record["workers"][str(task)] for record in records.values() for task in record["active"]]
    return request["active"] + workers


def check_clients(request, mode, active):
    if type(request["clients"]) is not int or len(active) >= request["clients"]:
        raise Hold("No free client slot")
    if active and (mode == "native" or request.get("stacked_by_task")):
        raise Hold("Sequential stack already has a worker")


def dispatch_base(request, plan, label, number, active):
    check_clients(request, plan.mode, active)
    parents = ready_base(request, plan, label, number, active)
    reason = headroom_hold(request.get("timeout_seconds", 30))
    if reason:
        raise Hold(reason)
    return parents


def worker_attempt(worker):
    attempt = worker.get("attempt", 1)
    if type(attempt) is not int or attempt < 1:
        raise Hold(f"Task {worker['task']} requires a positive integer attempt")
    return attempt


def activate_worker(record, worker):
    record = record.copy()
    record.pop("prepared_task", None)
    task = worker["task"]
    number = str(task)
    previous = record["workers"].get(number)
    attempt = worker_attempt(previous) + 1 if previous else 1
    return {
        **record, "workers": {**record["workers"], number: {**worker, "attempt": attempt}},
        "active": [*record["active"], task],
    }


def verify_notice(event, records):
    action = event["action"]
    if action == "fail" and "task" not in event:
        return
    if action not in ("finish", "fail", "account", "reconcile_stopped", "reconcile_integration"):
        return
    task = event["task"]
    record = records[event["pr"]]
    worker = record["workers"][str(task)]
    if worker_attempt(event) != worker_attempt(worker):
        raise Hold(f"Task {task} notice must match the recorded attempt")
    if action == "fail" and task not in record["active"]:
        raise Hold(f"Expected an active worker for task {task}")


def revise(request, records):
    event = request["event"]
    label = event["pr"]
    record = records[label]
    candidate = record.get("candidate")
    if not candidate or any(event[key] != value for key, value in candidate.items()):
        raise Hold("Revision must match the prepared task, base and tip")
    task = candidate["task"]
    number = str(task)
    plan = with_completed(read_plan(request), record)
    require_next(plan.changes[label], record, task)
    eligible = eligible_tasks(request, plan)
    if label in held_changes(plan, records) or task not in eligible[label] or number in plan.done:
        raise Hold(f"Task {task} requires active eligibility")
    active = active_workers(request, records)
    parents = dispatch_base(request, plan, label, number, active)
    verify_integration(request, label, parents, record)
    worker = reuse_worker(record["workers"][number], request, number)
    if candidate["base_tip"] != record["integration"]["tip"] or candidate["tip"] != worker["tip"]:
        raise Hold(f"Task {task} changed since preparation")
    return {
        **activate_worker(record, worker), "candidate": None,
        "pending": [pending for pending in record["pending"] if pending != task],
    }


def stop_worker(record, task):
    if type(task) is not int or task not in record["active"]:
        raise Hold(f"Expected an active worker for task {task}")
    return {**record, "active": [number for number in record["active"] if number != task]}


def verify_prepared_checkout(request, label, record):
    progress = ("failed", "candidate", "accepted", "gate_fix")
    if record["pending"] or record["completed"] or any(field in record for field in progress):
        raise Hold(f"{label} has progress without a worker")
    plan = read_plan(request)
    prepared = record["prepared_task"]
    task = prepared["task"]
    if task not in eligible_tasks(request, plan)[label] or str(task) in plan.done:
        raise Hold(f"{label} requires the original eligible task")
    if prepared["scope"] != request["tasks"][str(task)] or prepared["tip"] != record["integration"]["tip"]:
        raise Hold(f"{label} prepared assignment changed")
    parents = ready_base(request, plan, label, str(task), [])
    verify_integration(request, label, parents, record)


def verify_stopped_progress(worker):
    tip = git("rev-parse", "--verify", f"refs/heads/{worker['branch']}")
    git("merge-base", "--is-ancestor", worker["tip"], tip)
    clean_directory({**worker, "tip": tip})


def verify_stopped(request, label, record, *, verify_unreported=clean_directory):
    if record["active"]:
        raise Hold(f"{label} must account for workers {record['active']}")
    if record.get("publication"):
        raise Hold(f"{label} must reconcile publication before resuming")
    if record.get("draft"):
        verify_open_draft(request, label, record)
    elif not record["workers"]:
        verify_prepared_checkout(request, label, record)
    else:
        verify_record(request, label, record)
    for worker in record["workers"].values():
        if worker["task"] in record["completed"]:
            git("merge-base", "--is-ancestor", worker["tip"], record["integration"]["tip"])
        elif worker["task"] in record["pending"]:
            clean_directory(worker)
        else:
            verify_unreported(worker)


def verify_run(request, records, *, verify_unreported=clean_directory):
    if request.get("authorized") is not True or request.get("paused"):
        raise Hold("Resume requires active authorization")
    for label, record in records.items():
        verify_stopped(request, label, record, verify_unreported=verify_unreported)


def interrupted_candidate(event, record):
    candidate = record["candidate"]
    worker = record["workers"][str(event["task"])]
    if not candidate or event["verified"] is not True or "attempt" not in event:
        raise Hold("Verify the prepared integration and its dispatch attempt")
    verify_approval(event, candidate, record["owner"])
    if worker["pr"] != event["pr"] or worker["task"] != event["task"]:
        raise Hold("Integration must match the recorded worker")
    base = record["integration"]["tip"]
    tip = worker["tip"]
    if candidate != {"pr": event["pr"], "task": event["task"], "base_tip": base, "tip": tip} or tip == base:
        raise Hold("Expected an interrupted fast-forward to the prepared tip")
    git("merge-base", "--is-ancestor", base, tip)
    return advance(record, tip)


def reconcile_integration(request, records):
    event = request["event"]
    label = event["pr"]
    record = records[label]
    if request["active"] or record.get("draft"):
        raise Hold(f"{label} requires a stopped run and a pending integration")
    plan = with_completed(read_plan(request), record)
    require_next(plan.changes[label], record, event["task"])
    updated = interrupted_candidate(event, record)
    verify_run(request, {**records, label: updated}, verify_unreported=verify_stopped_progress)
    return updated


def recover_workers(request, records, pause):
    event = request["event"]
    action = event["action"]
    label = event["pr"]
    record = records[label]
    if action == "fail":
        if record.get("failed"):
            raise Hold(f"{label} must account for remaining workers before retry")
        stopped = stop_worker(record, event["task"])
        return {**stopped, "failed": event["task"]}
    if not pause and not record.get("failed"):
        raise Hold(f"{label} requires a pause or a failed task")
    if action == "reconcile_stopped":
        if event["stopped"] is not True or "attempt" not in event or type(event["task"]) is not int:
            raise Hold(f"{label} requires a stopped task and its dispatch attempt")
        return transition(request, record)
    if action == "account":
        if event["stopped"] is not True:
            raise Hold(f"{label} worker must confirm it stopped")
        return stop_worker(record, event["task"])
    if record["failed"] != event["task"]:
        raise Hold(f"{label} retry must match the failed task")
    verify_stopped(request, label, record)
    return {**record, "failed": None}


def held_changes(plan, records):
    held = {label for label, record in records.items() if record.get("failed")}
    pending = list(held)
    while pending:
        parent = pending.pop()
        for label, change in plan.changes.items():
            if parent in change.parents and label not in held:
                held.add(label)
                pending.append(label)
    return held


def reuse_worker(worker, request, number):
    if worker["scope"] != request["tasks"][number]:
        raise Hold(f"Task {number} scope changed before retry")
    clean_directory(worker)
    return worker

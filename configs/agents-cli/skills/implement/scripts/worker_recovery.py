from delivery_plan import Hold, git, read_plan, ready_base
from draft_publication import verify_open_draft
from task_integration import clean_directory, require_next, verify_integration, verify_record, with_completed


def stop_worker(record, task):
    if type(task) is not int or task not in record["active"]:
        raise Hold(f"Expected an active worker for task {task}")
    return {**record, "active": [number for number in record["active"] if number != task]}


def verify_stopped(request, label, record):
    if record["active"]:
        raise Hold(f"{label} must account for workers {record['active']}")
    if record.get("publication"):
        raise Hold(f"{label} must reconcile publication before resuming")
    if record.get("draft") and request["prs"][label]["status"] == "open":
        verify_open_draft(request, label, record)
    else:
        verify_record(request, label, record)
    for worker in record["workers"].values():
        if worker["task"] in record["completed"]:
            git("merge-base", "--is-ancestor", worker["tip"], record["integration"]["tip"])
        else:
            clean_directory(worker)


def verify_run(request, records):
    if request.get("authorized") is not True or request.get("paused"):
        raise Hold("Resume requires active authorization")
    for label, record in records.items():
        verify_stopped(request, label, record)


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

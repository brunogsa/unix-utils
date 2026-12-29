import sys
from dataclasses import replace
from pathlib import Path

from assignment_checkout import verified_directory
from delivery_plan import Hold, git, read_plan, ready_base

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from checkout.checkout_inventory import verify_update


def with_completed(plan, record):
    completed = {str(task) for task in record.get("completed", [])}
    return replace(plan, done=plan.done | completed)


def clean_directory(checkout):
    path = verified_directory(checkout)
    if git("status", "--porcelain", "--untracked-files=all", cwd=path):
        raise Hold(f"{path} must be clean before integration")
    for marker in ("index.lock", "MERGE_HEAD", "rebase-merge", "rebase-apply", "CHERRY_PICK_HEAD"):
        if (path / git("rev-parse", "--git-path", marker, cwd=path)).exists():
            raise Hold(f"{path} has unfinished Git work at {marker}")
    return path


def verify_identity(request, label, parents, record):
    pr = request["prs"][label]
    checkout = record["integration"]
    if checkout["branch"] != pr["branch"] or record["owner"] != pr["owner"]:
        raise Hold(f"{label} branch or owner changed")
    if list(record["parent_tips"].items()) != list(parents.items()) or record["root_tip"] != request["tip"]:
        raise Hold(f"{label} parent or root tip changed")


def verify_integration(request, label, parents, record):
    verify_identity(request, label, parents, record)
    return clean_directory(record["integration"])


def finish(event, record, worker):
    task = event["task"]
    tip = event["tip"]
    if task not in record["active"]:
        if worker["finished_tip"] != tip:
            raise Hold(f"Task {task} already reported another tip")
        return record
    git("merge-base", "--is-ancestor", worker["tip"], tip)
    finished = {**worker, "tip": tip, "finished_tip": tip}
    clean_directory(finished)
    return {
        **record, "workers": {**record["workers"], str(task): finished},
        "active": [number for number in record["active"] if number != task],
        "pending": [*record["pending"], task],
    }


def require_next(change, record, task):
    remaining = [int(number) for number in change.tasks if int(number) not in record["completed"]]
    if task not in record["pending"] or remaining[:1] != [task]:
        raise Hold(f"Task {task} must be pending and next in plan order")


def prepare(record, worker, path):
    base = record["integration"]["tip"]
    verify_update(path, target=base, rebase=True)
    git("rebase", base, cwd=path)
    tip = git("rev-parse", "HEAD", cwd=path)
    git("merge-base", "--is-ancestor", base, tip)
    updated = {**worker, "tip": tip}
    clean_directory(updated)
    candidate = {"pr": worker["pr"], "task": worker["task"], "base_tip": base, "tip": tip}
    return {
        **record, "candidate": candidate,
        "workers": {**record["workers"], str(worker["task"]): updated},
    }


def verify_approval(event, candidate, owner):
    if event["approved"] is not True or any(event[key] != value for key, value in candidate.items()):
        raise Hold("Approval must match the prepared task and integration base")
    if event["checks"] != candidate["tip"]:
        raise Hold("Repeat checks on the prepared task tip")
    review = event["review"]
    reviewer = review["reviewer"]
    if not isinstance(reviewer, str) or not reviewer.strip():
        raise Hold("Independent review requires a named reviewer")
    if reviewer.strip().casefold() == owner.strip().casefold():
        raise Hold("The PR owner cannot provide independent review")
    if review["verdict"] != "PASS" or review["tip"] != candidate["tip"]:
        raise Hold("Repeat independent review on the prepared task tip")


def advance(record, tip):
    return {**record, "integration": {**record["integration"], "tip": tip}, "candidate": None}


def integrate(event, record, path):
    candidate = record.get("candidate")
    if not candidate:
        raise Hold("Prepare the next pending task before integration")
    verify_approval(event, candidate, record["owner"])
    verify_update(path, target=candidate["tip"])
    git("merge", "--ff-only", candidate["tip"], cwd=path)
    updated = advance(record, candidate["tip"])
    clean_directory(updated["integration"])
    task = candidate["task"]
    return {
        **updated, "accepted": candidate, "gate_fix": None, "completed": [*record["completed"], task],
        "pending": [number for number in record["pending"] if number != task],
    }


def resume(event, record):
    base = record["integration"]["tip"]
    if event["approved"] is not True or event["base_tip"] != base:
        raise Hold("Resume requires approval from the recorded integration base")
    git("merge-base", "--is-ancestor", base, event["tip"])
    updated = advance(record, event["tip"])
    if record.get("accepted") and event["tip"] != base:
        updated["gate_fix"] = {**record["accepted"], "base_tip": base, "tip": event["tip"]}
    return updated


def verify_eligible_tasks(plan, label, tasks):
    if label not in plan.changes or not isinstance(tasks, list) or not tasks:
        raise Hold(f"Expected eligible tasks for a planned PR. Received {label}")
    allowed = plan.changes[label].tasks
    if any(type(task) is not int or str(task) not in allowed for task in tasks):
        raise Hold(f"Every eligible task must belong to {label}")


def verify_scope(request, plan, label, record, number):
    if number not in plan.changes[label].tasks:
        raise Hold(f"Task {number} must belong to {label}")
    eligible = request["eligible"][label]
    verify_eligible_tasks(plan, label, eligible)
    if int(number) not in eligible:
        raise Hold(f"{label} task {number} requires authorization")
    worker = record["workers"][number]
    if worker["pr"] != label or worker["scope"] != request["tasks"][number]:
        raise Hold(f"{label} task {number} changed since dispatch")


def verify_assignment(request, plan, label, record, number):
    verify_scope(request, plan, label, record, number)
    return ready_base(request, plan, label, number, [])


def verify_record(request, label, record):
    plan = with_completed(read_plan(request), record)
    if not record["workers"]:
        raise Hold(f"{label} needs matching recorded task assignments")
    parents = record["parent_tips"]
    for number in record["workers"]:
        parents = verify_assignment(request, plan, label, record, number)
    verify_integration(request, label, parents, record)
    return plan.changes[label]


def verified_worker_tip(*, event, record, worker):
    task = worker["task"]
    if task in record["active"] or event["previous_tip"] != worker["tip"]:
        raise Hold(f"Task {task} requires the recorded stopped worker tip")
    if event["approved"] is not True or event["verified"] is not True:
        raise Hold(f"Task {task} requires approval and independent verification of the changed series")
    base = record["integration"]["tip"]
    tip = event["tip"]
    if event["base_tip"] != base or tip == worker["tip"]:
        raise Hold(f"Task {task} requires a changed tip on the current integration base")
    updated = {**worker, "tip": tip}
    clean_directory(updated)
    return updated


def reconcile_task(event, record, worker):
    updated = verified_worker_tip(event=event, record=record, worker=worker)
    git("merge-base", "--is-ancestor", record["integration"]["tip"], updated["tip"])
    return {**record, "candidate": None, "workers": {**record["workers"], str(worker["task"]): updated}}


def reconcile_stopped(*, event, record, worker, change):
    task = worker["task"]
    if task in record["pending"]:
        require_next(change, record, task)
        base = record["integration"]["tip"]
        if git("merge-base", worker["tip"], base) == base:
            raise Hold(f"Task {task} already includes the current integration base")
        return reconcile_task(event, record, worker)
    if task in record["completed"]:
        raise Hold(f"Task {task} has already been integrated")
    updated = verified_worker_tip(event=event, record=record, worker=worker)
    git("merge-base", "--is-ancestor", worker["tip"], updated["tip"])
    return {**record, "workers": {**record["workers"], str(task): updated}}


def transition(request, record):
    event = request["event"]
    label = event["pr"]
    action = event["action"]
    if "batch" in event:
        raise Hold("Submit each task in a batch separately in PR order")
    if action == "resume":
        record = resume(event, record)
        verify_record(request, label, record)
        return record
    plan = with_completed(read_plan(request), record)
    task = str(event["task"])
    worker = record["workers"][task]
    parents = verify_assignment(request, plan, label, record, task)
    integration = verify_integration(request, label, parents, record)
    if action == "finish":
        return finish(event, record, worker)
    if action == "reconcile_stopped":
        return reconcile_stopped(event=event, record=record, worker=worker, change=plan.changes[label])
    require_next(plan.changes[label], record, event["task"])
    if action == "reconcile_task":
        return reconcile_task(event, record, worker)
    path = clean_directory(worker)
    if action == "prepare":
        return prepare(record, worker, path)
    if action == "integrate":
        return integrate(event, record, integration)
    raise Hold(f"Unknown coordinator action {action}")

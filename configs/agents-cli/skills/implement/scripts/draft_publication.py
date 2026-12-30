from delivery_plan import Hold, git, open_chain, read_plan, verify_tip
from task_integration import verify_approval, verify_identity, verify_record, verify_scope


def destination(request, label, record, change):
    if [int(task) for task in change.tasks] != record["completed"]:
        raise Hold(f"{label} must integrate every task before publication")
    candidate = record.get("gate_fix") or record["accepted"]
    if candidate["tip"] != record["integration"]["tip"]:
        raise Hold(f"{label} needs review of the current integration tip")
    return {
        **candidate, "branch": record["integration"]["branch"],
        "base": next(iter(record["parent_tips"]), request["base"]),
    }


def verify_open_draft(request, label, record):
    plan = read_plan(request)
    parents, _ = open_chain(request, plan, label)
    pr = request["prs"][label]
    if pr["status"] != "open" or type(pr["draft"]) is not int or pr["draft"] != record["draft"]:
        raise Hold(f"{label} requires the confirmed open draft")
    verify_identity(request, label, parents, record)
    for number in plan.changes[label].tasks:
        verify_scope(request, plan, label, record, number)
    expected = destination(request, label, record, plan.changes[label])
    if pr["tip"] != expected["tip"]:
        raise Hold(f"{label} draft changed since confirmation")
    event = request["event"]
    if event["pr"] == label:
        verify_confirmation(event, {**expected, "draft": record["draft"]})


def verify_confirmation(event, expected):
    if event["verified"] is not True or any(event[key] != value for key, value in expected.items()):
        raise Hold("Verify the draft at the recorded base, branch and tip")


def verify_observation(event, expected):
    verify_confirmation(event, expected)
    draft = event["draft"]
    if draft is None:
        ref = f"refs/remotes/origin/{expected['branch']}"
        if not git("for-each-ref", "--format=%(refname)", ref):
            return
        if event.get("draft_absent") is not True:
            raise Hold(f"{ref} exists. Reconcile its tip before retrying")
    elif type(draft) is not int or draft <= 0:
        raise Hold("Verify a positive draft number")
    try:
        verify_tip(expected["branch"], expected["tip"])
    except Hold as error:
        raise Hold(f"Cannot verify {expected['branch']} draft tip. {error}") from error


def publication(request, record):
    event = request["event"]
    action = event["action"]
    pending = record.get("publication")
    if pending and action != "confirm":
        raise Hold("Reconcile the outstanding publication before proceeding")
    change = verify_record(request, event["pr"], record)
    expected = destination(request, event["pr"], record, change)
    if record.get("draft"):
        verify_observation(event, {**expected, "draft": record["draft"]})
        return record
    if action == "publish":
        verify_approval(event, expected, record["owner"])
        return {**record, "publication": expected}
    if action != "confirm" or pending != expected:
        raise Hold("Confirmation requires the recorded publication request")
    verify_observation(event, pending)
    return {**record, "draft": event["draft"], "publication": None}

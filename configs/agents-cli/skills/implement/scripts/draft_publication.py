from delivery_plan import Hold, git, verify_tip
from task_integration import verify_approval, verify_record


def destination(request, label, record):
    change = verify_record(request, label, record)
    if [int(task) for task in change.tasks] != record["completed"]:
        raise Hold(f"{label} must integrate every task before publication")
    candidate = record.get("gate_fix") or record["accepted"]
    if candidate["tip"] != record["integration"]["tip"]:
        raise Hold(f"{label} needs review of the current integration tip")
    return {
        **candidate, "branch": record["integration"]["branch"],
        "base": next(iter(record["parent_tips"]), request["base"]),
    }


def verify_observation(event, expected):
    if event["verified"] is not True or any(event[key] != value for key, value in expected.items()):
        raise Hold("Verify the draft at the recorded base, branch and tip")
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
    expected = destination(request, event["pr"], record)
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

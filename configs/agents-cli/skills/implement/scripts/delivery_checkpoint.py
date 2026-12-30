import json
import re
import sys
from contextlib import contextmanager
from pathlib import Path

from delivery_plan import Hold
from draft_publication import publication
from task_integration import transition
from worker_recovery import reconcile_integration, recover_workers, revise, verify_notice, verify_run

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "scripts"))
from quality_metrics.atomic_write import write_text_atomically
from worktree_capacity import capacity_path, locked_capacity, unique_fields


def run_directory(run):
    if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9._-]*", run):
        raise Hold("Expected a worktree run identifier")
    common = capacity_path(Path.cwd()).parent
    directory = common / f"delivery-{run}"
    if directory.is_symlink():
        raise Hold(f"{directory} must be a real directory")
    directory.mkdir(exist_ok=True)
    return directory


@contextmanager
def locked_run(run):
    directory = run_directory(run)
    with locked_capacity(directory / "coordinator.lock"):
        yield directory


def read_records(directory):
    records = {}
    for path in sorted(directory.glob("*.json")):
        if path.is_symlink():
            raise Hold(f"{path} must be a regular checkpoint")
        records[path.stem] = json.loads(path.read_text(), object_pairs_hook=unique_fields)
    return records


def save_record(directory, label, record):
    write_text_atomically(directory / f"{label}.json", json.dumps(record), temp_prefix=label)


def pause_checkpoint(directory):
    checkpoint = directory / "run.hold"
    if checkpoint.is_symlink():
        raise Hold("Expected a regular pause checkpoint")
    return checkpoint


def check_pause(request, directory, records):
    event = request["event"]
    action = event["action"]
    checkpoint = pause_checkpoint(directory)
    if action == "pause" or (action == "fail" and event.get("scope") != "local"):
        reason = "Run paused" if action == "pause" else f"Failure with {event.get('scope', 'unknown')} scope"
        write_text_atomically(checkpoint, reason, temp_prefix="pause")
        raise Hold(reason)
    if not checkpoint.exists():
        return False
    if action == "resume":
        verify_run(request, records)
        checkpoint.unlink()
        return True
    if action not in ("account", "finish", "confirm", "reconcile_stopped", "reconcile_integration"):
        raise Hold(checkpoint.read_text())
    return False


def next_record(request, records, directory):
    event = request["event"]
    record = records[event["pr"]]
    action = event["action"]
    if action in ("fail", "account", "retry", "reconcile_stopped"):
        return recover_workers(request, records, (directory / "run.hold").exists())
    if record.get("failed") and action != "finish":
        raise Hold(f"{event['pr']} requires a retry after worker failure")
    if action == "reconcile_integration":
        if not pause_checkpoint(directory).exists():
            raise Hold("Pause the run before reconciling integration")
        return reconcile_integration(request, records)
    label = event["pr"]
    if action == "resume" and record.get("draft") and request["prs"][label]["status"] == "open":
        verify_run(request, {label: record})
        return record
    needs_publication = action in ("publish", "confirm") or record.get("publication") or record.get("draft")
    if needs_publication:
        return publication(request, record)
    if action == "revise":
        return revise(request, records)
    return transition(request, record)


def update_pr(request, directory, result):
    event = request["event"]
    label = event["pr"]
    updated = next_record(request, result["prs"], directory)
    save_record(directory, label, updated)
    result["prs"][label] = updated
    if event["action"] == "revise":
        result["started"].append(updated["workers"][str(event["task"])])
    if event["action"] == "fail":
        raise Hold(f"{label} failed at task {event['task']}")
    if event["action"] == "prepare":
        result["candidate"] = updated["candidate"]
    if event["action"] == "publish" and updated.get("publication"):
        result["handoff"] = updated["publication"]


def coordinate(request, dispatch):
    result = {"status": "ok", "started": [], "held": [], "prs": {}}
    try:
        with locked_run(request["run"]) as directory:
            result["prs"] = read_records(directory)
            action = request["event"]["action"]
            verify_notice(request["event"], result["prs"])
            if action == "status" or check_pause(request, directory, result["prs"]):
                return result
            if action == "dispatch":
                dispatch(request, directory, result)
            else:
                update_pr(request, directory, result)
    except (ValueError, OSError, KeyError, TypeError) as error:
        result.update(status="held", reason=str(error))
    return result

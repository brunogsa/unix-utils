import json
import re
import sys
from pathlib import Path

from delivery_plan import Hold
from draft_publication import publication
from task_integration import transition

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


def read_records(directory):
    records = {}
    for path in sorted(directory.glob("*.json")):
        if path.is_symlink():
            raise Hold(f"{path} must be a regular checkpoint")
        records[path.stem] = json.loads(path.read_text(), object_pairs_hook=unique_fields)
    return records


def save_record(directory, label, record):
    write_text_atomically(directory / f"{label}.json", json.dumps(record), temp_prefix=label)


def next_record(request, records, directory):
    event = request["event"]
    record = records[event["pr"]]
    action = event["action"]
    needs_publication = action in ("publish", "confirm") or record.get("publication") or record.get("draft")
    if needs_publication:
        return publication(request, record)
    return transition(request, record)


def update_pr(request, directory, result):
    event = request["event"]
    label = event["pr"]
    updated = next_record(request, result["prs"], directory)
    save_record(directory, label, updated)
    result["prs"][label] = updated
    if event["action"] == "prepare":
        result["candidate"] = updated["candidate"]
    if event["action"] == "publish" and updated.get("publication"):
        result["handoff"] = updated["publication"]


def coordinate(request, dispatch):
    result = {"status": "ok", "started": [], "held": [], "prs": {}}
    try:
        directory = run_directory(request["run"])
        with locked_capacity(directory / "coordinator.lock"):
            result["prs"] = read_records(directory)
            action = request["event"]["action"]
            if action == "dispatch":
                dispatch(request, directory, result)
            elif action != "status":
                update_pr(request, directory, result)
    except (ValueError, OSError, KeyError, TypeError) as error:
        result.update(status="held", reason=str(error))
    return result

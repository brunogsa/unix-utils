import json
import subprocess
import sys
from pathlib import Path

from delivery_plan import Hold, git


LIFECYCLE = Path(__file__).resolve().parents[2] / "git-worktrees/scripts/worktree-lifecycle.py"


def lifecycle(action, run, item, *args):
    result = subprocess.run(
        [sys.executable, LIFECYCLE, action, "--run", run, "--item", item, *args],
        text=True, capture_output=True,
    )
    reply = json.loads(result.stdout)
    if result.returncode or reply["status"] == "queued":
        raise Hold("Worktree " + reply.get("reason", reply["status"]))
    return reply


def create_assignment(request, label, number, parents):
    record = request["prs"][label]
    run = request["run"]
    item = f"{label}-task-{number}"
    branch = f"tasks/{run}/{item}"
    git("check-ref-format", f"refs/heads/{branch}")
    slots = lifecycle("reserve", run, item, "--helpers", str(request["tasks"][number]["helpers"]))["slots"]
    first_tip = next(iter(parents.values()), request["tip"])
    checkout = lifecycle(
        "create", run, item, "--slot", slots[0], "--branch", branch,
        "--base", first_tip, "--destination", record["branch"],
    )
    path = checkout["path"]
    for tip in list(parents.values())[1:]:
        git("merge", "--no-edit", "--no-ff", tip, cwd=path)
    return {
        "task": int(number), "pr": label, "owner": record["owner"],
        "run": run, "item": item, "slot": slots[0], "helpers": slots[1:],
        "path": path, "branch": branch, "base": next(iter(parents), request["base"]),
        "parent_tips": parents, "tip": git("rev-parse", "HEAD", cwd=path),
        "destination": record["branch"], "root_tip": request["tip"],
        "scope": request["tasks"][number],
    }


def verified_directory(worker):
    receipt = lifecycle(
        "inspect", worker["run"], worker["item"], "--slot", worker["slot"],
        "--expected-tip", worker["tip"],
    )
    for field in ("path", "branch", "slot", "run", "item", "destination"):
        if receipt[field] != worker[field]:
            raise Hold(f"Assignment {field} changed")
    path = Path(receipt["path"])
    if git("rev-parse", "HEAD", cwd=path) != worker["tip"]:
        raise Hold("Assignment tip changed")
    return path

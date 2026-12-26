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


def provision_branch(run, item, destination, *, base, task=None):
    if task is None:
        branch, helpers, kind = destination, 0, "pr"
        destination = f"origin/{branch}"
    else:
        branch, helpers, kind = f"tasks/{run}/{item}", task["helpers"], "task"
    git("check-ref-format", f"refs/heads/{branch}")
    slots = lifecycle("reserve", run, item, "--helpers", str(helpers))["slots"]
    checkout = lifecycle(
        "create", run, item, "--slot", slots[0], "--branch", branch,
        "--base", base, "--destination", destination, "--kind", kind,
    )
    return {
        "run": run, "item": item, "slot": slots[0], "helpers": slots[1:],
        "path": checkout["path"], "branch": branch, "destination": destination, "tip": base,
    }


def merge_parents(checkout, parents):
    path = checkout["path"]
    for tip in list(parents.values())[1:]:
        git("merge", "--no-edit", "--no-ff", tip, cwd=path)
    return {**checkout, "tip": git("rev-parse", "HEAD", cwd=path)}


def create_integration(request, label, parents):
    branch = request["prs"][label]["branch"]
    checkout = provision_branch(
        request["run"], label, branch,
        base=next(iter(parents.values()), request["tip"]),
    )
    return merge_parents(checkout, parents)


def create_assignment(request, label, number, parents, *, integration=None):
    record = request["prs"][label]
    run = request["run"]
    item = f"{label}-task-{number}"
    base = integration["tip"] if integration else next(iter(parents.values()), request["tip"])
    checkout = provision_branch(
        run, item, record["branch"],
        base=base, task=request["tasks"][number],
    )
    if not integration:
        checkout = merge_parents(checkout, parents)
    return {
        **checkout,
        "task": int(number), "pr": label, "owner": record["owner"],
        "base": next(iter(parents), request["base"]),
        "parent_tips": parents, "root_tip": request["tip"],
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

import json
import subprocess
import sys
from pathlib import Path

from delivery_plan import Hold, git

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "scripts"))
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from checkout.checkout_inventory import verify_update
from checkout.reserved_checkout import LIFECYCLE


def lifecycle(action, run, item, *args):
    result = subprocess.run(
        [sys.executable, LIFECYCLE, action, "--run", run, "--item", item, *args],
        text=True, capture_output=True,
    )
    reply = json.loads(result.stdout)
    if result.returncode or reply["status"] == "queued":
        raise Hold("Worktree " + reply.get("reason", reply["status"]))
    return reply


def provision_branch(request, label, number, *, base, kind):
    run = request["run"]
    task_item = f"{label}-task-{number}"
    helpers = request["tasks"][number]["helpers"]
    destination = request["prs"][label]["branch"]
    args = ["--helpers", str(helpers)]
    if kind == "pr":
        item = label
        branch = destination
        destination = f"origin/{branch}"
        args.extend(["--integration", label])
    else:
        item = task_item
        branch = f"tasks/{run}/{item}"
    git("check-ref-format", f"refs/heads/{branch}")
    reservation = lifecycle("reserve", run, task_item, *args)
    slots = reservation["integration"] if kind == "pr" else reservation["slots"]
    checkout = lifecycle(
        "create", run, item, "--slot", slots[0], "--branch", branch,
        "--base", base, "--destination", destination, "--kind", kind,
    )
    return {
        "run": run, "item": item, "slot": slots[0], "helpers": slots[1:],
        "path": checkout["path"], "branch": branch, "destination": destination, "tip": base,
    }


def merge_parents(checkout, parents):
    path = Path(checkout["path"])
    for tip in list(parents.values())[1:]:
        try:
            verify_update(path, target=tip)
        except (ValueError, OSError, subprocess.CalledProcessError) as error:
            raise Hold(str(error)) from error
        git("merge", "--no-overwrite-ignore", "--no-edit", "--no-ff", tip, cwd=path)
    return {**checkout, "tip": git("rev-parse", "HEAD", cwd=path)}


def create_integration(request, label, parents, number):
    checkout = provision_branch(
        request, label, number, kind="pr", base=next(iter(parents.values()), request["tip"]),
    )
    return merge_parents(checkout, parents)


def create_assignment(request, label, number, parents, *, integration=None):
    record = request["prs"][label]
    base = integration["tip"] if integration else next(iter(parents.values()), request["tip"])
    checkout = provision_branch(request, label, number, base=base, kind="task")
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

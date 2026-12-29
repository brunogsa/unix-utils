import runpy
import subprocess
import unicodedata
from dataclasses import dataclass
from pathlib import Path


SCRIPTS = Path(__file__).resolve().parent
READINESS = runpy.run_path(str(SCRIPTS / "check-pr-dependencies-ready.py"))
BREAKDOWN = READINESS["PR_BREAKDOWN"]
TASKS = runpy.run_path(str(READINESS["PLAN_TASKS"] / "parse-task-dependencies.py"))
split_list = READINESS["split_list"]
MAX_OPEN_LAYERS = 4


class Hold(ValueError):
    pass


@dataclass(frozen=True)
class Change:
    tasks: list
    parents: list
    gates: list
    branch: str


@dataclass(frozen=True)
class Plan:
    changes: dict
    dependencies: dict
    done: set
    mode: str


def stack_mode(request, breakdown, changes):
    if request.get("force_merge") or any(len(change.parents) > 1 for change in changes.values()):
        return "merge"
    declared = [line.strip()[6:] for _, line, _ in breakdown.labeled_rows if line.strip().startswith("Mode: ")]
    if len(declared) > 1:
        raise Hold("Plan must have a single mode")
    mode = declared[0] if declared else request["mode"]
    if mode in ("merge", "native"):
        return mode
    if mode != "auto":
        raise Hold("Unknown stack mode")
    try:
        probe = subprocess.run(["gh", "stack", "--help"], capture_output=True, timeout=5)
    except (OSError, subprocess.TimeoutExpired):
        return "merge"
    return "native" if not probe.returncode else "merge"


def read_plan(request):
    path = request["plan"]
    try:
        breakdown = BREAKDOWN["read_pr_breakdown"](path)
        statuses = READINESS["read_task_statuses"](path)
        edges = TASKS["read_task_edges"](path)
    except (READINESS["PlanSectionError"], TASKS["PlanSectionError"]) as error:
        raise Hold(error.message or "Cannot read plan") from error
    changes = {}
    assigned = set()
    for entry in breakdown.entries:
        tasks = split_list(BREAKDOWN["read_task_list"](entry.tasks))
        if entry.label in changes or assigned.intersection(tasks):
            raise Hold(f"Ambiguous ownership in {entry.label}")
        assigned.update(tasks)
        changes[entry.label] = Change(tasks, split_list(entry.deps), split_list(entry.gates), entry.branch)
    dependencies = {
        label.removeprefix("Task "): [name.removeprefix("Task ") for name in split_list(needs)]
        for label, needs in edges
    }
    if not changes or not assigned.issubset(dependencies):
        raise Hold("Expected a PR breakdown with known tasks")
    done = {task for task, status in statuses.items() if status == "Done"}
    return Plan(changes, dependencies, done, stack_mode(request, breakdown, changes))


def git(*args, cwd=None):
    result = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True)
    if result.returncode:
        raise Hold(result.stderr.strip() or f"Git {args[0]} failed")
    return result.stdout.strip()


def verify_tip(branch, tip):
    git("check-ref-format", f"refs/heads/{branch}")
    for ref in (f"refs/heads/{branch}", f"refs/remotes/origin/{branch}"):
        if git("rev-parse", "--verify", ref) != tip:
            raise Hold(f"{branch} tip changed")


def open_chain(request, plan, label, ancestors=()):
    if label in ancestors:
        raise Hold(f"{label} dependency cycle")
    change = plan.changes[label]
    record = request["prs"][label]
    if record.get("verified") is not True or not plan.done.issuperset(change.tasks):
        raise Hold(f"{label} requires verified completed tasks")
    if record["status"] == "merged":
        git("merge-base", "--is-ancestor", record["tip"], request["tip"])
        return {}, 0
    if record["status"] != "open" or record["branch"] != change.branch:
        raise Hold(f"{label} requires an open recorded branch")
    tips, depth = parent_tips(request, plan, change.parents, (*ancestors, label))
    if record["draft_base"] != next(iter(tips), request["base"]):
        raise Hold(f"{label} draft base changed")
    verify_tip(record["branch"], record["tip"])
    for tip in (tips or {request["base"]: request["tip"]}).values():
        git("merge-base", "--is-ancestor", tip, record["tip"])
    return tips, depth + 1


def parent_tips(request, plan, parents, ancestors=()):
    tips = {}
    depth = 0
    for label in parents:
        try:
            _, parent_depth = open_chain(request, plan, label, ancestors)
            depth = max(depth, parent_depth)
            parent = request["prs"][label]
            if parent["status"] == "open":
                tips[parent["branch"]] = parent["tip"]
        except (ValueError, KeyError) as error:
            raise Hold(f"{label} parent requires verification. {error}") from error
    return tips, depth


def ownership_key(path):
    current = Path.cwd()
    components = []
    for name in path.relative_to(current).parts:
        current /= name
        try:
            details = current.stat()
        except FileNotFoundError:
            components.append(unicodedata.normalize("NFC", name).casefold())
        else:
            components.append((details.st_dev, details.st_ino))
    return tuple(components)


def write_scope(task):
    if not task.get("writes"):
        raise Hold("Unknown write ownership")
    paths = {}
    for field in ("writes", "callers", "outputs"):
        entries = task.get(field)
        if not isinstance(entries, list):
            raise Hold(f"Unknown {field} ownership")
        for entry in entries:
            if not isinstance(entry, str) or not entry.strip():
                raise Hold(f"Unknown {field} ownership")
            path = Path(entry).resolve()
            if path == Path.cwd() or not path.is_relative_to(Path.cwd()):
                raise Hold(f"Unknown ownership for {entry}")
            paths[path] = ownership_key(path)
    return paths


def active_write_scope(tasks, worker):
    current = tasks.get(str(worker["task"]))
    if current is None or ("scope" in worker and worker["scope"] != current):
        raise Hold(f"Task {worker['task']} scope is missing or changed")
    return write_scope(current)


def verify_scope(request, label, task, active):
    owner = request["prs"][label].get("owner")
    if not owner:
        raise Hold(f"{label} needs one owner")
    proposed = write_scope(task)
    for worker in active:
        if worker["pr"] == label and worker["owner"] != owner:
            raise Hold(f"{label} owner changed")
        busy = active_write_scope(request["tasks"], worker)
        for path, key in proposed.items():
            if any(key[:len(other)] == other or other[:len(key)] == key for other in busy.values()):
                raise Hold(f"Write conflict with task {worker['task']} on {path}")


def verify_gates(request, task):
    for name in task.get("requires", []):
        result = request["gates"].get(name, {})
        approved = result.get("verified") is True and result.get("approved") is True
        if not approved or result.get("revision") != request["tip"]:
            raise Hold(f"Gate {name} requires verified approval for the current tip")


def ready_base(request, plan, label, number, active):
    if request.get("authorized") is not True or request.get("paused"):
        raise Hold("Dispatch requires active authorization")
    record = request["prs"][label]
    if record["status"] != "pending":
        raise Hold(f"{label} is {record['status']}")
    task = request["tasks"][number]
    verify_gates(request, task)
    verify_scope(request, label, task, active)
    change = plan.changes[label]
    tips, depth = parent_tips(request, plan, change.parents, (label,))
    if depth >= MAX_OPEN_LAYERS:
        raise Hold("Four open layers on this chain")
    required = set(plan.dependencies[number]).union(change.gates)
    if required - plan.done:
        raise Hold(f"Waiting for tasks {sorted(required - plan.done)}")
    verify_tip(request["base"], request["tip"])
    return tips

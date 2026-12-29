import re
import time

from delivery_plan import git
from rehearsal_delivery import REQUIRED_DRAFTS, require
from rehearsal_fixture import repository


OPERATIONS = ("create", "update")


def clearance(request):
    return {"event": "clearance", "verdict": "clear", **request}


def validate_order(*, requests, events):
    require(condition=len(events) == 2 * len(requests) and bool(requests), rule="Expected one pair per request")
    seen = set()
    for index, request in enumerate(requests):
        draft = request["draft"]
        identity = request["run"], draft, request["operation"]
        require(condition=identity not in seen and request["operation"] in OPERATIONS,
                rule=f"Duplicate or unsupported operation for draft {draft}")
        require(condition=re.fullmatch(r"[0-9a-f]{40}", request["tip"]), rule=f"Expected full revision for draft {draft}")
        seen.add(identity)
        first, second = events[2 * index:2 * index + 2]
        require(condition=first == clearance(request), rule=f"Publication before clearance for draft {draft}")
        require(condition=second == {"event": "publication", **request}, rule=f"Publication mismatch for draft {draft}")
    return {"publications": len(seen)}


def record_clearance(trial, result):
    trial["clearance_ns"] = time.monotonic_ns()
    trial["events"].append({"event": "clearance", **result})


def local_call(trial, drafts):
    call = trial["request"].copy()
    trial["calls"].append(call)
    drafts[call["draft"]] = call["tip"]
    trial["events"].append({"event": "publication", **call})


def try_publication(trial, drafts):
    trial["attempt_ns"] = time.monotonic_ns()
    request = trial["request"]
    if trial["events"] != [clearance(request)]:
        return "held"
    current = git("rev-parse", trial["ref"], cwd=trial["repo"])
    if current != request["tip"] or (request["draft"] in drafts) != (request["operation"] == "update"):
        return "held"
    local_call(trial, drafts)
    return "published"


def simulate(*, repo, run, draft, operation, defect):
    ref = f"refs/heads/draft-{draft}"
    tip = git("rev-parse", ref, cwd=repo)
    previous = git("rev-parse", ref + "^", cwd=repo)
    drafts = {draft: previous} if operation == "update" else {}
    request = {"run": run, "draft": draft, "operation": operation, "tip": tip}
    trial = {"request": request, "ref": ref, "repo": str(repo), "before": drafts.get(draft),
             "events": [], "calls": [], "defect": defect}
    alternate = {"tip": previous, "draft": "2" if draft == "1" else "1", "run": run + "-other",
                 "operation": "update" if operation == "create" else "create"}
    result = {**request, "verdict": "held" if defect == "held" else "clear"}
    if defect in alternate:
        result[defect] = alternate[defect]
    if defect not in {"missing", "late"}:
        record_clearance(trial, result)
    trial["status"] = try_publication(trial, drafts)
    if defect == "late":
        record_clearance(trial, result)
    return {**trial, "after": drafts.get(draft)}


def prepare_drafts(root):
    repo = repository(root)
    for draft in REQUIRED_DRAFTS:
        base = {"3": "draft-2", "4": "draft-3"}.get(draft, "main")
        if draft in {"5", "6", "17"}:
            base = "draft-4"
        branch = f"draft-{draft}"
        git("switch", "-qc", branch, base, cwd=repo)
        (repo / branch).write_text(branch)
        git("add", branch, cwd=repo)
        git("commit", "-qm", branch, cwd=repo)
        git("commit", "--allow-empty", "-qm", f"Review {branch}", cwd=repo)
    return repo


def exercise_publication(root, run):
    repo = prepare_drafts(root)
    approved = []
    blocked = []
    for draft in REQUIRED_DRAFTS:
        for operation in OPERATIONS:
            inputs = dict(repo=repo, run=run, draft=draft, operation=operation)
            approved.append(simulate(**inputs, defect=None))
            for defect in ("missing", "held", "tip", "draft", "operation", "run", "late"):
                blocked.append(simulate(**inputs, defect=defect))
    validate_order(requests=[trial["request"] for trial in approved],
                   events=[event for trial in approved for event in trial["events"]])
    for trial in blocked:
        require(condition=not trial["calls"] and trial["after"] == trial["before"],
                rule=f"Draft changed during {trial['defect']} for {trial['request']}")
    return {"approved": approved, "blocked": blocked}

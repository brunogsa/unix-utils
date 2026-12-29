import json
import os
import re
import subprocess
from pathlib import Path

from delivery_plan import MAX_OPEN_LAYERS


REQUIRED_TASK_DEPENDENCIES = {
    "2": "1",
    "3": "2",
    "4": "3",
    "5": "4",
    "6": "5",
    "7": "6",
    "8": "6",
    "19": "6",
}


REQUIRED_DRAFTS = {
    "1": ("2", []),
    "2": ("3", []),
    "3": ("4", ["2"]),
    "4": ("5", ["3"]),
    "5": ("7", ["4"]),
    "6": ("8", ["4"]),
    "17": ("19", ["4"]),
}


INTEGRATED = ("merged", "squashed")
PREVIOUS_MERGE = {"2": "1", "3": "2"}


def require(*, condition, rule):
    if not condition:
        raise ValueError(rule)


def match(*, field, actual, expected):
    if json.dumps(actual, sort_keys=True, allow_nan=False) != json.dumps(expected, sort_keys=True, allow_nan=False):
        raise ValueError(f"{field} must match the approved record")


def index_by(*, rows, key, field):
    require(condition=isinstance(rows, list), rule=f"{field} must be an array")
    entries = {}
    for row in rows:
        value = row[key]
        require(condition=isinstance(value, str) and value.strip() and value not in entries,
                rule=f"{field} requires a unique nonempty {key} per record")
        entries[value] = row
    return entries


def git_read(repo, *args):
    result = subprocess.run(
        ["git", "--no-optional-locks", "--no-replace-objects", "-c", "core.fsmonitor=false",
         "-c", "core.hooksPath=/dev/null", *args],
        cwd=repo, stdin=subprocess.DEVNULL, capture_output=True, timeout=10,
        env={"PATH": os.defpath, "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": os.devnull,
             "GIT_NO_LAZY_FETCH": "1", "GIT_ALLOW_PROTOCOL": ""},
    )
    require(condition=result.returncode == 0, rule=f"checkout could not verify {args[0]}")
    return result.stdout.decode().strip()


def checkout_refs(*, repo, revision, master):
    match(field="checkout", actual=git_read(repo, "rev-parse", "--show-toplevel"), expected=str(repo))
    match(field="commit", actual=git_read(repo, "rev-parse", "HEAD"), expected=revision)
    require(condition=not git_read(repo, "status", "--porcelain", "--untracked-files=all"),
            rule="checkout must be clean including pinned files")
    lines = git_read(repo, "for-each-ref", "--format=%(refname) %(objectname)", "refs/heads", "refs/remotes/origin")
    refs = dict(line.split() for line in lines.splitlines())
    match(field="origin/master", actual=refs["refs/remotes/origin/master"], expected=master)
    return refs


def integration_changes(*, repo, base, head):
    return git_read(repo, "diff", "--raw", "--no-abbrev", "--no-renames", "-z", base, head, "--")


def verify_merge(*, repo, draft, landed, first_parent):
    tip = draft["tip"]
    base = draft["base_tip"]
    require(condition=re.fullmatch("[0-9a-f]{40}", base), rule="draft requires the full original base")
    match(field="draft original base", actual=git_read(repo, "merge-base", first_parent, tip), expected=base)
    parents = git_read(repo, "show", "-s", "--format=%P", landed).split()
    require(condition=len(parents) == 2, rule="integration requires exactly two parents")
    match(field="integration first parent", actual=parents[0], expected=first_parent)
    match(field="integration second parent", actual=parents[1], expected=tip)
    match(field="integration changes", actual=integration_changes(repo=repo, base=first_parent, head=landed),
          expected=integration_changes(repo=repo, base=base, head=tip))


def verify_integration(*, repo, draft, proof, master, first_parent):
    tip = draft["tip"]
    require(condition=re.fullmatch("[0-9a-f]{40}", tip), rule="integration requires the full parent tip")
    landed = proof["landed"]
    require(condition=re.fullmatch("[0-9a-f]{40}", landed), rule="integration requires a full landed revision")
    tree = git_read(repo, "rev-parse", landed + "^{tree}")
    match(field="integration tree", actual=proof["tree"], expected=tree)
    match(field="integration", actual=proof, expected={"draft": draft["id"], "tip": tip, "landed": landed, "tree": tree})
    match(field="integration ancestry", actual=git_read(repo, "merge-base", landed, master), expected=landed)
    if draft["status"] == "squashed":
        match(field="integration tree", actual=git_read(repo, "rev-parse", tip + "^{tree}"), expected=tree)
        return
    verify_merge(repo=repo, draft=draft, landed=landed, first_parent=first_parent)


def verify_tip(*, draft, refs, final):
    branch, tip = draft["branch"], draft["tip"]
    require(condition=re.fullmatch("[0-9a-f]{40}", tip), rule=f"draft tip {branch} must be a full revision")
    match(field=f"local tip {branch}", actual=refs.get(f"refs/heads/{branch}"), expected=tip)
    remote = f"refs/remotes/origin/{branch}"
    if final or remote in refs:
        match(field=f"remote tip {branch}", actual=refs.get(remote), expected=tip)


def check_review(*, review, tip):
    match(field="review fields", actual=sorted(review), expected=["checks", "commit", "draft", "verdict"])
    match(field="review commit", actual=review["commit"], expected=tip)
    match(field="review verdict", actual=review["verdict"], expected="PASS")
    checks = review["checks"]
    require(condition=isinstance(checks, dict) and checks and set(checks.values()) == {"PASS"}, rule="review checks must pass")


def check_integrations(*, plan, drafts):
    proofs = index_by(rows=plan.get("integrations", []), key="draft", field="integrations")
    integrated = {key: draft for key, draft in drafts.items() if draft["status"] in INTEGRATED}
    match(field="integration drafts", actual=sorted(proofs), expected=sorted(integrated))
    for number, draft in integrated.items():
        first_parent = draft["base_tip"]
        if draft["status"] == "merged" and number != "1":
            require(condition=number in PREVIOUS_MERGE, rule="merge requires an ordered draft")
            previous = PREVIOUS_MERGE[number]
            require(condition=drafts[previous]["status"] == "merged", rule=f"first parent requires merged draft {previous}")
            first_parent = proofs[previous]["landed"]
            if number == "3":
                match(field="draft original base", actual=draft["base_tip"], expected=first_parent)
        verify_integration(repo=Path(plan["checkout"]), draft=draft, proof=proofs[number],
                           master=plan["master"], first_parent=first_parent)


def check_revisions(*, plan, drafts, refs):
    final = plan["stage"] == "final"
    reviews = index_by(rows=plan["reviews"], key="draft", field="reviews")
    reviewed = []
    for number, draft in drafts.items():
        if draft["status"] == "pending":
            match(field="pending draft tip", actual=draft["tip"], expected=None)
            continue
        if draft["status"] == "open":
            verify_tip(draft=draft, refs=refs, final=final)
        if final or number in reviews:
            require(condition=number in reviews, rule=f"review missing for draft {number}")
            check_review(review=reviews.pop(number), tip=draft["tip"])
            reviewed.append(draft["tip"])
    require(condition=not reviews, rule="review for an unexpected draft")
    return reviewed


def validate_tasks(records):
    tasks = index_by(rows=records, key="id", field="tasks")
    earlier = set()
    done = set()
    for number, task in tasks.items():
        match(field="tasks fields", actual=sorted(task), expected=["id", "needs", "status"])
        needs = task["needs"]
        require(condition=isinstance(needs, list) and len(needs) == len(set(needs)), rule="tasks require unique dependencies")
        require(condition=earlier.issuperset(needs), rule=f"task {number} requires its dependencies first")
        prerequisite = REQUIRED_TASK_DEPENDENCIES.get(number)
        if prerequisite is not None:
            require(condition=prerequisite in needs, rule=f"task {number} must depend on task {prerequisite}")
        earlier.add(number)
        require(condition=task["status"] in ("Done", "Pending"), rule=f"tasks {number} status")
        if task["status"] == "Done":
            require(condition=done.issuperset(needs), rule=f"tasks {number} requires completed prerequisites")
            done.add(number)
    return tasks, done


def check_required_drafts(*, drafts, tasks):
    require(condition=drafts.keys() >= REQUIRED_DRAFTS.keys(), rule="draft graph is incomplete")
    require(condition={"1", "6"} <= tasks.keys(), rule="tasks require the activation and release checks")
    for number, (task, parents) in REQUIRED_DRAFTS.items():
        draft = drafts[number]
        match(field=f"draft {number} parents", actual=draft["parents"], expected=parents)
        match(field=f"draft {number} tasks", actual=draft["tasks"], expected=[task])
        if parents == ["4"]:
            require(condition="6" in draft["gates"], rule=f"draft {number} requires gate 6")


def check_assignment(*, draft, assigned, done, known):
    tasks = draft["tasks"]
    require(condition=isinstance(tasks, list) and tasks and len(set(tasks)) == len(tasks), rule="draft tasks must be unique")
    require(condition=known.issuperset(tasks), rule=f"draft {draft['id']} has unknown tasks")
    gates = draft["gates"]
    require(condition=isinstance(gates, list) and known.issuperset(gates), rule=f"draft {draft['id']} has invalid gates")
    require(condition=assigned.isdisjoint(tasks), rule=f"draft {draft['id']} repeats an assigned task")
    require(condition=draft["status"] in ("open", "pending", *INTEGRATED),
            rule="draft status must be open, pending, merged or squashed")
    completed = draft["status"] != "pending"
    require(condition=all((task in done) == completed for task in tasks), rule=f"draft {draft['id']} task status differs")
    if completed:
        require(condition=done.issuperset(draft["gates"]), rule=f"draft {draft['id']} has an incomplete gate")


def draft_depth(*, draft, earlier, depths, master):
    parents = draft["parents"]
    require(condition=isinstance(parents, list) and len(set(parents)) == len(parents), rule="draft parents must be unique")
    require(condition=earlier.keys() >= set(parents), rule=f"draft {draft['id']} requires its parents first")
    active = [key for key in parents if earlier[key]["status"] not in INTEGRATED]
    base = earlier[active[0]] if active else {"branch": "master", "tip": master}
    match(field="draft base", actual=draft["base"], expected=base["branch"])
    match(field="draft base tip", actual=draft["base_tip"], expected=base["tip"])
    if draft["status"] in INTEGRATED:
        return 0
    return 1 + max((depths[key] for key in active), default=0)


def check_graph(*, plan, drafts, tasks, done):
    check_required_drafts(drafts=drafts, tasks=tasks)
    match(field="mode", actual=plan["mode"], expected="merge")
    match(field="order", actual=plan["order"], expected=[{"before": "1", "after": "2", "tip": drafts["1"]["tip"]}])
    match(field="draft 4 tip", actual=drafts["4"]["tip"], expected=plan["commit"])
    earlier, layers, assigned = {}, {}, {"1", "6"}
    known = set(tasks)
    for number, draft in drafts.items():
        match(field="draft fields", actual=sorted(draft),
              expected=["base", "base_tip", "branch", "gates", "id", "parents", "status", "tasks", "tip"])
        check_assignment(draft=draft, assigned=assigned, done=done, known=known)
        has_historical_base = not draft["parents"] or draft["status"] == "merged"
        original_base = draft["base_tip"] if has_historical_base else plan["master"]
        layers[number] = draft_depth(draft=draft, earlier=earlier, depths=layers, master=original_base)
        earlier[number] = draft
        assigned.update(draft["tasks"])
    return layers


def verify_ancestry(*, repo, draft, drafts, master, resume):
    if not draft["parents"]:
        base = draft["base_tip"]
        require(condition=re.fullmatch("[0-9a-f]{40}", base), rule="draft requires the full original base")
        match(field="draft original base", actual=git_read(repo, "merge-base", base, master), expected=base)
        match(field="draft ancestry", actual=git_read(repo, "merge-base", base, draft["tip"]), expected=base)
    for parent in draft["parents"]:
        prior = drafts[parent]
        ancestor = draft["base_tip"] if prior["status"] == "merged" else prior["tip"]
        if draft["id"] == "4" and resume.get("draft") == "4":
            ancestor = prior["tip"]
        match(field="draft ancestry", actual=git_read(repo, "merge-base", ancestor, draft["tip"]), expected=ancestor)


def verify_resume(*, repo, resume, drafts):
    draft = drafts[resume["draft"]]
    head = draft["tip"]
    require(condition=draft["status"] == "open", rule="resume requires an open draft")
    original = draft["base_tip"]
    if draft["id"] == "4" and drafts["3"]["status"] == "merged":
        original = drafts["3"]["tip"]
        match(field="resume changes", actual=integration_changes(repo=repo, base=draft["base_tip"], head=head),
              expected=integration_changes(repo=repo, base=original, head=head))
    match(field="resume base", actual=resume["original"], expected=original)
    match(field="resume head", actual=resume["head"], expected=head)
    match(field="resume ancestry", actual=git_read(repo, "merge-base", head, resume["original"]), expected=resume["original"])
    match(field="resume tree", actual=resume["tree"], expected=git_read(repo, "rev-parse", head + "^{tree}"))
    return {"draft": draft["id"], "original": original, "head": head}


def readiness(*, drafts, tasks, done, layers):
    ready, held = [], []
    for number, draft in drafts.items():
        if draft["status"] != "pending":
            continue
        parents_ready = all(drafts[key]["status"] != "pending" for key in draft["parents"])
        has_prerequisites = all(done.issuperset(tasks[task]["needs"]) for task in draft["tasks"])
        gates_ready = done.issuperset(draft["gates"])
        is_ready = parents_ready and has_prerequisites and gates_ready and layers[number] <= MAX_OPEN_LAYERS
        if is_ready:
            ready.append(number)
        else:
            held.append(number)
    return ready, held


def compare_delivery(plan):
    repo = Path(plan["checkout"])
    refs = checkout_refs(repo=repo, revision=plan["commit"], master=plan["master"])
    drafts = index_by(rows=plan["drafts"], key="id", field="drafts")
    tasks, done = validate_tasks(plan["tasks"])
    layers = check_graph(plan=plan, drafts=drafts, tasks=tasks, done=done)
    check_integrations(plan=plan, drafts=drafts)
    reviewed = check_revisions(plan=plan, drafts=drafts, refs=refs)
    for draft in drafts.values():
        if draft["status"] == "open":
            verify_ancestry(repo=repo, draft=draft, drafts=drafts, master=plan["master"], resume=plan.get("resume", {}))
    ready, held = readiness(drafts=drafts, tasks=tasks, done=done, layers=layers)
    report = {
        "integrations": plan.get("integrations", []),
        "reviewed": reviewed, "ready": ready, "held": held, "layers": layers, "merges": [], "order": plan["order"],
        "parents": {key: draft["parents"] for key, draft in drafts.items()},
        "bases": {key: draft["base"] for key, draft in drafts.items()},
        "base_tips": {key: draft["base_tip"] for key, draft in drafts.items()},
    }
    if "resume" in plan:
        report["resume"] = verify_resume(repo=repo, resume=plan["resume"], drafts=drafts)
    return report

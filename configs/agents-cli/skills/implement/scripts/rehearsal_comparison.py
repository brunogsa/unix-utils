import re
from hashlib import sha1
from pathlib import Path

from rehearsal_delivery import git_read, match, require


PARENTS = {"1": [], "2": [], "3": ["2"], "4": []}


def object_id(kind, data):
    return sha1(f"{kind} {len(data)}\0".encode() + data, usedforsecurity=False).digest()


def planned_tree(task):
    entries = []
    for feature in [*PARENTS[task], task]:
        blob = object_id("blob", f"amount = {feature}\n".encode())
        entries.append(f"100644 feature-{feature}.py\0".encode() + blob)
    return object_id("tree", b"".join(entries)).hex()


def expected_draft(repo, number):
    base = "feature-2" if number == "3" else "main"
    tip = git_read(repo, "rev-parse", f"refs/heads/feature-{number}")
    tree = planned_tree(number)
    require(condition=git_read(repo, "rev-parse", tip + "^{tree}") == tree, rule=f"Wrong tree for {number}")
    base_tip = git_read(repo, "rev-parse", base)
    require(condition=git_read(repo, "merge-base", base, tip) == base_tip, rule=f"Wrong base for {number}")
    return {"base": base, "base_tip": base_tip, "tip": tip, "tree": tree, "checks": {"suite": "PASS"},
            "review": {"commit": tip, "verdict": "PASS"}, "publications": 1}


def expected_results(repo):
    initial = git_read(repo, "rev-parse", "refs/heads/main")
    require(condition=git_read(repo, "ls-tree", "-r", initial) == "", rule="Initial tree must be empty")
    return {"initial": initial, "queue": dict.fromkeys(PARENTS, "Done"), "parents": PARENTS, "active": [],
            "drafts": {task: expected_draft(repo, task) for task in PARENTS}}


def intervals(run, mode):
    costs = run["costs"]
    for stage in ("build", "review"):
        start, stop = costs[stage]
        require(condition=costs["start_ns"] <= start < stop <= costs["stop_ns"], rule=f"{mode} {stage}")
        require(condition=costs[stage + "_ns"] == stop - start, rule=f"{mode} {stage}_ns")
    workers = run["workers"]
    require(condition=workers.keys() == PARENTS.keys(), rule=f"{mode} workers")
    verify_overlap(workers=workers, mode=mode)
    for task, worker in workers.items():
        require(condition=worker["pid"] > 0 and worker["exit"] == 0, rule=f"{mode} worker {task} exit")
        require(condition=costs["start_ns"] <= worker["start_ns"] < worker["stop_ns"] <= costs["stop_ns"],
                rule=f"{mode} worker {task} interval")


def verify_overlap(*, workers, mode):
    first, parent, child = (workers[number] for number in ("1", "2", "3"))
    require(condition=parent["stop_ns"] <= child["start_ns"], rule=f"{mode} prerequisite")
    if mode == "serial":
        ordered = sorted(workers.values(), key=lambda value: value["start_ns"])
        separated = all(left["stop_ns"] <= right["start_ns"] for left, right in zip(ordered, ordered[1:]))
        require(condition=separated, rule="serial overlap")
    else:
        require(condition=first["start_ns"] < parent["stop_ns"] <= child["start_ns"] < first["stop_ns"],
                rule="parallel overlap")
        require(condition=len({w["pid"] for w in (first, parent, child)}) == 3, rule="parallel worker identity")


def verify_costs(costs):
    require(condition=re.fullmatch("[0-9a-f]{40}", costs["commit"]), rule="Candidate revision")
    for field in ("system", "machine", "evidence"):
        require(condition=bool(costs[field]), rule=f"Missing {field}")
    require(condition=set(costs["clients"]) == {"codex", "claude"}, rule="Client inventory")
    for state in costs["clients"].values():
        require(condition=state in {"available", "unavailable"}, rule="Client availability")
    for field in ("human_ns", "interview_ns", "tokens", "price"):
        require(condition=costs[field] == "unused", rule=f"Unexpected {field}")
    require(condition=costs["defects"] == [], rule="Observed defects")


def compare_outcomes(*, mode, run):
    expected = expected_results(Path(run["repo"]).resolve(strict=True))
    return [f"{mode} {field} expected {value}" for field, value in expected.items() if run.get(field) != value]


def common_git_directory(repo):
    return Path(git_read(repo, "rev-parse", "--path-format=absolute", "--git-common-dir"))


def compare_runs(runs):
    differences = []
    try:
        require(condition=set(runs) == {"serial", "parallel"}, rule="Expected serial and parallel runs")
        for mode, run in runs.items():
            try:
                differences.extend(compare_outcomes(mode=mode, run=run))
                intervals(run, mode)
                verify_costs(run["costs"])
            except (ValueError, TypeError, IndexError, KeyError, OSError) as failure:
                differences.append(f"{mode} {failure}")
        left, right = runs["serial"], runs["parallel"]
        serial_dir = common_git_directory(left["repo"])
        parallel_dir = common_git_directory(right["repo"])
        require(condition=not serial_dir.samefile(parallel_dir), rule="Fixtures require separate Git repositories")
        require(condition=left["costs"]["stop_ns"] <= right["costs"]["start_ns"], rule="Run overlap")
        for field in ("initial", "drafts"):
            require(condition=left[field] == right[field], rule=f"Runs disagree on {field}")
        for field in ("commit", "system", "machine"):
            require(condition=left["costs"][field] == right["costs"][field], rule=f"Runs disagree on {field}")
    except (ValueError, TypeError, IndexError, KeyError, OSError) as failure:
        differences.append(str(failure))
    if differences:
        return {"differences": differences, "observed": runs}
    return {"differences": []}


def check_controls(controls):
    for name, diagnostic in (("withheld", "approved fields"), ("installed", "unpinned file")):
        trial = controls[name]
        require(condition=trial["exit"] == 1 and diagnostic in trial["stderr"], rule=f"Wrong worker hold for {name}")
        require(condition=not trial["children"], rule=f"Worker started during {name}")
        for scope in ("settings", "queue"):
            match(field=f"{name} {scope}", actual=trial[scope + "_after"], expected=trial[scope + "_before"])


def check_recovery(recovery):
    match(field="cleanup outcomes", actual=recovery["attempts"], expected=["refused", "interrupted", "released", "released"])
    match(field="cleanup effects", actual=recovery["effects"], expected=["integrate", "publish", "remove"])
    retained = recovery["failed"]["before"]
    resumed = recovery["resumed"]
    match(field="cleanup journal", actual=resumed["journal"], expected=retained["journal"])
    match(field="published branches", actual=resumed["pr_refs"], expected=recovery["pr_refs"])
    require(condition=retained["slot"] not in resumed["reservations"], rule="Accepted checkout still occupies capacity")
    check_retained("failure", recovery["failed"])


def check_retained(name, trial):
    require(condition=trial["status"] == "refused" and not trial["removals"], rule=f"Unsafe cleanup for {name}")
    match(field=f"Retained checkout during {name}", actual=trial["after"], expected=trial["before"])
    require(condition=trial["sibling_writes"][0] < trial["sibling_writes"][1], rule=f"Sibling stalled during {name}")


def check_inventory(inventory):
    indexes = {entry["index"] for entry in inventory.values()}
    require(condition=len(indexes) == len(inventory), rule="Checkouts share an index")
    for name, entry in inventory.items():
        expected = {"collected": [f"test_{name}.py::test_{name}"], "scanned": [f"{name}.py", f"test_{name}.py"],
                    "covered": [f"{name}.py"], "indexed": [f"{name}.py"], "ignored": [f"ignored-{name}"],
                    "dependency": f"package-{name}"}
        match(field=f"Inventory of {name}", actual={key: entry[key] for key in expected}, expected=expected)


def check_race(race):
    from rehearsal_capacity import LIMIT

    match(field="Last slot", actual=sorted(attempt["status"] for attempt in race["attempts"]), expected=["queued", "reserved"])
    match(field="Recovery counts", actual=race["counts"][-3:], expected=[LIMIT - 1, LIMIT, LIMIT])


def check_nested(nested):
    from rehearsal_capacity import LIMIT

    require(condition=nested["pair"] == nested["retry"], rule="Nested group acquired new slots on retry")
    require(condition=len(set(nested["final_slots"])) == LIMIT, rule="Nested allocation did not fill the remaining slots")


def check_shortage(shortage):
    require(condition=shortage["attempts"] == 20 and not shortage["starts"], rule="Persistent shortage retry limit")
    match(field="Persistent shortage", actual=shortage["after"], expected=shortage["before"])


def check_capacity(name, trial):
    match(field=f"{name} active work", actual=trial["held"], expected=trial["before"])
    require(condition=trial["reason"] and not trial["starts_before_recovery"], rule=f"Premature start at {name}")
    match(field=f"{name} restart", actual=trial["starts"], expected=[3])

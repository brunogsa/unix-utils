import fcntl
import json
import os
import platform
import runpy
import shutil
import subprocess
import sys
import time
from copy import deepcopy
from pathlib import Path

import pytest


TESTS = Path(__file__).resolve().parent
SCRIPT = TESTS.parent / "rehearse-worktrees.py"
CHECKS = runpy.run_path(str(TESTS / "check-worktree-rehearsal.test.py"))
RUN = CHECKS["RUN"]
DRAFTS = tuple(CHECKS["BASES"])
OPERATIONS = ("create", "update")
MODES = ("serial", "parallel")
TASKS = ("1", "2", "3", "4")
PARENTS = {"1": [], "2": [], "3": ["2"], "4": []}


def pinned_checkout(root):
    repo = root / "candidate"
    CHECKS["seed_checkout"](repo)
    git = CHECKS["git"]
    for source in (repo / CHECKS["ROOT"]).rglob("*"):
        if source.is_file():
            shutil.copyfile(SCRIPT.parents[5] / source.relative_to(repo), source)
    git("add", CHECKS["ROOT"], repo=repo)
    git("commit", "-qm", "Pin candidate instructions and executable helpers", repo=repo)
    git("update-ref", "refs/remotes/origin/draft-4", "HEAD", repo=repo)
    return repo


def invoke(root, *args, payload=None):
    env = CHECKS["support"].isolated_env(root)
    env.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_TERMINAL_PROMPT="0", GIT_ALLOW_PROTOCOL="file")
    return subprocess.run(
        [sys.executable, "-B", SCRIPT, *args], cwd=root, env=env, text=True, capture_output=True,
        input=json.dumps(payload) if payload is not None else "", timeout=300,
    )


def capture(root):
    root.mkdir(mode=0o700)
    checkout = pinned_checkout(root)
    commit = CHECKS["git"]("rev-parse", "HEAD", repo=checkout)
    sandbox = root / "sandbox"
    started = time.monotonic_ns()
    result = invoke(root, sandbox, RUN, checkout, commit)
    stopped = time.monotonic_ns()
    return {"root": str(root), "commit": commit, "start": started, "stop": stopped,
            "stdout": result.stdout, "stderr": result.stderr, "exit": result.returncode}


@pytest.fixture(scope="session")
def exercise(tmp_path_factory, request):
    base = tmp_path_factory.getbasetemp().resolve()
    if hasattr(request.config, "workerinput"):
        base = base.parent
    with (base / "worktree-rehearsal.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        receipt = base / "worktree-rehearsal.json"
        if not receipt.exists():
            receipt.write_text(json.dumps(capture(base / "worktree-rehearsal")))
        return json.loads(receipt.read_text())


@pytest.fixture
def report(exercise):
    assert exercise["exit"] == 0, exercise["stderr"]
    return json.loads(exercise["stdout"] or "{}")


def test_records_which_instructions_a_clean_worker_reads_and_which_pinned_helpers_it_runs(*, report, exercise):
    root = Path(exercise["root"])
    checkout = root / "candidate"
    worker = report.get("worker", {})
    assert worker.get("commit") == exercise["commit"]
    assert worker["checkout"] == str(checkout)
    assert worker["run"] == RUN
    assert worker["cwd"] == str(root / "sandbox" / RUN / "fixture")
    assert worker["pid"] > 0
    assert Path(report["worker_home"]).is_relative_to(root / "sandbox")
    assert report["worker_settings"] == []
    assert exercise["start"] <= worker["start_ns"] < worker["stop_ns"] <= exercise["stop"]
    expected = CHECKS["worker_record"](
        repo=checkout, commit=exercise["commit"], files=CHECKS["pinned_files"](checkout), cwd=Path(worker["cwd"]),
    )
    assert worker["skills"] == expected["skills"]
    assert worker["helper"] == expected["helper"]
    assert json.loads(worker["stdin"]) == json.loads(expected["stdin"])
    for event in ("open", "compile", "exec"):
        paths = [entry["path"] for entry in worker["audit"]
                 if entry["event"] == event and entry["path"].startswith(str(checkout))]
        targets = [entry["path"] for entry in expected["audit"] if entry["event"] == event]
        assert set(paths) == set(targets)
    assert CHECKS["git"]("status", "--porcelain", repo=checkout) == ""


def git_hash(*, repo, kind, content):
    return subprocess.check_output(
        ["git", "hash-object", "-t", kind, "--stdin"], cwd=repo, input=content,
        env=CHECKS["support"].isolated_env(repo.parent), timeout=10,
    ).decode().strip()


def expected_tree(repo, tasks):
    entries = []
    for task in tasks:
        blob = git_hash(repo=repo, kind="blob", content=f"amount = {task}\n".encode())
        entries.append(f"100644 feature-{task}.py\0".encode() + bytes.fromhex(blob))
    return git_hash(repo=repo, kind="tree", content=b"".join(entries))


def test_matches_the_expected_trees_bases_queue_checks_reviews_and_publication_counts_in_both_runs(report):
    runs = report.get("runs", {})
    assert set(runs) == set(MODES)
    git = CHECKS["git"]
    assert runs["serial"]["initial"] == runs["parallel"]["initial"]
    for run in runs.values():
        repo = Path(run["repo"])
        assert git("rev-parse", "main", repo=repo) == run["initial"]
        assert git("ls-tree", "-r", "main", repo=repo) == ""
        assert run["queue"] == {task: "Done" for task in TASKS}
        assert run["parents"] == PARENTS
        assert run["active"] == []
        assert set(run["drafts"]) == set(TASKS)
        for number, draft in run["drafts"].items():
            tip = git("rev-parse", f"feature-{number}", repo=repo)
            base = "feature-2" if number == "3" else "main"
            assert draft["base"] == base
            assert draft["base_tip"] == git("rev-parse", base, repo=repo)
            assert draft["tip"] == tip
            assert git("merge-base", base, tip, repo=repo) == draft["base_tip"]
            assert draft["tree"] == git("rev-parse", tip + "^{tree}", repo=repo)
            assert draft["tree"] == expected_tree(repo, [*PARENTS[number], number])
            assert draft["checks"] == {"suite": "PASS"}
            assert draft["review"] == {"commit": tip, "verdict": "PASS"}
            assert draft["publications"] == 1
    assert runs["serial"]["repo"] != runs["parallel"]["repo"]
    assert runs["serial"]["drafts"] == runs["parallel"]["drafts"]


def test_shows_overlapping_worker_lifetimes_and_starts_a_ready_child_before_an_unrelated_worker_exits(*, report, exercise):
    intervals = {mode: data["workers"] for mode, data in report.get("runs", {}).items()}
    assert set(intervals) == set(MODES)
    for workers in intervals.values():
        assert set(workers) == set(TASKS)
        for worker in workers.values():
            assert worker["pid"] > 0 and worker["exit"] == 0
            assert exercise["start"] <= worker["start_ns"] < worker["stop_ns"] <= exercise["stop"]
        assert workers["2"]["stop_ns"] <= workers["3"]["start_ns"]
    serial = sorted(intervals["serial"].values(), key=lambda worker: worker["start_ns"])
    assert all(left["stop_ns"] <= right["start_ns"] for left, right in zip(serial, serial[1:]))
    slow, parent, child = (intervals["parallel"][task] for task in ("1", "2", "3"))
    assert len({slow["pid"], parent["pid"], child["pid"]}) == 3
    assert slow["start_ns"] < parent["stop_ns"] <= child["start_ns"] < slow["stop_ns"]


def test_reports_measured_costs_separately_for_each_run(*, report, exercise):
    costs = {mode: value["costs"] for mode, value in report.get("runs", {}).items()}
    assert set(costs) == set(MODES)
    for mode, cost in costs.items():
        assert cost["system"] == platform.system()
        assert cost["machine"] == platform.machine()
        assert cost["commit"] == exercise["commit"]
        assert set(cost["clients"]) == {"codex", "claude"}
        assert all(value in ("available", "unavailable") for value in cost["clients"].values())
        assert cost["interview_ns"] == cost["human_ns"] == "unused"
        assert cost["tokens"] == cost["price"] == "unused"
        assert cost["defects"] == []
        assert cost["evidence"] == "local rehearsal"
        assert "speedup" not in cost
        assert exercise["start"] <= cost["start_ns"] < cost["stop_ns"] <= exercise["stop"]
        for stage in ("build", "review"):
            start, stop = cost[stage]
            assert cost["start_ns"] <= start < stop <= cost["stop_ns"], mode
            assert cost[stage + "_ns"] == stop - start
    assert costs["serial"]["stop_ns"] <= costs["parallel"]["start_ns"]


def compare(tmp_path, runs):
    result = invoke(tmp_path, "compare", payload=runs)
    return result.returncode, json.loads(result.stdout or "{}")


def comparison_records(root):
    scheduler = runpy.run_path(str(TESTS / "schedule-ready-work.test.py"))
    delivery = scheduler["Delivery"](root, CHECKS["support"].isolated_env(root))
    delivery.describe({int(task): [int(task)] for task in TASKS}, parents={3: [2]})
    drafts = {}
    for task in TASKS:
        tip = delivery.publish(int(task))
        base = "feature-2" if task == "3" else "main"
        drafts[task] = {
            "base": base, "base_tip": scheduler["git"](delivery.repo, "rev-parse", base), "tip": tip,
            "tree": expected_tree(delivery.repo, [*PARENTS[task], task]),
            "checks": {"suite": "PASS"}, "review": {"commit": tip, "verdict": "PASS"}, "publications": 1,
        }
    peer = root / "parallel"
    shutil.copytree(delivery.repo, peer)
    template = {
        "initial": delivery.request["tip"], "queue": {task: "Done" for task in TASKS},
        "parents": PARENTS, "drafts": drafts, "active": [],
    }
    return {
        "serial": {**deepcopy(template), "repo": str(delivery.repo), **comparison_intervals(100, [(2, 5), (6, 9), (10, 13), (14, 17)])},
        "parallel": {**deepcopy(template), "repo": str(peer), **comparison_intervals(200, [(2, 18), (3, 6), (7, 10), (8, 11)])},
    }


def comparison_intervals(offset, intervals):
    workers = {
        task: {"pid": offset + int(task), "exit": 0, "start_ns": offset + start, "stop_ns": offset + stop}
        for task, (start, stop) in zip(TASKS, intervals, strict=True)
    }
    costs = {
        "system": platform.system(), "machine": platform.machine(), "commit": "a" * 40,
        "clients": {"codex": "unavailable", "claude": "unavailable"}, "evidence": "local rehearsal",
        "start_ns": offset, "stop_ns": offset + 25, "interview_ns": "unused", "human_ns": "unused",
        "build": [offset + 1, offset + 18], "build_ns": 17, "review": [offset + 19, offset + 23],
        "review_ns": 4, "defects": [], "tokens": "unused", "price": "unused",
    }
    return {"workers": workers, "costs": costs}


def assert_comparison_hold(*, tmp_path, runs, defect):
    runs = deepcopy(runs)
    if defect == "tree":
        for run in runs.values():
            run["drafts"]["3"]["tree"] = "f" * 40
    elif defect == "queue":
        for run in runs.values():
            run["queue"]["2"] = "Pending"
    elif defect == "review":
        for run in runs.values():
            run["drafts"]["4"]["review"]["verdict"] = "HOLD"
    elif defect == "build_ns":
        del runs["parallel"]["costs"]["build_ns"]
    else:
        serial = runs["serial"]["workers"]
        workers = runs["parallel"]["workers"]
        shift = runs["parallel"]["costs"]["start_ns"] - runs["serial"]["costs"]["start_ns"]
        for task, worker in workers.items():
            worker.update(start_ns=serial[task]["start_ns"] + shift, stop_ns=serial[task]["stop_ns"] + shift)
    original = deepcopy(runs)
    status, verdict = compare(tmp_path, runs)
    assert status == 1, defect
    assert defect in json.dumps(verdict["differences"])
    assert verdict["observed"] == original


@pytest.mark.parametrize("defect", ["tree", "queue", "review", "build_ns", "overlap"])
def test_rejects_identical_wrong_results_missing_measurements_and_runs_without_overlap(*, tmp_path, report, defect):
    controls = comparison_records(tmp_path)
    assert_comparison_hold(tmp_path=tmp_path, runs=controls, defect=defect)
    assert compare(tmp_path, controls) == (0, {"differences": []})
    runs = report.get("runs", {})
    assert compare(tmp_path, runs) == (0, {"differences": []})
    assert_comparison_hold(tmp_path=tmp_path, runs=runs, defect=defect)


def test_leaves_the_queue_untouched_when_a_worker_record_is_withheld_or_an_installed_helper_is_substituted(
    *, report, exercise, tmp_path,
):
    candidate = CHECKS["Comparison"](tmp_path=tmp_path, seed=Path(exercise["root"]) / "candidate")
    for record in (candidate.expected, candidate.observed):
        record["stage"] = "rehearsal"
        record["authority"]["scope"] = "rehearse"
        record["platforms"].pop()
        record["tasks"][5]["status"] = "Pending"
    for receipt in candidate.expected["discovery"].values():
        receipt["stage"] = "rehearsal"
    check_worker_holds(candidate)
    holds = report.get("worker_controls", {})
    assert {name: trial["exit"] for name, trial in holds.items()} == {"withheld": 1, "installed": 1}
    assert "approved fields ['worker']" in holds["withheld"]["stderr"].lower()
    assert "worker opened an unpinned file" in holds["installed"]["stderr"].lower()
    for trial in holds.values():
        assert trial["queue_before"]
        assert trial["queue_before"] == trial["queue_after"]
        assert trial["settings_before"]
        assert trial["settings_before"] == trial["settings_after"]
        assert trial["children"] == []
        assert trial["stdout"] == ""
    worker = report["worker"]
    assert worker["run"] == RUN
    for record in (candidate.expected, candidate.observed):
        record["capture_checkout"] = str(Path(exercise["root"]) / "candidate")
        record["worker"] = json.loads(json.dumps(record["worker"]).replace(str(candidate.repo), record["capture_checkout"]))
        record["worker"]["cwd"] = str(Path(exercise["root"]) / "sandbox" / RUN / "fixture")
    candidate.observed["worker"] = worker
    probes = CHECKS["discovery_records"](tmp_path=candidate.root, worker=worker, versions=candidate.expected["versions"])
    candidate.expected["discovery"] = CHECKS["discovery_approvals"](
        root=candidate.root, plan=candidate.expected, probes=probes,
    )
    candidate.observed["discovery"] = probes
    check_worker_holds(candidate)


def check_worker_holds(candidate):
    original = candidate.observed["worker"]
    worker = deepcopy(original)
    with candidate.match() as verdict:
        assert verdict["ready"] == []
    del candidate.observed["worker"]
    candidate.hold("observations must include exactly the approved fields ['worker']")
    pinned = Path(worker["checkout"]) / CHECKS["ROOT"] / CHECKS["HELPERS"][3]
    installed = candidate.root / "home" / ".claude" / "skills" / "implement" / "scripts" / pinned.name
    installed.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(pinned, installed)
    for event in worker["audit"]:
        if event.get("path") == str(pinned):
            event["path"] = str(installed)
    candidate.observed["worker"] = worker
    candidate.hold("worker opened an unpinned file")
    assert not list(candidate.root.rglob(".worktrees"))
    candidate.observed["worker"] = original


def test_preserves_the_live_sibling_and_retains_the_failed_checkout_branch_and_slot(report):
    recovery = report.get("recovery", {})
    failed = recovery.get("failed", {})
    assert failed.get("status") == "refused"
    assert failed["before"] == failed["after"]
    retained = failed["after"]
    assert retained["path"] in failed["diagnostic"]
    assert retained["branch"] in failed["diagnostic"]
    assert "remov" in failed["diagnostic"].lower()
    assert retained["index"] != failed["sibling"]["index"]
    assert retained["slot"] != failed["sibling"]["slot"]
    assert retained["slot"] in retained["reservations"]
    assert retained["path"] in retained["registrations"]
    assert retained["refs"][retained["branch"]] == recovery["accepted"]
    assert retained["journal"]
    assert failed["sibling"]["pid"] > 0
    assert failed["sibling"]["writes_before"] < failed["sibling"]["writes_after"]


@pytest.mark.parametrize("risk", ["ignored", "staged", "unstaged", "untracked", "symlink", "destination", "writer"])
def test_keeps_unknown_ignored_files_changed_destinations_and_active_writers_safe(*, report, risk):
    trial = report.get("protected", {}).get(risk, {})
    assert trial.get("status") == "refused"
    assert trial["removals"] == []
    assert trial["diagnostic"]
    assert trial["before"] == trial["after"]
    kept = trial["after"]
    assert kept["slot"] in kept["reservations"]
    assert kept["path"] in kept["registrations"]
    assert kept["branch"] in kept["refs"]
    assert kept["identity"]
    assert kept["files"]
    assert risk in trial["trigger"]
    assert trial["sibling_writes"][0] < trial["sibling_writes"][1]


def test_resumes_interrupted_cleanup_without_repeating_integration_publication_or_removal(report):
    recovery = report.get("recovery", {})
    assert recovery.get("effects") == ["integrate", "publish", "remove"]
    assert recovery["attempts"] == ["refused", "interrupted", "released", "released"]
    failed = recovery["failed"]["after"]
    interrupted = recovery["interrupted"]
    resumed = recovery["resumed"]
    assert interrupted["journal"] == resumed["journal"] == failed["journal"]
    assert interrupted["exit"] != 0
    assert interrupted["pid"] != resumed["pid"]
    assert failed["slot"] in interrupted["reservations"]
    assert failed["slot"] not in resumed["reservations"]
    assert failed["path"] not in resumed["registrations"]
    assert not Path(failed["path"]).exists()
    assert failed["branch"] not in resumed["refs"]
    assert resumed["pr_refs"] == recovery["pr_refs"]
    assert recovery["accepted"] in resumed["pr_refs"].values()
    sibling = recovery["failed"]["sibling"]
    assert resumed["sibling"]["pid"] == sibling["pid"]
    assert resumed["sibling"]["writes_after"] > sibling["writes_after"]
    assert resumed["sibling"]["slot"] in resumed["reservations"]
    assert resumed["sibling"]["path"] in resumed["registrations"]


def test_keeps_test_discovery_scans_indexing_and_dependency_links_inside_each_selected_checkout(report):
    inventory = report.get("inventory", {})
    assert set(inventory) == {"primary", "task", "sibling"}
    assert len({root["index"] for root in inventory.values()}) == len(inventory)
    for name, root in inventory.items():
        path = Path(root["path"])
        assert CHECKS["git"]("rev-parse", "--path-format=absolute", "--git-path", "index", repo=path) == root["index"]
        assert root["collected"] == [f"test_{name}.py::test_{name}"]
        assert root["scanned"] == [f"{name}.py", f"test_{name}.py"]
        assert root["covered"] == [f"{name}.py"]
        assert root["indexed"] == [f"{name}.py"]
        assert root["ignored"] == [f"ignored-{name}"]
        assert root["dependency"] == f"package-{name}"
        assert (path / "node_modules" / "marker").read_text() == f"package-{name}"
        assert (path / f"ignored-{name}").read_text() == name
        assert CHECKS["git"]("diff", "--cached", "--name-only", repo=path) == f"{name}.py"


def test_simulates_opening_or_updating_each_draft_only_after_its_exact_tip_clears_publication(report):
    trials = report.get("publication", {}).get("approved", [])
    assert sorted((trial["request"]["draft"], trial["request"]["operation"]) for trial in trials) == sorted(
        (draft, operation) for draft in DRAFTS for operation in OPERATIONS
    )
    for trial in trials:
        request = trial["request"]
        assert request["run"] == RUN
        assert len(bytes.fromhex(request["tip"])) == 20
        assert request["tip"] == CHECKS["git"]("rev-parse", trial["ref"], repo=Path(trial["repo"]))
        clearance, call = trial["events"]
        assert clearance == {"event": "clearance", "verdict": "clear", **request}
        assert call == {"event": "publication", **request}
        assert trial["calls"] == [request]
        if request["operation"] == "create":
            assert trial["before"] is None
        else:
            assert len(bytes.fromhex(trial["before"])) == 20
        assert trial["before"] != request["tip"]
        assert trial["after"] == request["tip"]


def blocked_attempts(*, report, defect, operation):
    trials = report.get("publication", {}).get("blocked", [])
    selected = [trial for trial in trials if trial["defect"] == defect and trial["request"]["operation"] == operation]
    assert sorted(trial["request"]["draft"] for trial in selected) == sorted(DRAFTS), (defect, operation)
    for trial in selected:
        assert trial["calls"] == []
        assert trial["after"] == trial["before"]
        if operation == "create":
            assert trial["before"] is None
        else:
            assert len(bytes.fromhex(trial["before"])) == 20
        assert trial["request"]["run"] == RUN
        assert trial["status"] == "held"
    return selected


@pytest.mark.parametrize("operation", OPERATIONS)
@pytest.mark.parametrize("defect", ["missing", "held", "tip"])
def test_blocks_simulated_draft_creation_and_updates_when_clearance_is_missing_held_or_for_another_tip(
    *, report, defect, operation,
):
    for trial in blocked_attempts(report=report, defect=defect, operation=operation):
        expected = {"event": "clearance", "verdict": "clear", **trial["request"]}
        if defect == "missing":
            assert trial["events"] == []
        elif defect == "held":
            assert trial["events"] == [{**expected, "verdict": "held"}]
        else:
            gate, = trial["events"]
            assert len(bytes.fromhex(gate["tip"])) == 20
            assert gate["tip"] != expected["tip"]
            assert gate == {**expected, "tip": gate["tip"]}


@pytest.mark.parametrize("operation", OPERATIONS)
@pytest.mark.parametrize("defect", ["draft", "operation", "run"])
def test_blocks_creation_and_updates_with_clearance_for_another_draft_operation_or_run(*, report, defect, operation):
    for trial in blocked_attempts(report=report, defect=defect, operation=operation):
        gate, = trial["events"]
        request = trial["request"]
        assert gate[defect] != request[defect]
        assert gate == {"event": "clearance", "verdict": "clear", **request, defect: gate[defect]}


@pytest.mark.parametrize("operation", OPERATIONS)
def test_leaves_drafts_unchanged_when_clearance_arrives_after_the_creation_or_update_attempt(*, report, operation):
    for trial in blocked_attempts(report=report, defect="late", operation=operation):
        assert trial["events"] == [{"event": "clearance", "verdict": "clear", **trial["request"]}]
        assert trial["attempt_ns"] < trial["clearance_ns"]


def reject_reversed_pairs(*, tmp_path, requests, events):
    for index in range(0, len(events), 2):
        reversed_pair = events.copy()
        reversed_pair[index:index + 2] = reversed(events[index:index + 2])
        result = invoke(tmp_path, "order", payload={"requests": requests, "events": reversed_pair})
        assert result.returncode == 1, reversed_pair[index:index + 2]
        assert "before clearance" in result.stderr.lower()
        assert requests[index // 2]["draft"] in result.stderr
    approved = invoke(tmp_path, "order", payload={"requests": requests, "events": events})
    assert json.loads(approved.stdout or "{}") == {"publications": len(requests)}
    assert approved.returncode == 0, approved.stderr


@pytest.mark.parametrize("operation", OPERATIONS)
def test_rejects_publication_before_clearance_even_when_the_counts_match(*, report, operation, tmp_path, exercise):
    request = {"run": RUN, "draft": "4", "operation": operation, "tip": exercise["commit"]}
    clearance = {"event": "clearance", "verdict": "clear", **request}
    publication = {"event": "publication", **request}
    reject_reversed_pairs(tmp_path=tmp_path, requests=[request], events=[clearance, publication])
    trials = report.get("publication", {}).get("approved", [])
    events = [event for trial in trials if trial["request"]["operation"] == operation for event in trial["events"]]
    requests = [trial["request"] for trial in trials if trial["request"]["operation"] == operation]
    assert len(requests) == len(DRAFTS)
    reject_reversed_pairs(tmp_path=tmp_path, requests=requests, events=events)


def test_grants_slot_128_once_and_queues_request_129_without_eviction(report):
    race = report.get("race", {})
    attempts = race.get("attempts", [])
    assert sorted(entry["status"] for entry in attempts) == ["queued", "reserved"]
    assert len(race["before"]) == len(set(race["before"])) == 127
    assert {entry["root"] for entry in attempts} == {"primary", "linked"}
    assert len({entry["pid"] for entry in attempts}) == 2
    assert len({entry["run"] for entry in attempts}) == 2
    assert max(entry["start_ns"] for entry in attempts) < min(entry["stop_ns"] for entry in attempts)
    winner, waiter = sorted(attempts, key=lambda entry: len(entry["slots"]), reverse=True)
    assert winner["status"] == "reserved"
    assert waiter["status"] == "queued"
    slot, = winner["slots"]
    assert slot not in race["before"]
    assert waiter["slots"] == []
    assert race["after"] == [*race["before"], slot]
    assert race["pending"] == [waiter["run"]]
    assert waiter["path"] not in race["registrations"]
    assert winner["path"] in race["registrations"]
    assert max(race["counts"]) == 128


def test_starts_the_waiting_request_once_after_verified_removal(report):
    race = report.get("race", {})
    queued = {entry["run"] for entry in race.get("attempts", []) if entry["status"] == "queued"}
    starts = [run for event, run in race.get("events", []) if event == "start" and run in queued]
    assert len(starts) == 1
    assert set(starts) == queued
    assert len(race["attempts"]) == 2
    winner, = [request for request in race["attempts"] if request["status"] == "reserved"]
    waiter, = [request for request in race["attempts"] if request["status"] == "queued"]
    assert race["events"] == [
        ["start", winner["run"]], ["cleanup", "released"], ["ready", waiter["run"]],
        ["start", waiter["run"]], ["ready", waiter["run"]],
    ]
    assert race["counts"][-3:] == [127, 128, 128]
    assert race["pending_after"] == []
    assert winner["path"] not in race["final_registrations"]
    assert winner["slots"][0] not in race["final_slots"]
    assert waiter["path"] in race["final_registrations"]
    assert len(race["final_slots"]) == len(set(race["final_slots"])) == 128
    assert set(race["before"]) < set(race["final_slots"])
    assert Path(waiter["path"]).is_dir()
    assert not Path(winner["path"]).exists()


def test_keeps_nested_reservations_within_the_shared_limit_across_sessions(report):
    nested = report.get("nested", {})
    owners = nested.get("owners", {})
    for category in ("pending", "active", "retained", "detached"):
        assert owners.get(category), f"missing {category} reservations"
    assert set(owners) == {"pending", "active", "retained", "detached"}
    slots = [slot for group in nested["owners"].values() for slot in group]
    assert len(set(slots)) == len(slots) == 126
    assert nested["caller_slots"] == []
    assert len(set(nested["runs"])) >= 2
    assert len(set(nested["caller_paths"])) >= 2
    assert nested["triple"] == {"status": "queued", "slots": [], "paths": []}
    pair = nested["pair"]
    assert pair["status"] == "reserved"
    assert len(pair["slots"]) == len(set(pair["slots"])) == 2
    assert set(pair["slots"]).isdisjoint(slots)
    assert nested["retry"]["slots"] == pair["slots"]
    assert sorted(nested["final_slots"]) == sorted(slots + pair["slots"])
    assert nested["overflow"] == {"status": "queued", "slots": [], "paths": []}
    assert set(pair["paths"]).isdisjoint(nested["caller_paths"])
    assert len(set(pair["paths"])) == 2


PROBES = [(stage, resource, state) for stage in ("launch", "heavy")
          for resource in ("cpu", "memory", "disk") for state in ("low", "unknown")]
PROBES.extend([("launch", "clients", "low"), ("heavy", "budget", "low")])


@pytest.mark.parametrize(("stage", "resource", "state"), PROBES)
def test_preserves_workers_at_low_or_unknown_capacity_and_resumes_without_a_completion_event(
    *, report, stage, resource, state,
):
    key = f"{stage}-{resource}-{state}"
    trials = report.get("capacity", {})
    trial = trials.get(key, {})
    probes = trial.get("probes", [])
    if resource == "clients":
        assert [probe["clients"] for probe in probes] == [1, 2]
        assert [probe["cpu_slots_free"] for probe in probes] == [1, 1]
        assert "no free client slot" in trial["reason"].lower()
    elif resource == "budget":
        assert [probe["cpu_slots_free"] for probe in probes] == [0, 1]
        assert [probe["clients"] for probe in probes] == [2, 2]
        assert "no free cpu slot" in trial["reason"].lower()
    else:
        verdict = "HEADROOM=NO-GO" if state == "low" else "HEADROOM=UNKNOWN"
        reading = f'{verdict} reason="{resource} {state}"'
        assert [probe["stdout"] for probe in probes] == [reading, "HEADROOM=GO"]
        assert [probe["exit"] for probe in probes] == [1 if state == "low" else 2, 0]
        assert reading in trial["reason"]
    command = ["tick"] if stage == "launch" else ["heavy", "3", "cpu"]
    assert [probe["argv"][:len(command)] for probe in probes] == [command, command]
    assert trial["before"]["active"]
    assert trial["before"]["completed"]
    assert trial["held"] == trial["before"]
    assert trial["before"]["queued"] == [3]
    assert trial["reason"]
    assert trial["starts_before_recovery"] == []
    assert trial["changes"] == [resource]
    assert trial["events"] == ["held", "capacity", "started"]
    assert trial["starts"] == [3]
    assert trial["after"]["queued"] == []
    assert trial["after"]["completed"] == trial["before"]["completed"]
    assert trial["sibling_writes"][0] < trial["sibling_writes"][1]
    assert trial["active_pid"] in trial["before"]["active"]
    assert trial["active_pid"] in trial["after"]["active"]


def test_stops_retrying_at_the_limit_without_losing_queued_work_or_completed_results(report):
    shortage = report.get("shortage", {})
    assert shortage.get("attempts") == 20
    assert shortage["readings"] == ["HEADROOM=NO-GO"] * 20
    assert shortage["starts"] == []
    assert shortage["before"]["queued"] == [3]
    assert shortage["before"]["completed"]
    assert shortage["before"]["active"]
    assert shortage["after"] == shortage["before"]
    assert "headroom" in shortage["diagnostic"].lower()
    assert "3" in shortage["diagnostic"]

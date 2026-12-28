import json
import re
import subprocess
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

FIELDS = {
    "run", "stage", "checkout", "capture_checkout", "commit", "files", "versions", "worker",
    "platforms", "drafts", "mode", "tasks", "order", "master", "authority", "reviews", "settings", "discovery",
}
OPTIONAL = {"integrations", "resume"}
CAPTURES = {"worker", "platforms", "discovery"}
USAGE = "Usage: python3 check-worktree-rehearsal.py EXPECTED OBSERVED"


def print_help():
    print(USAGE)
    print("Compare two local JSON files against a pinned checkout and print a read-only JSON report.")
    print("Exit codes are 0 for agreement, 1 for a verification hold and 2 for a usage error.")


def unique_keys(pairs):
    record = dict(pairs)
    require(condition=len(record) == len(pairs), rule="Duplicate JSON key")
    return record


def load_record(filename):
    path = Path(filename)
    require(condition=path.is_file() and not path.is_symlink(), rule=f"JSON input must be a local regular file {filename}")
    with path.open(encoding="utf-8") as source:
        record = json.load(source, object_pairs_hook=unique_keys)
    require(condition=isinstance(record, dict), rule=f"JSON input {filename} must be an object")
    return record


def check_fields(*, plan, observations):
    extra = plan.keys() - FIELDS - OPTIONAL
    missing = FIELDS - plan.keys()
    require(condition=not extra and not missing, rule=f"expected fields must be complete and unique {sorted(extra | missing)}")
    difference = plan.keys() ^ observations.keys()
    require(condition=not difference, rule=f"observations must include exactly the approved fields {sorted(difference)}")
    for field in plan.keys() - CAPTURES:
        match(field=field, actual=observations[field], expected=plan[field])


def check_scope(plan):
    scopes = {"rehearsal": "rehearse", "final": "verify-final"}
    require(condition=plan["stage"] in scopes, rule="stage must be rehearsal or final")
    require(condition=re.fullmatch(r"[\w-]+", plan["run"]), rule="run requires a unique local name")
    require(condition=re.fullmatch("[a-f0-9]{40}", plan["commit"]), rule="commit requires a full Git revision")
    repo = Path(plan["checkout"])
    require(condition=repo.is_absolute() and repo.resolve(strict=True) == repo and repo.is_dir(), rule="checkout must be local")
    match(field="authority", actual=plan["authority"],
          expected={"run": plan["run"], "commit": plan["commit"], "scope": scopes[plan["stage"]]})
    match(field="versions", actual=sorted(plan["versions"]), expected=["claude", "codex"])
    settings = plan["settings"]
    match(field="settings", actual=sorted(settings), expected=["absent", "files"])
    require(condition=isinstance(settings["files"], dict) and isinstance(settings["absent"], list), rule="settings require inventories")
    paths = list(settings["files"]) + settings["absent"]
    require(condition=paths and len(paths) == len(set(paths)) and all(Path(path).is_absolute() for path in paths),
            rule="settings require distinct absolute paths")


def check_interval(*, label, capture):
    start, stop = capture["start_ns"], capture["stop_ns"]
    require(condition=type(start) is int and type(stop) is int and 0 < start < stop, rule=f"{label} requires increasing timestamps")


def platform_runs(*, plan, captures):
    from rehearsal_delivery import index_by

    approved = index_by(rows=plan["platforms"], key="system", field="platforms")
    actual = index_by(rows=captures, key="system", field="platforms")
    require(condition=approved and approved.keys() <= {"Darwin", "Linux"}, rule="platform must be Darwin or Linux")
    if plan["stage"] == "final":
        match(field="final platforms", actual=sorted(approved), expected=["Darwin", "Linux"])
    match(field="platforms", actual=sorted(actual), expected=sorted(approved))
    for system, record in actual.items():
        check_interval(label=f"platform {system}", capture=record)
        match(field="platform fields", actual=sorted(record),
              expected=["commit", "machine", "results", "run", "start_ns", "stop_ns", "system"])
        match(field="platform result", actual={key: record[key] for key in approved[system]}, expected=approved[system])
        match(field="platform run", actual=record["run"], expected=plan["run"])
        match(field="platform commit", actual=record["commit"], expected=plan["commit"])
        match(field="platform outcome", actual=record["results"]["status"], expected="ok")
        require(condition=isinstance(record["machine"], str) and record["machine"].strip(), rule="platform machine missing")
    return sorted(actual)


def compare(*, plan, observations):
    from rehearsal_delivery import compare_delivery
    from rehearsal_discovery import compare_approvals, compare_discovery
    from rehearsal_worker import compare_worker, pinned_files

    check_fields(plan=plan, observations=observations)
    check_scope(plan)
    systems = platform_runs(plan=plan, captures=observations["platforms"])
    delivery = compare_delivery(plan)
    pins = pinned_files(plan)
    worker = observations["worker"]
    check_interval(label="worker", capture=worker)
    execution = compare_worker(plan=plan, worker=worker, pins=pins)
    discovery = compare_discovery(probes=observations["discovery"], versions=plan["versions"], skills=worker["skills"])
    compare_approvals(plan=plan, probes=observations["discovery"])
    if plan["stage"] == "rehearsal":
        delivery["ready"] = []
    return {"stage": plan["stage"], "commit": plan["commit"], "run": plan["run"], "release": False,
            "platforms": systems, "worker": execution, **delivery, **discovery}


def main(args):
    if args == ["--help"]:
        print_help()
        return 0
    if len(args) != 2 or any(arg.startswith("-") for arg in args):
        print(USAGE, file=sys.stderr)
        return 2
    plan = {}
    try:
        plan = load_record(args[0])
        result = compare(plan=plan, observations=load_record(args[1]))
    except (OSError, ValueError, TypeError, KeyError, AttributeError, IndexError, RecursionError,
            subprocess.TimeoutExpired) as error:
        stage = plan.get("stage", "unknown stage")
        revision = plan.get("commit", "unknown revision")
        print(f"Hold {stage} at {revision}. JSON verification failed. {error}", file=sys.stderr)
        return 1
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    from rehearsal_delivery import match, require

    sys.exit(main(sys.argv[1:]))

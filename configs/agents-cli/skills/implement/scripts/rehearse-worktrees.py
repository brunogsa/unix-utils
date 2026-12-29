import json
import os
import re
import subprocess
import sys
from pathlib import Path


HERE = Path(__file__).resolve().parent
sys.dont_write_bytecode = True
sys.path.insert(0, str(HERE))
sys.path.insert(1, str(HERE.parents[2] / "scripts"))
sys.path.insert(2, str(HERE.parents[4] / "tests/support"))


def print_help():
    print("""Usage: python3 rehearse-worktrees.py SANDBOX RUN CHECKOUT COMMIT
Run disposable Git exercises under a new SANDBOX at the pinned local revision.
Use a fresh run name, an absolute clean candidate checkout and a full Git SHA.
Requires pytest in the current interpreter. Prints local observations as JSON.
The compare and order commands read paired runs or publication events as JSON on stdin.
Exit 0 for a match, 1 for a hold, 2 for invalid arguments.""")


def replay(command):
    payload = json.load(sys.stdin)
    if command == "compare":
        from rehearsal_comparison import compare_runs

        verdict = compare_runs(payload)
        print(json.dumps(verdict))
        return int(bool(verdict["differences"]))
    from rehearsal_publication import validate_order

    print(json.dumps(validate_order(requests=payload["requests"], events=payload["events"])))
    return 0


def sandbox(path, run, checkout, revision):
    from rehearsal_delivery import require

    require(condition=re.fullmatch("[A-Za-z0-9_-]+", run), rule="Expected a private run name")
    require(condition=re.fullmatch("[0-9a-f]{40}", revision), rule="Expected a full revision")
    destination = Path(path)
    parent = destination.parent.resolve(strict=True)
    source = Path(checkout).resolve(strict=True)
    require(condition=destination.name not in {"", ".", ".."}, rule="Expected a new sandbox")
    fresh = parent / destination.name
    require(condition=not fresh.is_relative_to(source), rule="Sandbox must be outside the candidate")
    fresh.mkdir(mode=0o700)
    root = fresh / run
    root.mkdir(mode=0o700)
    return root, source


def rehearse(root, run, checkout, revision):
    from rehearsal_fixture import isolate
    from rehearsal_capture import clean_worker
    from rehearsal_runs import run_mode
    from rehearsal_comparison import compare_runs
    from rehearsal_publication import exercise_publication
    from rehearsal_cleanup import recover, protected_trials
    from rehearsal_inventory import inventory
    from rehearsal_capacity import capacity

    isolate(root)
    os.chdir(root)
    report = clean_worker(root, run, checkout, revision)
    report["publication"] = exercise_publication(root / "publication", run)
    runs = {mode: run_mode(root, revision, mode) for mode in ("serial", "parallel")}
    report.update(runs=runs, comparison=compare_runs(runs))
    report["recovery"] = recover(root / "recovery")
    report["protected"] = protected_trials(root / "protected")
    report["inventory"] = inventory(root / "inventory")
    report.update(capacity(root / "capacity"))
    return report


def main(args):
    from rehearsal_comparison import verify_report

    try:
        if args in (["compare"], ["order"]):
            return replay(args[0])
        if args in (["--help"], ["-h"]):
            print_help()
            return 0
        if len(args) != 4:
            print_help()
            return 2
        path, run, checkout, revision = args
        root, source = sandbox(path, run, checkout, revision)
        report = rehearse(root, run, source, revision)
        print(json.dumps(report))
        verify_report(report)
        return int(bool(report["comparison"]["differences"]))
    except (OSError, AssertionError, ValueError, TypeError, KeyError, subprocess.SubprocessError) as error:
        print(error, file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

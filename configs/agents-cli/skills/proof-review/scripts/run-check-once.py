"""Run a proof check once and print its receipt path."""

import argparse
import fcntl
import hashlib
import json
import os
import runpy
import subprocess
import sys
from pathlib import Path
from typing import NamedTuple

from atomic_write import write_text_atomically
from repair_check import choose_repair

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "scripts"))
from machine.managed_pytest import checkout_runner, limited_runner, task_cpu, worker_request


HARNESS = Path(__file__).resolve().parents[3]
UNAVAILABLE = 125


class CheckoutRevision(NamedTuple):
    directory: Path
    commit: str


def fingerprint(value):
    serialized = json.dumps(value, sort_keys=True, ensure_ascii=True)
    return hashlib.sha256(serialized.encode()).hexdigest()


def git(cwd, *args):
    return subprocess.check_output(
        ["git", "--no-optional-locks", *args], cwd=cwd, text=True
    ).strip()


def checkout_problem(cwd, revision):
    if git(cwd, "rev-parse", "HEAD") != revision:
        return "Checkout HEAD differs from the requested revision."
    if git(cwd, "status", "--porcelain", "--untracked-files=no"):
        return "Checkout has tracked changes."
    return None


def saved_result(receipt_path, log, identity):
    receipt = json.loads(receipt_path.read_text())
    if not isinstance(receipt, dict):
        raise ValueError("Saved receipt must be a JSON object.")
    exit_code = receipt.get("exit_code")
    if (
        receipt.get("identity") != identity
        or receipt.get("log") != str(log)
        or not log.is_file()
        or "exit_code" not in receipt
        or "problem" not in receipt
        or (exit_code is None and not receipt.get("problem"))
        or (exit_code is not None and type(exit_code) is not int)
    ):
        raise ValueError("Saved receipt or its full output log is invalid.")
    return receipt


def pr_tasks(plan, pr):
    if not isinstance(plan, str):
        raise ValueError(f"{pr} requires a plan path")
    parser = runpy.run_path(str(HARNESS / "scripts/plan_tasks/parse-pr-breakdown.py"))
    try:
        entries = parser["read_pr_entries"](plan)
    except parser["PlanSectionError"] as error:
        raise ValueError(error.message or "Missing PR breakdown") from error
    matches = [entry for entry in entries if entry.label == pr]
    if len(matches) != 1:
        raise ValueError(f"Expected exactly one entry for {pr}")
    return [task.strip() for task in parser["read_task_list"](matches[0].tasks).split(",")]


def estimated_workers(args):
    if not args.snapshot or not (args.task or args.pr):
        raise ValueError("The checkout runner requires --snapshot and either --task or --pr")
    snapshot = json.loads(args.snapshot.read_text())
    if not isinstance(snapshot, dict) or snapshot.get("authorized") is not True or snapshot.get("paused"):
        raise ValueError("Worker estimates require an authorized, unpaused snapshot")
    tasks = pr_tasks(snapshot.get("plan"), args.pr) if args.pr else [args.task]
    return max(task_cpu(snapshot, task) for task in tasks)


def checker_identity(*, args, command, environment, cwd):
    if not checkout_runner(command=command, path=cwd):
        if args.snapshot or args.task or args.pr:
            raise ValueError("Use the checkout test runner directly or via Python with --snapshot")
        return {"command": command}
    estimated = estimated_workers(args)
    launched, requested = limited_runner(
        command=command, estimated=estimated, addopts=environment.get("PYTEST_ADDOPTS", ""), default="default",
    )
    return {
        "command": launched, "requested_command": command,
        "estimated_workers": estimated, "requested_workers": requested,
        "pr": args.pr, "task": args.task,
    }


def run_checker(identity, revision, environment, log):
    cwd = identity["cwd"]
    with log.open("xb") as output:
        if "estimated_workers" in identity:
            fields = worker_request(requested=identity["requested_workers"], estimated=identity["estimated_workers"])
            output.write(f"{fields}\n".encode())
            output.flush()
            environment = {**environment, "UNIX_UTILS_MANAGED_PYTEST": "1"}
        try:
            result = subprocess.run(
                identity["command"], cwd=cwd, env=environment, stdin=subprocess.DEVNULL,
                stdout=output, stderr=subprocess.STDOUT, check=False,
            )
        except OSError as error:
            output.write(f"{error}\n".encode())
            return None, "Checker could not start."
    problem = checkout_problem(cwd, revision)
    return result.returncode, problem


def get_receipt(args, command, environment, *, checkout, expected_repository=None):
    cwd = checkout.directory.resolve()
    commit = checkout.commit
    repository = (cwd / git(cwd, "rev-parse", "--git-common-dir")).resolve()
    if expected_repository is not None and str(repository) != expected_repository:
        raise ValueError("Baseline checkout is from a different repository.")
    identity = {
        "cwd": str(cwd),
        "repository": str(repository),
        "commit": commit,
        "scope": args.scope,
        "environment": args.environment,
        "environment_hash": fingerprint(environment),
        **checker_identity(args=args, command=command, environment=environment, cwd=cwd),
    }
    store = args.run_dir.resolve() / "checks"
    store.mkdir(parents=True, exist_ok=True)
    key = fingerprint(identity)
    log = store / f"{key}.log"
    receipt_path = store / f"{key}.json"
    with (store / f"{key}.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        problem = checkout_problem(cwd, commit)
        if problem:
            raise ValueError(problem)
        if receipt_path.exists():
            return receipt_path, saved_result(receipt_path, log, identity), True
        if log.exists():
            raise ValueError(f"Check stopped before publishing its receipt. Log is at {log}")
        exit_code, problem = run_checker(identity, commit, environment, log)
        receipt = {
            "identity": identity, "exit_code": exit_code,
            "log": str(log), "problem": problem,
        }
        write_text_atomically(receipt_path, json.dumps(receipt) + "\n", ".check-")
        return receipt_path, receipt, False


def baseline_result(args, command, environment, repository):
    try:
        path, receipt, reused = get_receipt(
            args, command, environment,
            checkout=CheckoutRevision(args.base_cwd, args.base_commit),
            expected_repository=repository,
        )
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        return {"problem": str(error)}
    return {"receipt": str(path), "reused": reused, "problem": receipt["problem"]}


def approved_repair_kind(args, command):
    if args.repair_plan is None and args.repair_id is None:
        return None
    if args.repair_plan is None or args.repair_id is None:
        raise ValueError("--repair-plan and --repair-id must be supplied together.")
    choice = choose_repair(plan_path=args.repair_plan, finding_id=args.repair_id, revision=args.commit)
    if choice["argv"] != command:
        raise ValueError(f"Finding {args.repair_id} requires the selected {choice['kind']} command.")
    return choice["kind"]


def print_repair_choice(inputs):
    if len(inputs) != 3:
        print("--choose-repair requires PLAN ID REVISION.", file=sys.stderr)
        return UNAVAILABLE
    plan, finding_id, revision = inputs
    try:
        choice = choose_repair(plan_path=Path(plan), finding_id=finding_id, revision=revision)
    except (OSError, ValueError) as error:
        print(str(error), file=sys.stderr)
        return UNAVAILABLE
    print(json.dumps(choice))
    return 0


def main():
    if sys.argv[1:2] == ["--choose-repair"]:
        return print_repair_choice(sys.argv[2:])
    parser = argparse.ArgumentParser(
        description=__doc__,
        epilog="Preflight only: --choose-repair PLAN ID REVISION prints the selected kind and argv.",
    )
    parser.add_argument("--run-dir", type=Path, required=True)
    parser.add_argument("--cwd", type=Path, required=True)
    parser.add_argument("--commit", required=True, help="Full checkout HEAD SHA")
    parser.add_argument("--scope", required=True, help="Canonical check scope")
    parser.add_argument("--environment", required=True, help="Nonsecret fixture identity")
    parser.add_argument("--base-cwd", type=Path, help="Working directory in a clean baseline checkout")
    parser.add_argument("--base-commit", help="Full baseline SHA. Run there only if the reviewed check fails")
    parser.add_argument("--repair-plan", type=Path, help="Reviewed repair plan for this commit")
    parser.add_argument("--repair-id", help="Original finding ID paired with --repair-plan")
    parser.add_argument("--snapshot", type=Path, help="Authorized task estimates for the checkout test runner")
    selection = parser.add_mutually_exclusive_group()
    selection.add_argument("--task", help="Task number for a standalone check")
    selection.add_argument("--pr", help="PR label in the snapshot plan")
    parser.add_argument("command", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    command = args.command[1:] if args.command[:1] == ["--"] else args.command
    if not command or not args.scope.strip() or not args.environment.strip():
        parser.error("checker command, scope and environment must be nonempty")
    if (args.base_cwd is None) != (args.base_commit is None):
        parser.error("--base-cwd and --base-commit must be supplied together")
    if args.base_commit == args.commit:
        parser.error("baseline and reviewed commits must differ")

    environment = dict(os.environ)
    environment.pop("_", None)
    try:
        repair_kind = approved_repair_kind(args=args, command=command)
        path, receipt, reused = get_receipt(
            args, command, environment, checkout=CheckoutRevision(args.cwd, args.commit),
        )
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        print(str(error), file=sys.stderr)
        return UNAVAILABLE
    reply = {"receipt": str(path), "reused": reused}
    if repair_kind:
        reply["repair_kind"] = repair_kind
    if receipt["problem"]:
        print(json.dumps(reply))
        print(receipt["problem"], file=sys.stderr)
        return UNAVAILABLE
    exit_code = receipt["exit_code"]
    if exit_code != 0 and args.base_cwd is not None:
        repository = receipt["identity"]["repository"]
        reply["baseline"] = baseline_result(args, command, environment, repository)
    print(json.dumps(reply))
    return 128 - exit_code if exit_code < 0 else exit_code


if __name__ == "__main__":
    raise SystemExit(main())

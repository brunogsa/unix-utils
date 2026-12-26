#!/usr/bin/env python3
import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "scripts"))
from quality_metrics.atomic_write import write_text_atomically
from worktree_capacity import STATE_FILE, capacity_path, locked_capacity, owned_slots, release_slot, reserve, unique_fields


WORKTREES = ".worktrees"
EXCLUSION = b"/.worktrees/"


def parse_arguments():
    parser = argparse.ArgumentParser(description="Reserve worktree slots or create a reserved checkout.")
    actions = parser.add_subparsers(dest="action", required=True)
    owner = argparse.ArgumentParser(add_help=False)
    owner.add_argument("--run", required=True)
    owner.add_argument("--item", required=True)
    reservation = actions.add_parser("reserve", parents=[owner])
    reservation.add_argument("--helpers", required=True, type=int, help="Peak extra checkouts needed alongside the item")
    creation = actions.add_parser("create", parents=[owner])
    creation.add_argument("--slot", required=True)
    creation.add_argument("--base", required=True)
    creation.add_argument("--kind", choices=["task", "pr"], default="task")
    creation.add_argument("--require", action="append", default=[])
    creation.add_argument("--destination")
    creation.add_argument("--expected-output", action="append", default=[])
    mode = creation.add_mutually_exclusive_group(required=True)
    mode.add_argument("--branch")
    mode.add_argument("--detach", action="store_true")
    inspection = actions.add_parser("inspect", parents=[owner])
    inspection.add_argument("--slot", required=True)
    recovery = actions.add_parser("reconcile", parents=[owner])
    recovery.add_argument("--slot", required=True)
    recovery.add_argument("--reuse", action="store_true")
    cleanup = actions.add_parser("cleanup", parents=[owner])
    cleanup.add_argument("--slot", required=True)
    cleanup.add_argument("--accepted-tip")
    cleanup.add_argument("--stopped", action="store_true")
    cleanup.add_argument("--paused", action="store_true")
    cleanup.add_argument("--reuse", action="store_true")
    cleanup.add_argument("--output", action="append", default=[])
    return parser.parse_args()


def git(repo, *args):
    result = subprocess.run(["git", *args], cwd=repo, text=True, capture_output=True, check=True)
    return result.stdout.removesuffix("\n")


def exclude_checkouts(root, common):
    exclude = common / "info/exclude"
    if exclude.parent.is_symlink() or exclude.is_symlink():
        raise ValueError(f"{exclude} must stay in the shared Git directory")
    exclude.parent.mkdir(exist_ok=True)
    with exclude.open("a+b") as rules:
        rules.seek(0)
        contents = rules.read()
        if EXCLUSION not in contents.splitlines():
            if contents and not contents.endswith(b"\n"):
                rules.write(b"\n")
            rules.write(EXCLUSION + b"\n")
    git(root, "check-ignore", "--no-index", "--quiet", ".worktrees/probe")


def directory_identity(path):
    info = path.lstat()
    return {"device": info.st_dev, "inode": info.st_ino}


def checkout_identity(path):
    if (path / ".git").is_symlink() or not (path / ".git").is_file():
        raise ValueError(f"{path} must have a direct Git registration")
    registration = Path(git(path, "rev-parse", "--absolute-git-dir"))
    if registration.resolve() != registration or (registration / "gitdir").is_symlink():
        raise ValueError(f"{path} requires a direct Git registration")
    if (registration / "gitdir").read_text().removesuffix("\n") != str(path / ".git"):
        raise ValueError(f"Git must register {path} at its original location")
    return {**directory_identity(path), "registration": str(registration)}


def verify_checkout(path, record):
    if git(path, "rev-parse", "HEAD") != record["base"]:
        raise ValueError(f"{path} must point to the reserved base")
    if git(path, "branch", "--show-current") != (record["branch"] or ""):
        raise ValueError(f"{path} must use the reserved branch")
    identity = checkout_identity(path)
    if record["identity"] != identity:
        raise ValueError(f"{path} must match the recorded checkout")


def save_checkout(state, record):
    write_text_atomically(state, json.dumps(record), temp_prefix=state.name)


def required_directory(root, name):
    source = root / name
    if source.parent != root or name.startswith("."):
        raise ValueError(f"{name} must be a dependency directory at the primary root")
    if not source.is_dir() or source.resolve() != source:
        raise ValueError(f"{source} must be a local directory")
    git(root, "check-ignore", "--quiet", "--", name)
    return source


def check_new_checkout(path, record):
    root = path.parent.parent
    base = record["base"]
    branch = record["branch"]
    if path.exists():
        raise ValueError(f"{path} is already occupied")
    verified = git(root, "rev-parse", "--verify", "--end-of-options", f"{base}^{{commit}}")
    if verified != base:
        raise ValueError(f"{base} must be a full commit ID")
    if record["dependencies"] and git(root, "ls-tree", "-z", base, "--", *record["dependencies"]):
        raise ValueError(f"{base} must leave the required dependency paths available")
    if branch is None:
        return
    if git(root, "check-ref-format", "--branch", branch) != branch:
        raise ValueError(f"{branch} must be a literal branch name")
    if git(root, "branch", "--list", branch):
        raise ValueError(f"Branch {branch} already exists")


def provision(path, record, state):
    root = path.parent.parent
    sources = [required_directory(root, name) for name in record["dependencies"]]
    check_new_checkout(path, record)
    exclude_checkouts(root, state.parent)
    save_checkout(state, {**record, "status": "creating"})
    path.mkdir(parents=True)
    creating = {**record, "directory": directory_identity(path), "status": "creating"}
    save_checkout(state, creating)
    mode = ["-b", record["branch"]] if record["branch"] else ["--detach"]
    git(root, "worktree", "add", *mode, str(path), record["base"])
    complete = completed_checkout(path, creating)
    for source in sources:
        (path / source.name).symlink_to(source, target_is_directory=True)
    verify_ready(path, complete)
    save_checkout(state, complete)


def completed_checkout(path, creating):
    if directory_identity(path) != creating.get("directory"):
        raise ValueError(f"{path} must retain the original directory")
    record = {key: value for key, value in creating.items() if key != "directory"}
    return {**record, "identity": checkout_identity(path), "status": "ready"}


def verify_ready(path, record):
    verify_checkout(path, record)
    for name in record["dependencies"]:
        source = required_directory(path.parent.parent, name)
        if (path / name).readlink() != source:
            raise ValueError(f"{path / name} must link to {source}")


def checkout_state(path, capacity, slot):
    if path.parent.is_symlink() or path.is_symlink():
        raise ValueError(f"{path} must use real directories")
    state = capacity.with_name(f"worktree-{slot}.json")
    if state.is_symlink():
        raise ValueError(f"{state} must be a regular ownership file")
    return state


def create_reserved(path, *, args, state, owner, saved):
    record = {
        **owner, "disposable": True,
        "branch": args.branch, "base": args.base, "kind": args.kind,
        "dependencies": sorted(set(args.require)),
    }
    if saved is not None:
        if saved != {**record, "identity": saved.get("identity"), "status": "ready"}:
            raise ValueError(f"{path} must match the completed reservation")
        verify_ready(path, saved)
    else:
        provision(path, record, state)
    return {"status": "ready", "path": str(path), "branch": args.branch}


def read_checkout(state):
    with state.open() as source:
        saved = json.load(source, object_pairs_hook=unique_fields)
    if not isinstance(saved, dict):
        raise ValueError(f"{state} must contain a checkout record")
    return saved


def validate_checkout(saved, owner):
    if any(saved.get(key) != value for key, value in owner.items()) or saved.get("disposable") is not True:
        raise ValueError(f"{owner['path']} requires matching disposable ownership")
    if saved.get("kind") not in ("task", "pr") or not isinstance(saved.get("base"), str):
        raise ValueError(f"{owner['path']} requires a checkout kind and starting revision")
    if "branch" not in saved or (saved["branch"] is not None and not isinstance(saved["branch"], str)):
        raise ValueError(f"{owner['path']} requires a branch or detached HEAD")
    dependencies = saved.get("dependencies")
    if not isinstance(dependencies, list) or not all(isinstance(name, str) for name in dependencies):
        raise ValueError(f"{owner['path']} requires a list of dependencies")


def reserved_path(path, capacity, args):
    slots = owned_slots(capacity, args.run, args.item)
    if args.slot not in slots:
        raise ValueError(f"{args.run}/{args.item} must own the requested slot")
    if args.slot == slots[0]:
        return path
    return path.with_name(f"{path.name}-{args.slot}")


def operate_locked(path, *, state, args, registrations, saved):
    owner = {"run": args.run, "item": args.item, "slot": args.slot, "path": str(path)}
    if args.action == "create":
        return create_reserved(path, args=args, state=state, owner=owner, saved=saved)
    if saved is not None:
        validate_checkout(saved, owner)
    if args.action == "reconcile":
        return reconcile(path, state=state, saved=saved, registrations=registrations, args=args)
    return inspect(path, saved)


def registered_branch(path, registrations):
    match = False
    for field in registrations:
        if field.startswith("worktree "):
            match = field == f"worktree {path}"
        if match and field.startswith("branch refs/heads/"):
            return field.removeprefix("branch refs/heads/")
    return None


def operate(repo: Path, args: argparse.Namespace) -> dict:
    if args.action == "cleanup":
        return {}
    path = repo / WORKTREES / f"{args.run}-{args.item}"
    branch = getattr(args, "branch", None)
    try:
        capacity = capacity_path(repo)
        with locked_capacity(capacity):
            registrations = git(repo, "worktree", "list", "--porcelain", "-z").split("\0")
            root = Path(registrations[0].removeprefix("worktree "))
            path = root / WORKTREES / f"{args.run}-{args.item}"
            if args.action != "create":
                branch = registered_branch(path, registrations)
            path = reserved_path(path, capacity, args)
            state = checkout_state(path, capacity, args.slot)
            saved = read_checkout(state) if state.exists() else None
            if saved and args.action != "create":
                branch = saved.get("branch")
            return operate_locked(path, state=state, args=args, registrations=registrations, saved=saved)
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        reason = getattr(error, "stderr", None) or str(error)
        return {"status": "refused", "path": str(path), "branch": branch, "reason": reason.strip()}


def inspect(path, saved):
    if not saved or saved.get("status") != "ready" or "identity" not in saved:
        raise ValueError(f"{path} requires a completed checkout")
    verify_ready(path, saved)
    return saved


def reconcile(path, *, state, saved, registrations, args):
    if os.path.lexists(path):
        if not saved or args.reuse:
            raise ValueError(f"{path} must be vacant before returning its slot")
        if saved.get("status") == "creating":
            complete = completed_checkout(path, saved)
            verify_ready(path, complete)
            save_checkout(state, complete)
            return complete
        return inspect(path, saved)
    if f"worktree {path}" in registrations:
        raise ValueError(f"{path} must be absent from Git before returning its slot")
    if saved:
        verify_removal(path, saved)
    if args.reuse:
        state.unlink(missing_ok=True)
        return {"status": "vacant", "path": str(path)}
    release_slot(state.with_name(STATE_FILE), owner=(args.run, args.item), slot=args.slot)
    state.unlink(missing_ok=True)
    return {"status": "released", "path": str(path)}


def verify_removal(path, saved):
    if saved.get("status") == "creating":
        return
    identity = saved.get("identity")
    if saved.get("status") != "ready" or not isinstance(identity, dict):
        raise ValueError(f"{path} requires a known checkout state")
    registration = identity.get("registration")
    if not isinstance(registration, str) or os.path.lexists(registration):
        raise ValueError(f"{path} requires confirmed removal of its Git registration")


def main() -> int:
    args = parse_arguments()
    if args.action != "reserve":
        result = operate(Path.cwd(), args)
        print(json.dumps(result))
        return int(result.get("status") == "refused")
    try:
        result = reserve(Path.cwd(), run=args.run, item=args.item, helpers=args.helpers)
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        print(json.dumps({"status": "refused", "reason": str(error), "slots": []}))
        return 1
    print(json.dumps(result))
    return 0


if __name__ == "__main__":
    sys.exit(main())

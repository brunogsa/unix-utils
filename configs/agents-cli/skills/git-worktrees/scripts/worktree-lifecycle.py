#!/usr/bin/env python3
import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "scripts"))
from quality_metrics.atomic_write import write_text_atomically
from worktree_capacity import capacity_path, locked_capacity, owned_slots, reserve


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
    mode = creation.add_mutually_exclusive_group(required=True)
    mode.add_argument("--branch")
    mode.add_argument("--detach", action="store_true")
    inspection = actions.add_parser("inspect", parents=[owner])
    inspection.add_argument("--slot", required=True)
    recovery = actions.add_parser("reconcile", parents=[owner])
    recovery.add_argument("--slot", required=True)
    recovery.add_argument("--reuse", action="store_true")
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


def checkout_identity(path):
    if (path / ".git").is_symlink():
        raise ValueError(f"{path} must have a direct Git registration")
    info = path.lstat()
    registration = Path(git(path, "rev-parse", "--absolute-git-dir"))
    if (registration / "gitdir").read_text().removesuffix("\n") != str(path / ".git"):
        raise ValueError(f"Git must register {path} at its original location")
    return {"device": info.st_dev, "inode": info.st_ino, "registration": str(registration)}


def verify_checkout(path, record):
    if git(path, "rev-parse", "HEAD") != record["base"]:
        raise ValueError(f"{path} must point to the reserved base")
    if git(path, "branch", "--show-current") != (record["branch"] or ""):
        raise ValueError(f"{path} must use the reserved branch")
    identity = checkout_identity(path)
    if record.get("identity", identity) != identity:
        raise ValueError(f"{path} must match the recorded checkout")
    return identity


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
    mode = ["-b", record["branch"]] if record["branch"] else ["--detach"]
    git(root, "worktree", "add", *mode, str(path), record["base"])
    identity = verify_checkout(path, record)
    for source in sources:
        (path / source.name).symlink_to(source, target_is_directory=True)
    save_checkout(state, {**record, "identity": identity, "status": "ready"})


def resume_checkout(path, record, state):
    saved = json.loads(state.read_text())
    if not isinstance(saved, dict) or saved != {**record, "identity": saved.get("identity"), "status": "ready"}:
        raise ValueError(f"{path} must match the completed reservation")
    verify_checkout(path, saved)
    for name in record["dependencies"]:
        source = required_directory(path.parent.parent, name)
        if (path / name).readlink() != source:
            raise ValueError(f"{path / name} must link to {source}")


def create_reserved(path, args, capacity):
    slots = owned_slots(capacity, args.run, args.item)
    if args.slot not in slots:
        raise ValueError(f"{args.run}/{args.item} must own the requested slot")
    if args.slot != slots[0]:
        path = path.with_name(f"{path.name}-{args.slot}")
    if path.parent.is_symlink() or path.is_symlink():
        raise ValueError(f"{path} must use real directories")
    state = capacity.with_name(f"worktree-{args.slot}.json")
    if state.is_symlink():
        raise ValueError(f"{state} must be a regular ownership file")
    record = {
        "run": args.run, "item": args.item, "slot": args.slot, "path": str(path),
        "branch": args.branch, "base": args.base, "kind": args.kind,
        "dependencies": sorted(set(args.require)),
    }
    if state.exists():
        resume_checkout(path, record, state)
    else:
        provision(path, record, state)
    return {"status": "ready", "path": str(path), "branch": args.branch}


def create(repo: Path, args: argparse.Namespace) -> dict:
    path = repo / WORKTREES / f"{args.run}-{args.item}"
    try:
        capacity = capacity_path(repo)
        primary = git(repo, "worktree", "list", "--porcelain", "-z").split("\0", 1)[0]
        root = Path(primary.removeprefix("worktree "))
        path = root / WORKTREES / f"{args.run}-{args.item}"
        with locked_capacity(capacity):
            return create_reserved(path, args, capacity)
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        reason = getattr(error, "stderr", None) or str(error)
        return {"status": "refused", "path": str(path), "branch": args.branch, "reason": reason.strip()}


def inspect(repo: Path, args: argparse.Namespace) -> dict:
    return {}


def reconcile(repo: Path, args: argparse.Namespace) -> dict:
    return {}


def main() -> int:
    args = parse_arguments()
    if args.action in ("inspect", "reconcile"):
        operation = inspect if args.action == "inspect" else reconcile
        result = operation(Path.cwd(), args)
        print(json.dumps(result))
        return int(result.get("status") == "refused")
    if args.action == "create":
        result = create(Path.cwd(), args)
        print(json.dumps(result))
        return int(result.get("status") == "refused")
    try:
        result = reserve(Path.cwd(), run=args.run, item=args.item, helpers=args.helpers)
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        print(error, file=sys.stderr)
        return 1
    print(json.dumps(result))
    return 0


if __name__ == "__main__":
    sys.exit(main())

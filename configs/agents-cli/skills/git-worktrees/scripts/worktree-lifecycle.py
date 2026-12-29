#!/usr/bin/env python3
import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "scripts"))
from quality_metrics.atomic_write import write_text_atomically
from checkout.checkout_sources import is_safe_source
from worktree_capacity import STATE_FILE, capacity_path, locked_capacity, owned_slots, release_slot, reserve, unique_fields
from checkout.checkout_inventory import git, output_receipts, verify_contents


WORKTREES = ".worktrees"
EXCLUSION = b"/.worktrees/"


def parse_arguments():
    parser = argparse.ArgumentParser(description="Reserve, create, inspect, reconcile or clean up owned worktrees.")
    actions = parser.add_subparsers(dest="action", required=True)
    owner = argparse.ArgumentParser(add_help=False)
    owner.add_argument("--run", required=True)
    owner.add_argument("--item", required=True)
    reservation = actions.add_parser("reserve", parents=[owner])
    reservation.add_argument("--helpers", required=True, type=int, help="Peak extra checkouts needed alongside the item")
    reservation.add_argument("--integration", help="Reserve this PR checkout together with its first task")
    creation = actions.add_parser("create", parents=[owner])
    creation.add_argument("--slot", required=True)
    creation.add_argument("--base", required=True)
    creation.add_argument("--kind", choices=["task", "pr"], default="task")
    creation.add_argument("--require", action="append", default=[])
    creation.add_argument("--destination")
    creation.add_argument("--existing-pr", action="store_true")
    creation.add_argument("--expected-output", action="append", default=[])
    mode = creation.add_mutually_exclusive_group(required=True)
    mode.add_argument("--branch")
    mode.add_argument("--detach", action="store_true")
    inspection = actions.add_parser("inspect", parents=[owner])
    inspection.add_argument("--slot", required=True)
    inspection.add_argument("--expected-tip")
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


def verify_checkout(path, record, tip):
    if git(path, "rev-parse", "HEAD") != tip:
        raise ValueError(f"{path} must point to {tip}")
    if git(path, "branch", "--show-current") != (record["branch"] or ""):
        raise ValueError(f"{path} must use the reserved branch")
    identity = checkout_identity(path)
    if record["identity"] != identity:
        raise ValueError(f"{path} must match the recorded checkout")


def save_checkout(state, record):
    write_text_atomically(state, json.dumps(record), temp_prefix=state.name)


def required_directory(root, name):
    source = root / name
    if source.parent != root or source.name != name or name.startswith("."):
        raise ValueError(f"{name} must be a dependency directory at the primary root")
    if source.is_symlink() or not source.is_dir() or source.resolve() != source:
        raise ValueError(f"{source} must be a local directory")
    git(root, "check-ignore", "--quiet", "--", name)
    if not is_safe_source(root, source):
        raise ValueError(f"All dependencies in {source} must stay within the primary checkout")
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
    if not record.get("existing_pr") and git(root, "branch", "--list", branch):
        raise ValueError(f"Branch {branch} already exists")


def verify_existing_pr(root, record):
    branch = record["branch"]
    if not branch or record["kind"] != "pr" or record["destination"] != f"origin/{branch}":
        raise ValueError(f"{branch} requires an attached PR branch published on origin")
    base = record["base"]
    if git(root, "rev-parse", "--verify", f"refs/heads/{branch}") != base:
        raise ValueError(f"{branch} must match the reserved starting revision")
    tracking = git(root, "rev-parse", "--verify", f"refs/remotes/origin/{branch}")
    git(root, "merge-base", "--is-ancestor", base, tracking)
    verify_publication(root, branch, record["destination"], tracking)


def dependency_identity(link, source):
    info = link.lstat()
    if os.readlink(link) != str(source):
        raise ValueError(f"{link} must link directly to {source}")
    return {"source": directory_identity(source), "device": info.st_dev, "inode": info.st_ino,
            "changed": info.st_ctime_ns}


def verify_dependencies(path, record):
    sources = [required_directory(path.parent.parent, name) for name in record["dependencies"]]
    if path.is_symlink() or path.parent.is_symlink():
        raise ValueError(f"{path} must use real directories")
    for key, value in directory_identity(path).items():
        if value != record["identity"][key]:
            raise ValueError(f"{path} must retain the original checkout directory")
    for source in sources:
        link = path / source.name
        expected = record["links"][source.name]
        if directory_identity(source) != expected["source"]:
            raise ValueError(f"{source} must retain its original directory")
        if source.name in record.get("retired", []):
            if os.path.lexists(link):
                raise ValueError(f"{link} must stay vacant after retirement")
        elif dependency_identity(link, source) != expected:
            raise ValueError(f"{link} must retain its original identity")


def provision(path, record, state):
    root = path.parent.parent
    sources = [required_directory(root, name) for name in record["dependencies"]]
    originals = {source: directory_identity(source) for source in sources}
    check_new_checkout(path, record)
    exclude_checkouts(root, state.parent)
    save_checkout(state, {**record, "status": "creating"})
    path.mkdir(parents=True)
    creating = {**record, "directory": directory_identity(path), "status": "creating"}
    save_checkout(state, creating)
    if record.get("existing_pr"):
        git(root, "worktree", "add", str(path), record["branch"])
    else:
        mode = ["-b", record["branch"]] if record["branch"] else ["--detach"]
        git(root, "worktree", "add", *mode, str(path), record["base"])
    complete = completed_checkout(path, creating)
    for source in sources:
        link = path / source.name
        link.symlink_to(source, target_is_directory=True)
        identity = dependency_identity(link, source)
        if identity["source"] != originals[source]:
            raise ValueError(f"{source} changed during provisioning")
        complete["links"][source.name] = identity
        save_checkout(state, {**creating, "links": complete["links"]})
    verify_ready(path, complete)
    save_checkout(state, complete)


def completed_checkout(path, creating):
    if directory_identity(path) != creating.get("directory"):
        raise ValueError(f"{path} must retain the original directory")
    record = {key: value for key, value in creating.items() if key != "directory"}
    return {**record, "identity": checkout_identity(path), "status": "ready"}


def verify_ready(path, record):
    verify_checkout(path, record, record["base"])
    verify_dependencies(path, record)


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
        "links": saved.get("links", {}) if saved else {},
        "destination": args.destination,
        "outputs": output_receipts(args.expected_output, args.run),
    }
    if args.existing_pr:
        record["existing_pr"] = True
        verify_existing_pr(path.parent.parent, record)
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
    if args.action == "cleanup":
        return cleanup(path, state=state, saved=saved, args=args)
    if args.action == "reconcile":
        return reconcile(path, state=state, saved=saved, registrations=registrations, args=args)
    return inspect(path, saved, args.expected_tip)


def registered_branch(path, registrations):
    match = False
    for field in registrations:
        if field.startswith("worktree "):
            match = field == f"worktree {path}"
        if match and field.startswith("branch refs/heads/"):
            return field.removeprefix("branch refs/heads/")
    return None


def operate(repo: Path, args: argparse.Namespace) -> dict:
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
            if args.action != "cleanup":
                path = reserved_path(path, capacity, args)
            state = checkout_state(path, capacity, args.slot)
            saved = read_checkout(state) if state.exists() else None
            if saved and args.action != "create":
                branch = saved.get("branch")
            foreign_run = args.action == "cleanup" and saved and saved.get("run") != args.run
            if foreign_run:
                path = Path(saved["path"])
                raise ValueError(f"{path} belongs to a different run")
            if args.action == "cleanup":
                path = cleanup_path(path, capacity, args, saved)
                checkout_state(path, capacity, args.slot)
            return operate_locked(path, state=state, args=args, registrations=registrations, saved=saved)
    except (OSError, ValueError, KeyError, TypeError, subprocess.CalledProcessError) as error:
        reason = getattr(error, "stderr", None) or str(error)
        return {"status": "refused", "path": str(path), "branch": branch, "reason": reason.strip()}


def cleanup_path(path, capacity, args, saved):
    if not saved or not args.stopped or args.paused:
        raise ValueError(f"{path} requires recorded ownership, stopped writers and an active run")
    if saved.get("status") in ("released", "releasing"):
        helper = path.with_name(f"{path.name}-{args.slot}")
        return helper if saved.get("path") == str(helper) else path
    slots = owned_slots(capacity, args.run, args.item)
    releasing_primary = not args.reuse and slots[0] == args.slot
    if releasing_primary and len(slots) > 1:
        raise ValueError(f"{path} must return its helper reservations first")
    return reserved_path(path, capacity, args)


def verify_destination(root, saved, tip):
    branch = saved["branch"]
    if branch is None:
        if tip != saved["base"]:
            raise ValueError("A detached helper must retain its reserved tip")
        return
    if git(root, "rev-parse", "--verify", f"refs/heads/{branch}") != tip:
        raise ValueError(f"{branch} must retain the accepted tip")
    destination = saved["destination"]
    if not destination or destination == branch:
        raise ValueError(f"{branch} requires an independent destination")
    git(root, "check-ref-format", f"refs/heads/{destination}")
    if saved["kind"] == "task":
        git(root, "merge-base", "--is-ancestor", tip, f"refs/heads/{destination}")
        return
    verify_publication(root, branch, destination, tip)


def verify_publication(root, branch, destination, tip):
    remote, _, published = destination.partition("/")
    if published != branch or remote not in git(root, "remote").splitlines():
        raise ValueError(f"{destination} must identify the published PR branch")
    ref = f"refs/heads/{branch}"
    if git(root, "ls-remote", "--exit-code", "--refs", "--", remote, ref) != f"{tip}\t{ref}":
        raise ValueError(f"{destination} must retain the published tip")


def verify_idle_checkout(path, saved, tip):
    if path.is_symlink() or path.parent.is_symlink():
        raise ValueError(f"{path} must use real directories")
    verify_checkout(path, saved, tip)
    registration = Path(saved["identity"]["registration"])
    for marker in ("locked", "index.lock", "HEAD.lock", "MERGE_HEAD", "CHERRY_PICK_HEAD",
                   "REVERT_HEAD", "rebase-merge", "rebase-apply", "sequencer", "BISECT_LOG"):
        if os.path.lexists(registration / marker):
            raise ValueError(f"{path} requires completion of {marker}")
    if (registration / "index").is_symlink():
        raise ValueError(f"{path} requires its own index")
    verify_destination(path.parent.parent, saved, tip)
    verify_dependencies(path, saved)
    verify_contents(path, saved["outputs"], saved["dependencies"])
    verify_checkout(path, saved, tip)
    verify_dependencies(path, saved)


def resume_retirement(path, pending):
    name = pending.get("retiring")
    if name is None:
        return
    retired = pending.get("retired", [])
    if pending["dependencies"][len(retired):len(retired) + 1] != [name]:
        raise ValueError(f"{path} requires the next recorded link")
    if not os.path.lexists(path / name):
        pending["retired"] = [*retired, pending.pop("retiring")]


def retire_links(path, state, pending):
    retired = pending.setdefault("retired", [])
    for name in pending["dependencies"][len(retired):]:
        pending["retiring"] = name
        save_checkout(state, pending)
        if read_checkout(state) != pending:
            raise ValueError(f"{path} must retain its link retirement intent")
        verify_idle_checkout(path, pending, pending["tip"])
        link = path / name
        if dependency_identity(link, path.parent.parent / name) != pending["links"][name]:
            raise ValueError(f"{link} changed before unlinking")
        link.unlink()
        if os.path.lexists(link):
            raise ValueError(f"{link} must be vacant after unlinking")
        retired.append(pending.pop("retiring"))
        save_checkout(state, pending)


def remove_checkout(path, state, pending):
    tip = pending["tip"]
    resume_retirement(path, pending)
    verify_idle_checkout(path, pending, tip)
    save_checkout(state, pending)
    if read_checkout(state) != pending:
        raise ValueError(f"{path} must retain its removal intent")
    if pending["dependencies"]:
        retire_links(path, state, pending)
    verify_idle_checkout(path, pending, tip)
    git(path.parent.parent, "worktree", "remove", str(path))


def confirm_absence(path, saved):
    registrations = git(path.parent.parent, "worktree", "list", "--porcelain", "-z").split("\0")
    if os.path.lexists(path) or f"worktree {path}" in registrations:
        raise ValueError(f"{path} must be absent from disk and Git")
    verify_removal(path, {**saved, "status": "ready"})


def integration_checkout(root, destination):
    ref = f"refs/heads/{destination}"
    checkout = git(root, "for-each-ref", "--format=%(worktreepath)", ref)
    if not checkout:
        return root
    path = Path(checkout)
    if path.resolve() != path or git(path, "symbolic-ref", "HEAD") != ref:
        raise ValueError(f"{path} must contain the integration branch {destination}")
    if git(path, "rev-parse", "--path-format=absolute", "--git-common-dir") != git(
        root, "rev-parse", "--path-format=absolute", "--git-common-dir"
    ):
        raise ValueError(f"{path} must belong to the same repository as {root}")
    return path


def delete_integrated_branch(root, state, saved):
    branch = saved["branch"]
    if not branch or saved["kind"] != "task":
        return
    ref = f"refs/heads/{branch}"
    branches = git(root, "for-each-ref", "--format=%(refname)", ref).splitlines()
    if saved["status"] == "deleting":
        if branches:
            raise ValueError(f"{branch} must be absent after the previous deletion attempt")
        return
    checkout = integration_checkout(root, saved["destination"])
    verify_destination(root, saved, saved["tip"])
    save_checkout(state, {**saved, "status": "deleting"})
    git(checkout, "branch", "-d", "--", branch)
    if git(root, "for-each-ref", "--format=%(refname)", ref):
        raise ValueError(f"{branch} must be absent after safe deletion")


def finish_cleanup(path, state, saved):
    confirm_absence(path, saved)
    delete_integrated_branch(path.parent.parent, state, saved)
    if saved["reuse"]:
        state.unlink()
        return {"status": "vacant", "path": str(path)}
    save_checkout(state, {**saved, "status": "releasing"})
    return finish_release(path, state, saved)


def finish_release(path, state, saved):
    owner = (saved["run"], saved["item"])
    release_slot(state.with_name(STATE_FILE), owner=owner, slot=saved["slot"], resume=True)
    save_checkout(state, {**saved, "status": "released"})
    return {"status": "released", "path": str(path)}


def cleanup(path, *, state, saved, args):
    tip = args.accepted_tip
    if not tip or output_receipts(args.output, args.run) != saved["outputs"]:
        raise ValueError(f"{path} requires acceptance and matching run outputs")
    pending = {**saved, "tip": tip, "reuse": args.reuse}
    if saved["status"] != "ready" and pending != saved:
        raise ValueError(f"{path} must resume the recorded cleanup")
    if saved["status"] == "releasing":
        confirm_absence(path, saved)
        return finish_release(path, state, saved)
    if saved["status"] == "released":
        return {"status": "released", "path": str(path)}
    root = path.parent.parent
    if git(root, "rev-parse", "--verify", "--end-of-options", f"{tip}^{{commit}}") != tip:
        raise ValueError(f"{path} requires the full accepted revision")
    git(root, "merge-base", "--is-ancestor", saved["base"], tip)
    if saved["status"] == "ready" or (saved["status"] == "removing" and os.path.lexists(path)):
        pending["status"] = "removing"
        remove_checkout(path, state, pending)
    elif saved["status"] not in ("removing", "deleting"):
        raise ValueError(f"{path} requires a completed checkout or pending removal")
    return finish_cleanup(path, state, pending)


def inspect(path, saved, expected_tip=None):
    if not saved or saved.get("status") != "ready" or "identity" not in saved:
        raise ValueError(f"{path} requires a completed checkout")
    if expected_tip is None:
        verify_ready(path, saved)
    else:
        verify_checkout(path, saved, expected_tip)
        git(path, "merge-base", "--is-ancestor", saved["base"], expected_tip)
        verify_dependencies(path, saved)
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
        if saved.get("status") == "creating":
            verify_creation_abandoned(path, saved, registrations)
        else:
            verify_removal(path, saved)
    if args.reuse:
        state.unlink(missing_ok=True)
        return {"status": "vacant", "path": str(path)}
    release_slot(state.with_name(STATE_FILE), owner=(args.run, args.item), slot=args.slot)
    state.unlink(missing_ok=True)
    return {"status": "released", "path": str(path)}


def verify_creation_abandoned(path, saved, registrations):
    if "directory" not in saved:
        return
    for field in registrations:
        if field.startswith("worktree "):
            checkout = Path(field.removeprefix("worktree "))
            if directory_identity(checkout) == saved["directory"]:
                raise ValueError(f"{path} still occupies its slot at {checkout}")


def verify_removal(path, saved):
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
        result = reserve(Path.cwd(), run=args.run, item=args.item, helpers=args.helpers, integration=args.integration)
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        print(json.dumps({"status": "refused", "reason": str(error), "slots": []}))
        return 1
    print(json.dumps(result))
    return 0


if __name__ == "__main__":
    sys.exit(main())

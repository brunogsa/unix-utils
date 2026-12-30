import argparse
import json
import os
import shlex
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path
from runpy import run_path


TOOLS = Path(__file__).resolve().parents[3]
GUARD = run_path(str(TOOLS / "hooks/check-git-commands.py"))


def print_help():
    print("""Run at the repository root with whole files you own.
  commit-owned.py inspect -- PATH...
  commit-owned.py commit --parent OID --tree OID -m SUBJECT -m TRAILER -- PATH...
Inspect prints JSON with the isolated index, parent, tree and paths for review.
Commit prints the verified commit ID. Exit 1 on refusal, 2 on invalid arguments.""")


def arguments():
    parser = argparse.ArgumentParser(allow_abbrev=False)
    parser.add_argument("action", choices=["inspect", "commit"])
    parser.add_argument("--parent")
    parser.add_argument("--tree")
    parser.add_argument("-m", action="append", dest="messages")
    parser.add_argument("paths", nargs="+")
    args = parser.parse_intermixed_args()
    approval = (args.parent, args.tree, args.messages)
    if args.action == "commit" and not all(approval):
        parser.error("Supply the reviewed parent, tree and messages.")
    if args.action == "inspect" and any(approval):
        parser.error("Inspection takes only file names.")
    return args


def git(*args, index=None, directory=None, worktree=None, data=None):
    environment = os.environ.copy()
    if index:
        environment["GIT_INDEX_FILE"] = str(index)
    if directory:
        environment.pop("GIT_COMMON_DIR", None)
        environment.update(GIT_DIR=str(directory), GIT_WORK_TREE=str(worktree))
    return subprocess.check_output(["git", "--literal-pathspecs", *args], cwd=worktree, env=environment, input=data)


def revision(name, **location):
    return git("rev-parse", "--verify", name, **location).decode().strip()


def staged_paths(parent, index):
    output = git("diff", "--cached", "--no-renames", "--name-only", "-z", parent, index=index)
    return {os.fsdecode(path) for path in output.split(b"\0") if path}


def validate_selection(parent, paths, shared):
    if os.access(repository_path("--git-path", "hooks/post-index-change"), os.X_OK):
        raise ValueError("Use a separate checkout for a post-index-change hook that can run during inspection.")
    if revision("HEAD") != parent:
        raise ValueError("HEAD changed. Inspect the selection again.")
    if len(paths) != len(set(paths)) or set(paths) & staged_paths(parent, shared):
        raise ValueError("Each file must be owned in full and separate from staged changes.")
    GUARD["check_form"]("add", ["--", *paths], os.getcwd())
    rule = GUARD["chain_checks"].get_staging_step_rule(
        staged=paths, is_git_add=True, cwd=os.getcwd(), chain_dir=os.getcwd(),
    )
    if rule:
        raise ValueError(rule)


def selection_tree(parent, paths, index):
    git("read-tree", parent, index=index)
    git("add", "--", *paths, index=index)
    if staged_paths(parent, index) != set(paths):
        raise ValueError("Every path must name one changed file. Inspect the selection again.")
    return git("write-tree", index=index).decode().strip()


def inspect(paths, shared):
    parent = revision("HEAD")
    validate_selection(parent, paths, shared)
    descriptor, filename = tempfile.mkstemp(prefix="owned-", dir=shared.parent)
    os.close(descriptor)
    index = Path(filename)
    try:
        tree = selection_tree(parent, paths, index)
        print(json.dumps(dict(parent=parent, tree=tree, paths=paths, index=str(index))))
    except (OSError, subprocess.CalledProcessError, ValueError):
        index.unlink(missing_ok=True)
        raise


def message_options(messages):
    options = [arg for message in messages for arg in ("-m", message)]
    command = shlex.join(["git", "commit", *options])
    vendor = subprocess.check_output([sys.executable, TOOLS / "scripts/get-agent-vendor.py"], text=True).strip()
    try:
        GUARD["check_commit_content"](command, os.getcwd(), vendor)
    except GUARD["Blocked"] as error:
        raise ValueError(GUARD["format_refusal"](error, vendor)) from error
    return options


def repository_path(*options):
    return Path(os.fsdecode(git("rev-parse", "--path-format=absolute", *options).rstrip(b"\n")))


def verify_repository_hooks(*, hooks, isolated):
    for hook in hooks.glob("*"):
        if not hook.is_file() or not os.access(hook, os.X_OK):
            continue
        reviewed = isolated / hook.name
        if not reviewed.is_file() or not os.access(reviewed, os.X_OK):
            raise ValueError(f"The reviewed tree lacks the executable hook {hook.name}.")
        if reviewed.read_bytes() != hook.read_bytes():
            raise ValueError(f"The reviewed hook {hook.name} differs from the active hook.")


def configure_hooks(common, metadata):
    hooks = repository_path("--git-path", "hooks")
    if hooks == common / "hooks":
        if hooks.is_dir():
            shutil.copytree(hooks, metadata / "hooks")
        hooks = metadata / "hooks"
    elif hooks.is_relative_to(Path.cwd()):
        isolated = metadata.parent / hooks.relative_to(Path.cwd())
        verify_repository_hooks(hooks=hooks, isolated=isolated)
        hooks = isolated
    git("config", "--file", metadata / "config", "core.hooksPath", str(hooks))


def head_destination():
    return os.fsdecode(git("rev-parse", "--symbolic-full-name", "--verify", "HEAD").strip())


def hook_checkout(args, directory, destination):
    common = repository_path("--git-common-dir")
    metadata = directory / ".git"
    (metadata / "refs").mkdir(parents=True)
    info = metadata / "objects/info"
    info.mkdir(parents=True)
    (info / "alternates").write_bytes(os.fsencode(common / "objects") + b"\n")
    (metadata / "HEAD").write_text(args.parent + "\n")
    if destination != "HEAD":
        git("update-ref", destination, args.parent, directory=metadata, worktree=directory)
        git("symbolic-ref", "HEAD", destination, directory=metadata, worktree=directory)
    shutil.copyfile(common / "config", metadata / "config")
    worktree_config = repository_path("--absolute-git-dir") / "config.worktree"
    if worktree_config.exists():
        shutil.copyfile(worktree_config, metadata / "config.worktree")
    git("read-tree", "--reset", "-u", args.tree, directory=metadata, worktree=directory)
    configure_hooks(common, metadata)
    return metadata


def checked_commit(args, destination):
    checkout = destination.checkout
    if selection_tree(args.parent, args.paths, checkout.parent / "selection") != args.tree:
        raise ValueError("The working files differ from the approved tree.")
    metadata = hook_checkout(args, checkout, destination.ref)
    location = dict(directory=metadata, worktree=checkout)
    git("commit", "-q", *message_options(args.messages), **location)
    candidate = revision("HEAD", **location)
    actual = git("show", "-s", "--format=%P %T", candidate, **location).decode().split()
    if actual != [args.parent, args.tree]:
        raise ValueError("A hook changed the approved parent or tree.")
    if git("write-tree", **location).decode().strip() != args.tree:
        raise ValueError("A hook changed the approved index.")
    git("diff-files", "--quiet", **location)
    content = git("cat-file", "commit", candidate, **location)
    if git("hash-object", "-w", "-t", "commit", "--stdin", data=content).decode().strip() != candidate:
        raise ValueError("The stored commit differs from the checked commit.")
    return candidate


def sibling_changes(parent, index, paths):
    exclusions = [f":(exclude,literal){path}" for path in paths]
    options = ["--binary", "--no-renames", "--no-ext-diff", "--no-textconv"]
    staged = git("diff", "--cached", *options, parent, index=index)
    working = subprocess.check_output(
        ["git", "diff", *options, "--", *exclusions],
        env={**os.environ, "GIT_INDEX_FILE": str(index)},
    )
    return staged, working


def prepare_selection(args, destination):
    shared = destination.shared
    validate_selection(args.parent, args.paths, shared)
    before = sibling_changes(args.parent, shared, args.paths)
    candidate = checked_commit(args, destination)
    pending = destination.checkout.parent / "pending"
    shutil.copyfile(shared, pending)
    git("restore", "--staged", "--source", args.tree, "--", *args.paths, index=pending)
    if sibling_changes(candidate, pending, args.paths) != before:
        raise ValueError("Another staged selection or working copy changed.")
    return candidate, pending.read_bytes()


@dataclass(frozen=True)
class Destination:
    ref: str
    shared: Path
    checkout: Path

    def update(self, target, expected, reason):
        if self.ref == "HEAD" and head_destination() != self.ref:
            raise ValueError("HEAD switched branches. Inspect the detached commit before retrying.")
        git("update-ref", "--no-deref", "-m", reason, self.ref, target, expected,
            directory=self.shared.parent, worktree=self.checkout, index=self.checkout / ".git/index")

    def verify(self, args, expected):
        if selection_tree(args.parent, args.paths, self.checkout.parent / "recheck") != args.tree:
            raise ValueError("The selected files changed while Git ran checks.")
        if head_destination() != self.ref or revision("HEAD") != expected:
            raise ValueError("HEAD changed. Inspect the selection again.")


def owns_lock(stream):
    try:
        return os.path.samestat(os.lstat(stream.name), os.fstat(stream.fileno()))
    except FileNotFoundError:
        return False


def install_index(destination, stream, candidate, args):
    try:
        destination.verify(args, candidate)
        if not owns_lock(stream):
            raise ValueError("The index lock changed while updating HEAD.")
        Path(stream.name).replace(destination.shared)
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        try:
            destination.update(args.parent, candidate, "Restore HEAD after index failure")
        except (OSError, ValueError, subprocess.CalledProcessError) as failure:
            raise ValueError(
                f"Index installation failed after publishing {candidate}. Inspect HEAD before retrying."
            ) from failure
        raise ValueError(f"Index installation failed. Restored {destination.ref} to {args.parent}. {error}") from error


def commit(args, shared):
    lock = shared.with_name("index.lock")
    with tempfile.TemporaryDirectory() as directory, lock.open("xb") as stream:
        try:
            original = shared.read_bytes()
            destination = Destination(head_destination(), shared, Path(directory) / "review")
            candidate, updated = prepare_selection(args, destination)
            stream.write(updated)
            stream.flush()
            destination.verify(args, args.parent)
            if shared.read_bytes() != original or not owns_lock(stream):
                raise ValueError("The shared index or its lock changed during checks.")
            destination.update(candidate, args.parent, f"commit: {args.messages[0]}")
            install_index(destination, stream, candidate, args)
        finally:
            if owns_lock(stream):
                lock.unlink()
    print(candidate)


def main() -> int:
    if sys.argv[1:] == ["--help"]:
        print_help()
        return 0
    args = arguments()
    try:
        if git("rev-parse", "--show-prefix").strip() or "GIT_INDEX_FILE" in os.environ:
            raise ValueError("Run from the worktree root with its default index.")
        shared = Path(os.fsdecode(git("rev-parse", "--absolute-git-dir").rstrip(b"\n"))) / "index"
        if args.action == "inspect":
            inspect(args.paths, shared)
        else:
            commit(args, shared)
    except (OSError, ValueError, subprocess.CalledProcessError, GUARD["Blocked"]) as error:
        print(error, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""Extracts the source trees a dependency tool runs over."""

import re
import stat
import tarfile
import tempfile
from contextlib import contextmanager
from pathlib import Path

from checkout.checkout_sources import is_safe_source
from quality_metrics.tools import ToolError, run_command, run_tool
from quality_metrics.touched import FULL_COMMIT_ID
from checkout.reserved_checkout import WorktreeQueued, provisioned_dependency, reserved_checkout

# The node tools `install.sh` installs into a gitignored folder
# beside this package, which no export or fresh worktree holds.
NODE_MODULES_DIR = Path(__file__).resolve().parent / "node_tools" / "node_modules"

# `git status` given no path reports the whole tree.
WHOLE_CHECKOUT = ()
DEPENDENCY_DIRECTORY = "node_modules"


def _has_provisioned_packages(repo_dir):
    repo = Path(repo_dir).resolve()
    if repo.parent.name != ".worktrees" or not (repo / DEPENDENCY_DIRECTORY).is_symlink():
        return False
    return provisioned_dependency(repo, DEPENDENCY_DIRECTORY) is not None


@contextmanager
def head_tree(repo_dir, head_ref):
    """With a head ref, its tree, not the working tree.

    An uncommitted edit to any file must not change what
    the range is judged on.
    """
    if not head_ref:
        yield Path(repo_dir)
        return
    with tempfile.TemporaryDirectory() as head_dir:
        extract_tree_at(repo_dir, head_ref, Path(head_dir))
        yield Path(head_dir)


def is_clean_checkout_of(repo_dir, head_ref, paths, *, allow_provisioned_packages=False):
    """Whether the checkout sits on the head ref's commit with
    no uncommitted edit to any of the paths, so it holds the
    same files an export of the ref would."""
    is_clean = _pinned_checkout_is_clean(
        repo_dir, head_ref, paths, allow_provisioned_packages=allow_provisioned_packages,
    )
    if is_clean is not None:
        return is_clean
    checkout_sha = _commit_sha(repo_dir=repo_dir, ref="HEAD")
    if checkout_sha is None:
        return False
    if head_ref != checkout_sha and _commit_sha(repo_dir=repo_dir, ref=head_ref) != checkout_sha:
        return False
    status = run_command(["git", "-C", str(repo_dir), "status", "--porcelain", "--", *paths])
    return status.returncode == 0 and not status.stdout.strip()


def _commit_sha(*, repo_dir, ref) -> str | None:
    commit = run_command(["git", "-C", str(repo_dir), "rev-parse", "--verify", f"{ref}^{{commit}}"])
    return commit.stdout.strip() if commit.returncode == 0 else None


def _pinned_checkout_is_clean(repo_dir, head_ref, paths, *, allow_provisioned_packages) -> bool | None:
    if not head_ref or not FULL_COMMIT_ID.fullmatch(head_ref):
        return None
    status = run_command([
        "git", "-C", str(repo_dir), "status", "--porcelain=v2", "--branch",
        "--no-ahead-behind", "-z", "--", *paths,
    ])
    oid_header = f"# branch.oid {head_ref}\x00"
    if status.returncode != 0 or not status.stdout.startswith(oid_header):
        return None
    remaining_status = status.stdout.removeprefix(oid_header)
    clean_status = (
        r"# branch\.head (?:\(detached\)|[^\x00-\x20\x7f]+)\x00"
        r"(?:# branch\.upstream [^\x00-\x20\x7f]+\x00"
        r"(?:# branch\.ab (?:\+[0-9]+ -[0-9]+|\+\? -\?)\x00)?)?"
        r"(?:# stash [1-9][0-9]*\x00)?"
    )
    untracked_packages = f"? {DEPENDENCY_DIRECTORY}\x00"
    if re.fullmatch(clean_status, remaining_status):
        return True
    has_only_packages = re.fullmatch(clean_status + re.escape(untracked_packages), remaining_status)
    return allow_provisioned_packages and has_only_packages is not None and _has_provisioned_packages(repo_dir)


@contextmanager
def clean_checkout_of(repo_dir, head_ref):
    if not head_ref or is_clean_checkout_of(repo_dir, head_ref, WHOLE_CHECKOUT):
        yield Path(repo_dir)
        return
    revision = _commit_sha(repo_dir=repo_dir, ref=head_ref)
    if not revision:
        raise ToolError(f"Cannot resolve {head_ref} in {repo_dir}")
    try:
        required = [DEPENDENCY_DIRECTORY] if _has_provisioned_packages(repo_dir) else []
        with reserved_checkout(repo_dir, revision, "metrics", required=required) as worktree:
            with _installed_tools(repo_dir, worktree):
                yield worktree
    except WorktreeQueued:
        raise
    except (OSError, ToolError) as error:
        changes = run_command(["git", "-C", str(repo_dir), "diff", "--name-only", revision, "--"])
        raise ToolError(f"Cannot measure {head_ref} in {repo_dir}: {error}\n{changes.stdout.strip()}") from error


def _inventory(path):
    root = path.lstat()
    if not stat.S_ISDIR(root.st_mode):
        raise ToolError(f"Installed tools require a directory at {path}")
    entries = {path: root}
    for child in path.iterdir():
        details = child.lstat()
        if stat.S_ISDIR(details.st_mode):
            entries.update(_inventory(child))
        elif stat.S_ISREG(details.st_mode) or stat.S_ISLNK(details.st_mode):
            entries[child] = details
        else:
            raise ToolError(f"Cannot verify installed tool {child}")
    return entries


def _remove_copy(destination, original):
    current = _inventory(destination)
    if original.keys() != current.keys():
        raise ToolError(f"Installed files changed under {destination}")
    for path, saved in original.items():
        if saved.st_ino != current[path].st_ino or saved.st_ctime_ns != current[path].st_ctime_ns:
            raise ToolError(f"Installed tool changed at {path}")
    for path, details in reversed(original.items()):
        if stat.S_ISDIR(details.st_mode):
            path.rmdir()
        else:
            path.unlink()


@contextmanager
def _installed_tools(repo_dir, worktree):
    installed = Path(NODE_MODULES_DIR)
    repo = Path(repo_dir).resolve()
    is_missing = not installed.exists() and not installed.is_symlink()
    if is_missing or not installed.is_relative_to(repo):
        yield
        return
    if not is_safe_source(repo, installed) or not installed.is_dir():
        raise ToolError(f"Installed tools in {installed} must stay within {repo}")
    installed = installed.resolve()
    destination = worktree / installed.relative_to(repo)
    if destination.is_symlink() or destination.exists() or destination.resolve() != destination:
        raise ToolError(f"Installed tools require a vacant path at {destination}")
    destination.parent.mkdir(parents=True, exist_ok=True)
    run_tool(["cp", "-Rp", str(installed), str(destination)])
    inventory = _inventory(destination)
    try:
        if not is_safe_source(worktree, destination):
            raise ToolError(f"Copied tools in {destination} must stay within {worktree}")
        yield
    finally:
        if destination.resolve() != destination:
            raise ToolError(f"Installed tools require a direct path at {destination}")
        _remove_copy(destination, inventory)


def extract_tree_at(repo_dir, ref, destination):
    archive = destination / "tree.tar"
    run_tool(["git", "-C", str(repo_dir), "archive", "--format=tar", "-o", str(archive), ref])
    with tarfile.open(archive) as tree:
        tree.extractall(destination, filter="data")
    archive.unlink()

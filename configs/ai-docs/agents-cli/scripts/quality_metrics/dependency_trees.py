"""Extracts the source trees a dependency tool runs over."""

import re
import shutil
import sys
import tarfile
import tempfile
from contextlib import contextmanager
from pathlib import Path

from quality_metrics.tools import run_command, run_tool
from quality_metrics.touched import FULL_COMMIT_ID

# The node tools `install.sh` installs into a gitignored folder
# beside this package, which no export or fresh worktree holds.
NODE_MODULES_DIR = Path(__file__).resolve().parent / "node_tools" / "node_modules"

# `git status` given no path reports the whole tree.
WHOLE_CHECKOUT = ()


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


def is_clean_checkout_of(repo_dir, head_ref, paths):
    """Whether the checkout sits on the head ref's commit with
    no uncommitted edit to any of the paths, so it holds the
    same files an export of the ref would."""
    is_clean = _pinned_checkout_is_clean(repo_dir, head_ref, paths)
    if is_clean is not None:
        return is_clean
    checkout_commit = run_command(["git", "-C", str(repo_dir), "rev-parse", "--verify", "HEAD^{commit}"])
    if checkout_commit.returncode != 0:
        return False
    checkout_sha = checkout_commit.stdout.strip()
    if head_ref != checkout_sha:
        head_commit = run_command(["git", "-C", str(repo_dir), "rev-parse", "--verify", f"{head_ref}^{{commit}}"])
        if head_commit.returncode != 0 or head_commit.stdout.strip() != checkout_sha:
            return False
    status = run_command(["git", "-C", str(repo_dir), "status", "--porcelain", "--", *paths])
    return status.returncode == 0 and not status.stdout.strip()


def _pinned_checkout_is_clean(repo_dir, head_ref, paths) -> bool | None:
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
    return re.fullmatch(clean_status, remaining_status) is not None


@contextmanager
def clean_checkout_of(repo_dir, head_ref):
    """A checkout holding exactly the head ref's commit and
    nothing uncommitted: `repo_dir` itself when it already is
    one, else a temp worktree at that commit, removed once the
    block ends.

    The worktree gets a copy of the checkout's installed node
    tools. With no head ref, or when no worktree can be made,
    it is `repo_dir`, measured as before.
    """
    if not head_ref or is_clean_checkout_of(repo_dir, head_ref, WHOLE_CHECKOUT):
        yield Path(repo_dir)
        return
    parent = Path(tempfile.mkdtemp(prefix="quality-metrics-head-"))
    worktree = parent / "checkout"
    if not add_detached_worktree(repo_dir, head_ref, worktree):
        shutil.rmtree(parent, ignore_errors=True)
        yield Path(repo_dir)
        return
    copied_node_tools = None
    try:
        copied_node_tools = _copy_installed_node_tools(repo_dir, worktree)
        yield worktree
    finally:
        _remove_worktree(repo_dir, worktree, parent, copied_node_tools)


def add_detached_worktree(repo_dir, head_ref, worktree):
    """Whether a detached worktree of the head ref's commit was
    made at `worktree`."""
    commit = run_command(["git", "-C", str(repo_dir), "rev-parse", "--verify", f"{head_ref}^{{commit}}"])
    if commit.returncode != 0:
        return False
    added = run_command([
        "git", "-C", str(repo_dir), "worktree", "add", "--quiet", "--detach",
        str(worktree), commit.stdout.strip(),
    ])
    return added.returncode == 0


def _copy_installed_node_tools(repo_dir, worktree):
    """Copy the checkout's node_modules into the same place in
    the worktree and return the copy's path; None when the
    checkout has none, or keeps it outside the repo.

    A symlink would not do: the ignore rule ends in `/`, so it
    matches only a real directory, and a link shows untracked.
    `cp -Rp` reads the same on BSD and GNU cp.
    """
    installed = Path(NODE_MODULES_DIR).resolve()
    try:
        relative = installed.relative_to(Path(repo_dir).resolve())
    except ValueError:
        return None
    if not installed.is_dir():
        return None
    destination = worktree / relative
    destination.parent.mkdir(parents=True, exist_ok=True)
    run_tool(["cp", "-Rp", str(installed), str(destination)])
    return destination


def _remove_worktree(repo_dir, worktree, parent, copied_node_tools):
    """Remove the worktree without --force, which would also
    discard a file a tool left behind.

    - When git refuses, delete the node_modules copy, then try
      again.
    - A second refusal leaves the worktree in place and names
      it on stderr.
    """
    remove = ["git", "-C", str(repo_dir), "worktree", "remove", str(worktree)]
    removed = run_command(remove)
    if removed.returncode != 0 and copied_node_tools:
        shutil.rmtree(copied_node_tools, ignore_errors=True)
        removed = run_command(remove)
    if removed.returncode != 0:
        print(
            f"measure-quality-metrics: left the worktree {worktree} in place: {removed.stderr.strip()}",
            file=sys.stderr,
        )
        return
    shutil.rmtree(parent, ignore_errors=True)


def extract_tree_at(repo_dir, ref, destination):
    archive = destination / "tree.tar"
    run_tool(["git", "-C", str(repo_dir), "archive", "--format=tar", "-o", str(archive), ref])
    with tarfile.open(archive) as tree:
        tree.extractall(destination, filter="data")
    archive.unlink()

import json
import os
import subprocess
import sys
from contextlib import contextmanager
from pathlib import Path
from uuid import uuid4

from quality_metrics.tools import ToolError, run_tool


SCRIPTS = Path(__file__).resolve().parent
if SCRIPTS.name == "mutants":
    SCRIPTS = SCRIPTS.parent
LIFECYCLE = SCRIPTS.parent / "skills/git-worktrees/scripts/worktree-lifecycle.py"
DELEGATION = ("HARNESS_WORKTREE_RUN", "HARNESS_WORKTREE_ITEM", "HARNESS_WORKTREE_SLOT")


class WorktreeQueued(ToolError):
    pass


@contextmanager
def _without_delegation():
    held = {name: os.environ.pop(name) for name in DELEGATION if name in os.environ}
    try:
        yield
    finally:
        os.environ.update(held)


def _lifecycle(repo, action, *arguments):
    result = subprocess.run(
        [sys.executable, LIFECYCLE, action, *arguments],
        cwd=repo, capture_output=True, text=True,
    )
    try:
        reply = json.loads(result.stdout)
    except ValueError as error:
        raise ToolError(f"Worktree {action} failed in {repo}: {result.stderr.strip()}") from error
    if reply["status"] == "queued":
        raise WorktreeQueued(f"Worktree {action} queued in {repo}")
    if result.returncode:
        reason = reply.get("reason", reply["status"])
        raise ToolError(f"Worktree {action} held at {reply.get('path', repo)}: {reason}")
    return reply


def provisioned_dependency(repo, name):
    from worktree_capacity import checkout_owner

    try:
        checkout = repo.resolve(strict=True)
        run, item, slot = checkout_owner(checkout)
        tip = run_tool(["git", "rev-parse", "HEAD"], cwd=checkout).strip()
        saved = _lifecycle(
            checkout, "inspect", "--run", run, "--item", item, "--slot", slot, "--expected-tip", tip,
        )
    except (OSError, ValueError, subprocess.CalledProcessError, ToolError):
        return None
    if saved["path"] != str(checkout) or name not in saved["dependencies"]:
        return None
    return checkout.parent.parent / name


def _reservation(repo, item):
    run, owner, slot = (os.environ.get(name) for name in DELEGATION)
    if any(value is not None for value in (run, owner, slot)):
        if not all((run, owner, slot)):
            raise ToolError(f"Incomplete worktree delegation for {repo}")
        arguments = ["--run", run, "--item", owner, "--slot", slot]
        _lifecycle(repo, "reconcile", *arguments, "--reuse")
        return arguments, ["--reuse"]
    owner_args = ["--run", uuid4().hex, "--item", item]
    slot, = _lifecycle(repo, "reserve", *owner_args, "--helpers", "0")["slots"]
    return [*owner_args, "--slot", slot], []


@contextmanager
def reserved_checkout(repo, revision, item, *, required=()):
    repo = Path(repo).resolve()
    requirements = [argument for name in required for argument in ("--require", name)]
    owner, reuse = _reservation(repo, item)
    try:
        created = _lifecycle(repo, "create", *owner, "--base", revision, "--detach", *requirements)
    except ToolError:
        if not reuse:
            _lifecycle(repo, "reconcile", *owner)
        raise
    checkout = Path(created["path"])
    try:
        with _without_delegation():
            yield checkout
    finally:
        _lifecycle(repo, "cleanup", *owner, "--accepted-tip", revision, "--stopped", *reuse)

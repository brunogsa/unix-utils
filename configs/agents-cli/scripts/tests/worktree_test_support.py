import json
import subprocess
import sys
from pathlib import Path


SCRIPTS = Path(__file__).resolve().parents[1]
if SCRIPTS.name == "mutants":
    SCRIPTS = SCRIPTS.parent
LIFECYCLE = SCRIPTS.parent / "skills/git-worktrees/scripts/worktree-lifecycle.py"
CAPACITY = 64


def lifecycle(repo, action, item, *arguments):
    result = subprocess.run(
        [sys.executable, LIFECYCLE, action, "--run", "autumn", "--item", item, *arguments],
        cwd=repo, text=True, capture_output=True, check=True, timeout=30,
    )
    return json.loads(result.stdout)


def reserve(repo, item, count=1):
    return lifecycle(repo, "reserve", item, "--helpers", str(count - 1))


def reserve_last_slot(repo):
    assert reserve(repo, "batch", CAPACITY - 1)["status"] == "reserved"
    slot, = reserve(repo, "verification")["slots"]
    return {
        "HARNESS_WORKTREE_RUN": "autumn",
        "HARNESS_WORKTREE_ITEM": "verification",
        "HARNESS_WORKTREE_SLOT": slot,
    }


def assert_slot_reusable(repo, delegation):
    slot = delegation["HARNESS_WORKTREE_SLOT"]
    assert reserve(repo, "verification")["slots"] == [slot]
    assert reserve(repo, "waiter")["status"] == "queued"
    result = lifecycle(repo, "reconcile", "verification", "--slot", slot, "--reuse")
    assert result["status"] == "vacant"


def track_instructions(repo):
    (repo / "AGENTS.md").write_text("Keep the invoice totals precise.\n")
    (repo / "CLAUDE.md").symlink_to("AGENTS.md")

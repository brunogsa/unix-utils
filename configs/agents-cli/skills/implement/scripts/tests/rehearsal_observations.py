import runpy
import shutil
from pathlib import Path


TESTS = Path(__file__).resolve().parent
CHECKS = runpy.run_path(str(TESTS / "check-worktree-rehearsal.test.py"))


def pinned_checkout(root):
    repo = root / "candidate"
    CHECKS["seed_checkout"](repo)
    git = CHECKS["git"]
    for source in (repo / CHECKS["ROOT"]).rglob("*"):
        if source.is_file():
            shutil.copyfile(TESTS.parents[5] / source.relative_to(repo), source)
    git("add", CHECKS["ROOT"], repo=repo)
    git("commit", "-qm", "Pin candidate instructions and executable helpers", repo=repo)
    git("update-ref", "refs/remotes/origin/draft-4", "HEAD", repo=repo)
    return repo


def reserve_output(*, output, run, checkout, commit):
    return None


def record_observation(*, output, run, checkout, commit, scenario, observed):
    return None

import json
import re
import runpy
import shutil
from pathlib import Path

from rehearsal_delivery import git_read, require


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
    require(condition=re.fullmatch("[A-Za-z0-9_-]+", run), rule="Expected a private run name")
    require(condition=re.fullmatch("[0-9a-f]{40}", commit), rule="Expected a full revision")
    destination = Path(output)
    source = Path(checkout)
    require(condition=source.is_absolute() and destination.is_absolute(), rule="Expected absolute rehearsal paths")
    require(condition=destination.name not in {"", ".", ".."}, rule="Expected a new output directory")
    fresh = destination.parent.resolve(strict=True) / destination.name
    require(condition=not fresh.is_relative_to(source.resolve(strict=True)), rule="Output must be outside the candidate")
    require(condition=git_read(source, "rev-parse", "--show-toplevel") == str(source.resolve()), rule="Expected checkout root")
    require(condition=git_read(source, "rev-parse", "HEAD") == commit, rule="Candidate revision changed")
    require(condition=not git_read(source, "status", "--porcelain"), rule="Candidate must be clean")
    fresh.mkdir(mode=0o700)


def record_observation(*, output, scenario, observed, **identity):
    require(condition=re.fullmatch("[A-Za-z0-9_-]+", scenario), rule="Expected a scenario name")
    envelope = {**identity, "observed": observed}
    with (Path(output) / f"{scenario}.json").open("x") as artifact:
        json.dump(envelope, artifact, allow_nan=False)

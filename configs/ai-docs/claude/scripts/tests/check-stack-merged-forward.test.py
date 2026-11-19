"""Blackbox CLI tests for check-stack-merged-forward.py.

The script walks a stacked PR down to its open child PRs and
reports, per parent -> child pair, whether the parent branch
is merged into the child branch, or how many of the parent's
commits the child is missing.

Fixtures: each test builds a throwaway origin repo and a clone
under tmp_path, and puts a fake `gh` first on PATH that answers
from a stack table. The live repo, the user's git config and
GitHub are never touched.

Usage:
  ./run-tests.py <this file>
"""

import json
import os
import subprocess
import sys
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "check-stack-merged-forward.py"

# Isolated identity and no global/system config, so a fixture
# never depends on the machine's real git settings.
GIT_ENV = {
    **os.environ,
    "GIT_CONFIG_GLOBAL": os.devnull,
    "GIT_CONFIG_NOSYSTEM": "1",
    "GIT_AUTHOR_NAME": "Test",
    "GIT_AUTHOR_EMAIL": "test@example.com",
    "GIT_COMMITTER_NAME": "Test",
    "GIT_COMMITTER_EMAIL": "test@example.com",
}

ROOT_PR = 41
ROOT_HEAD = "feat/cart/pr1"
MIDDLE_HEAD = "feat/cart/pr2"
LEAF_HEAD = "feat/cart/pr3"

# Each PR's head, and the open PRs whose base is that head.
STACK = {
    "heads": {str(ROOT_PR): ROOT_HEAD, "42": MIDDLE_HEAD, "43": LEAF_HEAD},
    "children": {
        ROOT_HEAD: [{"number": 42, "headRefName": MIDDLE_HEAD}],
        MIDDLE_HEAD: [{"number": 43, "headRefName": LEAF_HEAD}],
        LEAF_HEAD: [],
    },
}

# Answers `gh pr view <n> --json headRefName` and
# `gh pr list --base <head> ...` from stack.json beside it, or
# fails every call when gh-fails exists beside it.
FAKE_GH = """\
import json
import sys
from pathlib import Path

here = Path(__file__).resolve().parent
if (here / "gh-fails").exists():
    print("HTTP 502: Bad Gateway (https://api.github.com/graphql)", file=sys.stderr)
    sys.exit(1)
stack = json.loads((here / "stack.json").read_text())
arguments = sys.argv[1:]
if arguments[:2] == ["pr", "view"]:
    print(json.dumps({"headRefName": stack["heads"][arguments[2]]}))
elif arguments[:2] == ["pr", "list"]:
    base = arguments[arguments.index("--base") + 1]
    print(json.dumps(stack["children"].get(base, [])))
else:
    print(f"fake gh: unexpected arguments {arguments}", file=sys.stderr)
    sys.exit(1)
"""


def _git(repo, *args):
    subprocess.run(
        ["git", "-C", str(repo), *args],
        check=True,
        capture_output=True,
        text=True,
        env=GIT_ENV,
    )


def _add_change(repo, message):
    _git(repo, "commit", "-q", "--allow-empty", "-m", message)


def _clone_of_stack_missing_two_middle_changes(tmp_path):
    """Clone of an origin where pr1 is merged into pr2, but pr2
    gained two changes after pr3 branched off it."""
    origin = tmp_path / "origin.git"
    seed = tmp_path / "seed"
    clone = tmp_path / "clone"
    subprocess.run(
        ["git", "init", "-q", "--bare", "--initial-branch=main", str(origin)],
        check=True, capture_output=True, env=GIT_ENV,
    )
    subprocess.run(
        ["git", "init", "-q", "--initial-branch=main", str(seed)],
        check=True, capture_output=True, env=GIT_ENV,
    )
    _add_change(seed, "base")
    _git(seed, "checkout", "-q", "-b", ROOT_HEAD)
    _add_change(seed, "add the cart total")
    _git(seed, "checkout", "-q", "-b", MIDDLE_HEAD)
    _add_change(seed, "add the cart discount")
    _git(seed, "checkout", "-q", "-b", LEAF_HEAD)
    _add_change(seed, "add the cart checkout")
    _git(seed, "checkout", "-q", MIDDLE_HEAD)
    _add_change(seed, "fix the discount rounding from review")
    _add_change(seed, "rename the discount field from review")
    _git(seed, "push", "-q", str(origin), "main", ROOT_HEAD, MIDDLE_HEAD, LEAF_HEAD)
    subprocess.run(
        ["git", "clone", "-q", str(origin), str(clone)],
        check=True, capture_output=True, env=GIT_ENV,
    )
    return clone


def _fake_gh_bin(tmp_path, gh_fails=False):
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    gh = bin_dir / "gh"
    gh.write_text(f"#!{sys.executable}\n{FAKE_GH}")
    gh.chmod(0o755)
    (bin_dir / "stack.json").write_text(json.dumps(STACK))
    if gh_fails:
        (bin_dir / "gh-fails").write_text("")
    return bin_dir


def _run(cwd, bin_dir, *args):
    env = {**GIT_ENV, "PATH": f"{bin_dir}{os.pathsep}{os.environ['PATH']}"}
    return subprocess.run(
        [sys.executable, str(SCRIPT), *args],
        cwd=cwd,
        capture_output=True,
        text=True,
        env=env,
    )


def test_unmerged_pair_in_a_two_level_stack_fails_with_its_missing_commit_count(tmp_path):
    clone = _clone_of_stack_missing_two_middle_changes(tmp_path)
    bin_dir = _fake_gh_bin(tmp_path)

    result = _run(clone, bin_dir, str(ROOT_PR), "--repo", "acme/shop")

    assert result.returncode == 1, result.stderr
    assert result.stdout.splitlines() == [
        f"{ROOT_HEAD} -> {MIDDLE_HEAD}: merged",
        f"{MIDDLE_HEAD} -> {LEAF_HEAD}: NOT merged (2 commits)",
    ]


def test_github_lookup_failure_never_reads_as_merged(tmp_path):
    clone = _clone_of_stack_missing_two_middle_changes(tmp_path)
    bin_dir = _fake_gh_bin(tmp_path, gh_fails=True)

    result = _run(clone, bin_dir, str(ROOT_PR), "--repo", "acme/shop")

    assert result.returncode == 2
    assert "merged" not in result.stdout
    assert "502" in result.stderr

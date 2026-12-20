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

import importlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
run_python_cli = importlib.import_module("python_cli").run_python_cli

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

here = Path(sys.argv[0]).parent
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
        ["git", "-c", "maintenance.auto=false", "-C", str(repo), *args],
        check=True,
        capture_output=True,
        text=True,
        env=GIT_ENV,
    )


def _add_change(repo, message):
    _git(repo, "commit", "-q", "--allow-empty", "-m", message)


def _publish_seed(tmp_path, build_seed):
    """Origin holding every branch build_seed made
    in a seed repo whose main already has one change."""
    origin = tmp_path / "origin.git"
    seed = tmp_path / "seed"
    subprocess.run(
        ["git", "init", "-q", "--template=", "--bare", "--initial-branch=main", str(origin)],
        check=True, capture_output=True, env=GIT_ENV,
    )
    subprocess.run(
        ["git", "init", "-q", "--template=", "--initial-branch=main", str(seed)],
        check=True, capture_output=True, env=GIT_ENV,
    )
    _add_change(seed, "base")
    build_seed(seed)
    _git(seed, "push", "-q", str(origin), "--all")
    return origin


def _clone_origin(tmp_path, origin):
    clone = tmp_path / "clone"
    subprocess.run(
        ["git", "clone", "-q", "--template=", str(origin), str(clone)],
        check=True, capture_output=True, env=GIT_ENV,
    )
    return clone


def _clone_of_published_seed(tmp_path, build_seed):
    return _clone_origin(tmp_path, _publish_seed(tmp_path, build_seed))


def _branch_the_three_level_cart_stack(seed):
    _git(seed, "checkout", "-q", "-b", ROOT_HEAD)
    _add_change(seed, "add the cart total")
    _git(seed, "checkout", "-q", "-b", MIDDLE_HEAD)
    _add_change(seed, "add the cart discount")
    _git(seed, "checkout", "-q", "-b", LEAF_HEAD)
    _add_change(seed, "add the cart checkout")


@pytest.fixture(scope="module")
def origin_missing_two_middle_changes(tmp_path_factory):
    """Origin where pr1 is merged into pr2, but pr2
    gained two changes after pr3 branched off it."""

    def build(seed):
        _branch_the_three_level_cart_stack(seed)
        _git(seed, "checkout", "-q", MIDDLE_HEAD)
        _add_change(seed, "fix the discount rounding from review")
        _add_change(seed, "rename the discount field from review")

    return _publish_seed(tmp_path_factory.mktemp("missing-two-middle-changes"), build)


@pytest.fixture(scope="module")
def clone_missing_two_middle_template(tmp_path_factory, origin_missing_two_middle_changes):
    return _clone_origin(tmp_path_factory.mktemp("missing-two-middle-clone"), origin_missing_two_middle_changes)


@pytest.fixture
def clone_missing_two_middle_changes(tmp_path, clone_missing_two_middle_template):
    return Path(shutil.copytree(clone_missing_two_middle_template, tmp_path / "clone"))


def _clone_of_stack_missing_one_root_change(tmp_path):
    """Clone of an origin where pr2 is merged into pr3, but pr1
    gained one change after pr2 branched off it."""

    def build(seed):
        _branch_the_three_level_cart_stack(seed)
        _git(seed, "checkout", "-q", ROOT_HEAD)
        _add_change(seed, "fix the cart total rounding from review")

    return _clone_of_published_seed(tmp_path, build)


@pytest.fixture(scope="module")
def fully_merged_origin(tmp_path_factory):
    return _publish_seed(tmp_path_factory.mktemp("fully-merged-stack"), _branch_the_three_level_cart_stack)


@pytest.fixture(scope="module")
def fully_merged_clone_template(tmp_path_factory, fully_merged_origin):
    return _clone_origin(tmp_path_factory.mktemp("fully-merged-clone"), fully_merged_origin)


@pytest.fixture
def fully_merged_clone(tmp_path, fully_merged_clone_template):
    return Path(shutil.copytree(fully_merged_clone_template, tmp_path / "clone"))


@pytest.fixture(scope="module")
def fake_gh(tmp_path_factory):
    gh = tmp_path_factory.mktemp("fake-gh") / "gh"
    gh.write_text(f"#!{sys.executable}\n{FAKE_GH}")
    gh.chmod(0o555)
    return gh


@pytest.fixture(autouse=True)
def fake_gh_link(tmp_path, fake_gh):
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    (bin_dir / "gh").symlink_to(fake_gh)


def _fake_gh_bin(tmp_path, gh_fails=False, stack=STACK):
    bin_dir = tmp_path / "bin"
    (bin_dir / "stack.json").write_text(json.dumps(stack))
    if gh_fails:
        (bin_dir / "gh-fails").write_text("")
    return bin_dir


def _run(cwd, bin_dir, *args, subprocess_cli=False):
    env = {**GIT_ENV, "PATH": f"{bin_dir}{os.pathsep}{os.environ['PATH']}"}
    if not subprocess_cli:
        return run_python_cli(SCRIPT, *args, cwd=cwd, env=env)
    return subprocess.run(
        [sys.executable, str(SCRIPT), *args],
        cwd=cwd,
        capture_output=True,
        text=True,
        env=env,
    )


def test_unmerged_pair_in_a_two_level_stack_fails_with_its_missing_commit_count(tmp_path, clone_missing_two_middle_changes):
    clone = clone_missing_two_middle_changes
    bin_dir = _fake_gh_bin(tmp_path)

    result = _run(clone, bin_dir, str(ROOT_PR), "--repo", "acme/shop", subprocess_cli=True)

    assert result.returncode == 1, result.stderr
    assert result.stdout.splitlines() == [
        f"{ROOT_HEAD} -> {MIDDLE_HEAD}: merged",
        f"{MIDDLE_HEAD} -> {LEAF_HEAD}: NOT merged (2 commits)",
    ]


def test_every_pair_merged_passes(tmp_path, fully_merged_clone):
    clone = fully_merged_clone
    bin_dir = _fake_gh_bin(tmp_path)

    result = _run(clone, bin_dir, str(ROOT_PR))

    assert result.returncode == 0, result.stderr
    assert result.stdout.splitlines() == [
        f"{ROOT_HEAD} -> {MIDDLE_HEAD}: merged",
        f"{MIDDLE_HEAD} -> {LEAF_HEAD}: merged",
    ]


def test_pr_with_no_open_child_prs_passes_and_says_so(tmp_path, clone_missing_two_middle_changes):
    clone = clone_missing_two_middle_changes
    bin_dir = _fake_gh_bin(tmp_path)

    result = _run(clone, bin_dir, "43")

    assert result.returncode == 0, result.stderr
    assert result.stdout.splitlines() == [f"{LEAF_HEAD}: no open child PRs"]


def test_merge_order_lists_every_child_below_an_unmerged_parent_top_of_stack_first(tmp_path):
    # pr3 already holds pr2, but merging pr1's new change into
    # pr2 makes pr2 move again, so pr3 must be merged after it.
    clone = _clone_of_stack_missing_one_root_change(tmp_path)
    bin_dir = _fake_gh_bin(tmp_path)

    result = _run(clone, bin_dir, str(ROOT_PR), "--json")

    assert result.returncode == 1, result.stderr
    assert json.loads(result.stdout)["merge_order"] == [
        {"parent": ROOT_HEAD, "child": MIDDLE_HEAD, "child_pr": 42, "missing_commits": 1},
        {"parent": MIDDLE_HEAD, "child": LEAF_HEAD, "child_pr": 43, "missing_commits": 0},
    ]


def test_merge_order_leaves_out_a_merged_pair_above_the_first_unmerged_one(tmp_path, clone_missing_two_middle_changes):
    clone = clone_missing_two_middle_changes
    bin_dir = _fake_gh_bin(tmp_path)

    result = _run(clone, bin_dir, str(ROOT_PR), "--json")

    assert result.returncode == 1, result.stderr
    assert json.loads(result.stdout)["merge_order"] == [
        {"parent": MIDDLE_HEAD, "child": LEAF_HEAD, "child_pr": 43, "missing_commits": 2},
    ]


def test_json_report_carries_every_pair_with_its_merge_status(tmp_path, clone_missing_two_middle_changes):
    clone = clone_missing_two_middle_changes
    bin_dir = _fake_gh_bin(tmp_path)

    result = _run(clone, bin_dir, str(ROOT_PR), "--json")

    assert json.loads(result.stdout)["pairs"] == [
        {"parent": ROOT_HEAD, "child": MIDDLE_HEAD, "child_pr": 42, "merged": True, "missing_commits": 0},
        {"parent": MIDDLE_HEAD, "child": LEAF_HEAD, "child_pr": 43, "merged": False, "missing_commits": 2},
    ]


def test_fully_merged_stack_has_an_empty_merge_order_and_passes(tmp_path, fully_merged_clone):
    clone = fully_merged_clone
    bin_dir = _fake_gh_bin(tmp_path)

    result = _run(clone, bin_dir, str(ROOT_PR), "--json")

    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout)["merge_order"] == []


def test_github_lookup_failure_never_reads_as_merged(tmp_path, clone_missing_two_middle_changes):
    clone = clone_missing_two_middle_changes
    bin_dir = _fake_gh_bin(tmp_path, gh_fails=True)

    result = _run(clone, bin_dir, str(ROOT_PR), "--repo", "acme/shop", subprocess_cli=True)

    assert result.returncode == 2
    assert "merged" not in result.stdout
    assert "502" in result.stderr


def test_child_branch_missing_from_origin_fails_as_a_git_error_never_as_merged(tmp_path, clone_missing_two_middle_changes):
    # The child PR's branch was deleted on origin, so the fetch
    # of it fails before any ancestry check can run.
    clone = clone_missing_two_middle_changes
    stack = {
        "heads": {str(ROOT_PR): ROOT_HEAD},
        "children": {ROOT_HEAD: [{"number": 44, "headRefName": "feat/cart/deleted"}]},
    }
    bin_dir = _fake_gh_bin(tmp_path, stack=stack)

    result = _run(clone, bin_dir, str(ROOT_PR), subprocess_cli=True)

    assert result.returncode == 2
    assert result.stdout == ""
    assert "git fetch" in result.stderr


def test_stack_deeper_than_ten_levels_fails_without_a_verdict(tmp_path):
    levels = [f"feat/tall/pr{level}" for level in range(12)]

    def build(seed):
        for branch in levels:
            _git(seed, "branch", branch)

    clone = _clone_of_published_seed(tmp_path, build)
    stack = {
        "heads": {"100": levels[0]},
        "children": {
            parent: [{"number": 101 + index, "headRefName": child}]
            for index, (parent, child) in enumerate(zip(levels, levels[1:]))
        },
    }
    bin_dir = _fake_gh_bin(tmp_path, stack=stack)

    result = _run(clone, bin_dir, "100", subprocess_cli=True)

    assert result.returncode == 2
    assert result.stdout == ""
    assert "deeper than 10 levels" in result.stderr

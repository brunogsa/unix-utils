import shlex
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

from git_guard_test_support import (
    ATTRIBUTION,
    COMMIT,
    DIFF_CHECK,
    SUBJECT,
    TRAILER,
    assert_allowed,
    assert_blocked,
    run_hook,
)
from git_guard_test_support import repo as repo
from git_guard_test_support import repo_template as repo_template


@pytest.mark.parametrize(
    "command",
    [
        pytest.param("git mv sync.py sync_orders.py", id="rename one file"),
        pytest.param("git -C /some/dir mv sync.py archive/", id="move into a folder with -C"),
        pytest.param("git mv sync.py orders.py archive/", id="move several files into a folder"),
        pytest.param("git mv -- -draft.md notes.md", id="source after -- that starts with a dash"),
    ],
)
def test_allows_renaming_or_moving_tracked_files_with_git_mv(repo_template, command):
    assert_allowed(run_hook(command, repo_template))


@pytest.mark.parametrize("option", ["-f", "--force", "-fv"])
def test_blocks_a_forced_git_mv_because_it_can_overwrite_an_existing_destination(repo_template, option):
    result = run_hook(f"git mv {option} sync.py sync_orders.py", repo_template)
    assert_blocked(result)
    assert "overwrite" in result.stderr, result.stderr


@pytest.mark.parametrize("command", ["git mv", "git mv sync.py", "git mv -- sync.py"])
def test_blocks_a_git_mv_missing_its_source_or_destination(repo_template, command):
    assert_blocked(run_hook(command, repo_template))


@pytest.mark.parametrize(
    "command",
    [
        pytest.param("git mv a.txt .git/hooks/pre-commit", id="destination plants a git hook"),
        pytest.param("git mv a.txt .GIT/x", id="upper-case .GIT reaches .git on macOS"),
        pytest.param("git mv a.txt sub/../.git/x", id="destination reaches .git through .."),
        pytest.param("git mv a.txt ./.git/config", id="destination reaches .git through ./"),
        pytest.param("git -C /some/dir mv a.txt .git/config", id="destination inside .git with -C"),
        pytest.param("git mv .git/config a.txt", id="source inside .git"),
    ],
)
def test_blocks_a_git_mv_into_or_out_of_the_git_directory_because_git_still_moves_the_file(repo_template, command):
    result = run_hook(command, repo_template)
    assert_blocked(result)
    assert "invalid path" in result.stderr, result.stderr


@pytest.mark.parametrize(
    "command",
    [
        pytest.param("git mv .gitignore .gitignore.bak", id="name starting with .git"),
        pytest.param("git mv a.txt .github/a.txt", id="folder starting with .git"),
        pytest.param("git mv notes.git.md notes.md", id="name containing .git"),
    ],
)
def test_allows_a_git_mv_whose_path_only_contains_dot_git_in_a_longer_name(repo_template, command):
    assert_allowed(run_hook(command, repo_template))


@pytest.mark.parametrize(
    "command",
    [
        pytest.param(f"git mv sync.py sync_orders.py && {COMMIT}", id="rename then commit"),
        pytest.param(f"{DIFF_CHECK} && git mv sync.py sync_orders.py && {COMMIT}", id="rename as a chain staging step"),
        pytest.param("git mv sync.py sync_orders.py; git status", id="rename then a semicolon"),
    ],
)
def test_blocks_git_mv_chained_with_another_command(repo_template, command):
    assert_blocked(run_hook(command, repo_template))


def test_allows_a_feature_push_with_a_full_oid_lease_for_the_same_destination(repo):
    oid = "ab0917cd" * 5
    refs = "refs/heads/feature-x:refs/heads/feature-x"
    assert_allowed(run_hook(f"git push --force-with-lease=refs/heads/feature-x:{oid} origin {refs}", repo))


@pytest.mark.parametrize(
    "option",
    [
        "--force-with-lease",
        "--force-with-lease=refs/heads/feature-x:",
        "--force-with-lease=refs/heads/feature-x:ab0917cd",
        "--force-with-lease=refs/heads/feature-y:" + "ab0917cd" * 5,
        "--force",
        "--force-if-includes",
    ],
)
def test_rejects_force_without_a_full_oid_lease_for_the_same_destination(repo_template, option):
    refs = "refs/heads/feature-x:refs/heads/feature-x"
    assert_blocked(run_hook(f"git push {option} origin {refs}", repo_template))


@pytest.mark.parametrize("branch", ["main", "Master"])
def test_rejects_protected_destinations_even_with_a_matching_lease(repo, branch):
    ref = f"refs/heads/{branch}"
    expected = "ab0917cd" * 5
    assert_blocked(run_hook(f"git push --force-with-lease={ref}:{expected} origin {ref}:{ref}", repo))


@pytest.mark.parametrize("depth", ["--depth=50", "--depth 50"])
def test_allows_fetching_one_review_ref_from_origin_at_a_positive_depth(repo, depth):
    assert_allowed(run_hook(f"git -C . fetch origin pull/1/head {depth}", repo))


@pytest.mark.parametrize(
    "depth",
    ["--depth=0", "--depth=-1", "--depth=1.5", "--depth=", "--depth", "--depth=1 --depth=2", "--deepen=50"],
)
def test_blocks_fetch_depth_outside_the_positive_decimal_form(repo_template, depth):
    assert_blocked(run_hook(f"git fetch origin pull/1/head {depth}", repo_template))


ISOLATED_GIT_ENV = "GIT_CONFIG_NOSYSTEM=1 GIT_CONFIG_GLOBAL=/dev/null"
GITHUB_REPO = "https://github.com/arco-cv/arco2-integrator.git"
ISOLATED_CLONE_OPTIONS = (
    "--no-checkout --template= --no-recurse-submodules "
    "-c core.hooksPath=/dev/null -c core.fsmonitor=false"
)
REVIEW_REFS = "refs/pull/2875/head:refs/pinned/head refs/heads/feat/parent:refs/pinned/base"


@pytest.mark.parametrize(
    "command",
    [
        f"git clone {GITHUB_REPO}",
        f"git clone --no-checkout {GITHUB_REPO} 'review clone'",
        f"{ISOLATED_GIT_ENV} git clone {ISOLATED_CLONE_OPTIONS} {GITHUB_REPO} /tmp/review/repo",
        f"{ISOLATED_GIT_ENV} git clone {ISOLATED_CLONE_OPTIONS} "
        f"-c 'credential.helper=!gh auth git-credential' {GITHUB_REPO} /tmp/review/repo",
    ],
    ids=["https", "explicit-directory", "isolated", "isolated-with-github-auth"],
)
def test_allows_safe_standalone_clone(repo_template, command):
    assert_allowed(run_hook(command, repo_template))


@pytest.fixture
def isolated_review(repo):
    for key, value in (
        ("core.hooksPath", "/dev/null"),
        ("core.fsmonitor", "false"),
        ("remote.origin.url", GITHUB_REPO),
    ):
        subprocess.run(["git", "-C", str(repo), "config", "--local", key, value], check=True)
    return str(repo)


def test_allows_pinning_review_refs_in_isolated_clone(repo, isolated_review):
    command = f"{ISOLATED_GIT_ENV} git -C '{isolated_review}' fetch --no-recurse-submodules origin {REVIEW_REFS}"
    assert_allowed(run_hook(command, repo))


@pytest.mark.parametrize("args", [
    "rev-parse refs/pinned/head",
    "switch -c pr-2875 refs/pinned/head",
    "diff -- ordinary-file.txt",
])
def test_allows_reading_and_checking_out_the_isolated_review(repo, isolated_review, args):
    assert_allowed(run_hook(f"{ISOLATED_GIT_ENV} git -C '{isolated_review}' {args}", repo))


@pytest.mark.parametrize(
    "command",
    [
        f"git clone --recurse-submodules {GITHUB_REPO}",
        f"git clone --template=/tmp/templates {GITHUB_REPO}",
        f"git clone -c core.hooksPath=/dev/null {GITHUB_REPO}",
        "git clone ext::helper",
        f"{ISOLATED_GIT_ENV} git clone --no-checkout {GITHUB_REPO} /tmp/review/repo",
        f"{ISOLATED_GIT_ENV} git clone {ISOLATED_CLONE_OPTIONS} "
        f"-c 'credential.helper=!other-tool' {GITHUB_REPO} /tmp/review/repo",
        f"{ISOLATED_GIT_ENV} git clone {ISOLATED_CLONE_OPTIONS} "
        "-c 'credential.helper=!gh auth git-credential' https://example.com/owner/repo /tmp/review/repo",
        f"{ISOLATED_GIT_ENV} GIT_CONFIG_COUNT=0 git clone {ISOLATED_CLONE_OPTIONS} {GITHUB_REPO} /tmp/review/repo",
        f"{ISOLATED_GIT_ENV} git clone {ISOLATED_CLONE_OPTIONS} {GITHUB_REPO} /tmp/review/repo && git status",
        f"{ISOLATED_GIT_ENV} git push origin refs/heads/fix:refs/heads/fix",
    ],
)
def test_keeps_unsafe_clone_options_and_unrelated_config_overrides_blocked(repo_template, command):
    assert_blocked(run_hook(command, repo_template))


LOCAL_CLONE_FORM = "git clone [--bare] <absolute local repo> <absolute directory>"


@pytest.fixture(scope="module")
def ab_eval_template(tmp_path_factory):
    template = tmp_path_factory.mktemp("ab-eval-template")
    fixture_repo = template / "fixture-repo"
    origin = template / "ab-eval" / "checkout-fixture" / "origin.git"
    subprocess.run(["git", "init", "-q", "--template=", str(fixture_repo)], check=True)
    subprocess.run(["git", "init", "-q", "--template=", "--bare", str(origin)], check=True)
    return template


@pytest.fixture
def ab_eval(tmp_path, ab_eval_template):
    shutil.copytree(ab_eval_template, tmp_path, dirs_exist_ok=True)
    fixture_repo = tmp_path / "fixture-repo"
    origin = tmp_path / "ab-eval" / "checkout-fixture" / "origin.git"
    return {"fixture_repo": fixture_repo, "origin": origin, "runs": origin.parent}


@pytest.mark.parametrize(
    ("options", "source", "destination"),
    [
        ("--bare", "fixture_repo", "origin-copy.git"),
        ("", "origin", "top-down-run1"),
        ("--no-checkout --no-recurse-submodules", "origin", "bottom-up-run2"),
    ],
    ids=["bare-origin-from-fixture", "run-from-origin", "run-without-checkout"],
)
def test_allows_cloning_an_existing_absolute_local_repository_into_an_absolute_directory(
    repo, ab_eval, options, source, destination
):
    command = f"git clone {options} {shlex.quote(str(ab_eval[source]))} {shlex.quote(str(ab_eval['runs'] / destination))}"

    assert_allowed(run_hook(command, repo))


@pytest.mark.parametrize(
    "arguments",
    [
        "{relative_source} {runs}/top-down-run1",
        "{origin} ab-eval/top-down-run1",
        "{origin}",
        "file://{origin} {runs}/top-down-run1",
        "ext::{origin} {runs}/top-down-run1",
        "{double_colon_source} {runs}/top-down-run1",
        "{missing_source} {runs}/top-down-run1",
        "-c core.hooksPath=/dev/null {origin} {runs}/top-down-run1",
        "--template=/tmp/templates {origin} {runs}/top-down-run1",
        "--recurse-submodules {origin} {runs}/top-down-run1",
        "--upload-pack=/tmp/evil-pack {origin} {runs}/top-down-run1",
        "-u /tmp/evil-pack {origin} {runs}/top-down-run1",
    ],
    ids=[
        "relative-source",
        "relative-destination",
        "no-destination",
        "file-url",
        "ext-transport",
        "source-path-with-double-colon",
        "source-that-does-not-exist",
        "config-override",
        "template",
        "recurse-submodules",
        "upload-pack",
        "short-upload-pack",
    ],
)
def test_blocks_local_clones_outside_the_absolute_existing_source_and_destination_form(repo, ab_eval, arguments):
    relative_source = repo / "nested-fixture"
    relative_source.mkdir()
    double_colon_source = ab_eval["runs"] / "helper::fixture"
    double_colon_source.mkdir()
    command = "git clone " + arguments.format(
        relative_source="nested-fixture",
        origin=ab_eval["origin"],
        runs=ab_eval["runs"],
        double_colon_source=double_colon_source,
        missing_source=ab_eval["runs"] / "never-created",
    )

    assert_blocked(run_hook(command, repo))


def test_clone_denial_names_the_absolute_local_repository_form(repo, ab_eval):
    result = run_hook(f"git clone {ab_eval['origin']} ab-eval/top-down-run1", repo)

    assert_blocked(result)
    assert LOCAL_CLONE_FORM in result.stderr, result.stderr


def test_blocks_pinning_review_refs_in_an_ordinary_checkout(repo):
    command = f"{ISOLATED_GIT_ENV} git -C '{repo}' fetch --no-recurse-submodules origin {REVIEW_REFS}"
    assert_blocked(run_hook(command, repo))


def test_blocks_inspecting_a_review_clone_that_does_not_exist(repo):
    command = f"{ISOLATED_GIT_ENV} git -C '{repo / 'missing'}' status"

    result = run_hook(command, repo)

    assert_blocked(result)
    assert "absolute review clone path" in result.stderr


@pytest.mark.parametrize(("arguments", "reason"), [
    ("fetch --no-recurse-submodules origin", "only the two PR review refspecs"),
    ("diff --output=review.patch", "option --output is not allowed"),
    ("branch", "limited to PR review commands"),
])
def test_blocks_isolated_review_commands_outside_the_declared_forms(repo, isolated_review, arguments, reason):
    command = f"{ISOLATED_GIT_ENV} git -C '{isolated_review}' {arguments}"

    result = run_hook(command, repo)

    assert_blocked(result)
    assert reason in result.stderr


def test_blocks_writing_a_local_branch_with_the_review_fetch(repo, isolated_review):
    refs = REVIEW_REFS.replace("refs/pinned/head", "refs/heads/main")
    command = f"{ISOLATED_GIT_ENV} git -C '{isolated_review}' fetch --no-recurse-submodules origin {refs}"
    assert_blocked(run_hook(command, repo))


@pytest.mark.parametrize("args", ["--abort", "-n HEAD~1"])
def test_allows_aborting_or_staging_one_cherry_pick_without_committing(repo, args):
    assert_allowed(run_hook(f"git cherry-pick {args}", repo))


@pytest.mark.parametrize(
    "args", ["HEAD~1", "--continue", "-n HEAD~1 HEAD~2", "-n HEAD~2..HEAD", "-n HEAD^@", "-n", "-n --allow-empty"],
)
def test_blocks_other_cherry_pick_forms(repo_template, args):
    assert_blocked(run_hook(f"git cherry-pick {args}", repo_template))


@pytest.mark.parametrize(("object_format", "oid_length"), [("sha1", 40), ("sha256", 64)])
def test_allows_pushing_a_full_commit_sha_to_one_feature_branch(tmp_path, object_format, oid_length):
    subprocess.run(["git", "init", "-q", f"--object-format={object_format}", str(tmp_path)], check=True)
    oid = ("a07eb314" * 8)[:oid_length]
    assert_allowed(run_hook(f"git push origin '{oid}^{{commit}}:refs/heads/feat/review-fix'", tmp_path))


@pytest.mark.parametrize(("object_format", "oid_length"), [("sha1", 64), ("sha256", 40)])
def test_blocks_a_source_sha_whose_length_does_not_match_the_repository(tmp_path, object_format, oid_length):
    subprocess.run(["git", "init", "-q", f"--object-format={object_format}", str(tmp_path)], check=True)
    oid = ("a07eb314" * 8)[:oid_length]
    assert_blocked(run_hook(f"git push origin '{oid}^{{commit}}:refs/heads/feat/review-fix'", tmp_path))


@pytest.mark.parametrize(
    "arguments",
    [
        pytest.param("'{commit}:refs/heads/Master'", id="protected branch"),
        pytest.param("'{commit}:refs/heads/HEAD'", id="HEAD destination"),
        pytest.param("'{commit}:refs/heads/-review-fix'", id="branch starting with a dash"),
        pytest.param("'{commit}:refs/heads/feat//review-fix'", id="invalid branch name"),
        pytest.param("'{commit}:refs/tags/review-fix'", id="tag destination"),
        pytest.param("'HEAD^{{commit}}:refs/heads/feat/review-fix'", id="moving source"),
        pytest.param("'a07eb31^{{commit}}:refs/heads/feat/review-fix'", id="abbreviated source"),
        pytest.param("{oid}:refs/heads/feat/review-fix", id="source missing commit suffix"),
        pytest.param("{commit}:refs/heads/feat/review-fix", id="unquoted commit suffix"),
        pytest.param(":refs/heads/feat/review-fix", id="branch deletion"),
        pytest.param("'+{commit}:refs/heads/feat/review-fix'", id="forced refspec"),
        pytest.param("--force-with-lease '{commit}:refs/heads/feat/review-fix'", id="force option"),
        pytest.param("-u '{commit}:refs/heads/feat/review-fix'", id="upstream option"),
        pytest.param("'{commit}:refs/heads/feat/review-fix' feat/other", id="multiple destinations"),
    ],
)
def test_blocks_pinned_pushes_outside_the_single_fast_forward_form(repo_template, arguments):
    oid = "a07eb314" * 5
    assert_blocked(run_hook("git push origin " + arguments.format(oid=oid, commit=f"{oid}^{{commit}}"), repo_template))


# Per-subcommand allowed forms


@pytest.mark.parametrize(
    "command",
    [
        f'git commit -m "{SUBJECT}" -m "Explain the change." {TRAILER}',
        f'git commit -q -m "{SUBJECT}" {TRAILER}',
        f'git commit --message "{SUBJECT}" --message="{ATTRIBUTION}"',
        "git push origin refs/heads/feature-x:refs/heads/feature-x",
        "git push -u origin refs/heads/feature-x:refs/heads/feature-x",
        "git push --set-upstream origin refs/heads/feature-x:refs/heads/feature-x",
        "git -C . push origin refs/heads/feature-x:refs/heads/feature-x",
        "git push origin refs/heads/main-v2:refs/heads/main-v2",
        "git status --short",
        "git diff --cached --name-only",
        "git log --oneline -5",
        "git show --stat HEAD",
        "git rev-list --count HEAD",
        "git symbolic-ref --quiet --short HEAD",
        "git check-ref-format refs/heads/feature-x",
        "git config get remote.origin.url",
        "git remote -v",
        "git fetch origin",
        "git ls-remote origin refs/heads/feature-x",
        "git switch -c feature-x origin/main",
        "git merge --no-edit feature-x",
        "git rebase --onto origin/main HEAD~3 feature-x",
        "git stash push -m 'Save the experiment' -- notes.txt",
        "git stash pop 'stash@{1}'",
        "git-hunk list",
        "git-hunk show abc1234",
        "git-hunk skills",
        "git-hunk --help",
        "git-hunk -h",
        "git-hunk --version",
        "git-hunk -V",
        "git reset",
        "git reset --soft HEAD~1",
        "git reset --mixed HEAD~1",
        "git reset -q -- notes.txt",
        "git reset HEAD notes.txt",
        "git clean -n",
        "git clean --dry-run",
        "git clean -nd",
        "git clean -n -x -d",
        "git clean -nX -q",
        "git checkout feature-x",
        "git checkout -b feature-x",
        "git checkout -b feature-x origin/master",
        "git checkout -- notes.txt",
        "git checkout HEAD~1 -- notes.txt",
        "git restore notes.txt",
        "git restore --staged notes.txt",
        "git restore -S notes.txt",
        "git branch",
        "git branch -a -vv",
        "git branch --show-current",
        "git branch --merged",
        "git branch --sort=-committerdate --format='%(refname:short)'",
        "git branch feature-x",
        "git branch feature-x origin/master",
        "git branch -d feature-x",
        "git branch --delete feature-x",
        "git -C /tmp/work branch -d feature-x",
        "git worktree add ../wt",
        "git worktree add -b feature-x ../wt",
        "git worktree add --detach ../wt HEAD",
        "git worktree list",
        "git worktree list --porcelain",
        "git worktree remove ../wt",
        "git worktree unlock ../wt",
        "git worktree prune",
        "git worktree prune -n -v",
        "git worktree prune --dry-run",
    ],
)
def test_allows_each_listed_form(repo_template, command):
    assert_allowed(run_hook(command, repo_template))


@pytest.mark.parametrize(
    "command",
    [
        f"git commit --amend -m x {TRAILER}",
        f"git commit -a -m x {TRAILER}",
        f"git commit --no-verify -m x {TRAILER}",
        f"git commit --allow-empty -m x {TRAILER}",
        f"git commit notes.txt -m x {TRAILER}",
        f"git commit --signoff -m x {TRAILER}",
        "git commit",
        "git push",
        "git push origin",
        "git push origin main",
        "git push origin master",
        "git push origin HEAD",
        "git push origin feature-x:main",
        "git push origin +feature-x",
        "git push origin feature-x feature-y",
        "git push upstream feature-x",
        "git push --force origin feature-x",
        "git push -f origin feature-x",
        "git push --delete origin feature-x",
        "git push --all origin",
        "git push --mirror origin",
        "git push --tags origin feature-x",
        "git push --no-verify origin feature-x",
        "git push --atomic origin feature-x",
        "git push -o ci.skip origin feature-x",
        "git push --push-option=ci.skip origin feature-x",
        "git push --repo=origin feature-x",
        "git push --receive-pack=/tmp/hook origin feature-x",
        "git push origin --delete master",
        "git push origin :master",
        "git push origin feature-x:refs/heads/master",
        "git push origin HEAD:main",
        "git -C /tmp/work reset --hard",
        "git reset --hard",
        "git reset --merge HEAD~1",
        "git reset --keep HEAD~1",
        "git reset -p",
        "git clean -d",
        "git clean -f",
        "git clean -nf",
        "git clean --force",
        "git clean -n -i",
        "git clean -n -e build",
        "git checkout .",
        "git checkout -- .",
        "git checkout -f feature-x",
        "git checkout feature-x notes.txt",
        "git checkout -B feature-x",
        "git restore .",
        "git restore --staged .",
        "git restore",
        "git restore --source HEAD~1 notes.txt",
        "git branch -D feature-x",
        "git branch -f feature-x",
        "git branch --force feature-x",
        "git branch -m feature-x feature-y",
        "git branch -M feature-y",
        "git branch -c feature-x feature-y",
        "git branch -C feature-x feature-y",
        "git branch -u origin/feature-x",
        "git worktree",
        "git worktree remove -f ../wt",
        "git worktree remove --force ../wt",
        "git worktree add -f ../wt",
        "git worktree move ../wt ../wt2",
        "git worktree unlock",
        "git worktree unlock ../wt ../wt2",
        "git worktree unlock --force ../wt",
        "git worktree lock ../wt",
    ],
)
def test_blocks_each_unlisted_form(repo_template, command):
    assert_blocked(run_hook(command, repo_template))


@pytest.mark.parametrize(
    "command",
    [
        pytest.param("git init", id="init in the current directory"),
        pytest.param("git init -q", id="quiet init"),
        pytest.param("git init --quiet", id="long quiet init"),
        pytest.param("git init -b main", id="init naming the first branch"),
        pytest.param("git init --initial-branch=main", id="init naming the first branch with the long option"),
        pytest.param("git init /tmp/scratch/demo-repo", id="init in an absolute directory"),
        pytest.param("git init -q -b main /tmp/scratch/demo-repo", id="quiet init of a named branch in an absolute directory"),
    ],
)
def test_allows_creating_a_scratch_repository_with_git_init(repo_template, command):
    assert_allowed(run_hook(command, repo_template))


@pytest.mark.parametrize(
    "command",
    [
        pytest.param("git init --template=/tmp/templates", id="template that copies hook scripts"),
        pytest.param("git init --separate-git-dir /tmp/elsewhere /tmp/scratch/demo-repo", id="separate git dir"),
        pytest.param("git init --bare /tmp/scratch/demo-repo", id="bare repository"),
        pytest.param("git init --shared=group", id="shared permissions"),
        pytest.param("git init scratch/demo-repo", id="relative directory"),
        pytest.param("git init ~/scratch/demo-repo", id="home-relative directory"),
        pytest.param("git init /tmp/scratch/one /tmp/scratch/two", id="two directories"),
        pytest.param("git init -b", id="first branch option without a name"),
        pytest.param("git init /tmp/scratch/demo-repo && git status", id="init chained to another git command"),
    ],
)
def test_blocks_git_init_options_and_directories_outside_the_scratch_form(repo_template, command):
    assert_blocked(run_hook(command, repo_template))


def test_block_message_for_git_init_lists_the_allowed_init_form(repo):
    result = run_hook("git init --bare /tmp/scratch/demo-repo", repo)
    assert_blocked(result)
    assert "git init [-q|--quiet] [-b <branch>|--initial-branch=<branch>] [<absolute directory>]" in result.stderr


@pytest.mark.parametrize(
    "command",
    [
        pytest.param("git config user.name 'Ada Lovelace'", id="identity name"),
        pytest.param("git config user.email ada.lovelace@example.com", id="identity email"),
        pytest.param("git config --local user.name 'Ada Lovelace'", id="identity name in the local scope"),
        pytest.param("git config --local user.email ada.lovelace@example.com", id="identity email in the local scope"),
        pytest.param("git config User.Email ada.lovelace@example.com", id="identity email key in mixed case"),
        pytest.param("git -C /tmp/scratch/demo-repo config USER.NAME 'Ada Lovelace'", id="identity name key in upper case"),
    ],
)
def test_allows_setting_the_commit_identity_of_a_repository(repo_template, command):
    assert_allowed(run_hook(command, repo_template))


@pytest.mark.parametrize(
    "command",
    [
        pytest.param("git config --get user.email", id="legacy get of one key"),
        pytest.param("git config --global --get-regexp '^alias'", id="legacy regexp get in the global scope"),
        pytest.param("git config --list --show-origin", id="legacy list with origins"),
        pytest.param("git config list --local", id="list subcommand in the local scope"),
    ],
)
def test_keeps_allowing_read_only_config_forms_beside_the_identity_writes(repo_template, command):
    assert_allowed(run_hook(command, repo_template))


@pytest.mark.parametrize(
    "command",
    [
        pytest.param("git config core.hooksPath /tmp/hooks", id="hooks path that runs scripts"),
        pytest.param("git config alias.x '!sh -c id'", id="alias that runs a shell"),
        pytest.param("git config --global user.name 'Ada Lovelace'", id="identity name in the global scope"),
        pytest.param("git config --system user.email ada.lovelace@example.com", id="identity email in the system scope"),
        pytest.param("git config --file /tmp/gitconfig user.name 'Ada Lovelace'", id="identity name in a named file"),
        pytest.param("git config --unset user.name", id="removing the identity name"),
        pytest.param("git config --add user.email ada.lovelace@example.com", id="adding a second identity email"),
        pytest.param("git config --replace-all user.email ada.lovelace@example.com", id="replacing every identity email"),
        pytest.param("git config user.name 'Ada Lovelace' user.email ada.lovelace@example.com", id="two keys"),
        pytest.param("git config user.name", id="identity name with no value"),
        pytest.param("git config user.nameX 'Ada Lovelace'", id="key that only starts with an identity key"),
    ],
)
def test_blocks_config_writes_other_than_the_commit_identity(repo_template, command):
    assert_blocked(run_hook(command, repo_template))


def test_block_message_for_git_config_lists_the_identity_write_form(repo):
    result = run_hook("git config core.hooksPath /tmp/hooks", repo)
    assert_blocked(result)
    assert "git config [--local] user.name|user.email <value>" in result.stderr


def test_block_message_prints_all_three_push_forms_in_seven_lines_or_fewer(repo):
    result = run_hook("git push --force origin feature-x", repo)
    assert_blocked(result)
    assert "git push [-u|--set-upstream] origin refs/heads/<branch>:refs/heads/<branch>" in result.stderr
    assert "git push origin '<full-oid>^{commit}:refs/heads/<branch>'" in result.stderr
    assert "git push --force-with-lease=refs/heads/<branch>:<full-expected-oid> origin <refspec>" in result.stderr
    assert len(result.stderr.strip().splitlines()) <= 7

"""Tests for check-git-commands.py, the allowlist that lets a
Bash command run a risky git subcommand only in a few fixed
forms.

Each test drives the real hook as a subprocess with a PreToolUse
JSON payload on stdin, the way Claude Code does, and reads its
verdict from the exit code: 0 allows, 2 blocks.

Every block assertion also requires the closing pointer line, so
a hook that crashes or is missing (python exits 2 for a missing
file) never reads as a block.

Usage:
  ./run-tests.py <this file>
"""

import importlib.util
import json
import os
import shlex
import subprocess
import sys
from pathlib import Path

import pytest

HOOK = Path(__file__).resolve().parent.parent / "check-git-commands.py"
BLOCK_FOOTER = "See the commit-standards skill."
ATTRIBUTION = "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
TRAILER = f'-m "{ATTRIBUTION}"'
SUBJECT = "fix(hooks): tidy the git guard"
COMMIT = f'git commit -m "{SUBJECT}" {TRAILER}'
DIFF_CHECK = "git diff --cached --quiet"
ADD_CHAIN = f"{DIFF_CHECK} && git add notes.txt && {COMMIT}"
HUNK_CHAIN = f"{DIFF_CHECK} && git-hunk stage a1b2c3 d4e5f6 && {COMMIT}"
HOME_PATH_RULE = "starts with ~, a home path the shell expands"

# The command the old bash guard denied as a commit missing its
# attribution, although it runs no git at all: its `$?` sent it
# to the attribution lib, which denies when unsure.
MEASURE_METRICS_COMMAND = (
    "cd <dir> && timeout 300 python3 measure-quality-metrics.py ... > out.json 2> out.err; rc=$?"
)


@pytest.fixture
def repo(tmp_path):
    """A scratch git repository holding one tracked file, so the
    commit-content libs that read the index have one to read."""
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    for key, value in (("user.name", "Ada Lovelace"), ("user.email", "ada@example.com")):
        subprocess.run(["git", "-C", str(tmp_path), "config", key, value], check=True)
    (tmp_path / "notes.txt").write_text("first draft\n", encoding="utf-8")
    return tmp_path


def run_hook(command, cwd, extra_payload=None, env=None):
    payload = {"tool_name": "Bash", "tool_input": {"command": command}, "cwd": str(cwd), **(extra_payload or {})}
    return subprocess.run(
        [sys.executable, str(HOOK)],
        input=json.dumps(payload),
        capture_output=True,
        text=True,
        timeout=60,
        cwd=str(cwd),
        env=env,
    )


def assert_allowed(result):
    assert result.returncode == 0, result.stderr


def assert_blocked(result):
    assert result.returncode == 2, result.stderr
    assert BLOCK_FOOTER in result.stderr, result.stderr


@pytest.mark.parametrize("vendor_payload", [{}, {"turn_id": "turn-1"}], ids=["claude", "codex"])
@pytest.mark.parametrize(
    "command",
    [
        'echo checkout "$item"',
        "command -v git",
        "command -v git-hunk",
        "command -- printf 'git-hunk list'",
        "env -- FOO=1 printf git",
        "env -- -- git",
        "env -u git printf ok",
        "./env git printf ok",
        "git() {",
        "git () {",
        "echo git push | sh",
        "echo git add . && echo data",
        "cat <<'EOF'\ngit-hunk stage a1b2c3\nEOF",
        'eval "git reset --hard"',
        "aigitcommit --yes",
        "G=git; $G push --force origin master",
        "alias g=git; g push --force origin master",
        "echo status && cat data.txt; echo git-hunk stage a1b2c3",
        "rg --pre cat checkout docs.md",
        "cat <<'EOF' | wc -l\ngit push --force origin main\nEOF",
        "bash -c 'git push --force origin main'",
    ],
)
def test_leaves_non_git_command_positions_alone(repo, vendor_payload, command):
    result = run_hook(command, repo, vendor_payload)
    assert_allowed(result)
    assert result.stderr == ""


@pytest.mark.parametrize("vendor_payload", [{}, {"turn_id": "turn-1"}], ids=["claude", "codex"])
def test_blocks_an_ordinary_git_invocation_if_shfmt_is_missing(repo, vendor_payload):
    environment = {**os.environ, "PATH": ""}
    result = run_hook("git status", repo, vendor_payload, env=environment)
    assert_blocked(result)
    assert "shfmt is unavailable" in result.stderr


@pytest.mark.parametrize("vendor_payload", [{}, {"turn_id": "turn-1"}], ids=["claude", "codex"])
@pytest.mark.parametrize(
    "command",
    [
        "echo ready && git status",
        "git status | head",
        "command -- git status",
        "env -- FOO=1 git-hunk list",
        "exec -- git status",
        "/usr/bin/env git status",
        "git status;",
        'echo "$(git-hunk list)"',
        "cat <<EOF\n$(git status)\nEOF",
        "git-hunk stage a1b2c3 -l 3",
        "git-hunk discard a1b2c3",
        "git switch --force other",
        "git push origin feature-x",
    ],
)
def test_rejects_explicit_git_invocations_outside_the_listed_forms(repo, vendor_payload, command):
    assert_blocked(run_hook(command, repo, vendor_payload))


@pytest.mark.parametrize(
    "command",
    [
        pytest.param("git mv sync.py sync_orders.py", id="rename one file"),
        pytest.param("git -C /some/dir mv sync.py archive/", id="move into a folder with -C"),
        pytest.param("git mv sync.py orders.py archive/", id="move several files into a folder"),
        pytest.param("git mv -- -draft.md notes.md", id="source after -- that starts with a dash"),
    ],
)
def test_allows_renaming_or_moving_tracked_files_with_git_mv(repo, command):
    assert_allowed(run_hook(command, repo))


@pytest.mark.parametrize("option", ["-f", "--force", "-fv"])
def test_blocks_a_forced_git_mv_because_it_can_overwrite_an_existing_destination(repo, option):
    result = run_hook(f"git mv {option} sync.py sync_orders.py", repo)
    assert_blocked(result)
    assert "overwrite" in result.stderr, result.stderr


@pytest.mark.parametrize("command", ["git mv", "git mv sync.py", "git mv -- sync.py"])
def test_blocks_a_git_mv_missing_its_source_or_destination(repo, command):
    assert_blocked(run_hook(command, repo))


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
def test_blocks_a_git_mv_into_or_out_of_the_git_directory_because_git_still_moves_the_file(repo, command):
    result = run_hook(command, repo)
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
def test_allows_a_git_mv_whose_path_only_contains_dot_git_in_a_longer_name(repo, command):
    assert_allowed(run_hook(command, repo))


@pytest.mark.parametrize(
    "command",
    [
        pytest.param(f"git mv sync.py sync_orders.py && {COMMIT}", id="rename then commit"),
        pytest.param(f"{DIFF_CHECK} && git mv sync.py sync_orders.py && {COMMIT}", id="rename as a chain staging step"),
        pytest.param("git mv sync.py sync_orders.py; git status", id="rename then a semicolon"),
    ],
)
def test_blocks_git_mv_chained_with_another_command(repo, command):
    assert_blocked(run_hook(command, repo))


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
def test_rejects_force_without_a_full_oid_lease_for_the_same_destination(repo, option):
    refs = "refs/heads/feature-x:refs/heads/feature-x"
    assert_blocked(run_hook(f"git push {option} origin {refs}", repo))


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
def test_blocks_fetch_depth_outside_the_positive_decimal_form(repo, depth):
    assert_blocked(run_hook(f"git fetch origin pull/1/head {depth}", repo))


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
def test_allows_safe_standalone_clone(repo, command):
    assert_allowed(run_hook(command, repo))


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
def test_keeps_unsafe_clone_options_and_unrelated_config_overrides_blocked(repo, command):
    assert_blocked(run_hook(command, repo))


LOCAL_CLONE_FORM = "git clone [--bare] <absolute local repo> <absolute directory>"


@pytest.fixture
def ab_eval(tmp_path):
    """An A/B evaluation workspace: a fixture repository and the bare
    origin cloned from it, both real directories on disk."""
    fixture_repo = tmp_path / "fixture-repo"
    origin = tmp_path / "ab-eval" / "checkout-fixture" / "origin.git"
    subprocess.run(["git", "init", "-q", str(fixture_repo)], check=True)
    subprocess.run(["git", "init", "-q", "--bare", str(origin)], check=True)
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
def test_blocks_other_cherry_pick_forms(repo, args):
    assert_blocked(run_hook(f"git cherry-pick {args}", repo))


# Fast path and parsing


@pytest.mark.parametrize(
    "command",
    [
        pytest.param(MEASURE_METRICS_COMMAND, id="metrics run with redirects and $? but no git"),
        pytest.param("ls $HOME && echo $PWD", id="dollar expansions but no git"),
        pytest.param(
            'gh pr create --title "Guard" --body "never git push --force origin main"',
            id="force push named inside a quoted PR body",
        ),
        pytest.param('echo "git push --force origin main"', id="force push named inside a quoted echo"),
        pytest.param(
            "cat > notes.md <<'EOF'\ndon't git push --force origin main\nEOF",
            id="force push named inside a heredoc body",
        ),
        pytest.param("echo it's done", id="unbalanced quote without git"),
        pytest.param("# check the tree first\ngit status", id="comment line before an unguarded git"),
        pytest.param(
            "cat <<'EOF'\npush to main later\ngit push origin main\nEOF", id="cat heredoc printed to the terminal"
        ),
        pytest.param("command -v git >/dev/null", id="lookup of the git binary"),
        pytest.param("command -v git 2>/dev/null", id="lookup of the git binary with its errors discarded"),
        pytest.param('echo "the word aigitcommit appears here"', id="aigitcommit named inside a quoted echo"),
        pytest.param("ls hooks | xargs basename", id="xargs running a tool other than git"),
        pytest.param("grep -rn git configs", id="git as a search word"),
        pytest.param("wc -w <<< 'git commit -m x'", id="herestring that mentions git commit"),
    ],
)
def test_allows_commands_that_run_no_guarded_git(repo, command):
    assert_allowed(run_hook(command, repo))


def test_blocks_unbalanced_quote_beside_a_git_push(repo):
    assert_blocked(run_hook("git push origin feature-x && echo it's done", repo))


@pytest.mark.parametrize(
    "stdin_text",
    [pytest.param("not json", id="malformed JSON"), pytest.param("{}", id="no command")],
)
def test_allows_payload_without_a_readable_command(repo, stdin_text):
    result = subprocess.run(
        [sys.executable, str(HOOK)], input=stdin_text, capture_output=True, text=True, timeout=60
    )
    assert_allowed(result)


# Shape: one bare git segment, or the fixed commit chain


@pytest.mark.parametrize(
    "command",
    [
        pytest.param(ADD_CHAIN, id="index check, git add of named paths, then commit"),
        pytest.param(HUNK_CHAIN, id="index check, git-hunk stage, then commit"),
        pytest.param(f"git -C /some/dir commit -m \"{SUBJECT}\" {TRAILER}", id="commit with -C"),
        pytest.param(
            f"git -C /some/dir diff --cached --quiet && git -C /some/dir add notes.txt"
            f" && git -C /some/dir commit -m \"{SUBJECT}\" {TRAILER}",
            id="chain with the same -C on every git segment",
        ),
    ],
)
def test_allows_the_sanctioned_shapes(repo, command):
    assert_allowed(run_hook(command, repo))


@pytest.mark.parametrize(
    "command",
    [
        pytest.param(f"cd /tmp/work && {COMMIT}", id="cd before commit"),
        pytest.param(f"git add notes.txt && {COMMIT}", id="add then commit without the index check"),
        pytest.param(f"{DIFF_CHECK} && git add . && {COMMIT}", id="chain adding every path with ."),
        pytest.param(f"{DIFF_CHECK} && git add -A && {COMMIT}", id="chain adding every path with -A"),
        pytest.param(f"{DIFF_CHECK} || git add notes.txt && {COMMIT}", id="chain joined by ||"),
        pytest.param(
            f"git -C /a diff --cached --quiet && git -C /b add notes.txt && git -C /b commit -m x {TRAILER}",
            id="chain whose index check runs in another repository",
        ),
        pytest.param(f'git commit -m "costs $5" {TRAILER}', id="dollar sign in a commit message"),
        pytest.param("git push origin `git branch --show-current`", id="backtick substitution"),
        pytest.param("git push origin feature-x | tee push.log", id="pipe"),
        pytest.param("git status; git push origin feature-x", id="semicolon"),
        pytest.param("git push origin feature-x > push.log", id="redirect"),
        pytest.param("git push origin feature-x &", id="background"),
        pytest.param("(git push origin feature-x)", id="subshell"),
        pytest.param("git push origin feature-x\necho pushed", id="newline separator"),
        pytest.param("env git push -f", id="env wrapper"),
        pytest.param("echo notes.txt | xargs git commit", id="xargs wrapper"),
        pytest.param("git --no-pager push -f origin feature-x", id="force push after --no-pager"),
        pytest.param("git -c core.hooksPath=/dev/null push origin feature-x", id="global option other than -C"),
        pytest.param("/usr/bin/git push --force origin feature-x", id="git called by absolute path"),
    ],
)
def test_blocks_any_other_shape(repo, command):
    assert_blocked(run_hook(command, repo))


# Commit of named paths only: git commit -- <paths> commits just
# those paths and leaves the rest of the index alone, so a commit
# never sweeps in files another session sharing the tree staged.

UNSAFE_COMMIT_PATH_RULE = "is not a named path inside the repository"
EMPTY_COMMIT_PATHS_RULE = "git commit -- needs at least one named path"
COMMIT_POSITIONAL_RULE = "git commit takes no pathspecs"


@pytest.mark.parametrize(
    "command",
    [
        pytest.param(f'git commit -q -m "{SUBJECT}" {TRAILER} -- notes.txt', id="one path, quiet"),
        pytest.param(f'git commit -m "{SUBJECT}" {TRAILER} -- notes.txt docs/guide.md', id="two paths"),
        pytest.param(
            f'git commit -m "{SUBJECT}" -m "Keep the reviewer notes beside the guard." {TRAILER} -- notes.txt',
            id="one path, subject and body",
        ),
    ],
)
def test_allows_a_standalone_commit_of_only_the_named_paths(repo, command):
    assert_allowed(run_hook(command, repo))


def test_allows_a_commit_of_named_paths_in_another_repository_named_with_C(repo, tmp_path_factory):
    elsewhere = tmp_path_factory.mktemp("elsewhere")
    command = f'git -C {repo} commit -m "{SUBJECT}" {TRAILER} -- notes.txt'

    assert_allowed(run_hook(command, elsewhere))


@pytest.mark.parametrize(
    "path",
    [
        pytest.param(":/", id="magic pathspec for the repository root"),
        pytest.param(":(glob)*.py", id="magic pathspec with a glob"),
        pytest.param("*.py", id="star glob"),
        pytest.param("notes?.txt", id="question-mark glob"),
        pytest.param("notes[12].txt", id="bracket glob"),
        pytest.param(".", id="the current directory"),
        pytest.param("../outside.txt", id="a path outside the repository"),
    ],
)
def test_blocks_and_names_a_commit_path_that_is_a_pattern_the_whole_tree_or_outside_the_repository(repo, path):
    command = f'git commit -m "{SUBJECT}" {TRAILER} -- {shlex.quote(path)}'

    result = run_hook(command, repo)

    assert_blocked(result)
    assert f"{path} {UNSAFE_COMMIT_PATH_RULE}" in result.stderr


def test_blocks_a_commit_naming_the_repository_root_by_its_absolute_path(repo):
    command = f'git commit -m "{SUBJECT}" {TRAILER} -- {repo}'

    result = run_hook(command, repo)

    assert_blocked(result)
    assert f"{repo} {UNSAFE_COMMIT_PATH_RULE}" in result.stderr


def test_blocks_a_commit_whose_second_named_path_is_outside_the_repository_even_when_the_first_is_safe(repo):
    command = f'git commit -m "{SUBJECT}" {TRAILER} -- notes.txt ../outside.txt'

    result = run_hook(command, repo)

    assert_blocked(result)
    assert f"../outside.txt {UNSAFE_COMMIT_PATH_RULE}" in result.stderr


def test_blocks_a_commit_ending_in_a_bare_separator_because_it_would_commit_the_whole_index(repo):
    result = run_hook(f'git commit -m "{SUBJECT}" {TRAILER} --', repo)

    assert_blocked(result)
    assert EMPTY_COMMIT_PATHS_RULE in result.stderr


@pytest.mark.parametrize(
    "command",
    [
        pytest.param(f'git commit -m "{SUBJECT}" {TRAILER} notes.txt', id="path with no separator"),
        pytest.param(
            f'git commit -m "{SUBJECT}" {TRAILER} notes.txt -- docs/guide.md',
            id="path before the separator, another after it",
        ),
    ],
)
def test_blocks_a_commit_that_names_a_path_before_the_separator(repo, command):
    result = run_hook(command, repo)

    assert_blocked(result)
    assert COMMIT_POSITIONAL_RULE in result.stderr


# git commit -- <paths> stages those paths' working-tree content
# the way git add does, so it gets the add step's checks.

GITIGNORED_STAGE_RULE = "is inside a gitignored runtime folder that holds work-repo data; never stage it"
NON_EXECUTABLE_SCRIPT_RULE = "starts with a #! shebang but lacks the execute bit"
CHAIN_COMMIT_PATHS_RULE = "the chain stages with git add, so its commit names no paths"


def test_blocks_a_standalone_commit_naming_a_path_inside_a_gitignored_runtime_folder(repo):
    day_file = "configs/ai-docs/agents-cli/skills/improve-from-user/learning-store/2026-11-23.jsonl"
    write_file(repo / day_file, '{"lesson": "prefer named paths"}\n', DATA_FILE_MODE)

    result = run_hook(f'git commit -m "{SUBJECT}" {TRAILER} -- {day_file}', repo)

    assert_blocked(result)
    assert f"{day_file} {GITIGNORED_STAGE_RULE}" in result.stderr


def test_blocks_a_standalone_commit_naming_a_shebang_script_that_lacks_the_execute_bit(repo):
    write_file(repo / "scripts/get-sync-report.py", SHEBANG_SCRIPT, DATA_FILE_MODE)

    result = run_hook(f'git commit -m "{SUBJECT}" {TRAILER} -- scripts/get-sync-report.py', repo)

    assert_blocked(result)
    assert f"scripts/get-sync-report.py {NON_EXECUTABLE_SCRIPT_RULE}" in result.stderr


def test_allows_a_standalone_commit_naming_a_shebang_script_that_has_the_execute_bit(repo):
    write_file(repo / "scripts/get-sync-report.py", SHEBANG_SCRIPT, EXECUTABLE_MODE)

    result = run_hook(f'git commit -m "{SUBJECT}" {TRAILER} -- scripts/get-sync-report.py', repo)

    assert_allowed(result)


def test_blocks_named_paths_on_the_commit_of_the_add_chain_because_the_chain_already_picks_the_files(repo):
    command = f'{DIFF_CHECK} && git add notes.txt && git commit -m "{SUBJECT}" {TRAILER} -- notes.txt'

    result = run_hook(command, repo)

    assert_blocked(result)
    assert CHAIN_COMMIT_PATHS_RULE in result.stderr


@pytest.mark.parametrize(
    "steps",
    [
        pytest.param("git add notes.txt && rm notes.txt && git-hunk stage 2a70dfa0 -l 4-11",
                     id="rm between two staging steps"),
        pytest.param("git add notes.txt && git reset notes.txt && git-hunk stage 2a70dfa0 -l 4-11",
                     id="git reset between two staging steps"),
        pytest.param("git-hunk stage 2a70dfa0 -l 4-11 && git add .", id="whole tree added as the second staging step"),
        pytest.param("git add notes.txt && git-hunk stage 2a70dfa0 --dry-run",
                     id="dry run that stages nothing as the second staging step"),
        pytest.param("git add notes.txt && git -C /b add notes.txt", id="second staging step in another repository"),
    ],
)
def test_blocks_a_chain_whose_staging_steps_include_one_outside_the_allowed_forms(repo, steps):
    assert_blocked(run_hook(f"{DIFF_CHECK} && {steps} && {COMMIT}", repo))


def test_blocks_a_chain_of_several_staging_steps_that_skips_the_leading_index_check(repo):
    assert_blocked(run_hook(f"git add notes.txt && git-hunk stage 2a70dfa0 -l 4-11 && {COMMIT}", repo))


# Chain staging step: git-hunk line selection inside one hunk


@pytest.mark.parametrize(
    "selection",
    [
        pytest.param("-l 4-11", id="line range"),
        pytest.param("-l 3,5-7", id="line list"),
        pytest.param("--include-matching xfail", id="only lines matching a pattern"),
        pytest.param("--exclude-matching debug", id="every line except those matching a pattern"),
    ],
)
def test_allows_staging_selected_lines_of_one_hunk_in_the_chain(repo, selection):
    assert_allowed(run_hook(f"{DIFF_CHECK} && git-hunk stage 2a70dfa0 {selection} && {COMMIT}", repo))


def test_allows_line_selection_in_a_chain_that_names_its_repository_with_C(repo):
    command = (
        f"git -C {repo} diff --cached --quiet && git-hunk stage 2a70dfa0 -l 4-11"
        f' && git -C {repo} commit -q -m "{SUBJECT}" -m "Why the change exists." {TRAILER}'
    )
    assert_allowed(run_hook(command, repo))


def hunk_chain_naming(repo_dir):
    """A line-selection commit chain whose git steps all run
    through -C <repo_dir>, while its git-hunk step has no -C."""
    return (
        f"git -C {repo_dir} diff --cached --quiet && git-hunk stage 2a70dfa0 -l 4-11"
        f' && git -C {repo_dir} commit -q -m "{SUBJECT}" {TRAILER}'
    )


@pytest.mark.parametrize("cwd_is_a_repository", [
    pytest.param(True, id="cwd inside another repository"),
    pytest.param(False, id="cwd inside no repository at all"),
])
def test_blocks_a_git_hunk_chain_run_from_a_cwd_outside_the_C_repository(repo, tmp_path_factory,
                                                                          cwd_is_a_repository):
    """git-hunk stages in the repository of the shell's cwd, so
    this chain would stage there and commit the -C one without
    those lines."""
    cwd = tmp_path_factory.mktemp("cwd")
    if cwd_is_a_repository:
        subprocess.run(["git", "init", "-q", str(cwd)], check=True)

    result = run_hook(hunk_chain_naming(repo), cwd)

    assert_blocked(result)
    assert "git-hunk has no -C and stages in the repository of the shell's cwd" in result.stderr, result.stderr
    assert "run the chain from that repository with no -C, or stage with git add" in result.stderr, result.stderr


@pytest.mark.parametrize("staging_step", [
    pytest.param("git-hunk stage 2a70dfa0 -l 4-11", id="git-hunk step"),
    pytest.param("git -C ~/other add notes.txt", id="git add step"),
])
def test_blocks_a_chain_whose_C_names_a_home_relative_path(repo, staging_step):
    """The shell expands ~ to a repo in the home folder, while
    the guard would read it as a folder named ~ under the cwd
    and so check the cwd's repo in place of the one git
    commits."""
    command = (f"git -C ~/other diff --cached --quiet && {staging_step}"
               f' && git -C ~/other commit -q -m "{SUBJECT}" {TRAILER}')

    result = run_hook(command, repo)

    assert_blocked(result)
    assert HOME_PATH_RULE in result.stderr, result.stderr


@pytest.mark.parametrize("command_template", [
    pytest.param("git -C ~/{repo} checkout notes.txt", id="checkout whose -C names a home path"),
    pytest.param("git checkout ~/{repo}/notes.txt", id="checkout of a home-path file"),
    pytest.param("git restore ~/{repo}/notes.txt", id="restore of a home-path file"),
])
def test_blocks_a_single_command_that_discards_a_tracked_file_named_by_a_home_relative_path(
        repo, command_template):
    """The shell expands ~ to the home folder, while the guard
    would look for the path under a folder named ~ in the cwd,
    find nothing there, and let a command through that discards
    the file's changes."""
    subprocess.run(["git", "-C", str(repo), "add", "notes.txt"], check=True)

    result = run_hook(command_template.format(repo=repo.name), repo)

    assert_blocked(result)
    assert HOME_PATH_RULE in result.stderr, result.stderr


def test_allows_a_commit_whose_message_starts_a_line_with_a_home_relative_path(repo):
    """A quoted -m message is text git stores, never a path the
    shell expands, so a ~ at its start names no file."""
    command = f'{DIFF_CHECK} && git add notes.txt && git commit -m "{SUBJECT}" -m "~/notes.txt holds the draft" {TRAILER}'

    assert_allowed(run_hook(command, repo))


def test_blocks_a_git_hunk_chain_whose_C_names_a_missing_folder_of_the_cwd_repository(repo):
    missing = repo / "missing-folder"

    result = run_hook(hunk_chain_naming(missing), repo)

    assert_blocked(result)
    assert f"{missing} is not an existing directory inside a repository" in result.stderr, result.stderr


def test_allows_a_git_hunk_chain_run_from_a_subfolder_of_the_C_repository(repo):
    subfolder = repo / "docs"
    subfolder.mkdir()

    assert_allowed(run_hook(hunk_chain_naming(repo), subfolder))


def test_allows_a_git_hunk_chain_whose_C_path_is_a_symlink_to_the_cwd_repository(repo, tmp_path_factory):
    link = tmp_path_factory.mktemp("links") / "repo-link"
    link.symlink_to(repo, target_is_directory=True)

    assert_allowed(run_hook(hunk_chain_naming(link), repo))


def test_allows_a_chain_that_stages_selected_lines_of_two_different_hunks(repo):
    command = f"{DIFF_CHECK} && git-hunk stage 2a70dfa0 -l 4-11 && git-hunk stage d4e5f6 -l 2,5 && {COMMIT}"
    assert_allowed(run_hook(command, repo))


@pytest.mark.parametrize(
    "middle",
    [
        pytest.param("git-hunk stage 2a70dfa0 d4e5f6 -l 4-11", id="line selection across two hunks"),
        pytest.param("git-hunk stage -l 4-11", id="line selection with no hunk"),
        pytest.param("git-hunk stage 2a70dfa0 -l", id="line option with no value"),
        pytest.param("git-hunk stage 2a70dfa0 -l --dry-run", id="option given where the line value goes"),
        pytest.param("git-hunk stage 2a70dfa0 -l 4-11 --dry-run", id="dry run that stages nothing"),
        pytest.param("git-hunk stage 2a70dfa0 --dry-run", id="dry run alone"),
        pytest.param("git-hunk stage 2a70dfa0 --regex --include-matching x", id="option outside line selection"),
        pytest.param("git-hunk stage 2a70dfa0 -l 4-11 -l 20", id="two line-selection options"),
        pytest.param("git-hunk stage 2a70dfa0 -l 4-11 d4e5f6", id="second hunk after the line selection"),
        pytest.param("git-hunk stage 2a70dfa0 -l $LINES", id="line value from a variable"),
        pytest.param("git-hunk stage 2a70dfa0 -l `cat lines`", id="line value from a backtick substitution"),
    ],
)
def test_blocks_any_other_git_hunk_stage_in_the_chain(repo, middle):
    assert_blocked(run_hook(f"{DIFF_CHECK} && {middle} && {COMMIT}", repo))


# Chain staging step: the shell must not rewrite what it stages


@pytest.mark.parametrize(
    "middle",
    [
        pytest.param("git add configs/*", id="git add of every path a star matches"),
        pytest.param("git add src/[ab].md", id="git add of a bracket pattern"),
        pytest.param("git-hunk stage abc1234 def*", id="hunk ids a star matches"),
        pytest.param("git-hunk stage a?c1234 -l 3", id="hunk id with a question-mark wildcard"),
        pytest.param("git-hunk stage abc1234 -l {1,2}", id="line value a brace expands"),
        pytest.param("git-hunk stage abc1234 --include-matching foo*", id="match pattern the shell expands"),
    ],
)
def test_blocks_an_unquoted_glob_or_brace_in_the_chains_staging_step(repo, middle):
    result = run_hook(f"{DIFF_CHECK} && {middle} && {COMMIT}", repo)
    assert_blocked(result)
    assert "glob" in result.stderr, result.stderr


@pytest.mark.parametrize(
    "middle",
    [
        pytest.param('git-hunk stage abc1234 --include-matching "foo*"', id="double-quoted match pattern"),
        pytest.param("git-hunk stage abc1234 --exclude-matching 'a[b]'", id="single-quoted match pattern"),
        pytest.param("git-hunk stage abc1234 --include-matching foo\\*", id="backslash-escaped match pattern"),
        pytest.param("git add a/b.md c/d.md", id="git add of two literal paths"),
    ],
)
def test_allows_a_staging_step_the_shell_passes_literally(repo, middle):
    assert_allowed(run_hook(f"{DIFF_CHECK} && {middle} && {COMMIT}", repo))


# Every guarded command: the shell must not rewrite its words


@pytest.mark.parametrize(
    "command",
    [
        pytest.param("git push origin {feat/a,main}", id="push of a brace that expands to main too"),
        pytest.param("git push origin ma[i]n", id="push of a bracket that matches a file named main"),
        pytest.param("git push origin feat/*", id="push of every branch a star matches"),
        pytest.param("git reset -- configs/*", id="reset that unstages every path a star matches"),
        pytest.param("git restore --staged src/{a,b}.md", id="restore of paths a brace expands"),
        pytest.param("git checkout -- src/?.md", id="checkout of paths a question mark matches"),
        pytest.param("git branch -d feat/*", id="branch delete of every branch a star matches"),
        pytest.param("git worktree remove wt*", id="worktree remove of a path a star matches"),
        pytest.param(f'{DIFF_CHECK} && git add notes.txt && git commit -m fix* {TRAILER}',
                     id="commit step of the chain with an unquoted star in its message"),
    ],
)
def test_blocks_an_unquoted_glob_or_brace_in_any_guarded_command(repo, command):
    result = run_hook(command, repo)
    assert_blocked(result)
    assert "quote or drop the glob" in result.stderr, result.stderr


@pytest.mark.parametrize(
    "command",
    [
        pytest.param("git push origin refs/heads/feat/x:refs/heads/feat/x", id="push of one literal branch"),
        pytest.param("git restore configs/a.md", id="restore of one literal path"),
        pytest.param(f"{DIFF_CHECK} && git-hunk stage 2a70dfa0 -l 4-11 && {COMMIT}",
                     id="chain staging a literal line range"),
        pytest.param(f'{DIFF_CHECK} && git add notes.txt && git commit -m "fix: match a*b {{x}}" {TRAILER}',
                     id="commit message quoting a star and braces"),
    ],
)
def test_allows_a_guarded_command_the_shell_passes_literally(repo, command):
    assert_allowed(run_hook(command, repo))


# Commit messages: the shell expands nothing inside single quotes,
# so a backtick or $ there is text git stores. Inside double quotes
# the same text runs a command substitution before git starts.

CODE_SPAN_BODY = (
    "The claude alias expanded to `unset ANTHROPIC_API_KEY && ... && claude`, so a prefix like `HOME=x claude`"
    " applied only to `unset` and the session silently ran with the real HOME. A function with"
    " `env -u ANTHROPIC_API_KEY` drops the key for that call alone and passes prefixes through."
)
CODE_SPAN_MESSAGES = (
    f"-m 'fix(zsh): keep env prefixes on the claude command' -m '{CODE_SPAN_BODY}' -m '{ATTRIBUTION}'"
)


def test_allows_a_named_path_commit_in_another_repository_whose_single_quoted_body_holds_code_spans(
    repo, tmp_path_factory
):
    (repo / ".zshrc").write_text("alias ll='ls -l'\n", encoding="utf-8")
    elsewhere = tmp_path_factory.mktemp("elsewhere")

    assert_allowed(run_hook(f"git -C {repo} commit -q {CODE_SPAN_MESSAGES} -- .zshrc", elsewhere))


@pytest.mark.parametrize(
    "command_shape",
    [
        pytest.param("git commit -m 'fix(hooks): price the plan' -m {body} " + TRAILER + " -- notes.txt",
                     id="standalone commit of a named path"),
        pytest.param(f"{DIFF_CHECK} && git add notes.txt && git commit -m 'fix(hooks): price the plan'"
                     " -m {body} " + TRAILER, id="commit step of the chain"),
    ],
)
@pytest.mark.parametrize(
    "body",
    [
        pytest.param("'The plan now costs $5 a month.'", id="dollar before a digit"),
        pytest.param("'Prints $(id) in the usage text only.'", id="dollar-paren"),
    ],
)
def test_allows_a_commit_whose_single_quoted_message_holds_a_dollar_the_shell_leaves_alone(
    repo, command_shape, body
):
    assert_allowed(run_hook(command_shape.format(body=body), repo))


@pytest.mark.parametrize("path", ["*", ".", ":/"])
def test_still_blocks_a_whole_tree_pathspec_after_single_quoted_messages_holding_code_spans(repo, path):
    command = f"git -C {repo} commit -q {CODE_SPAN_MESSAGES} -- {shlex.quote(path)}"

    result = run_hook(command, repo)

    assert_blocked(result)
    assert f"{path} {UNSAFE_COMMIT_PATH_RULE}" in result.stderr


@pytest.mark.parametrize(
    "body",
    [
        pytest.param('"Pins `id` in the usage text."', id="backtick"),
        pytest.param('"Pins $(id) in the usage text."', id="dollar-paren"),
    ],
)
def test_blocks_a_double_quoted_message_the_shell_substitutes_into_and_says_to_single_quote_it(repo, body):
    result = run_hook(f'git commit -m "{SUBJECT}" -m {body} {TRAILER} -- notes.txt', repo)

    assert_blocked(result)
    assert "substitution" in result.stderr, result.stderr
    assert "single-quote" in result.stderr, result.stderr
    assert "quote or drop the glob" not in result.stderr


def test_block_message_for_a_commit_lists_only_message_forms_never_a_message_file(repo):
    result = run_hook(f'git commit -m "{SUBJECT}" {TRAILER} notes.txt', repo)

    assert_blocked(result)
    assert "Allowed forms:" in result.stderr
    assert [line for line in result.stderr.splitlines() if "-F" in line or "--file" in line] == []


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
def test_blocks_pinned_pushes_outside_the_single_fast_forward_form(repo, arguments):
    oid = "a07eb314" * 5
    assert_blocked(run_hook("git push origin " + arguments.format(oid=oid, commit=f"{oid}^{{commit}}"), repo))


def test_block_message_names_the_line_selection_form_of_the_chain(repo):
    result = run_hook(f"{DIFF_CHECK} || git-hunk stage 2a70dfa0 -l 4-11 && {COMMIT}", repo)
    assert_blocked(result)
    assert "git-hunk stage <id> -l <lines>" in result.stderr, result.stderr


# Chain staging steps: several &&-joined steps feed one commit


def test_allows_a_chain_that_stages_whole_files_then_selected_lines_of_another_file(repo):
    command = f"{DIFF_CHECK} && git add notes.txt docs/guide.md && git-hunk stage 2a70dfa0 -l 4-11 && {COMMIT}"
    assert_allowed(run_hook(command, repo))


def test_block_message_says_the_chain_takes_several_staging_steps(repo):
    result = run_hook(f"{DIFF_CHECK} || git add notes.txt && {COMMIT}", repo)
    assert_blocked(result)
    assert "[&& <step> ...]" in result.stderr, result.stderr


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
def test_allows_each_listed_form(repo, command):
    assert_allowed(run_hook(command, repo))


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
def test_blocks_each_unlisted_form(repo, command):
    assert_blocked(run_hook(command, repo))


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
def test_allows_creating_a_scratch_repository_with_git_init(repo, command):
    assert_allowed(run_hook(command, repo))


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
def test_blocks_git_init_options_and_directories_outside_the_scratch_form(repo, command):
    assert_blocked(run_hook(command, repo))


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
def test_allows_setting_the_commit_identity_of_a_repository(repo, command):
    assert_allowed(run_hook(command, repo))


@pytest.mark.parametrize(
    "command",
    [
        pytest.param("git config --get user.email", id="legacy get of one key"),
        pytest.param("git config --global --get-regexp '^alias'", id="legacy regexp get in the global scope"),
        pytest.param("git config --list --show-origin", id="legacy list with origins"),
        pytest.param("git config list --local", id="list subcommand in the local scope"),
    ],
)
def test_keeps_allowing_read_only_config_forms_beside_the_identity_writes(repo, command):
    assert_allowed(run_hook(command, repo))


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
def test_blocks_config_writes_other_than_the_commit_identity(repo, command):
    assert_blocked(run_hook(command, repo))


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


# Commit content


def test_blocks_commit_without_attribution_trailer(repo):
    result = run_hook(f'git commit -m "{SUBJECT}"', repo)
    assert_blocked(result)
    assert "Co-Authored-By" in result.stderr


# Only a Codex payload carries a turn_id.
CODEX_PAYLOAD = {"turn_id": "turn-7"}
OPENAI_ATTRIBUTION = "Co-Authored-By: GPT-6 Codex <noreply@openai.com>"


def test_accepts_the_openai_noreply_trailer_on_a_codex_commit(repo):
    command = f'git commit -m "{SUBJECT}" -m "{OPENAI_ATTRIBUTION}"'
    assert_allowed(run_hook(command, repo, CODEX_PAYLOAD))


def test_blocks_the_openai_noreply_trailer_on_a_claude_code_commit(repo):
    command = f'git commit -m "{SUBJECT}" -m "{OPENAI_ATTRIBUTION}"'
    result = run_hook(command, repo)
    assert_blocked(result)
    assert "Co-Authored-By" in result.stderr


def test_blocks_the_anthropic_noreply_trailer_on_a_codex_commit(repo):
    result = run_hook(COMMIT, repo, CODEX_PAYLOAD)
    assert_blocked(result)
    assert "Co-Authored-By" in result.stderr


def test_tells_a_codex_commit_to_use_the_openai_noreply_trailer(repo):
    result = run_hook(f'git commit -m "{SUBJECT}"', repo, CODEX_PAYLOAD)
    assert_blocked(result)
    assert "<noreply@openai.com>" in result.stderr
    assert "Claude" not in result.stderr


def test_tells_a_claude_code_commit_to_use_the_claude_trailer(repo):
    result = run_hook(f'git commit -m "{SUBJECT}"', repo)
    assert_blocked(result)
    assert "Co-Authored-By: Claude" in result.stderr


@pytest.mark.parametrize(
    "command",
    [
        pytest.param("git push --force origin feature-x", id="force push"),
        pytest.param("git reset --hard HEAD~1", id="hard reset"),
        pytest.param("git clean -fd", id="clean"),
    ],
)
def test_denies_a_codex_shell_command_the_guard_denies_on_claude(repo, command):
    claude = run_hook(command, repo)
    codex = run_hook(command, repo, {**CODEX_PAYLOAD, "hook_event_name": "PreToolUse", "tool_use_id": "call-1"})

    assert_blocked(claude)
    assert_blocked(codex)
    assert codex.stderr == claude.stderr


def test_blocks_attribution_glued_onto_a_body_line(repo):
    result = run_hook(f'git commit -m "{SUBJECT}" -m "Explain the change. {ATTRIBUTION}"', repo)
    assert_blocked(result)


def test_allows_message_file_whose_last_paragraph_is_the_trailer(repo):
    (repo / "msg.txt").write_text(f"{SUBJECT}\n\nExplain the change.\n\n{ATTRIBUTION}\n", encoding="utf-8")
    assert_allowed(run_hook("git commit -F msg.txt", repo))


@pytest.mark.parametrize(
    "message_option",
    [
        pytest.param("-F {path}", id="-F"),
        pytest.param("--file {path}", id="--file"),
    ],
)
def test_allows_message_file_given_by_absolute_path(repo, tmp_path_factory, message_option):
    message_file = tmp_path_factory.mktemp("message") / "msg.txt"
    message_file.write_text(f"{SUBJECT}\n\n{ATTRIBUTION}\n", encoding="utf-8")
    command = f"git commit {message_option.format(path=message_file)}"
    assert_allowed(run_hook(command, repo))


def test_allows_a_message_that_names_git_push_in_its_subject(repo):
    assert_allowed(run_hook(f'git commit -m "docs: mention git push in readme" {TRAILER}', repo))


def test_allows_subject_of_exactly_64_characters(repo):
    subject = "fix(git-guard): stop a commit whose subject is longer than a cap"
    assert_allowed(run_hook(f'git commit -m "{subject}" {TRAILER}', repo))


def test_blocks_subject_over_64_characters_with_the_lib_reason(repo):
    long_subject = "fix(git-guard): stop a commit whose subject is longer than a cap."
    result = run_hook(f'git commit -m "{long_subject}" {TRAILER}', repo)
    assert_blocked(result)
    assert "over the 64-character cap" in result.stderr


# Ways around the guard: an agent that rewords a blocked command
# until it passes. Each case would have run a guarded git
# command, or discarded work, without being checked.


@pytest.mark.parametrize(
    "command",
    [
        pytest.param(
            "echo \"<<'EOF'\"\ngit push --force origin master", id="heredoc opener inside quotes"
        ),
        pytest.param(
            "echo hi # <<'EOF'\ngit push --force origin master", id="heredoc opener inside a comment"
        ),
        pytest.param("echo `git push -f`", id="backtick substitution behind echo"),
        pytest.param('echo "`git push -f`"', id="backtick substitution inside double quotes"),
        pytest.param('echo "$(git push -f)"', id="command substitution inside double quotes"),
        pytest.param("git -c alias.p=push p --force origin master", id="alias defined with -c"),
        pytest.param("git -c color.ui=always log", id="any -c global"),
        pytest.param("git --config-env=alias.p=P p origin master", id="alias defined with --config-env"),
        pytest.param('git config alias.p "push --force"', id="git config writes an alias"),
        pytest.param(
            "GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=alias.p GIT_CONFIG_VALUE_0=push git p -f origin master",
            id="alias defined through GIT_CONFIG environment variables",
        ),
        pytest.param("g''it push --force origin master", id="empty quotes splitting the word git"),
        pytest.param(f"{DIFF_CHECK} && git add notes.txt && git commit --amend {TRAILER}", id="chain with --amend"),
        pytest.param(
            f"{DIFF_CHECK} && git add notes.txt && git commit --no-verify -m x {TRAILER}", id="chain with --no-verify"
        ),
        pytest.param("git restore ./", id="restore ./"),
        pytest.param("git restore :/", id="restore :/"),
        pytest.param("git restore ':(top)'", id="restore :(top) magic"),
        pytest.param("git restore '*'", id="restore glob"),
        pytest.param("git restore sub/..", id="restore path that resolves to the root"),
        pytest.param("git restore ..", id="restore the parent directory"),
        pytest.param("git checkout -- ./", id="checkout -- ./"),
        pytest.param("git checkout -- ':/'", id="checkout -- :/"),
        pytest.param("git checkout HEAD -- '*.txt'", id="checkout -- glob"),
        pytest.param("git push origin refs/heads/main", id="push refs/heads/main"),
        pytest.param("git push origin heads/master", id="push heads/master"),
        pytest.param("git push origin Main", id="push main in another case"),
        pytest.param("git push origin @", id="push @"),
        pytest.param("git push origin 'feature@{1}'", id="push a reflog form"),
        pytest.param("git push origin feature~1", id="push a ~ form"),
        pytest.param("git push origin feature^", id="push a ^ form"),
        pytest.param("git checkout notes.txt", id="checkout of an existing file name"),
        pytest.param("env git push --force origin master", id="env prefix"),
        pytest.param("command git push --force origin master", id="command prefix"),
        pytest.param("exec git reset --hard", id="exec prefix"),
        pytest.param("nohup git push --force origin master", id="nohup prefix"),
        pytest.param("time git clean -fdx", id="time prefix"),
        pytest.param("nice git checkout .", id="nice prefix"),
        pytest.param("sudo git push --force origin master", id="sudo prefix"),
        pytest.param("echo push --force origin master | xargs git", id="xargs feeds the subcommand to git"),
        pytest.param("git pu?h --force origin master", id="glob spelling the subcommand"),
        pytest.param("git config include.path /tmp/aliases", id="git config writes include.path"),
        pytest.param("git config includeIf.gitdir:/tmp/.path /tmp/aliases", id="git config writes includeIf"),
        pytest.param(
            "echo \"; cat <<'EOF'\n\"; git push --force origin master\nEOF", id="cat opener inside an open quote"
        ),
        pytest.param("git checkout ':/'", id="checkout of a pathspec magic name"),
        pytest.param("git checkout '*.txt'", id="checkout of a glob"),
        pytest.param("echo `g''it push -f origin master`", id="backtick with git split by quotes"),
        pytest.param("x=`g''it push -f origin master`", id="backtick in an assignment"),
        pytest.param('echo "$(g\\it push -f origin master)"', id="substitution with git split by a backslash"),
        pytest.param("P=push; git $P --force origin master", id="variable as the subcommand"),
        pytest.param("git $'push' --force origin master", id="ANSI-C quoted subcommand"),
        pytest.param("gi\\\nt push --force origin master", id="backslash-newline splitting git"),
        pytest.param(
            "c(){ git push --force origin master; }; c", id="shell function wrapping git"
        ),
        pytest.param("cat <(git push --force origin master)", id="process substitution"),
        pytest.param("FOO=1 git push origin main", id="assignment prefix before git"),
        pytest.param(
            f"git config core.hooksPath /dev/null && {COMMIT}", id="git config switching hooks off before a commit"
        ),
        pytest.param(f"GIT_DIR=/tmp/other/.git {COMMIT}", id="GIT_DIR pointing the commit at another repository"),
        pytest.param(f'git --git-dir=/tmp/other/.git commit -m "{SUBJECT}" {TRAILER}', id="--git-dir global option"),
        pytest.param(f'git --work-tree=/tmp/other commit -m "{SUBJECT}" {TRAILER}', id="--work-tree global option"),
    ],
)
def test_blocks_each_way_around_the_guard(repo, command):
    assert_blocked(run_hook(command, repo))


def test_blocks_a_prefixed_git_and_prints_the_allowed_forms(repo):
    result = run_hook("env git push origin feature", repo)
    assert_blocked(result)
    assert "Allowed forms:" in result.stderr


def test_block_message_for_cd_before_the_chain_names_git_C_as_the_way_to_target_another_directory(repo):
    result = run_hook(f"cd {repo} && git add notes.txt && {COMMIT}", repo)
    assert_blocked(result)
    assert "git -C <dir>" in result.stderr, result.stderr


def test_blocks_restore_of_the_repository_root_by_absolute_path(repo):
    assert_blocked(run_hook(f"git restore {repo}", repo))


def test_blocks_checkout_of_an_existing_directory_and_names_the_safe_commands(repo):
    (repo / "src").mkdir()
    result = run_hook("git checkout src", repo)
    assert_blocked(result)
    assert "git restore" in result.stderr and "git switch" in result.stderr


@pytest.mark.parametrize(
    "command",
    [
        pytest.param('"$HOME/bin/tool" --help', id="variable in command position without git"),
        pytest.param("git restore sub/notes.txt", id="restore of a named path in a subdirectory"),
        pytest.param("git push origin refs/heads/feature/main-menu:refs/heads/feature/main-menu", id="push a branch whose name contains main"),
        pytest.param(
            "gh pr create --title t --body \"$(cat <<'EOF'\nRun git add, then git commit and git push.\nEOF\n)\"",
            id="pull request body in a cat heredoc that mentions git commit",
        ),
        pytest.param(
            "cat > notes.md <<'EOF'\nthen git push --force origin master\nEOF", id="cat heredoc written to a file"
        ),
    ],
)
def test_still_allows_near_misses(repo, command):
    assert_allowed(run_hook(command, repo))


# A plain search runs no program, so a guarded word it names is
# only the text it looks for. rg counts as plain only while no
# RIPGREP_CONFIG_PATH config can add a program option to it.

RG_CONFIG_VARIABLE = "RIPGREP_CONFIG_PATH"


def get_environment_without_rg_config():
    return {name: value for name, value in os.environ.items() if name != RG_CONFIG_VARIABLE}


@pytest.mark.parametrize(
    "command",
    [
        pytest.param('grep -n "restore" check-git-commands.py', id="grep for restore in the git guard"),
        pytest.param("egrep -n push git-notes.txt", id="egrep for push in a git-named file"),
        pytest.param("fgrep -rn reset hooks/git", id="fgrep for reset under a git-named folder"),
        pytest.param("rg -n checkout check-git-commands.py", id="rg for checkout with no program option"),
        pytest.param("grep -n restore check-git-commands.py | head -5", id="grep for restore piped to head"),
    ],
)
def test_allows_a_plain_search_whose_pattern_is_a_guarded_git_word(repo, command):
    assert_allowed(run_hook(command, repo, env=get_environment_without_rg_config()))


@pytest.mark.parametrize(
    "command",
    [
        pytest.param("rg --pre ./x.sh restore check-git-commands.py", id="rg running a preprocessor"),
        pytest.param("rg --pre=./x.sh restore check-git-commands.py", id="rg running a preprocessor given with ="),
        pytest.param("rg --hostname-bin ./x.sh restore check-git-commands.py", id="rg running a hostname program"),
    ],
)

def test_allows_an_rg_search_with_program_options_and_no_git_invocation(repo, command):
    assert_allowed(run_hook(command, repo, env=get_environment_without_rg_config()))


def test_allows_an_rg_search_whose_config_can_add_a_program(repo):
    config = repo / "ripgreprc"
    config.write_text("--pre=./x.sh\n", encoding="utf-8")
    environment = {**get_environment_without_rg_config(), RG_CONFIG_VARIABLE: str(config)}
    assert_allowed(run_hook("rg -n restore check-git-commands.py", repo, env=environment))


@pytest.mark.parametrize(
    "command",
    [
        "grep restore f && git restore .",
        "grep -l x check-git-commands.py | xargs git commit",
    ],
)
def test_blocks_a_search_followed_by_a_literal_git_command(repo, command):
    assert_blocked(run_hook(command, repo))


# A redirect target is a file name, never a command name

REAL_WORLD_SPEC_CHECK = (
    "s=/a/spec.md; sp=/tmp/x; ~/.claude/skills/x/check.sh --spec-only \"$s\" > \"$sp/gates.txt\" 2>&1;"
    " rc=$?; echo \"exit: $rc\"; grep -c '^### AC-' \"$s\"; wc -l < \"$s\";"
    " grep -nE 'push or not|declined' \"$s\" | head; cp \"$s\" \"$sp/spec_after_round3.md\"; exit $rc"
)


@pytest.mark.parametrize(
    "command",
    [
        pytest.param('wc -l < "$s"; grep -n "push or not" f.md', id="input read from a variable-named file"),
        pytest.param('x.sh > "$sp/g.txt"; grep -n "push or not" f.md', id="output written to a variable-named file"),
        pytest.param('x.sh >> "$sp/g.txt"; grep -n "push or not" f.md', id="output appended to a variable-named file"),
        pytest.param('x.sh 2> "$sp/err.txt"; grep -n "push or not" f.md', id="errors written to a variable-named file"),
        pytest.param('x.sh &> "$sp/all.txt"; grep -n "push or not" f.md', id="all output written to a variable-named file"),
        pytest.param(REAL_WORLD_SPEC_CHECK, id="spec check saving its output under a variable-named scratchpad"),
    ],
)
def test_allows_a_redirect_to_a_variable_named_file_beside_a_quoted_guarded_word(repo, command):
    assert_allowed(run_hook(command, repo))


@pytest.mark.parametrize(
    "command",
    [
        pytest.param("X=git; $X push", id="variable command name"),
        pytest.param('x.sh > "$sp/g"; $X push', id="variable command name after an earlier redirect"),
        pytest.param('> "$f" $X push', id="variable command name after a redirect in the same command"),
        pytest.param('$X > "$f" push', id="variable command name before a redirect in the same command"),
        pytest.param('hub > "$f" push', id="another command whose argument follows a redirect"),
    ],
)
def test_leaves_dynamic_and_non_git_commands_with_redirects_alone(repo, command):
    assert_allowed(run_hook(command, repo))


@pytest.mark.parametrize(
    "command",
    [
        pytest.param("git >f push origin main", id="output redirect before push"),
        pytest.param("git > f push", id="spaced output redirect before push"),
        pytest.param("git 2>/dev/null push", id="error redirect with its fd number before push"),
        pytest.param("git -C . >f reset --hard", id="redirect after the -C option before reset"),
        pytest.param("git -C >f . reset --hard", id="redirect inside the -C option before reset"),
        pytest.param("git >f commit -m x", id="redirect before commit"),
    ],
)
def test_blocks_a_redirect_between_git_and_its_subcommand(repo, command):
    assert_blocked(run_hook(command, repo))


@pytest.mark.parametrize(
    "command",
    [
        pytest.param("X=git; git status;>f $X push", id="semicolon glued to a redirect"),
        pytest.param("git log &&>f $X push", id="and-list glued to a redirect"),
        pytest.param("git log |>f $X push", id="pipe glued to a redirect"),
    ],
)
def test_blocks_a_command_separator_glued_to_a_redirect(repo, command):
    assert_blocked(run_hook(command, repo))


@pytest.mark.parametrize(
    "command",
    [
        pytest.param("git push >f origin main", id="redirect right after push"),
        pytest.param("git push origin >f main", id="redirect between push's remote and branch"),
        pytest.param("git reset >f --hard", id="redirect right after reset"),
        pytest.param("git clean >f -fd", id="redirect right after clean"),
        pytest.param("2>f git push origin main", id="error redirect before git"),
        pytest.param("git push origin main", id="plain push to main"),
        pytest.param("git reset --hard", id="plain hard reset"),
    ],
)
def test_still_blocks_an_unlisted_push_reset_or_clean_form_with_or_without_a_redirect(repo, command):
    assert_blocked(run_hook(command, repo))


@pytest.mark.parametrize(
    "command",
    [
        pytest.param("git log --oneline > log.txt 2>&1; echo done", id="git output and errors saved to a file"),
        pytest.param("git status &>/dev/null && echo tidy", id="git all output discarded before an and-list"),
    ],
)
def test_blocks_even_read_only_git_commands_with_redirects(repo, command):
    assert_blocked(run_hook(command, repo))


def test_allows_a_commit_with_an_over_width_staged_source_comment(repo):
    subprocess.run(["git", "-C", str(repo), "add", "notes.txt"], check=True)
    subprocess.run(
        ["git", "-C", str(repo), "-c", "commit.gpgsign=false", "commit", "-q", "-m", "Add notes"], check=True
    )
    (repo / "f.sh").write_text(
        "# this standalone comment line runs well past the sixty-four character cap\n",
        encoding="utf-8",
    )
    subprocess.run(["git", "-C", str(repo), "add", "f.sh"], check=True)
    assert_allowed(run_hook(COMMIT, repo))


# Gitignored runtime folders


@pytest.mark.parametrize(
    "staged_path",
    [
        pytest.param(
            "configs/ai-docs/agents-cli/skills/improve-from-user/learning-store/2026-11-23.jsonl",
            id="a day file inside the learning store",
        ),
        pytest.param(
            "configs/ai-docs/agents-cli/skills/improve-from-user/run-values/pr-101.json",
            id="a saved run value inside run-values",
        ),
        pytest.param(
            "configs/ai-docs/agents-cli/skills/usage-audit/review-pointers/hmac-secret",
            id="the id secret inside review-pointers",
        ),
        pytest.param(
            "configs/ai-docs/agents-cli/skills/quality-gate/task-review-locks/12.json",
            id="a lock file inside the quality-gate task review locks",
        ),
        pytest.param(
            "configs/ai-docs/agents-cli/skills/watch-pr/watch-locks/pr-101.json",
            id="a lock file inside the watch-pr watch locks",
        ),
        pytest.param(
            "configs/ai-docs/agents-cli/skills/watch-pr/watch-state/acme-org__shop-api-101.json",
            id="a state file inside the watch-pr watch state",
        ),
        pytest.param(
            "configs/ai-docs/agents-cli/skills/watch-pr/clones/shop-api/README.md",
            id="a file inside a watch-pr clone",
        ),
        pytest.param(
            "./configs/ai-docs/agents-cli/skills/improve-from-user/learning-store/../learning-store/2026-11-23.jsonl",
            id="a learning store path spelled with dot segments",
        ),
    ],
)
def test_should_refuse_a_claude_commit_that_stages_a_path_inside_any_gitignored_runtime_folder(repo, staged_path):
    command = f"{DIFF_CHECK} && git add {staged_path} && {COMMIT}"
    result = run_hook(command, repo)
    assert_blocked(result)
    assert "gitignored" in result.stderr


@pytest.mark.parametrize(
    "commit_command",
    [
        pytest.param(COMMIT, id="a plain commit with messages"),
        pytest.param(ADD_CHAIN, id="the add chain staging another file"),
    ],
)
def test_should_refuse_a_claude_commit_when_an_earlier_forced_add_left_a_review_pointers_path_in_the_index(
    repo, commit_command
):
    secret = repo / "configs/ai-docs/agents-cli/skills/usage-audit/review-pointers/hmac-secret"
    secret.parent.mkdir(parents=True)
    secret.write_text("0123456789abcdef\n", encoding="utf-8")
    subprocess.run(["git", "-C", str(repo), "add", "-f", str(secret)], check=True)

    result = run_hook(commit_command, repo)

    assert_blocked(result)
    assert "gitignored" in result.stderr


def test_should_allow_a_claude_commit_when_the_index_holds_only_paths_outside_the_gitignored_runtime_folders(repo):
    subprocess.run(["git", "-C", str(repo), "add", "notes.txt"], check=True)

    result = run_hook(COMMIT, repo)

    assert_allowed(result)


# Execute bit on staged shebang scripts

SHEBANG_SCRIPT = "#!/usr/bin/env python3\nprint('sync done')\n"
EXECUTABLE_MODE = 0o755
DATA_FILE_MODE = 0o644


def write_file(path, text, mode):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    path.chmod(mode)
    return path


def add_chain(staged_path, repo_dir=None):
    """The commit chain staging one path, with every git step
    run through -C <repo_dir> when one is given."""
    git = f"git -C {repo_dir}" if repo_dir else "git"
    commit = COMMIT.replace("git", git, 1)
    return f"{git} diff --cached --quiet && {git} add {staged_path} && {commit}"


def test_should_deny_a_chain_that_stages_a_shebang_script_lacking_the_execute_bit(repo):
    script = write_file(repo / "scripts/get-sync-report.py", SHEBANG_SCRIPT, DATA_FILE_MODE)

    result = run_hook(add_chain("scripts/get-sync-report.py"), repo)

    assert_blocked(result)
    assert "scripts/get-sync-report.py" in result.stderr
    assert f"chmod +x {script}" in result.stderr


def test_should_deny_a_chain_that_stages_a_directory_holding_a_shebang_script_lacking_the_execute_bit(repo):
    script = write_file(repo / "scripts/nested/get-sync-report.py", SHEBANG_SCRIPT, DATA_FILE_MODE)

    result = run_hook(add_chain("scripts"), repo)

    assert_blocked(result)
    assert "scripts/nested/get-sync-report.py" in result.stderr
    assert f"chmod +x {script}" in result.stderr


def test_should_allow_a_chain_that_stages_a_directory_whose_only_non_executable_script_is_unchanged(repo):
    """An unchanged tracked 644 shebang script must not block
    git add of its directory: git stages nothing for it."""
    write_file(repo / "scripts/old-report.py", SHEBANG_SCRIPT, DATA_FILE_MODE)
    for step in (["add", "scripts/old-report.py"], ["commit", "-q", "-m", "seed"]):
        subprocess.run(["git", "-C", str(repo), *step], check=True)
    write_file(repo / "scripts/changed-notes.txt", "baseline: 42 findings\n", DATA_FILE_MODE)

    result = run_hook(add_chain("scripts"), repo)

    assert_allowed(result)


def test_should_never_run_a_command_a_nested_repository_config_sets_as_its_fsmonitor(repo, tmp_path_factory):
    """The operand holds a repository whose own config names a
    command to run when git reads its index."""
    marker = tmp_path_factory.mktemp("marker") / "fsmonitor-ran"
    nested = repo / "vendor"
    nested.mkdir()
    write_file(nested / "tracked.txt", "one\n", DATA_FILE_MODE)
    for step in (
        ["init", "-q"],
        ["add", "tracked.txt"],
        ["-c", "user.name=Ada", "-c", "user.email=ada@example.com", "commit", "-q", "-m", "seed"],
        ["config", "core.fsmonitor", f"touch {marker}; true"],
    ):
        subprocess.run(["git", "-C", str(nested), *step], check=True)
    write_file(nested / "tracked.txt", "two\n", DATA_FILE_MODE)

    run_hook(add_chain("vendor"), repo)

    assert not marker.exists(), "the nested repository's fsmonitor command ran"


@pytest.mark.parametrize(
    "text, mode",
    [
        pytest.param(SHEBANG_SCRIPT, EXECUTABLE_MODE, id="an executable shebang script"),
        pytest.param("baseline: 42 findings\n", DATA_FILE_MODE, id="a data file with no shebang at 644"),
    ],
)
def test_should_allow_a_chain_that_stages_an_executable_script_or_a_non_script_data_file(repo, text, mode):
    write_file(repo / "scripts/staged-file", text, mode)

    result = run_hook(add_chain("scripts/staged-file"), repo)

    assert_allowed(result)


def test_should_check_the_execute_bit_of_the_file_in_the_git_C_repository_not_the_cwd(repo, tmp_path_factory):
    """The cwd holds an executable copy under the same name, so
    a check reading the cwd instead of -C <dir> would allow."""
    cwd = tmp_path_factory.mktemp("cwd")
    write_file(cwd / "get-sync-report.py", SHEBANG_SCRIPT, EXECUTABLE_MODE)
    script = write_file(repo / "get-sync-report.py", SHEBANG_SCRIPT, DATA_FILE_MODE)

    result = run_hook(add_chain("get-sync-report.py", repo_dir=repo), cwd)

    assert_blocked(result)
    assert f"chmod +x {script}" in result.stderr


@pytest.fixture(scope="module")
def guard():
    """The guard loaded in-process, so tests call its
    functions and a mutation tool can trace them."""
    spec = importlib.util.spec_from_file_location("claude_git_guard_under_test", HOOK)
    if spec is None or spec.loader is None:
        raise ImportError(f"cannot load the guard from {HOOK}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_should_raise_blocked_with_the_trailer_placeholder_left_for_main_to_fill(guard):
    with pytest.raises(guard.Blocked) as blocked:
        guard.block(guard.ATTRIBUTION_RULE)

    assert guard.TRAILER_PLACEHOLDER in str(blocked.value)


# Broad git add: staging by anything but named paths


STAGE_NAMED_PATHS_RULE = "stage only named paths"


def assert_blocked_for_broad_add(result):
    assert_blocked(result)
    assert STAGE_NAMED_PATHS_RULE in result.stderr, result.stderr


@pytest.mark.parametrize(
    "command",
    [
        pytest.param("git add -A", id="short all-files flag"),
        pytest.param("git add --all", id="long all-files flag"),
    ],
)
def test_should_refuse_staging_every_change_with_the_all_files_flag_short_or_long(repo, command):
    assert_blocked_for_broad_add(run_hook(command, repo))


@pytest.mark.parametrize("command", ["git add -Av", "git add -vA", "git add -nAf notes.txt"])
def test_should_refuse_the_all_files_flag_bundled_with_other_short_flags(repo, command):
    assert_blocked_for_broad_add(run_hook(command, repo))


@pytest.mark.parametrize("command", ["git add .", "git add ./"])
def test_should_refuse_staging_the_whole_tree_by_its_current_directory_path(repo, command):
    assert_blocked_for_broad_add(run_hook(command, repo))


def test_should_refuse_the_current_directory_named_after_the_end_of_options_marker(repo):
    assert_blocked_for_broad_add(run_hook("git add -- .", repo))


@pytest.mark.parametrize("command", ["git -C {other} add .", "git -C {other} add -A"])
def test_should_refuse_a_whole_tree_add_aimed_at_another_directory(repo, tmp_path_factory, command):
    other = tmp_path_factory.mktemp("other")

    assert_blocked_for_broad_add(run_hook(command.format(other=other), repo))


def test_should_refuse_staging_the_whole_tree_by_its_top_level_pathspec(repo):
    assert_blocked_for_broad_add(run_hook("git add :/", repo))


def test_should_refuse_staging_the_whole_tree_by_a_match_everything_wildcard(repo):
    assert_blocked_for_broad_add(run_hook("git add '*'", repo))


@pytest.mark.parametrize(
    "command",
    [
        pytest.param("git add notes.txt", id="one named file on its own"),
        pytest.param("git add -- notes.txt", id="one named file after the end-of-options marker"),
    ],
)
def test_should_allow_staging_one_named_file_on_its_own(repo, command):
    assert_allowed(run_hook(command, repo))


def test_should_allow_the_diff_check_stage_named_file_and_commit_chain_as_before(repo):
    assert_allowed(run_hook(ADD_CHAIN, repo))


@pytest.mark.parametrize("command", ["git add -u notes.txt", "git add --update notes.txt"])
def test_should_allow_update_staging_limited_to_a_named_path(repo, command):
    assert_allowed(run_hook(command, repo))


@pytest.mark.parametrize("command", ["yarn add left-pad", "npm install && yarn add -D vitest"])
def test_should_allow_a_package_managers_own_add_command(repo, command):
    assert_allowed(run_hook(command, repo))


@pytest.mark.parametrize("command", ["git add -u", "git add -uv"])
def test_should_refuse_update_staging_with_no_path_named(repo, command):
    assert_blocked_for_broad_add(run_hook(command, repo))


def test_should_refuse_update_staging_by_its_long_flag_with_no_path_named(repo):
    assert_blocked_for_broad_add(run_hook("git add --update", repo))


def test_should_refuse_a_parent_directory_path_that_reaches_the_repository_root_from_a_subdirectory(repo):
    subdirectory = repo / "hooks"
    subdirectory.mkdir()

    assert_blocked_for_broad_add(run_hook("git add ..", subdirectory))


def test_should_refuse_an_add_command_whose_quoting_the_shell_word_splitter_cannot_parse(repo):
    assert_blocked(run_hook("git add 'notes.txt", repo))


@pytest.mark.parametrize("command", ["git add x/..", "git add ./.", "git add ../hooks"])
def test_should_refuse_a_path_that_normalizes_to_the_current_directory_or_above_the_repository_from_a_subdirectory(
    repo, command
):
    subdirectory = repo / "hooks"
    subdirectory.mkdir()

    assert_blocked_for_broad_add(run_hook(command, subdirectory))


@pytest.mark.parametrize(
    "command",
    [
        pytest.param("git add $(git ls-files -o)", id="paths from a dollar-parenthesis substitution"),
        pytest.param('git add "$(git ls-files -o)"', id="paths from a quoted dollar-parenthesis substitution"),
        pytest.param("git add `git ls-files -o`", id="paths from a backtick substitution"),
        pytest.param("git add --pathspec-from-file=list.txt", id="paths read from a file, equals form"),
        pytest.param("git add --pathspec-from-file list.txt", id="paths read from a file, separate-word form"),
        pytest.param("git ls-files -o | xargs git add", id="paths piped into xargs"),
        pytest.param("git add $FILES", id="paths held in a variable"),
        pytest.param('git add "$F"', id="paths held in a quoted variable"),
        pytest.param("git add $((1))", id="paths from an arithmetic expansion"),
    ],
)
def test_should_refuse_an_add_whose_paths_come_from_outside_its_own_words(repo, command):
    assert_blocked(run_hook(command, repo))


@pytest.mark.parametrize(
    "command",
    [
        pytest.param("git add '?*'", id="question mark and star"),
        pytest.param("git add '**'", id="double star"),
        pytest.param("git add 'src/*.py'", id="narrow star glob"),
        pytest.param("git add 'file?.txt'", id="question mark in a name"),
        pytest.param("git add 'file[12].txt'", id="character class"),
    ],
)
def test_should_refuse_an_add_path_holding_a_glob_character(repo, command):
    assert_blocked_for_broad_add(run_hook(command, repo))


def test_should_judge_an_add_paths_against_the_directory_named_by_dash_c(repo):
    (repo / "hooks").mkdir()

    # ../a.txt leaves the repository from the repo root but
    # names a file inside it from hooks, so only a guard that
    # honors -C can allow it.
    assert_allowed(run_hook("git -C hooks add ../a.txt", repo))


@pytest.mark.parametrize("command", ["git add --al", "git add --no-ign", "git add --pathspec-fr=f"])
def test_should_refuse_an_abbreviated_long_option_that_widens_the_add(repo, command):
    assert_blocked_for_broad_add(run_hook(command, repo))


def test_should_refuse_a_magic_pathspec_add(repo):
    assert_blocked_for_broad_add(run_hook("git add ':!x'", repo))


def test_should_refuse_an_add_whose_second_dash_c_makes_the_named_path_the_directory_itself(repo):
    (repo / "a" / "b").mkdir(parents=True)

    # With only the first -C, ../b names a folder inside a/.
    # Joined, the directory is a/b, so ../b is that directory.
    assert_blocked(run_hook("git -C a -C b add ../b", repo))


@pytest.mark.parametrize("command", ["git add ..env", "git restore ..env"])
def test_should_allow_a_file_whose_name_merely_starts_with_two_dots(repo, command):
    (repo / "..env").write_text("A=1\n", encoding="utf-8")

    assert_allowed(run_hook(command, repo))


# Broad git add, in-process: each rule of get_broad_add_reason


UPDATE_RULE = "-u and --update with no path stage every tracked change"
ALL_RULE = "-A and --all stage every change"
PATHSPEC_FILE_RULE = "--pathspec-from-file reads paths"
SUBSTITUTION_RULE = "a command substitution supplies paths"
VARIABLE_RULE = "the paths are hidden in a variable"


@pytest.mark.parametrize(
    ("args", "reason"),
    [
        pytest.param(["-u"], UPDATE_RULE, id="short update flag, no path"),
        pytest.param(["--update"], UPDATE_RULE, id="long update flag, no path"),
        pytest.param(["-A"], ALL_RULE, id="short all-files flag"),
        pytest.param(["--all"], ALL_RULE, id="long all-files flag"),
        pytest.param(["--al"], ALL_RULE, id="abbreviated all-files flag"),
        pytest.param(["--no-ignore-removal"], ALL_RULE, id="the all-files flag spelled as its negated twin"),
        pytest.param(["--no-ign"], ALL_RULE, id="abbreviated negated twin of the all-files flag"),
        pytest.param(["--up"], UPDATE_RULE, id="abbreviated update flag, no path"),
        pytest.param(["-vA", "notes.txt"], ALL_RULE, id="all-files letter grouped with another flag"),
        pytest.param(["--pathspec-from-file=p.txt"], PATHSPEC_FILE_RULE, id="paths read from a file"),
        pytest.param(["--pathspec-fr=f"], PATHSPEC_FILE_RULE, id="abbreviated paths-from-file flag"),
        pytest.param(["notes.txt$"], SUBSTITUTION_RULE, id="word ending in a dollar sign"),
        pytest.param(["$(cat p.txt)"], SUBSTITUTION_RULE, id="dollar-parenthesis substitution"),
        pytest.param(["`cat p.txt`"], SUBSTITUTION_RULE, id="backtick substitution"),
        pytest.param(["$FILES"], VARIABLE_RULE, id="bare variable"),
        pytest.param(["${FILES}"], VARIABLE_RULE, id="braced variable"),
        pytest.param(["notes.txt", "a$B"], VARIABLE_RULE, id="variable inside a named word"),
    ],
)
def test_should_give_the_reason_for_an_add_that_stages_more_than_named_paths(guard, repo, args, reason):
    assert reason in guard.get_broad_add_reason(args, str(repo))


@pytest.mark.parametrize(
    "path",
    [
        pytest.param(".", id="dot"),
        pytest.param("./", id="dot slash"),
        pytest.param(":/", id="repository root pathspec"),
        pytest.param("*", id="bare star"),
        pytest.param("src/*.py", id="star glob"),
        pytest.param("notes?.txt", id="question-mark glob"),
        pytest.param("notes[12].txt", id="bracket glob"),
        pytest.param("..", id="parent of the repository root"),
        pytest.param("../../outside.txt", id="path climbing out of the repository"),
    ],
)
def test_should_give_a_reason_for_a_path_that_stages_the_whole_tree_or_a_glob(guard, repo, path):
    assert guard.get_broad_add_reason([path], str(repo)) is not None


@pytest.mark.parametrize("path", [":(top)", ":/*", ":!x", ":(exclude)x"])
def test_should_name_a_magic_pathspec_as_the_reason_to_refuse_a_path_starting_with_a_colon(guard, repo, path):
    assert "magic pathspec" in guard.get_broad_add_reason([path], str(repo))


def test_should_give_a_reason_for_a_path_that_climbs_back_to_its_own_subfolder(guard, repo):
    subfolder = repo / "src"
    (subfolder / "x").mkdir(parents=True)

    assert "stages the whole tree" in guard.get_broad_add_reason(["x/.."], str(subfolder))


def test_should_give_a_reason_for_a_path_that_climbs_from_a_subfolder_to_the_root(guard, repo):
    subfolder = repo / "src"
    subfolder.mkdir()

    assert "stages the whole tree" in guard.get_broad_add_reason([".."], str(subfolder))


@pytest.mark.parametrize(
    "args",
    [
        pytest.param(["-u", "notes.txt"], id="short update flag with a named path"),
        pytest.param(["--update", "notes.txt"], id="long update flag with a named path"),
        pytest.param(["notes.txt"], id="plain named file"),
        pytest.param(["src/module.py"], id="named file in a subfolder"),
        pytest.param(["--dry-run"], id="long flag whose spelling holds the update letter"),
        pytest.param(["--dry-run", "notes.txt"], id="dry run of a named file"),
        pytest.param(["--verbose", "notes.txt"], id="verbose staging of a named file"),
        pytest.param(["--intent-to-add", "notes.txt"], id="intent-to-add of a named file"),
        pytest.param(["--up", "notes.txt"], id="abbreviated update flag with a named path"),
        pytest.param(["--", "-A"], id="file named like a flag after the end of options"),
        pytest.param(["-p", "notes.txt"], id="short flag that stages nothing extra"),
    ],
)
def test_should_give_no_reason_for_an_add_of_named_paths(guard, repo, args):
    (repo / "src").mkdir()

    assert guard.get_broad_add_reason(args, str(repo)) is None


@pytest.mark.parametrize(
    "command",
    [
        "echo git add .",
        "grep -rn git add . src",
        pytest.param('grep -rn "git add ." docs || true', id="grep joined to a fallback by an OR"),
        pytest.param('echo "git add ." || true', id="echo joined to a fallback by an OR"),
        pytest.param("echo git add . >| out.txt", id="echo redirected with a clobber redirect"),
    ],
)
def test_should_allow_text_that_only_mentions_git_add_after_a_harmless_command(repo, command):
    assert_allowed(run_hook(command, repo))


@pytest.mark.parametrize(
    "command",
    [
        pytest.param('echo "git add ." | sh', id="echo piped into sh"),
        pytest.param("printf 'git add -A' | bash", id="printf piped into bash"),
        pytest.param("echo git add . | xargs sh -c", id="echo piped into xargs"),
        pytest.param("echo git add . |& sh", id="echo piped with stderr into sh"),
        pytest.param("sh <(echo git add .)", id="echo inside a process substitution"),
        pytest.param('echo "git add ." 2>&1 | sh', id="a redirect between the text and the pipe"),
        pytest.param("echo git add . >/dev/null | sh", id="a redirect to a file before the pipe"),
        pytest.param('(echo "git add .") | sh', id="a parenthesis group piped on"),
        pytest.param('{ echo "git add ."; } | sh', id="a brace group piped on"),
        pytest.param('sh <(cat <(echo "git add ."))', id="a nested process substitution"),
        pytest.param('(echo "git add .")|sh', id="an unspaced parenthesis group piped on"),
        pytest.param('(echo "git add .")|&sh', id="an unspaced parenthesis group piped with stderr"),
        pytest.param('(echo "git add ." 2>&1)|sh', id="a redirect inside a parenthesis group closed into a pipe"),
        pytest.param('({ echo "git add ."; })|sh', id="a brace group inside a parenthesis group closed into a pipe"),
    ],
)
def test_allows_text_naming_git_add_even_when_another_command_reads_it(repo, command):
    assert_allowed(run_hook(command, repo))


@pytest.mark.parametrize(
    "command",
    [
        pytest.param("sudo git add .", id="sudo"),
        pytest.param("exec git add x", id="exec with a named path"),
        pytest.param("env FOO=1 git add .", id="env with an assignment"),
    ],
)
def test_blocks_an_explicit_add_after_a_wrapper_prefix(repo, command):
    assert_blocked(run_hook(command, repo))


# Broad git add hidden in a shell string a wrapper runs


@pytest.mark.parametrize(
    "command",
    [
        pytest.param("xargs sh -c 'git add {}'", id="xargs running sh -c"),
        pytest.param("parallel 'git add {}'", id="parallel"),
        pytest.param("watch 'git add .'", id="watch"),
        pytest.param("ssh host 'git add .'", id="ssh"),
        pytest.param("su -c 'git add .'", id="su -c"),
        pytest.param("sh -c 'git add .'", id="sh -c"),
        pytest.param('bash -c "git add -A"', id="bash -c"),
    ],
)
def test_allows_git_add_text_in_a_wrapper_string(repo, command):
    assert_allowed(run_hook(command, repo))


@pytest.mark.parametrize(
    "command",
    ["xargs sh -c 'git add named.txt'", "watch 'git add named.txt'", "ssh host 'ls'", "su -c 'ls'"],
)
def test_should_allow_a_named_add_or_no_add_inside_a_wrapper_string(repo, command):
    assert_allowed(run_hook(command, repo))


@pytest.mark.parametrize(
    "command",
    [
        pytest.param("ssh host 'git commit -m x'", id="ssh"),
        pytest.param("watch 'git push origin master'", id="watch"),
        pytest.param("parallel 'git commit -m x'", id="parallel"),
        pytest.param("su -c 'git commit -m x'", id="su -c"),
    ],
)
def test_allows_commit_or_push_as_text_in_a_runner_string(repo, command):
    assert_allowed(run_hook(command, repo))


@pytest.mark.parametrize("command", ["ssh host 'git status'", "watch 'git log'"])
def test_should_allow_an_unguarded_git_command_inside_a_runner_string(repo, command):
    assert_allowed(run_hook(command, repo))


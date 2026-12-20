import shlex
from importlib import import_module
from pathlib import Path
from subprocess import run
from unittest.mock import Mock

import pytest


@pytest.fixture
def forms(monkeypatch):
    hooks_dir = Path(__file__).resolve().parents[1]
    monkeypatch.syspath_prepend(str(hooks_dir))
    return import_module("lib.git_guard_forms")


@pytest.mark.parametrize(
    "command",
    [
        "reset",
        "reset --soft HEAD~1",
        "reset --mixed -q -- notes.txt",
        "clean --dry-run",
        "clean -n",
        "clean -ndX -q",
        "branch --sort=-committerdate --format='%(refname:short)'",
        "branch -d feature-x",
        "branch --delete feature-x",
        "worktree add -b feature-x ../wt",
        "worktree add --detach ../wt HEAD",
        "worktree list --porcelain",
        "worktree remove ../wt",
        "worktree unlock ../wt",
        "worktree prune -n -v",
        "switch feature-x",
        "switch -c feature-x",
        "switch -c feature-x origin/main",
        "switch --create feature-x",
        "switch --detach HEAD",
        "merge --continue",
        "merge --abort",
        "merge --ff-only --no-edit feature-x",
        "merge -m 'Merge feature' feature-x",
        "merge --message 'Merge feature' feature-x",
        "rebase --continue",
        "rebase --abort",
        "rebase --skip",
        "rebase --update-refs origin/main",
        "rebase --onto origin/main HEAD~3 feature-x",
        "fetch origin",
        "fetch --depth=50 origin pull/1/head",
        "fetch --depth 001 --prune origin pull/1/head",
        "fetch -p --tags origin",
        "fetch --no-tags origin pull/1/head --depth 50",
        "cherry-pick --abort",
        "cherry-pick -n HEAD~1",
        "remote",
        "remote -v",
        "remote --verbose",
        "remote get-url origin",
        "config --local USER.NAME 'Ada Lovelace'",
        "config user.email ada.lovelace@example.com",
        "config get remote.origin.url",
        "config get --get-all --show-origin --show-scope --global user.email",
        "config list --local",
        "config list --system",
        "config --get user.email",
        "config --get-all user.email",
        "config --get-regexp '^alias'",
        "config --list --show-origin",
        "config --list --local --show-scope",
        "config --list --system",
        "config -l",
        "symbolic-ref HEAD",
        "symbolic-ref --quiet --short HEAD",
        "init",
        "init --quiet --initial-branch=main /tmp/scratch/demo-repo",
        "init --initial-branch=feature=v2 /tmp/scratch/demo-repo",
        "init /tmp/scratch/report=2025",
        "init -q -b main /tmp/scratch/demo-repo",
    ],
)
def test_allows_supported_forms(forms, command, tmp_path):
    subcommand, *arguments = shlex.split(command)

    assert forms.FORM_CHECKS[subcommand](arguments, str(tmp_path)) is None


@pytest.mark.parametrize(
    ("command", "rule"),
    [
        ("clean -d", "git clean must be a dry run (-n or --dry-run)"),
        ("clean -nf", "option -nf is not allowed"),
        ("clean -zn", "option -zn is not allowed"),
        ("clean --force", "option --force is not allowed"),
        ("worktree", "git worktree runs only add, list, remove, unlock or prune"),
        ("worktree lock ../wt", "git worktree runs only add, list, remove, unlock or prune"),
        ("worktree unlock", "wrong number of paths for git worktree unlock"),
        ("worktree unlock ../wt ../wt2", "wrong number of paths for git worktree unlock"),
        ("switch", "git switch takes a branch, -c <new-branch> [<start>] or --detach <ref>"),
        ("switch --detach -c feature-x", "git switch takes a branch, -c <new-branch> [<start>] or --detach <ref>"),
        ("switch --detach -c feature-x HEAD", "git switch takes a branch, -c <new-branch> [<start>] or --detach <ref>"),
        ("switch one two", "git switch takes a branch, -c <new-branch> [<start>] or --detach <ref>"),
        ("merge", "git merge takes one ref with --ff-only, --no-edit or -m <message>"),
        ("merge --ff-only --no-edit -m notes feature-x", "git merge takes one ref with --ff-only, --no-edit or -m <message>"),
        ("rebase one two", "git rebase takes one upstream, or --onto <new-base> <old-base> [<branch>]"),
        ("fetch", "git fetch names origin"),
        ("fetch upstream", "git fetch names origin"),
        ("fetch origin +main", "git fetch takes only source refs from origin"),
        ("fetch origin main:other", "git fetch takes only source refs from origin"),
        ("cherry-pick HEAD~1", "git cherry-pick supports --abort or -n <one ref>"),
        ("cherry-pick -n HEAD~2..HEAD", "git cherry-pick supports --abort or -n <one ref>"),
        ("cherry-pick -n HEAD^@", "git cherry-pick supports --abort or -n <one ref>"),
        ("cherry-pick -n HEAD^!", "git cherry-pick supports --abort or -n <one ref>"),
        ("cherry-pick -n HEAD^-", "git cherry-pick supports --abort or -n <one ref>"),
        ("cherry-pick -n --allow-empty", "git cherry-pick supports --abort or -n <one ref>"),
        ("cherry-pick -n one two", "git cherry-pick supports --abort or -n <one ref>"),
        ("remote get-url", "git remote supports -v or get-url <remote>"),
        ("remote get-url -x", "git remote supports -v or get-url <remote>"),
        ("remote add origin https://example.com/repo", "git remote supports -v or get-url <remote>"),
        ("symbolic-ref refs/heads/main", "git symbolic-ref supports [-q|--quiet] [--short] HEAD"),
        ("symbolic-ref -q --quiet --short HEAD", "git symbolic-ref supports [-q|--quiet] [--short] HEAD"),
        ("init scratch/demo-repo", "git init takes [-q] [-b <branch>] and at most one absolute directory"),
        ("init /tmp/repo1 /tmp/repo2", "git init takes [-q] [-b <branch>] and at most one absolute directory"),
    ],
)
def test_rejects_unsupported_forms_with_their_rule(forms, command, rule, tmp_path):
    subcommand, *arguments = shlex.split(command)

    assert forms.FORM_CHECKS[subcommand](arguments, str(tmp_path)) == rule


@pytest.mark.parametrize(
    "depth",
    ["--depth=0", "--depth=-1", "--depth=1.5", "--depth=", "--depth=5=0", "--depth 1 --depth 2", "--depth"],
)
def test_fetch_rejects_depth_outside_positive_decimal_form(forms, depth, tmp_path):
    arguments = ["origin", "pull/1/head", *shlex.split(depth)]

    assert forms.check_fetch(arguments, str(tmp_path)) == "git fetch takes one positive decimal --depth"


@pytest.mark.parametrize(
    "arguments",
    [
        "get",
        "list remote.origin.url",
        "--get",
        "--get --list user.email",
        "--list user.email",
        "user.nameX 'Ada Lovelace'",
        "--global user.name 'Ada Lovelace'",
    ],
)
def test_config_rejects_invalid_read_arguments_and_non_identity_writes(forms, arguments, tmp_path):
    expected = "git config supports read-only get and list forms, and writes only user.name or user.email"

    assert forms.check_config(shlex.split(arguments), str(tmp_path)) == expected


@pytest.mark.parametrize(
    ("command", "option"),
    [
        ("reset --hard", "--hard"),
        ("branch -D feature-x", "-D"),
        ("worktree remove --force ../wt", "--force"),
        ("fetch origin --tags=unexpected", "--tags=unexpected"),
        ("init --bare /tmp/scratch/demo-repo", "--bare"),
        ("config --unset user.name", "--unset"),
        ("config user.name -unexpected", "-unexpected"),
    ],
)
def test_rejects_unlisted_options(forms, command, option, tmp_path):
    subcommand, *arguments = shlex.split(command)

    with pytest.raises(ValueError, match="option") as failure:
        forms.FORM_CHECKS[subcommand](arguments, str(tmp_path))

    assert str(failure.value) == f"option {option} is not allowed"


FEATURE_REF = "refs/heads/feature-x"
FEATURE_REFSPEC = f"{FEATURE_REF}:{FEATURE_REF}"
COMMIT_OID = "a07eb314" * 5


@pytest.fixture(scope="module")
def push_repo(tmp_path_factory):
    tmp_path = tmp_path_factory.mktemp("sha1-push-repo")
    run(["git", "init", "-q", "--object-format=sha1", str(tmp_path)], check=True)
    return str(tmp_path)


@pytest.mark.parametrize(("object_format", "length"), [("sha1", 40), ("sha256", 64)])
def test_accepts_full_uppercase_object_id_in_the_repository_format(forms, object_format, length, tmp_path, monkeypatch):
    run(["git", "init", "-q", f"--object-format={object_format}", str(tmp_path)], check=True)
    object_id = ("A07EB314" * 8)[:length]
    git_run = Mock(wraps=run)
    monkeypatch.setattr(forms.subprocess, "run", git_run)

    assert forms.is_full_object_id(object_id, str(tmp_path)) is True
    assert git_run.call_args.args[0][0] == "git"


def test_rejects_a_sha256_object_id_in_a_sha1_repository(forms, push_repo):
    assert forms.is_full_object_id("a07eb314" * 8, push_repo) is False


def test_rejects_a_full_object_id_when_git_cannot_inspect_the_directory(forms, tmp_path):
    assert forms.is_full_object_id(COMMIT_OID, str(tmp_path / "missing-repository")) is False


def test_ref_name_check_reports_failure_without_writing_git_stderr(forms, tmp_path, monkeypatch, capfd):
    git_run = Mock(wraps=run)
    monkeypatch.setattr(forms.subprocess, "run", git_run)

    assert forms.is_ref_name(FEATURE_REF, str(tmp_path / "missing-repository")) is False
    assert capfd.readouterr().err == ""
    assert git_run.call_args.args[0][0] == "git"


@pytest.mark.parametrize(
    ("name", "protected"),
    [("refs/heads/feature@{1}", True), ("refs/heads/feature~1", True), ("refs/heads/FEATURE-X", False)],
)
def test_classifies_revision_expressions_without_protecting_ordinary_names(forms, name, protected):
    assert forms.is_protected_branch(name) is protected


@pytest.mark.parametrize(
    "arguments",
    [
        f"origin {FEATURE_REFSPEC}",
        f"-u origin {FEATURE_REFSPEC}",
        f"--set-upstream origin {FEATURE_REFSPEC}",
        f"origin '{COMMIT_OID}^{{commit}}:{FEATURE_REF}'",
        f"--force-with-lease={FEATURE_REF}:{COMMIT_OID} origin {FEATURE_REFSPEC}",
    ],
)
def test_allows_explicit_feature_push_forms(forms, arguments, push_repo):
    assert forms.check_push(shlex.split(arguments), push_repo) is None


@pytest.mark.parametrize(
    "arguments",
    [
        "",
        "origin",
        f"upstream {FEATURE_REFSPEC}",
        f"-u --set-upstream origin {FEATURE_REFSPEC}",
    ],
)
def test_push_requires_origin_and_exactly_one_refspec(forms, arguments, push_repo):
    assert forms.check_push(shlex.split(arguments), push_repo) == "git push names exactly origin and one explicit branch refspec"


@pytest.mark.parametrize(
    "refspec",
    [
        "refs/heads/main:refs/heads/main",
        "refs/heads/Master:refs/heads/Master",
        "refs/heads/HEAD:refs/heads/HEAD",
        "refs/heads/@:refs/heads/@",
        "refs/heads/main@{1}:refs/heads/main@{1}",
        "refs/heads/main~1:refs/heads/main~1",
        "refs/heads/main^:refs/heads/main^",
        "refs/heads/refs/other:refs/heads/refs/other",
        "refs/heads/-feature:refs/heads/-feature",
        "refs/heads/+feature:refs/heads/+feature",
        "refs/heads/feat//review-fix:refs/heads/feat//review-fix",
        "refs/tags/feature-x:refs/tags/feature-x",
        f"HEAD^{{commit}}:{FEATURE_REF}",
        f"a07eb31^{{commit}}:{FEATURE_REF}",
        f"{COMMIT_OID}:{FEATURE_REF}",
        f"{COMMIT_OID}1234^{{commit}}:{FEATURE_REF}",
        f":{FEATURE_REF}",
    ],
)
def test_push_rejects_unsafe_destination_or_source(forms, refspec, push_repo):
    assert forms.check_push(["origin", refspec], push_repo) == f"git push may not push {refspec}"


@pytest.mark.parametrize("refspec", [f"{FEATURE_REF}:refs/tags/feature-x", f"feature-x:{FEATURE_REF}"])
def test_push_diagnostic_names_the_refspec_after_the_upstream_flag(forms, refspec, push_repo):
    assert forms.check_push(["-u", "origin", refspec], push_repo) == f"git push may not push {refspec}"


@pytest.mark.parametrize(
    "option",
    [
        "--force",
        "--force-with-lease",
        f"--force-with-lease={FEATURE_REF}:",
        f"--force-with-lease={FEATURE_REF}:a07eb31",
        f"--force-with-lease=refs/heads/other:{COMMIT_OID}",
    ],
)
def test_push_rejects_force_without_a_full_oid_lease_for_destination(forms, option, push_repo):
    assert forms.check_push([option, "origin", FEATURE_REFSPEC], push_repo) == f"option {option} is not allowed for this refspec"

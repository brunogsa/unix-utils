import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

from git_guard_test_support import ATTRIBUTION, SUBJECT
from git_guard_test_support import repo as repo
from git_guard_test_support import repo_template as repo_template
from hook_cli import run_python_cli

COMMIT_TOOL = Path(__file__).resolve().parents[2] / "skills/commit-standards/scripts/commit-owned.py"
OWNED = "notes.txt"
SIBLING = "guide.md"
APPROVED = b"Publish the release notes.\n"
CODEX_ATTRIBUTION = "Co-Authored-By: Codex Sol 6.2 <noreply@openai.com>"


def git(directory, *arguments, **environment):
    return subprocess.run(
        ["git", *arguments], cwd=directory, capture_output=True, check=True,
        env={**os.environ, **environment},
    ).stdout


@pytest.fixture
def shared(repo, monkeypatch):
    return prepare_shared_repo(repo, monkeypatch=monkeypatch)


def prepare_shared_repo(repo, *, monkeypatch):
    inherited_markers = (
        "CODEX_THREAD_ID", "CODEX_SESSION_ID", "CODEX_VERSION", "CLAUDE_GIT_COMMIT_VENDOR", "AGENT_CLI_NESTED_DIR",
    )
    for name in inherited_markers:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("CLAUDE_CODE_ENTRYPOINT", "cli")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", os.devnull)
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    (repo / SIBLING).write_bytes(b"Original guide\n")
    git(repo, "add", OWNED, SIBLING)
    git(repo, "commit", "-qm", "Start release documentation")
    (repo / SIBLING).write_bytes(b"Another contributor's staged wording\n")
    git(repo, "add", SIBLING)
    (repo / SIBLING).write_bytes(b"Unstaged follow-up\n")
    (repo / OWNED).write_bytes(APPROVED)
    return repo


def revision(directory, name):
    return git(directory, "rev-parse", name).decode().strip()


def review_tree(directory):
    isolated = {"GIT_INDEX_FILE": str(directory / ".git" / "review-index")}
    git(directory, "read-tree", "HEAD", **isolated)
    git(directory, "add", "--", OWNED, **isolated)
    return git(directory, "write-tree", **isolated).decode().strip()


def sibling_selection(directory):
    return (
        git(directory, "ls-files", "--stage", "-z", "--", SIBLING),
        git(directory, "show", f":{SIBLING}"),
        (directory / SIBLING).read_bytes(),
    )


def selection(directory):
    return (
        sibling_selection(directory),
        git(directory, "ls-files", "--stage", "-z"),
        git(directory, "show", f":{OWNED}"),
        (directory / OWNED).read_bytes(),
        (directory / OWNED).stat().st_mode,
    )


def invoke(directory, *arguments):
    return subprocess.run(
        [sys.executable, str(COMMIT_TOOL), *arguments], cwd=directory, capture_output=True, text=True,
    )


def commit(directory, parent, tree, path=OWNED, *, attribution=ATTRIBUTION):
    return invoke(
        directory, "commit", "--parent", parent, "--tree", tree, "-m", SUBJECT, "-m", attribution, "--", path,
    )


def test_inspection_shows_only_owned_content_in_a_separate_index_at_the_pinned_parent(shared):
    before = selection(shared)
    parent = revision(shared, "HEAD")
    tree = review_tree(shared)

    result = invoke(shared, "inspect", "--", OWNED)

    assert result.returncode == 0, result.stderr
    assert result.stdout.strip(), "Inspection must identify the staged tree for review"
    review = json.loads(result.stdout)
    assert review["parent"] == parent
    assert review["tree"] == tree
    assert review["paths"] == [OWNED]
    index = Path(review["index"])
    assert index.resolve() != (shared / ".git/index").resolve()
    assert git(shared, "write-tree", GIT_INDEX_FILE=str(index)) == f"{tree}\n".encode()
    assert selection(shared) == before


@pytest.mark.parametrize("attribution", [ATTRIBUTION, CODEX_ATTRIBUTION], ids=["claude", "codex"])
def test_commit_only_verified_owned_content_while_preserving_another_staged_file(
    shared, monkeypatch, attribution, tmp_path_factory,
):
    if attribution == CODEX_ATTRIBUTION:
        monkeypatch.delenv("CLAUDE_CODE_ENTRYPOINT")
        monkeypatch.setenv("CODEX_THREAD_ID", "release-notes")
    parent = revision(shared, "HEAD")
    tree = review_tree(shared)
    before = sibling_selection(shared)
    hook = shared / ".git/hooks/pre-commit"
    checked_tree = tmp_path_factory.mktemp("hook-output") / "checked-tree"
    monkeypatch.setenv("CHECKED_TREE", str(checked_tree))
    hook.write_text('#!/bin/sh\ngit write-tree > "$CHECKED_TREE"\n')
    hook.chmod(0o755)

    result = commit(shared, parent, tree, attribution=attribution)

    assert result.returncode == 0, result.stderr
    assert revision(shared, "HEAD^{tree}") == tree
    assert revision(shared, "HEAD^") == parent
    assert checked_tree.read_text().strip() == tree
    assert sibling_selection(shared) == before
    assert git(shared, "show", f":{OWNED}") == APPROVED
    assert (shared / OWNED).read_bytes() == APPROVED
    assert git(shared, "diff", "--cached", "--raw", "--", OWNED) == b""


def test_sha256_branch_commits_only_approved_content_and_preserves_sibling_edits(tmp_path, monkeypatch):
    git(tmp_path, "init", "--object-format=sha256", "--initial-branch=release", "--template=")
    git(tmp_path, "config", "user.name", "Ada Lovelace")
    git(tmp_path, "config", "user.email", "ada@example.com")
    (tmp_path / OWNED).write_bytes(b"First draft\n")
    repo = prepare_shared_repo(tmp_path, monkeypatch=monkeypatch)
    parent = revision(repo, "HEAD")
    tree = review_tree(repo)
    before = sibling_selection(repo)

    result = commit(repo, parent, tree)

    assert result.returncode == 0, result.stderr
    assert git(repo, "symbolic-ref", "HEAD") == b"refs/heads/release\n"
    assert revision(repo, "HEAD^") == parent
    assert revision(repo, "HEAD^{tree}") == tree
    assert git(repo, "show", f"HEAD:{OWNED}") == APPROVED
    assert git(repo, "show", f"HEAD:{SIBLING}") == git(repo, "show", f"{parent}:{SIBLING}")
    assert git(repo, "show", f":{OWNED}") == APPROVED
    assert (repo / OWNED).read_bytes() == APPROVED
    assert sibling_selection(repo) == before


@pytest.mark.parametrize(
    "change",
    ["partial overlap", "empty inspection", "edited bytes", "different mode", "different parent",
     "different path", "hook changes index"],
)
def test_refuse_partial_overlap_an_empty_inspection_or_edits_after_approval(shared, change):
    parent = revision(shared, "HEAD")
    tree = review_tree(shared)
    path = OWNED
    if change == "partial overlap":
        (shared / OWNED).write_bytes(b"Another contributor's selection\n")
        git(shared, "add", OWNED)
        (shared / OWNED).write_bytes(APPROVED)
    elif change == "empty inspection":
        tree = revision(shared, "HEAD^{tree}")
    elif change == "edited bytes":
        (shared / OWNED).write_bytes(b"New wording after review\n")
    elif change == "different mode":
        (shared / OWNED).chmod(0o755)
    elif change == "different parent":
        sibling_index = {"GIT_INDEX_FILE": str(shared / ".git/sibling-index")}
        git(shared, "read-tree", "HEAD", **sibling_index)
        git(shared, "commit", "--allow-empty", "-qm", "Advance release", **sibling_index)
    elif change == "different path":
        path = SIBLING
    elif change == "hook changes index":
        hook = shared / ".git/hooks/pre-commit"
        hook.write_text("#!/bin/sh\ngit update-index --chmod=+x notes.txt\n")
        hook.chmod(0o755)
    head = revision(shared, "HEAD")
    before = selection(shared)

    result = commit(shared, parent, tree, path)

    assert revision(shared, "HEAD") == head
    assert selection(shared) == before
    assert result.returncode != 0, f"Commit accepted despite {change}"


def test_refuse_an_empty_inspection_even_with_another_file_staged(shared):
    (shared / OWNED).write_bytes(git(shared, "show", f"HEAD:{OWNED}"))
    before = selection(shared)

    result = invoke(shared, "inspect", "--", OWNED)

    assert selection(shared) == before
    assert result.returncode != 0, "Inspection accepted an empty owned diff"


def commit_during_git_operation(shared, monkeypatch, parent, tree, after_command):
    check_output = subprocess.check_output

    def run_git_and_observe(command, **options):
        output = check_output(command, **options)
        if command[0] == "git":
            after_command(command)
        return output

    monkeypatch.setattr(subprocess, "check_output", run_git_and_observe)
    return run_python_cli(
        COMMIT_TOOL, "commit", "--parent", parent, "--tree", tree, "-m", SUBJECT, "-m", ATTRIBUTION, "--", OWNED,
        cwd=shared,
    )


def assert_preserved_selection(shared, before, expected_content):
    assert not (shared / ".git/index.lock").exists()
    assert selection(shared) == (*before[:3], expected_content, before[4])


def test_save_during_pending_restore_stops_publication_and_preserves_staging(shared, monkeypatch):
    parent = revision(shared, "HEAD")
    tree = review_tree(shared)
    before = selection(shared)
    saved = b"New release date during restore\n"
    tips = []

    def save_during_restore(command):
        if "restore" in command and "--staged" in command:
            (shared / OWNED).write_bytes(saved)
        if "update-ref" in command:
            current = revision(shared, "HEAD")
            if current != parent:
                tips.append(current)

    result = commit_during_git_operation(shared, monkeypatch, parent, tree, save_during_restore)

    assert (shared / OWNED).read_bytes() == saved
    assert tips == []
    assert revision(shared, "HEAD") == parent
    assert_preserved_selection(shared, before, saved)
    assert result.returncode != 0


@pytest.mark.parametrize("another_writer", [False, True], ids=["restore parent", "keep newer tip"])
def test_save_after_publication_rolls_back_only_the_approved_commit(shared, monkeypatch, another_writer):
    parent = revision(shared, "HEAD")
    tree = review_tree(shared)
    before = selection(shared)
    saved = b"New release date after publication\n"
    published = []
    expected_head = parent

    def save_after_publication(command):
        nonlocal expected_head
        if "update-ref" not in command or published:
            return
        current = revision(shared, "HEAD")
        if current == parent:
            return
        published.append(current)
        (shared / OWNED).write_bytes(saved)
        if another_writer:
            newer = git(shared, "commit-tree", tree, "-p", current, "-m", "Release")
            expected_head = newer.decode().strip()
            git(shared, "update-ref", "HEAD", expected_head, current)

    result = commit_during_git_operation(shared, monkeypatch, parent, tree, save_after_publication)

    assert published
    assert revision(shared, f"{published[0]}^") == parent
    assert revision(shared, f"{published[0]}^{{tree}}") == tree
    assert revision(shared, "HEAD") == expected_head
    assert_preserved_selection(shared, before, saved)
    assert result.returncode != 0
    if another_writer:
        assert "HEAD" in result.stderr


def test_branch_hook_accepts_a_detached_parent_and_vetoes_the_same_parent_on_release(
    shared, tmp_path_factory, monkeypatch,
):
    git(shared, "branch", "-M", "release")
    parent = revision(shared, "HEAD")
    tree = review_tree(shared)
    before = selection(shared)
    observed = tmp_path_factory.mktemp("branch-check")
    hook = shared / ".git/hooks/pre-commit"
    hook.write_text(
        "#!/bin/sh\n"
        'branch=$(git rev-parse --abbrev-ref HEAD) || exit 1\n'
        'echo "$branch" > "$CHECK_OUTPUT"\n'
        'git rev-parse HEAD >> "$CHECK_OUTPUT" || exit 1\n'
        'test "$branch" != release\n'
    )
    hook.chmod(0o755)
    detached = shutil.copytree(shared, observed / "detached")
    git(detached, "checkout", "--detach", "-q", parent)

    monkeypatch.setenv("CHECK_OUTPUT", str(observed / "detached-tip"))
    accepted = commit(detached, parent, tree)

    assert accepted.returncode == 0, accepted.stderr
    assert (observed / "detached-tip").read_text().splitlines() == ["HEAD", parent]
    assert git(detached, "branch", "--show-current") == b""
    assert revision(detached, "HEAD^") == parent
    assert revision(detached, "HEAD^{tree}") == tree
    assert revision(detached, "release") == parent
    assert sibling_selection(detached) == before[0]

    monkeypatch.setenv("CHECK_OUTPUT", str(observed / "branch-tip"))
    refused = commit(shared, parent, tree)

    assert (observed / "branch-tip").read_text().splitlines() == ["release", parent]
    assert refused.returncode != 0
    assert git(shared, "branch", "--show-current") == b"release\n"
    assert revision(shared, "HEAD") == parent
    assert_preserved_selection(shared, before, APPROVED)


def test_switching_the_destination_to_another_branch_at_the_same_tip_stops_publication(shared, monkeypatch):
    parent = revision(shared, "HEAD")
    original = git(shared, "symbolic-ref", "HEAD").decode().strip()
    git(shared, "branch", "other-release", parent)
    tree = review_tree(shared)
    before = selection(shared)
    monkeypatch.setenv("CALLER_GIT_DIR", str(shared / ".git"))
    hook = shared / ".git/hooks/pre-commit"
    hook.write_text('#!/bin/sh\ngit --git-dir="$CALLER_GIT_DIR" symbolic-ref HEAD refs/heads/other-release\n')
    hook.chmod(0o755)

    refused = commit(shared, parent, tree)

    assert git(shared, "branch", "--show-current") == b"other-release\n"
    assert revision(shared, original) == parent
    assert revision(shared, "HEAD") == parent
    assert_preserved_selection(shared, before, APPROVED)
    assert refused.returncode != 0


@pytest.mark.parametrize(
    "client, hint",
    [
        ("claude", "Co-Authored-By: Claude <model> <version> <noreply@anthropic.com>"),
        ("codex", "Co-Authored-By: Codex <model> <version> <noreply@openai.com>"),
    ],
)
def test_missing_trailer_refuses_publication_and_shows_the_callers_attribution(shared, monkeypatch, client, hint):
    if client == "codex":
        monkeypatch.delenv("CLAUDE_CODE_ENTRYPOINT")
        monkeypatch.setenv("CODEX_THREAD_ID", "release-notes")
    parent = revision(shared, "HEAD")
    tree = review_tree(shared)
    before = selection(shared)

    result = invoke(shared, "commit", "--parent", parent, "--tree", tree, "-m", SUBJECT, "--", OWNED)

    assert result.returncode == 1
    assert revision(shared, "HEAD") == parent
    assert_preserved_selection(shared, before, APPROVED)
    assert hint in result.stderr
    assert "<attribution-trailer>" not in result.stderr


class TestOwnershipRepair:
    def test_commit_requires_the_reviewed_pre_commit_hook_to_match_the_active_hook(
        self, shared, monkeypatch, tmp_path_factory,
    ):
        hook = shared / ".githooks/pre-commit"
        hook.parent.mkdir()
        reviewed = '#!/bin/sh\ngit write-tree > "$CHECKED_TREE"\nexit 0\n'
        hook.write_text(reviewed)
        hook.chmod(0o755)
        setup = {"GIT_INDEX_FILE": str(shared / ".git/hook-index")}
        git(shared, "read-tree", "HEAD", **setup)
        git(shared, "add", ".githooks/pre-commit", **setup)
        git(shared, "commit", "-qm", "Install release check", **setup)
        git(shared, "restore", "--staged", ".githooks/pre-commit")
        git(shared, "config", "core.hooksPath", ".githooks")
        checked_tree = tmp_path_factory.mktemp("hook-output") / "checked-tree"
        monkeypatch.setenv("CHECKED_TREE", str(checked_tree))
        parent = revision(shared, "HEAD")
        tree = review_tree(shared)
        hook.write_text("#!/bin/sh\nexit 1\n")
        before = selection(shared)

        refused = commit(shared, parent, tree)

        assert refused.returncode != 0, "Commit used an outdated pre-commit hook"
        assert revision(shared, "HEAD") == parent
        assert selection(shared) == before
        assert not checked_tree.exists()

        hook.write_text(reviewed)
        accepted = commit(shared, parent, tree)

        assert accepted.returncode == 0, accepted.stderr
        assert checked_tree.read_text().strip() == tree
        assert revision(shared, "HEAD^{tree}") == tree
        assert sibling_selection(shared) == before[0]
        assert git(shared, "show", f":{OWNED}") == APPROVED
        assert (shared / OWNED).read_bytes() == APPROVED

    def test_failing_hook_reads_the_reviewed_files_and_leaves_the_callers_edits_intact(
        self, shared, monkeypatch, tmp_path_factory,
    ):
        parent = revision(shared, "HEAD")
        tree = review_tree(shared)
        before = selection(shared)
        observed = tmp_path_factory.mktemp("hook-output") / "hook-input"
        monkeypatch.setenv("HOOK_INPUT", str(observed))
        hook = shared / ".git/hooks/pre-commit"
        hook.write_text(
            "#!/bin/sh\n"
            'cat notes.txt guide.md > "$HOOK_INPUT"\n'
            'cat "$(git rev-parse --show-toplevel)/guide.md" >> "$HOOK_INPUT"\n'
            "echo reformatted > guide.md\n"
            "echo reformatted > notes.txt\n"
            "exit 1\n"
        )
        hook.chmod(0o755)

        result = commit(shared, parent, tree)

        assert result.returncode != 0
        assert revision(shared, "HEAD") == parent
        assert observed.read_bytes() == APPROVED + b"Original guide\nOriginal guide\n"
        assert selection(shared) == before

    @pytest.mark.parametrize("concurrent_commit", [False, True], ids=["alone", "another writer advances HEAD"])
    def test_failed_index_installation_preserves_staging_and_reports_the_commit_outcome(
        self, shared, monkeypatch, concurrent_commit,
    ):
        parent = revision(shared, "HEAD")
        tree = review_tree(shared)
        before = selection(shared)
        index = shared / ".git/index"
        replace = os.replace
        failed_at = []
        expected_head = parent

        def fail_first_install(source, destination, **options):
            nonlocal expected_head
            if Path(destination).resolve() != index.resolve() or failed_at:
                return replace(source, destination, **options)
            current = revision(shared, "HEAD")
            failed_at.append(current)
            if concurrent_commit:
                release = git(shared, "commit-tree", f"{parent}^{{tree}}", "-p", current, "-m", "Release")
                expected_head = release.decode().strip()
                git(shared, "update-ref", "HEAD", expected_head, current)
            raise OSError("Cannot install the shared index")

        monkeypatch.setattr(os, "replace", fail_first_install)
        result = run_python_cli(
            COMMIT_TOOL, "commit", "--parent", parent, "--tree", tree, "-m", SUBJECT, "-m", ATTRIBUTION, "--", OWNED,
            cwd=shared,
        )

        assert failed_at, "The shared index installation must encounter the filesystem error"
        assert not (shared / ".git/index.lock").exists()
        if result.returncode == 0:
            assert not concurrent_commit
            assert result.stdout.strip() == revision(shared, "HEAD")
            assert revision(shared, "HEAD^") == parent
            assert revision(shared, "HEAD^{tree}") == tree
            assert sibling_selection(shared) == before[0]
            assert git(shared, "show", f":{OWNED}") == APPROVED
            assert (shared / OWNED).read_bytes() == APPROVED
            return

        assert revision(shared, "HEAD") == expected_head
        assert selection(shared) == before
        assert "index" in result.stderr.lower()
        if concurrent_commit:
            assert "HEAD" in result.stderr

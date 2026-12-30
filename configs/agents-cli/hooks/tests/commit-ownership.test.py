import json
import os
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

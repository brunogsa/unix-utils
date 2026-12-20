from importlib import import_module
from pathlib import Path
from subprocess import CompletedProcess, TimeoutExpired
from unittest.mock import Mock

import pytest


@pytest.fixture
def git_reads(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1]))
    module = import_module("lib.tdd_commit_evidence.git_reads")
    module.runs_configured_program.cache_clear()
    module.fires_program_in_repo.cache_clear()
    yield module
    module.runs_configured_program.cache_clear()
    module.fires_program_in_repo.cache_clear()


def test_requires_an_absolute_directory_for_a_leading_cd(git_reads, tmp_path):
    assert git_reads.get_lone_reads("cd review && git log", str(tmp_path)) is None
    assert git_reads.get_lone_reads(f"cd {tmp_path} && git log", None) == [(str(tmp_path), "log")]


@pytest.mark.parametrize("error", [OSError("git unavailable"), TimeoutExpired(["git"], 3)])
def test_unavailable_git_cannot_prove_a_read_is_safe(git_reads, monkeypatch, tmp_path, error):
    def run(command, **kwargs):
        assert command[0] == "git"
        assert kwargs == {
            "cwd": str(tmp_path), "capture_output": True, "text": True, "timeout": 3, "check": False,
        }
        raise error

    monkeypatch.setattr(git_reads.subprocess, "run", run)

    assert git_reads.fires_program_in_repo(str(tmp_path), "status") is True
    assert git_reads.has_dot_git_dir(str(tmp_path)) is False


def test_only_shell_free_reads_are_classified_with_their_target_repositories(git_reads, tmp_path):
    reads = git_reads.get_lone_reads("git status && git -C child log --oneline", str(tmp_path))

    assert reads == [(str(tmp_path), "status"), (str(tmp_path / "child"), "log")]
    assert git_reads.get_lone_reads("git status && printf done", str(tmp_path)) is None
    assert git_reads.get_lone_reads("git diff --output=patch.txt", str(tmp_path)) is None


@pytest.mark.parametrize(
    ("command", "uses_current_directory"),
    [
        ("git -C project log", False),
        ("git -C project log && git status", True),
        ("git status && git -C project log", True),
    ],
)
def test_identifies_when_a_step_runs_git_in_the_current_directory(git_reads, command, uses_current_directory):
    assert git_reads.runs_git_in_cwd(command) is uses_current_directory


@pytest.mark.parametrize("command", ["", "git", "git status # notes", "printf status", "git -C", "git log '*.py'"])
def test_incomplete_or_unrelated_commands_are_not_proven_git_reads(git_reads, command):
    assert git_reads.get_lone_reads(command, None) is None


def test_directory_option_reports_its_operand_before_the_subcommand_is_known(git_reads):
    assert git_reads.get_directory_option_value(["git", "-C", "child"]) == "child"
    assert git_reads.get_directory_option_value(["git", "-C"]) is None


def test_worktree_add_is_classified_against_the_requested_repository(git_reads, tmp_path):
    assert git_reads.get_lone_reads("git worktree add ../new", str(tmp_path)) == [(str(tmp_path), "worktree")]
    assert git_reads.get_lone_reads("git -C child worktree add ../new", str(tmp_path)) == [
        (str(tmp_path / "child"), "worktree"),
    ]


def test_worktree_add_requires_a_standalone_call(git_reads, tmp_path, monkeypatch):
    command = "printf ready && git worktree add --detach ../checkout HEAD"
    check_worktree = Mock(return_value=True)
    monkeypatch.setattr(git_reads, "adds_worktree_safely", check_worktree)

    assert git_reads.is_no_commit_call(command, len("printf ready && git"), str(tmp_path)) is False
    check_worktree.assert_not_called()


def test_git_log_is_recognized_after_an_earlier_shell_step(git_reads, tmp_path):
    command = "printf ready && git log"

    assert git_reads.is_no_commit_call(command, len("printf ready && git"), str(tmp_path)) is True


@pytest.mark.parametrize(
    ("command", "is_safe"),
    [
        ("git worktree list", True),
        ("git worktree list --porcelain", True),
        ("git -C project worktree list", False),
        ('git worktree list "project"', False),
        ("git worktree add --detach ../checkout HEAD", True),
        ("git -C project worktree add -b feature ../checkout", True),
        ("git worktree add --quiet -q --no-checkout ../checkout", True),
        ("git worktree add", False),
        ("git worktree add -b", False),
        ("git worktree add -B --detach ../checkout", False),
        ("git worktree add --unknown ../checkout", False),
        ("git worktree add ../checkout --unknown", False),
        ("git worktree add ../checkout branch extra", False),
        ('git worktree add "../checkout"', False),
        ("git worktree prune", False),
    ],
)
def test_classifies_worktree_calls_in_a_repository_with_default_hooks(git_reads, monkeypatch, tmp_path, command, is_safe):
    repo = tmp_path / "project"
    (repo / ".git" / "hooks").mkdir(parents=True)
    run_against_parent = command.startswith("git -C ")
    cwd = tmp_path if run_against_parent else repo
    outputs = {
        ("config", "-z", "--get-regexp", "."): "user.name\nTest User\0",
        ("rev-parse", "--git-path", "hooks"): ".git/hooks\n",
        ("rev-parse", "--git-common-dir"): ".git\n",
    }

    def run(directory, *arguments):
        assert directory == str(repo)
        return CompletedProcess(arguments, 0, outputs[arguments])

    monkeypatch.setattr(git_reads, "run_git", run)

    assert git_reads.is_no_commit_call(command, len("git"), str(cwd)) is is_safe


@pytest.mark.parametrize(
    ("target", "is_unsafe"),
    [
        ("../checkout", False),
        (".git/checkout", True),
        ("hooks/checkout", True),
    ],
)
def test_worktree_destination_respects_git_and_hook_directories(git_reads, monkeypatch, tmp_path, target, is_unsafe):
    outputs = {
        ("rev-parse", "--git-common-dir"): ".git\n",
        ("rev-parse", "--git-path", "hooks"): "hooks\n",
    }

    def run(repo, *arguments):
        assert repo == str(tmp_path)
        return CompletedProcess(arguments, 0, outputs[arguments])

    monkeypatch.setattr(git_reads, "run_git", run)

    assert git_reads.places_tree_in_git_or_hooks_dir_or_unreadable(str(tmp_path), target) is is_unsafe


@pytest.mark.parametrize("failure", [None, CompletedProcess([], 128, "")])
@pytest.mark.parametrize("metadata", ["--git-common-dir", "--git-path"])
def test_worktree_destination_requires_both_git_paths(git_reads, monkeypatch, tmp_path, failure, metadata):
    def run(repo, *arguments):
        assert repo == str(tmp_path)
        return failure if arguments[1] == metadata else CompletedProcess(arguments, 0, ".git\n")

    monkeypatch.setattr(git_reads, "run_git", run)

    assert git_reads.places_tree_in_git_or_hooks_dir_or_unreadable(str(tmp_path), "../checkout") is True


def test_worktree_target_rejects_a_symlink_in_any_path_component(git_reads, tmp_path):
    repo = tmp_path / "project"
    repo.mkdir()
    (tmp_path / "checkout").mkdir()
    (repo / "link").symlink_to(tmp_path / "checkout", target_is_directory=True)
    (tmp_path / "alias").symlink_to(tmp_path / "checkout", target_is_directory=True)

    assert git_reads.passes_through_link(str(repo), "link/nested") is True
    assert git_reads.passes_through_link(str(repo), "../alias/nested") is True
    assert git_reads.passes_through_link(str(repo), "missing/../../alias/nested") is True
    assert git_reads.passes_through_link(str(repo), "../checkout/nested") is False


def test_worktree_does_not_inspect_git_metadata_when_the_target_is_a_symlink(git_reads, monkeypatch, tmp_path):
    (tmp_path / "alias").symlink_to(tmp_path, target_is_directory=True)
    read_metadata = Mock()
    monkeypatch.setattr(git_reads, "run_git", read_metadata)

    assert git_reads.adds_worktree_safely(str(tmp_path), ["alias"]) is False
    read_metadata.assert_not_called()


def test_worktree_rejects_a_repository_with_an_executable_reference_hook(git_reads, monkeypatch, tmp_path):
    hooks = tmp_path / ".git" / "hooks"
    hooks.mkdir(parents=True)
    (hooks / "reference-transaction").touch(mode=0o755)
    outputs = {
        ("config", "-z", "--get-regexp", "."): "user.name\nTest User\0",
        ("rev-parse", "--git-path", "hooks"): ".git/hooks\n",
        ("rev-parse", "--git-common-dir"): ".git\n",
    }

    def run(repo, *arguments):
        assert repo == str(tmp_path)
        return CompletedProcess(arguments, 0, outputs[arguments])

    monkeypatch.setattr(git_reads, "run_git", run)

    assert git_reads.adds_worktree_safely(str(tmp_path), ["new-checkout"]) is False


def test_any_executable_hook_marks_the_hooks_directory_active(git_reads, tmp_path):
    assert git_reads.has_active_hook(tmp_path) is False

    (tmp_path / "post-index-change").touch(mode=0o755)

    assert git_reads.has_active_hook(tmp_path) is True


@pytest.mark.parametrize(
    ("hooks_path", "expected"),
    [
        pytest.param("project-hooks", True, id="relative-configured-path"),
        pytest.param(None, False, id="default-path"),
    ],
)
def test_relative_hooks_configuration_remains_significant_for_worktrees(
    git_reads, monkeypatch, tmp_path, hooks_path, expected,
):
    default_hooks = tmp_path / ".git" / "hooks"
    entries = [] if hooks_path is None else [("core.hooksPath", hooks_path)]

    def run(repo, *arguments):
        assert repo == str(tmp_path)
        assert arguments == ("rev-parse", "--git-common-dir")
        return CompletedProcess(arguments, 0, ".git\n")

    monkeypatch.setattr(git_reads, "run_git", run)

    assert git_reads.runs_worktree_hooks_elsewhere(str(tmp_path), entries, default_hooks) is expected


@pytest.mark.parametrize("answer", [None, CompletedProcess([], 128, "")])
def test_cannot_confirm_the_default_hooks_directory_without_git_metadata(
    git_reads, monkeypatch, tmp_path, answer,
):
    monkeypatch.setattr(git_reads, "run_git", Mock(return_value=answer))

    assert git_reads.runs_hooks_elsewhere(str(tmp_path), tmp_path / ".git" / "hooks") is True


@pytest.mark.parametrize(
    ("status", "output", "expected"),
    [
        (0, "user.name\nTest User\0custom.note\nfirst\nsecond\0", [("user.name", "Test User"), ("custom.note", "first\nsecond")]),
        (1, "", []),
        (128, "", None),
    ],
)
def test_git_configuration_preserves_newlines_in_values(git_reads, monkeypatch, status, output, expected):
    def run(repo, *arguments):
        assert repo == "repo"
        assert arguments == ("config", "-z", "--get-regexp", ".")
        return CompletedProcess(arguments, status, output)

    monkeypatch.setattr(git_reads, "run_git", run)

    assert git_reads.get_config_entries("repo") == expected


def test_read_checks_only_executable_hooks_that_its_subcommand_can_fire(git_reads, monkeypatch, tmp_path):
    hooks = tmp_path / ".git" / "hooks"
    hooks.mkdir(parents=True)
    (hooks / "POST-INDEX-CHANGE").touch(mode=0o755)
    (hooks / "post-checkout.sample").touch(mode=0o755)
    (hooks / "pre-commit").touch(mode=0o644)

    def run(repo, *arguments):
        assert repo == str(tmp_path)
        output = {
            ("config", "-z", "--get-regexp", "."): "user.name\nTest User\0",
            ("rev-parse", "--git-path", "hooks"): ".git/hooks\n",
            ("rev-parse", "--git-common-dir"): ".git\n",
        }[arguments]
        return CompletedProcess(arguments, 0, output)

    monkeypatch.setattr(git_reads, "run_git", run)

    assert git_reads.get_active_hook_names(hooks) == {"post-index-change"}
    assert git_reads.runs_only_hook_free_reads("git status", str(tmp_path)) is False
    assert git_reads.runs_only_hook_free_reads("git log", str(tmp_path)) is True


@pytest.mark.parametrize("key", ["core.pager", "alias.log"])
def test_read_refuses_a_repository_with_program_configuration(git_reads, monkeypatch, tmp_path, key):
    def run(repo, *arguments):
        assert repo == str(tmp_path)
        output = {
            ("config", "-z", "--get-regexp", "."): f"{key}\ncat\0",
            ("rev-parse", "--git-path", "hooks"): ".git/hooks\n",
            ("rev-parse", "--git-common-dir"): ".git\n",
        }[arguments]
        return CompletedProcess(arguments, 0, output)

    monkeypatch.setattr(git_reads, "run_git", run)

    assert git_reads.runs_only_hook_free_reads("git log", str(tmp_path)) is False


def mock_other_repository_git(git_reads, monkeypatch, repo, config, *, has_index_change_hook=False):
    hooks = repo / ".git" / "hooks"
    hooks.mkdir(parents=True)
    if has_index_change_hook:
        (hooks / "post-index-change").touch(mode=0o755)

    def run(directory, *arguments):
        assert directory == str(repo)
        return {
            ("config", "-z", "--get-regexp", "."): config,
            ("rev-parse", "--git-path", "hooks"): CompletedProcess(arguments, 0, ".git/hooks\n"),
            ("rev-parse", "--git-common-dir"): CompletedProcess(arguments, 0, ".git\n"),
        }[arguments]

    monkeypatch.setattr(git_reads, "run_git", run)


@pytest.mark.parametrize("has_index_change_hook", [False, True])
def test_log_accepts_another_repository_with_safe_configuration(git_reads, monkeypatch, tmp_path, has_index_change_hook):
    config = CompletedProcess([], 0, "user.name\nTest User\0")
    mock_other_repository_git(
        git_reads, monkeypatch, tmp_path / "project", config, has_index_change_hook=has_index_change_hook,
    )

    assert git_reads.is_no_commit_call("git -C project log", len("git"), str(tmp_path)) is True
    assert git_reads.is_no_commit_call("git -C project add file.py", len("git"), str(tmp_path)) is False


@pytest.mark.parametrize(
    "config",
    [
        CompletedProcess([], 0, "alias.log\nshow\0"),
        CompletedProcess([], 0, "core.pager\ncat\0"),
        CompletedProcess([], 128, ""),
    ],
)
def test_log_rejects_another_repository_with_unsafe_or_unavailable_configuration(git_reads, monkeypatch, tmp_path, config):
    mock_other_repository_git(git_reads, monkeypatch, tmp_path / "project", config)

    assert git_reads.is_no_commit_call("git -C project log", len("git"), str(tmp_path)) is False
    assert git_reads.is_no_commit_call("git -C project add file.py", len("git"), str(tmp_path)) is False


def test_read_check_refuses_when_git_cannot_identify_the_repository(git_reads, monkeypatch, tmp_path):
    responses = {
        ("config", "-z", "--get-regexp", "."): CompletedProcess([], 0, "user.name\nTest User\0"),
        ("rev-parse", "--git-common-dir"): CompletedProcess([], 128, ""),
    }

    def run(directory, *arguments):
        assert directory == str(tmp_path / "project")
        return responses[arguments]

    monkeypatch.setattr(git_reads, "run_git", run)

    assert git_reads.is_no_commit_call("git -C project log", len("git"), str(tmp_path)) is False


def test_submodule_metadata_must_be_under_its_superprojects_git_directory(git_reads, monkeypatch, tmp_path):
    superproject = tmp_path / "project"
    submodule = superproject / "child"

    def run(repo, *arguments):
        output = {
            (str(submodule), "rev-parse", "--git-common-dir"): "../.git/modules/child\n",
            (str(submodule), "rev-parse", "--show-superproject-working-tree"): f"{superproject}\n",
            (str(superproject), "rev-parse", "--git-common-dir"): ".git\n",
        }[(repo, *arguments)]
        return CompletedProcess(arguments, 0, output)

    monkeypatch.setattr(git_reads, "run_git", run)

    assert git_reads.has_dot_git_dir(str(submodule)) is True
    assert git_reads.sits_in_superproject_git_dir(str(submodule), superproject / "outside") is False


@pytest.mark.parametrize("failure", ["no response", "failed response", "empty path", "missing common dir"])
def test_unavailable_superproject_metadata_cannot_prove_the_git_directory(git_reads, monkeypatch, tmp_path, failure):
    superproject = tmp_path / "project"
    submodule = superproject / "child"
    responses = {
        "no response": None,
        "failed response": CompletedProcess([], 128, f"{superproject}\n"),
        "empty path": CompletedProcess([], 0, "\n"),
        "missing common dir": CompletedProcess([], 0, f"{superproject}\n"),
    }

    def run(repo, *arguments):
        if arguments == ("rev-parse", "--show-superproject-working-tree"):
            assert repo == str(submodule)
            return responses[failure]
        assert arguments == ("rev-parse", "--git-common-dir")
        assert repo == str(superproject)
        return None

    monkeypatch.setattr(git_reads, "run_git", run)

    assert git_reads.sits_in_superproject_git_dir(str(submodule), superproject / ".git" / "modules" / "child") is False


@pytest.mark.parametrize(
    ("committed", "current", "expected"),
    [
        (CompletedProcess([], 0, "abc\n"), CompletedProcess([], 0, "abc\n"), (True, 2)),
        (CompletedProcess([], 0, "abc\n"), CompletedProcess([], 0, "def\n"), (False, 2)),
        (CompletedProcess([], 1, "abc\n"), CompletedProcess([], 0, "abc\n"), (False, 1)),
        (CompletedProcess([], 0, "abc\n"), CompletedProcess([], 1, "abc\n"), (False, 2)),
        (None, CompletedProcess([], 0, "abc\n"), (False, 1)),
        (CompletedProcess([], 0, "abc\n"), None, (False, 2)),
    ],
)
def test_unchanged_scripts_require_two_successful_matching_digests(git_reads, monkeypatch, committed, current, expected):
    responses = {
        ("rev-parse", "--verify", "--quiet", "HEAD:./verify.py"): committed,
        ("hash-object", "--no-filters", "--", "verify.py"): current,
    }

    calls = []

    def run(repo, *arguments):
        assert repo == "checkout"
        calls.append(arguments)
        return responses[arguments]

    monkeypatch.setattr(git_reads, "run_git", run)

    expected_unchanged, expected_call_count = expected
    assert git_reads.is_committed_unchanged(Path("checkout/verify.py")) is expected_unchanged
    assert calls == list(responses)[:expected_call_count]

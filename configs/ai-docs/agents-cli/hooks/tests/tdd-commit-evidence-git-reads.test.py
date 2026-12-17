from importlib import import_module
from pathlib import Path
from subprocess import CompletedProcess, TimeoutExpired

import pytest


@pytest.fixture
def git_reads(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1]))
    return import_module("lib.tdd_commit_evidence.git_reads")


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
    ("status", "output", "expected"),
    [
        (0, "user.name\nTest User\0custom.note\nfirst\nsecond\0", [("user.name", "Test User"), ("custom.note", "first\nsecond")]),
        (1, "", []),
        (128, "", None),
    ],
)
def test_git_configuration_preserves_newlines_in_values(git_reads, monkeypatch, tmp_path, status, output, expected):
    def run(repo, *arguments):
        assert repo == str(tmp_path)
        assert arguments == ("config", "-z", "--get-regexp", ".")
        return CompletedProcess(arguments, status, output)

    monkeypatch.setattr(git_reads, "run_git", run)

    assert git_reads.get_config_entries(str(tmp_path)) == expected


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

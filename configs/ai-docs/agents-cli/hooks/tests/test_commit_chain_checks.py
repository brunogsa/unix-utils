from importlib import import_module
from pathlib import Path
from subprocess import run
from unittest.mock import Mock

import pytest


@pytest.fixture
def chain_checks(monkeypatch):
    hooks_dir = Path(__file__).resolve().parents[1]
    monkeypatch.syspath_prepend(str(hooks_dir))
    return import_module("lib.commit_chain_checks")


@pytest.fixture
def repo(tmp_path):
    run(["git", "init", "-q", str(tmp_path)], check=True)
    return tmp_path


def stage_file(repo, name):
    path = repo / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("{}\n", encoding="utf-8")
    run(["git", "-C", str(repo), "add", "--", name], check=True)


@pytest.mark.parametrize(
    "path",
    [
        "/repo/skills/watch-pr/watch-state",
        "/repo/skills/watch-pr/watch-state/session.json",
    ],
    ids=["runtime-folder-itself", "runtime-file"],
)
def test_identifies_runtime_paths(chain_checks, path):
    assert chain_checks.is_gitignored_runtime_path(path) is True


@pytest.mark.parametrize(
    "path",
    [
        "/repo/skills/watch-pr/watch-state-backup/session.json",
        "/repo/docs/session.json",
    ],
    ids=["similarly-named-directory", "ordinary-path"],
)
def test_allows_non_runtime_paths(chain_checks, path):
    assert chain_checks.is_gitignored_runtime_path(path) is False


def test_finds_a_staged_runtime_file_after_an_ordinary_file(chain_checks, repo, monkeypatch):
    stage_file(repo, "README.md")
    protected = "skills/watch-pr/watch-state/session\nnotes.json"
    stage_file(repo, protected)
    git_run = Mock(wraps=run)
    monkeypatch.setattr(chain_checks.subprocess, "run", git_run)

    assert chain_checks.get_staged_gitignored_path(str(repo)) == protected
    assert git_run.call_args.args[0][0] == "git"


def test_returns_no_runtime_path_when_only_ordinary_files_are_staged(chain_checks, repo):
    stage_file(repo, "README.md")

    assert chain_checks.get_staged_gitignored_path(str(repo)) is None


def test_returns_no_runtime_path_when_git_index_cannot_be_read(chain_checks, tmp_path):
    missing_repo = tmp_path / "missing-repository"

    assert chain_checks.get_staged_gitignored_path(str(missing_repo)) is None


@pytest.mark.parametrize(
    ("directory", "operand"),
    [
        ("docs", "../skills/watch-pr/watch-state/session.json"),
        ("skills/watch-pr/watch-state", "session.json"),
    ],
    ids=["relative-parent-traversal", "cwd-inside-runtime-folder"],
)
def test_rejects_a_named_operand_that_resolves_into_a_runtime_folder(chain_checks, tmp_path, directory, operand):
    base_dir = tmp_path / directory
    paths = [str(tmp_path / "README.md"), operand]

    assert chain_checks.get_gitignored_operand_rule(paths, str(base_dir)) == (
        f"{operand} is inside a gitignored runtime folder that holds work-repo data; never stage it"
    )


def test_allows_named_operands_outside_runtime_folders(chain_checks, tmp_path):
    paths = ["README.md", "skills/watch-pr/watch-state-backup/session.json"]

    assert chain_checks.get_gitignored_operand_rule(paths, str(tmp_path)) is None

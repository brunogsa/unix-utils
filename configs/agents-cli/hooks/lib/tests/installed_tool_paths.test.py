import importlib.util
import shutil
import subprocess
from pathlib import Path

import pytest

LIB_PATH = Path(__file__).resolve().parent.parent / "installed_tool_paths.py"


def _load_module():
    spec = importlib.util.spec_from_file_location("installed_tool_paths", LIB_PATH)
    if spec is None or spec.loader is None:
        raise ImportError(f"cannot build an import spec for {LIB_PATH}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


tool_paths = _load_module()

TOOL_DIR = Path("configs") / "linter"
INSTALLED = TOOL_DIR / "node_modules"


def git(repo, *args):
    subprocess.run(
        ["git", "-c", "maintenance.auto=false", *args],
        cwd=str(repo), check=True, capture_output=True, text=True,
    )


def install(folder):
    (folder / ".bin").mkdir(parents=True)
    (folder / ".bin" / "eslint").write_text("#!/bin/sh\nexit 0\n")


@pytest.fixture(scope="module")
def main_checkout_template(tmp_path_factory):
    main = (tmp_path_factory.mktemp("main-checkout") / "unix-utils").resolve()
    (main / TOOL_DIR).mkdir(parents=True)
    (main / TOOL_DIR / "package.json").write_text('{"name": "linter"}\n')
    (main / ".gitignore").write_text("node_modules/\n")
    git(main, "init", "--template=", "-q")
    git(main, "config", "user.email", "ana.souza@example.com")
    git(main, "config", "user.name", "Ana Souza")
    git(main, "add", ".")
    git(main, "commit", "-q", "-m", "linter package")
    install(main / INSTALLED)
    return main


@pytest.fixture
def main_checkout_and_tracked_only_worktree(tmp_path, main_checkout_template):
    main = (tmp_path / "unix-utils").resolve()
    shutil.copytree(main_checkout_template, main)
    worktree = (tmp_path / "harness-worktree").resolve()
    git(main, "worktree", "add", "-q", "--detach", str(worktree))
    return main, worktree


def test_finds_the_main_checkouts_install_when_the_worktree_has_none(main_checkout_and_tracked_only_worktree):
    main, worktree = main_checkout_and_tracked_only_worktree

    assert tool_paths.installed_path(worktree / INSTALLED) == main / INSTALLED


def test_finds_the_main_checkouts_install_when_the_worktree_lacks_even_its_parent_folder(main_checkout_and_tracked_only_worktree):
    main, worktree = main_checkout_and_tracked_only_worktree
    install(main / "tools" / "formatter" / "node_modules")

    found = tool_paths.installed_path(worktree / "tools" / "formatter" / "node_modules")

    assert found == main / "tools" / "formatter" / "node_modules"


def test_prefers_the_worktrees_own_install_over_the_main_checkouts(main_checkout_and_tracked_only_worktree):
    _, worktree = main_checkout_and_tracked_only_worktree
    install(worktree / INSTALLED)

    assert tool_paths.installed_path(worktree / INSTALLED) == worktree / INSTALLED


def test_returns_the_asked_path_when_neither_checkout_has_the_install(main_checkout_and_tracked_only_worktree):
    _, worktree = main_checkout_and_tracked_only_worktree
    missing = worktree / "tools" / "absent" / "node_modules"

    assert tool_paths.installed_path(missing) == missing


def test_returns_the_asked_path_when_the_main_checkout_itself_lacks_the_install(main_checkout_and_tracked_only_worktree):
    main, _ = main_checkout_and_tracked_only_worktree
    missing = main / "tools" / "absent" / "node_modules"

    assert tool_paths.installed_path(missing) == missing


def test_returns_the_asked_path_outside_any_git_checkout(tmp_path):
    missing = tmp_path.resolve() / "loose-scripts" / "node_modules"
    (tmp_path / "loose-scripts").mkdir()

    assert tool_paths.installed_path(missing) == missing

"""Tests for the ignored-path filter, scripts/git_ignored.py.

Every branch where the filter cannot ask git a clean question
must keep the paths, so a broken filter never hides a suite or
a skill from the tools that call it. Fixtures are throwaway
folders under tmp_path.

Usage:
  ./run-tests.py <this file>
"""

import importlib
import shutil
import subprocess
import sys
from pathlib import Path

from checkout_roots import selected_checkouts

SCRIPTS_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SCRIPTS_DIR))
git_ignored = importlib.import_module("git_ignored")

GIT_USAGE_ERROR_EXIT_CODE = 128


def checkout_inventory(repo):
    collected = subprocess.run(
        [sys.executable, "-m", "pytest", "--collect-only", "-q", "-n", "0", "-o", "norecursedirs=.git"],
        cwd=repo, capture_output=True, text=True, check=True, timeout=30,
    )
    candidates = sorted(repo.rglob("test_*.py"))
    scan = subprocess.run(
        [sys.executable, SCRIPTS_DIR / "filter-git-ignored.py"], cwd=repo,
        input="".join(f"{path}\n" for path in candidates), capture_output=True, text=True, check=True,
    )
    index = subprocess.run(
        ["git", "ls-files", "--cached", "--others", "--exclude-standard", "--", "*test_*.py"],
        cwd=repo, capture_output=True, text=True, check=True,
    )
    return (
        [line for line in collected.stdout.splitlines() if "::" in line],
        [Path(line).relative_to(repo).as_posix() for line in scan.stdout.splitlines()],
        index.stdout.splitlines(),
    )


def test_collect_tests_scan_and_index_only_the_selected_checkout_from_each_root(selected_checkouts):
    selected, isolated, roots = selected_checkouts
    source = SCRIPTS_DIR.parents[2]
    for name, root in [*roots.items(), (selected, isolated)]:
        for relative in ("conftest.py", "pytest.ini", "configs/agents-cli/scripts/git_ignored.py"):
            (root / relative).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source / relative, root / relative)
        (root / "tests").mkdir()
        (root / f"tests/test_{name}.py").write_text(f"def test_{name}():\n    assert True\n")
        (root / "cache").mkdir()
        (root / "cache/test_skipped.py").write_text("def test_skipped():\n    assert False\n")
        (root / ".gitignore").write_text("/cache/\n")

    expected = f"tests/test_{selected}.py"
    baseline = checkout_inventory(isolated)
    assert baseline == ([f"{expected}::test_{selected}"], [expected], [expected])
    assert checkout_inventory(roots[selected]) == baseline


def make_work_tree(folder):
    folder.mkdir()
    subprocess.run(["git", "init", "-q", str(folder)], check=True)
    return folder


def test_keeps_every_path_when_none_sits_inside_a_git_work_tree(tmp_path):
    paths = [str(tmp_path / "suite-a.py"), str(tmp_path / "suite-b.py")]

    assert git_ignored.drop_ignored(paths) == paths


def test_keeps_every_path_when_none_sits_inside_the_given_work_tree(tmp_path):
    work_tree = make_work_tree(tmp_path / "repo")
    (work_tree / ".gitignore").write_text("ignored-suite.py\n")
    outside = tmp_path / "ignored-suite.py"
    paths = [str(outside)]

    assert git_ignored.drop_ignored(paths, worktree=work_tree.resolve()) == paths


def test_keeps_every_path_when_git_check_ignore_exits_with_an_error(tmp_path, monkeypatch):
    work_tree = make_work_tree(tmp_path / "repo")
    (work_tree / ".gitignore").write_text("ignored-suite.py\n")
    paths = [str(work_tree / "ignored-suite.py"), str(work_tree / "kept-suite.py")]
    real_run = subprocess.run

    def failing_check_ignore(command, **options):
        if "check-ignore" in command:
            return subprocess.CompletedProcess(command, GIT_USAGE_ERROR_EXIT_CODE, "", "fatal: bad index")
        return real_run(command, **options)

    monkeypatch.setattr(git_ignored.subprocess, "run", failing_check_ignore)

    assert git_ignored.drop_ignored(paths) == paths

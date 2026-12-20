"""Temp-git-repo helpers and fixtures the split-forced-refactors
suites share.

Named without a `.test.py` or `test_` marker, so pytest
imports it and never collects it.
"""

import importlib.machinery
import json
import shutil
import subprocess
import types
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parent.parent / "split-forced-refactors.py"
FEATURE_BRANCH = "feature/pr-3-metrics-gate"
REFACTOR_BRANCH = "feature/pr-3-metrics-gatea"
BEHAVIOR_BRANCH = "feature/pr-3-metrics-gateb"


def load_script():
    loader = importlib.machinery.SourceFileLoader(
        "split_forced_refactors", str(SCRIPT)
    )
    module = types.ModuleType(loader.name)
    module.__file__ = str(SCRIPT)
    loader.exec_module(module)
    return module


split_forced_refactors = load_script()

GIT_ENV = {
    "GIT_CONFIG_GLOBAL": "/dev/null",
    "GIT_CONFIG_NOSYSTEM": "1",
    "GIT_AUTHOR_NAME": "Test Author",
    "GIT_AUTHOR_EMAIL": "author@example.com",
    "GIT_COMMITTER_NAME": "Test Author",
    "GIT_COMMITTER_EMAIL": "author@example.com",
}


@pytest.fixture(autouse=True)
def isolated_git_env(monkeypatch):
    for name, value in GIT_ENV.items():
        monkeypatch.setenv(name, value)


def git(repo, *args):
    result = subprocess.run(
        ["git", "-c", "maintenance.auto=false", "-c", "commit.gpgsign=false", *args],
        cwd=repo, check=True, capture_output=True, text=True,
    )
    return result.stdout.strip()


def commit_files(repo, subject, line_counts, gate=None):
    for name, count in line_counts.items():
        body = "".join(f"{name} line {n}\n" for n in range(count))
        (repo / name).write_text(body)
    if line_counts:
        git(repo, "add", "--", *line_counts)
    message = subject if gate is None else f"{subject}\n\nGate: {gate}"
    git(repo, "commit", "-m", message)


def build_base_repo(repo, base_files):
    repo.mkdir()
    git(repo, "init", "--template=", "-b", "master")
    git(repo, "config", "--local", "maintenance.auto", "false")
    for name in base_files or {}:
        (repo / name).parent.mkdir(parents=True, exist_ok=True)
    commit_files(repo, "chore: base", {"README.md": 1, **(base_files or {})})
    base = git(repo, "rev-parse", "HEAD")
    git(repo, "checkout", "-b", FEATURE_BRANCH)
    return base


@pytest.fixture(scope="session")
def build_feature_repo(tmp_path_factory):
    seed = tmp_path_factory.mktemp("forced-refactors-base") / "repo"
    with pytest.MonkeyPatch.context() as monkeypatch:
        for name, value in GIT_ENV.items():
            monkeypatch.setenv(name, value)
        seed_base = build_base_repo(seed, None)
    histories = {}

    def build(tmp_path, commits, base_files=None):
        repo = tmp_path / "repo"
        history = json.dumps([commits, base_files])
        if history not in histories:
            source = tmp_path_factory.mktemp("forced-refactors-history") / "repo"
            if base_files:
                base = build_base_repo(source, base_files)
            else:
                shutil.copytree(seed, source)
                base = seed_base
            for subject, line_counts, gate in commits:
                commit_files(source, subject, line_counts, gate)
            histories[history] = source, base
        source, base = histories[history]
        shutil.copytree(source, repo)
        return repo, base

    return build


def get_split_arguments(
    repo, base, extra_arguments, feature_branch=FEATURE_BRANCH
):
    return [
        "--repo", str(repo),
        "--base", base,
        "--feature-branch", feature_branch,
        *extra_arguments,
    ]


@pytest.fixture(scope="module")
def run_split():
    def run(repo, base, *extra_arguments, feature_branch=FEATURE_BRANCH):
        arguments = get_split_arguments(
            repo, base, extra_arguments, feature_branch
        )
        output = StringIO()
        with redirect_stdout(output):
            assert split_forced_refactors.main(arguments) == 0
        return json.loads(output.getvalue())

    return run


def subjects_between(repo, older, newer):
    log = git(repo, "log", "--format=%s", f"{older}..{newer}")
    return log.splitlines()


PLAN_TEXT = """\
## Task Breakdown

### 1. Parse the declaration

**Depends on**: none

### 2. Gate the metrics

**Depends on**:
- Task 1

## PR Breakdown

### PR-1. Parse the declaration

**Tasks**: 1

**Depends on**: none

**Gates**: none

**Branch**: `master`

**Issue**:

The declaration is parsed.

### PR-2. Gate the metrics

**Tasks**: 2

**Depends on**: PR-1

**Gates**: none

**Branch**: `feature/pr-3-metrics-gate`

**Issue**:

The metrics gate runs.

---

## Open Questions

None.
"""

# Plans written before the rename to **Issue** carry
# **Linear**; readers accept them until 2027-03-19, then this
# fixture goes.
LEGACY_LINEAR_PLAN_TEXT = PLAN_TEXT.replace("**Issue**:", "**Linear**:")

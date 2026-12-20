"""split-forced-refactors moves or keeps the forced refactors,
by the file and changed-line limits."""

import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

import split_forced_refactors_support as support
from split_forced_refactors_support import (
    BEHAVIOR_BRANCH,
    FEATURE_BRANCH,
    REFACTOR_BRANCH,
    SCRIPT,
    commit_files,
    get_split_arguments,
    git,
    subjects_between,
)

# Re-bound at module level so pytest finds the shared fixtures.
isolated_git_env = support.isolated_git_env
run_split = support.run_split
build_feature_repo = support.build_feature_repo


@pytest.fixture(scope="module")
def seed_with_behavior(tmp_path_factory, build_feature_repo, run_split):
    with pytest.MonkeyPatch.context() as monkeypatch:
        for name, value in support.GIT_ENV.items():
            monkeypatch.setenv(name, value)
        repo, base = build_feature_repo(tmp_path_factory.mktemp("forced-refactors"), [
            ("refactor: split parser", {"parser.py": 51}, "metrics"),
            ("refactor: split writer", {"writer.py": 50}, "metrics"),
            ("feat: add report", {"report.py": 3}, None),
        ])
        feature_head = git(repo, "rev-parse", FEATURE_BRANCH)
        report = run_split(repo, base)
        return repo, base, feature_head, report


@pytest.fixture
def repo_with_behavior(tmp_path, seed_with_behavior):
    source, base, feature_head, report = seed_with_behavior
    return shutil.copytree(source, tmp_path / "repo"), base, feature_head, report


def test_should_print_the_json_report_and_exit_0_when_run_as_a_command(
    tmp_path, build_feature_repo,
):
    repo, base = build_feature_repo(tmp_path, [
        ("refactor: split parser", {"parser.py": 51}, "metrics"),
        ("refactor: split writer", {"writer.py": 50}, "metrics"),
    ])

    completed = subprocess.run(
        [
            sys.executable, str(SCRIPT),
            *get_split_arguments(repo, base, []),
        ],
        capture_output=True, text=True,
    )

    assert completed.returncode == 0, completed.stderr
    assert json.loads(completed.stdout)["outcome"] == "moved"


def test_should_move_the_forced_refactors_onto_the_pr_branch_name_plus_a_from_the_base(
    repo_with_behavior,
):
    repo, base, _, report = repo_with_behavior

    assert report["outcome"] == "moved"
    assert report["refactor_branch"] == "feature/pr-3-metrics-gatea"
    assert subjects_between(repo, base, "feature/pr-3-metrics-gatea") == [
        "refactor: split writer",
        "refactor: split parser",
    ]


def test_should_rebase_the_behavior_commits_onto_the_pr_branch_name_plus_b_leaving_the_pr_branch_untouched(
    repo_with_behavior,
):
    repo, _, feature_head, report = repo_with_behavior

    assert report["behavior_branch"] == "feature/pr-3-metrics-gateb"
    assert subjects_between(
        repo, "feature/pr-3-metrics-gatea", "feature/pr-3-metrics-gateb"
    ) == ["feat: add report"]
    assert git(repo, "rev-parse", FEATURE_BRANCH) == feature_head
    assert report["needs_push"] == [
        {"branch": "feature/pr-3-metrics-gatea", "force_with_lease": False},
        {"branch": "feature/pr-3-metrics-gateb", "force_with_lease": False},
    ]


def test_should_continue_the_letters_with_c_and_d_when_the_b_branch_is_split_again(
    tmp_path, run_split, build_feature_repo,
):
    repo, base = build_feature_repo(tmp_path, [
        ("refactor: split parser", {"parser.py": 65}, "metrics"),
        ("feat: add report", {"report.py": 3}, None),
    ])
    run_split(repo, base)
    git(repo, "checkout", BEHAVIOR_BRANCH)
    commit_files(repo, "refactor: split writer", {"writer.py": 65}, "metrics")
    commit_files(repo, "feat: add summary", {"summary.py": 3})
    behavior_head = git(repo, "rev-parse", BEHAVIOR_BRANCH)

    report = run_split(
        repo, REFACTOR_BRANCH, feature_branch=BEHAVIOR_BRANCH
    )

    assert report["refactor_branch"] == "feature/pr-3-metrics-gatec"
    assert report["behavior_branch"] == "feature/pr-3-metrics-gated"
    assert subjects_between(
        repo, REFACTOR_BRANCH, "feature/pr-3-metrics-gatec"
    ) == ["refactor: split writer"]
    assert subjects_between(
        repo, "feature/pr-3-metrics-gatec", "feature/pr-3-metrics-gated"
    ) == ["feat: add summary", "feat: add report"]
    assert git(repo, "rev-parse", BEHAVIOR_BRANCH) == behavior_head


def test_should_sum_three_40_line_forced_refactors_to_120_lines_and_move_them(
    tmp_path, run_split, build_feature_repo,
):
    repo, base = build_feature_repo(tmp_path, [
        ("refactor: split parser", {"parser.py": 40}, "metrics"),
        ("refactor: split writer", {"writer.py": 40}, "metrics"),
        ("refactor: split loader", {"loader.py": 40}, "metrics"),
    ])

    report = run_split(repo, base)

    assert report["outcome"] == "moved"
    assert report["files"] == 3
    assert report["lines"] == 120
    assert len(subjects_between(repo, base, REFACTOR_BRANCH)) == 3
    assert subjects_between(repo, REFACTOR_BRANCH, BEHAVIOR_BRANCH) == []


def test_should_move_3_files_of_30_changed_lines_because_only_the_file_limit_is_exceeded(
    tmp_path, run_split, build_feature_repo,
):
    repo, base = build_feature_repo(tmp_path, [
        (
            "refactor: split three modules",
            {f"module_{n}.py": 10 for n in range(3)},
            "metrics",
        ),
    ])

    report = run_split(repo, base)

    assert report["outcome"] == "moved"
    assert report["files"] == 3
    assert report["lines"] == 30


def test_should_move_1_file_of_65_changed_lines_because_only_the_line_limit_is_exceeded(
    tmp_path, run_split, build_feature_repo,
):
    repo, base = build_feature_repo(tmp_path, [
        ("refactor: rewrite parser", {"parser.py": 65}, "metrics"),
    ])

    report = run_split(repo, base)

    assert report["outcome"] == "moved"
    assert report["files"] == 1
    assert report["lines"] == 65


def test_should_keep_exactly_2_files_and_64_changed_lines_in_the_feature_pr(
    tmp_path, run_split, build_feature_repo,
):
    repo, base = build_feature_repo(tmp_path, [
        (
            "refactor: split two modules",
            {"module_0.py": 32, "module_1.py": 32},
            "metrics",
        ),
    ])
    feature_head = git(repo, "rev-parse", FEATURE_BRANCH)

    report = run_split(repo, base)

    assert report["outcome"] == "kept"
    assert report["files"] == 2
    assert report["lines"] == 64
    assert report["needs_push"] == []
    assert git(repo, "rev-parse", FEATURE_BRANCH) == feature_head
    assert git(repo, "branch", "--list", REFACTOR_BRANCH) == ""


def test_should_sum_only_gate_metrics_refactor_commits_leaving_gate_forced_test_commits_out(
    tmp_path, run_split, build_feature_repo,
):
    repo, base = build_feature_repo(tmp_path, [
        ("refactor: split parser", {"parser.py": 30}, "metrics"),
        (
            "test: cover the parser branches",
            {"test_parser.py": 150},
            "changed-line coverage",
        ),
    ])
    refactor_sha = git(repo, "rev-parse", f"{FEATURE_BRANCH}~1")

    report = run_split(repo, base)

    assert report["outcome"] == "kept"
    assert report["files"] == 1
    assert report["lines"] == 30
    assert report["commits"] == [refactor_sha]


def test_should_keep_nothing_and_leave_both_branches_alone_on_a_rerun_after_the_forced_refactors_moved(
    repo_with_behavior, run_split,
):
    repo, base, _, first_report = repo_with_behavior
    assert first_report["outcome"] == "moved"
    heads = {
        branch: git(repo, "rev-parse", branch)
        for branch in (FEATURE_BRANCH, REFACTOR_BRANCH, BEHAVIOR_BRANCH)
    }

    report = run_split(repo, base)

    assert report["outcome"] == "kept"
    assert report["commits"] == []
    assert report["needs_push"] == []
    assert {branch: git(repo, "rev-parse", branch) for branch in heads} == heads
    assert git(repo, "branch", "--list", f"{FEATURE_BRANCH}c") == ""

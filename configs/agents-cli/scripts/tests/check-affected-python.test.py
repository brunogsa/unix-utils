import json
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

from python_cli import run_python_cli
from quality_metrics_support import GIT_ENV, SCRIPTS_DIR, commit_all, head_of, make_repo

sys.path.insert(0, str(SCRIPTS_DIR))

from quality_metrics import type_check

CHECK = SCRIPTS_DIR / "check-affected-python.py"
HARNESS = "configs/agents-cli/"
RUNNER = "run-tests.py"
LOGIC = "tests/test_run_tests_logic.py"
ORPHANS = HARNESS + "scripts/tests/quality-metrics-orphan-functions.test.py"
METRIC = HARNESS + "scripts/quality_metrics/coverage.py"
CALLER = HARNESS + "scripts/a-caller.py"
RUNNER_SOURCE = """#!/usr/bin/env python3
import os
import sys
from pathlib import Path

with Path(os.environ["SUITE_LOG"]).open("a") as log:
    for suite in sys.argv[1:]:
        runner = Path(__file__).resolve().relative_to(os.environ["REPO"])
        print(runner, Path(suite).resolve().relative_to(os.environ["REPO"]), file=log)
        print("checked", Path(suite).name)
sys.exit(int(os.environ.get("SUITE_STATUS", "0")))
"""


@pytest.fixture
def repo(tmp_path):
    return make_repo(tmp_path, {
        RUNNER: RUNNER_SOURCE,
        LOGIC: "",
        HARNESS + RUNNER: RUNNER_SOURCE,
        HARNESS + LOGIC: "",
        ORPHANS: "",
        METRIC: "def coverage(): return 100\n",
        CALLER: "from quality_metrics.coverage import coverage\ncoverage()\n",
        "report.py": "total: int = 'unknown'\n",
    })


@pytest.fixture
def checked_files(monkeypatch):
    files = []

    def pyright(command, *, cwd):
        diagnostics = []
        for argument in command:
            path = Path(argument)
            if path.suffix != ".py":
                continue
            files.append(path.name)
            for index, line in enumerate(path.read_text().splitlines()):
                if ": int = '" in line:
                    diagnostics.append({
                        "file": str(path),
                        "severity": "error",
                        "range": {"start": {"line": index}},
                        "rule": "reportAssignmentType",
                        "message": f"Invalid integer assignment to {line.split(':')[0]}",
                    })
        return subprocess.CompletedProcess(command, int(bool(diagnostics)), json.dumps({"generalDiagnostics": diagnostics}), "")

    monkeypatch.setattr(type_check, "run_bounded", pyright)
    return files


def check(repo, base, head, suite_status=0):
    log = repo.parent / "suites"
    env = {**GIT_ENV, "REPO": str(repo.resolve()), "SUITE_LOG": str(log), "SUITE_STATUS": str(suite_status)}
    result = run_python_cli(CHECK, base, head, cwd=repo, env=env, merge_stderr=True)
    suites = log.read_text().splitlines() if log.exists() else []
    return result, suites


@pytest.mark.parametrize("prefix", ["", HARNESS], ids=["legacy", "current"])
def test_runner_edits_run_only_the_matching_logic_suite(repo, checked_files, prefix):
    base = head_of(repo)
    (repo / (prefix + RUNNER)).write_text(RUNNER_SOURCE + "\n")
    commit_all(repo, "Edit runner")

    result, suites = check(repo, base, head_of(repo))

    assert suites == [f"{prefix}{RUNNER} {prefix}{LOGIC}"]
    assert result.returncode == 0, result.stdout


@pytest.mark.parametrize("prefix", ["", HARNESS], ids=["legacy", "current"])
def test_changed_runner_logic_suite_runs_itself_through_its_matching_runner(repo, checked_files, prefix):
    base = head_of(repo)
    (repo / (prefix + LOGIC)).write_text("def test_workers(): assert True\n")
    commit_all(repo, "Change runner logic test")

    result, suites = check(repo, base, head_of(repo))

    assert suites == [f"{prefix}{RUNNER} {prefix}{LOGIC}"]
    assert result.returncode == 0, result.stdout


@pytest.mark.parametrize("prefix", ["", HARNESS], ids=["legacy", "current"])
def test_changed_orphan_suite_runs_itself_through_the_available_runner(repo, checked_files, prefix):
    if not prefix:
        (repo / (HARNESS + RUNNER)).unlink()
        commit_all(repo, "Keep only the legacy runner")
    base = head_of(repo)
    (repo / ORPHANS).write_text("def test_callers(): assert True\n")
    commit_all(repo, "Change orphan test")

    result, suites = check(repo, base, head_of(repo))

    assert suites == [f"{prefix}{RUNNER} {ORPHANS}"]
    assert result.returncode == 0, result.stdout


def test_runner_and_logic_edits_run_logic_once_alongside_changed_orphan_suite(repo, checked_files):
    base = head_of(repo)
    (repo / (HARNESS + RUNNER)).write_text(RUNNER_SOURCE + "\n")
    (repo / (HARNESS + LOGIC)).write_text("def test_workers(): assert True\n")
    (repo / ORPHANS).write_text("def test_callers(): assert True\n")
    commit_all(repo, "Change runner and both suites")

    result, suites = check(repo, base, head_of(repo))

    assert sorted(suites) == sorted([f"{HARNESS}{RUNNER} {HARNESS}{LOGIC}", f"{HARNESS}{RUNNER} {ORPHANS}"])
    assert result.returncode == 0, result.stdout


@pytest.mark.parametrize("path", [METRIC, CALLER], ids=["edit implementation", "delete caller"])
def test_metrics_edits_or_deleted_sibling_callers_run_only_orphan_checks(repo, checked_files, path):
    base = head_of(repo)
    if path == CALLER:
        (repo / path).unlink()
    else:
        (repo / path).write_text("def coverage(): return 98\n")
    commit_all(repo, "Change coverage usage")

    result, suites = check(repo, base, head_of(repo))

    assert suites == [f"{HARNESS}{RUNNER} {ORPHANS}"]
    assert result.returncode == 0, result.stdout


def test_legacy_layout_runs_metrics_orphan_checks_through_root_runner(repo, checked_files):
    (repo / (HARNESS + RUNNER)).unlink()
    (repo / (HARNESS + LOGIC)).unlink()
    commit_all(repo, "Keep only the legacy runner")
    base = head_of(repo)
    (repo / CALLER).unlink()
    commit_all(repo, "Delete coverage caller")

    result, suites = check(repo, base, head_of(repo))

    assert suites == [f"{RUNNER} {ORPHANS}"]
    assert result.returncode == 0, result.stdout


def test_incremental_comparison_checks_only_changed_python_including_tests(repo, checked_files):
    (repo / "earlier.py").write_text("total = 3\n")
    commit_all(repo, "Earlier edit")
    base = head_of(repo)
    (repo / "tests/test_report.py").write_text("def test_total(): assert True\n")
    (repo / "summary.py").write_text("total = 4\n")
    (repo / "README.md").write_text("Summary")
    commit_all(repo, "Add summary and test")
    (repo / "review_foo.md").write_text("Pending review")

    result, suites = check(repo, base, head_of(repo))

    assert set(checked_files) == {"test_report.py", "summary.py"}
    assert suites == []
    assert result.returncode == 0, result.stdout


def test_inherited_error_stays_visible_without_blocking(repo, checked_files):
    base = head_of(repo)
    (repo / "report.py").write_text("total: int = 'unknown'\ncount = 3\n")
    commit_all(repo, "Add count")

    result, _ = check(repo, base, head_of(repo))

    assert "Invalid integer assignment to total" in result.stdout
    assert result.returncode == 0, result.stdout


@pytest.mark.parametrize("spacing", ["\n", "\n\n\n\n\n"], ids=["different line", "same line"])
def test_matching_errors_moved_between_functions_are_new_while_unchanged_errors_survive_line_shifts(
    repo, checked_files, spacing,
):
    report = repo / "report.py"
    stable = "def summarize():\n    count: int = 'three'\n"
    report.write_text(
        stable + spacing
        + "def subtotal():\n    total: int = 'unknown'\n\n"
        + "def grand_total():\n    total: int = 0\n"
    )
    commit_all(repo, "Record existing errors in summary and subtotal")
    base = head_of(repo)
    report.write_text(
        "currency = 'USD'\n" + stable + "\n"
        "def subtotal():\n    total: int = 0\n\n"
        "def grand_total():\n    total: int = 'unknown'\n"
    )
    commit_all(repo, "Fix subtotal and introduce the same error in grand total")

    result, _ = check(repo, base, head_of(repo))

    diagnostics = [" ".join(line.split()) for line in result.stdout.splitlines()]
    assert "report.py:3 (inherited) Invalid integer assignment to count" in diagnostics
    assert "report.py:9 (new) Invalid integer assignment to total" in diagnostics
    assert result.returncode == 1, result.stdout


def test_new_type_error_alone_blocks_when_the_selected_suite_passes(repo, checked_files):
    base = head_of(repo)
    (repo / METRIC).write_text("percent: int = 'unknown'\n")
    commit_all(repo, "Introduce a metrics type error")

    result, suites = check(repo, base, head_of(repo))

    assert "Invalid integer assignment to percent" in result.stdout
    assert suites == [f"{HARNESS}{RUNNER} {ORPHANS}"]
    assert result.returncode == 1, result.stdout


def test_failing_suite_alone_blocks_when_types_are_clean(repo, checked_files):
    base = head_of(repo)
    (repo / METRIC).write_text("def coverage(): return 98\n")
    commit_all(repo, "Change coverage")

    result, suites = check(repo, base, head_of(repo), suite_status=1)

    assert Path(METRIC).name in checked_files
    assert suites == [f"{HARNESS}{RUNNER} {ORPHANS}"]
    assert Path(ORPHANS).name in result.stdout
    assert result.returncode == 1, result.stdout


def test_new_error_blocks_and_both_failing_suites_still_report(repo, checked_files):
    base = head_of(repo)
    (repo / "report.py").write_text("total: int = 'unknown'\ncount: int = 'three'\n")
    (repo / (HARNESS + RUNNER)).write_text(RUNNER_SOURCE + "\n")
    (repo / METRIC).write_text("def coverage(): return 98\n")
    commit_all(repo, "Change runner and metrics and introduce an error")

    result, suites = check(repo, base, head_of(repo), suite_status=1)

    assert "Invalid integer assignment to count" in result.stdout
    assert sorted(suites) == sorted([f"{HARNESS}{RUNNER} {HARNESS}{LOGIC}", f"{HARNESS}{RUNNER} {ORPHANS}"])
    assert Path(LOGIC).name in result.stdout
    assert Path(ORPHANS).name in result.stdout
    assert result.returncode == 1, result.stdout


def test_missing_expected_suite_fails_explicitly(repo, checked_files):
    base = head_of(repo)
    (repo / (HARNESS + LOGIC)).unlink()
    (repo / (HARNESS + RUNNER)).write_text(RUNNER_SOURCE + "\n")
    commit_all(repo, "Remove required runner suite")

    result, _ = check(repo, base, head_of(repo))

    assert result.returncode == 2, result.stdout
    assert Path(LOGIC).name in result.stdout


@pytest.mark.parametrize("state", ["dirty", "different head"])
def test_dirty_or_different_checkout_rejected_before_checks(repo, checked_files, state):
    base = head_of(repo)
    (repo / (HARNESS + RUNNER)).write_text(RUNNER_SOURCE + "\n")
    commit_all(repo, "Change runner")
    head = head_of(repo)
    (repo / "report.py").write_text("total = 3\n")
    if state == "different head":
        commit_all(repo, "Advance beyond requested head")

    result, suites = check(repo, base, head)

    assert result.returncode == 2, result.stdout
    assert checked_files == []
    assert suites == []

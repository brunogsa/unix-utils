"""Blackbox CLI tests for get-plan-tasks-for-branch.py.

Fixtures: each test writes a throwaway plan_*.md under tmp_path
and runs the script on it. Nothing reads the live repo.

Usage:
  ./run-tests.py <this file>
"""

import importlib
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).parent.parent / "get-plan-tasks-for-branch.py"
sys.path.insert(0, str(SCRIPT.parent / "tests"))
run_python_cli = importlib.import_module("python_cli").run_python_cli

BRANCH_PR1 = "feat/abc-791-2027-merge/pr1"
BRANCH_PR9 = "feat/abc-791-2027-merge/pr9"
BRANCH_PR10 = "feat/abc-791-2027-merge/pr10"

PLAN_INTRO = """# Plan: 2027 contract merge

## Tasks

### Task 8. Controller wiring for Omicron

**Branch**: `feat/abc-791-2027-merge/pr1` named in a task body, not a PR entry

"""


def _pr_entry(heading, tasks_line, branch_line):
    return f"""### {heading}

{tasks_line}

**Depends on**: none

{branch_line}

Prose naming `{BRANCH_PR1}` in passing.

"""


def _plan_with_breakdown(*entries):
    return PLAN_INTRO + "## PR Breakdown\n\nMode: merge\n\n" + "".join(entries)


def _run(plan, branch):
    return subprocess.run(
        [sys.executable, str(SCRIPT), str(plan), branch],
        capture_output=True,
        text=True,
    )


def _write_plan(tmp_path, text):
    plan = tmp_path / "plan_2027-contract-merge.md"
    plan.write_text(text, encoding="utf-8")
    return plan


class TestTaskIdsPrintedForTheBranch:
    @pytest.mark.parametrize("branch", ["feature/revisão", "`feature/revisão`"])
    def test_should_recognize_existing_utf8_branch_names(self, tmp_path, branch):
        entry = _pr_entry("PR-6. Revisão", "**Tasks**: 3, 8", f"**Branch**: {branch}")
        plan = _write_plan(tmp_path, _plan_with_breakdown(entry))
        completed = _run(plan, "feature/revisão")
        assert completed.returncode == 0, completed.stderr
        assert completed.stdout == "3,8\n"

    def test_should_return_only_shipped_ids_from_linked_bullets(self, tmp_path):
        plan = _write_plan(tmp_path, _plan_with_breakdown(f"""### PR-9. Implement rules

<details>
<summary>Review changes</summary>

**Tasks**:

- [Task 13. Handle 405, 409](#task-13)
- [Task 27. Reject unknown states](#task-27)

**Dependencies**:

- [Task 4. Check approval](#task-4)

**Branch**: `{BRANCH_PR9}`

</details>
"""))
        completed = _run(plan, BRANCH_PR9)
        assert completed.returncode == 0, completed.stderr
        assert completed.stdout == "13,27\n"

    def test_should_print_the_task_ids_of_the_pr_whose_branch_matches_exactly_as_a_comma_list_without_spaces(
        self, tmp_path
    ):
        plan = _write_plan(
            tmp_path,
            _plan_with_breakdown(
                _pr_entry(
                    "PR-1. [Done] BKO API key",
                    "**Tasks**: 14",
                    f"**Branch**: `{BRANCH_PR1}`",
                ),
                _pr_entry(
                    "PR-9. Rho child and fork",
                    "**Tasks**: 10, 11",
                    f"**Branch**: `{BRANCH_PR9}`",
                ),
                _pr_entry(
                    "PR-10. [Done] Omicron consumer fork",
                    "**Tasks**: 12",
                    f"**Branch**: `{BRANCH_PR10}`",
                ),
            ),
        )

        completed = _run(plan, BRANCH_PR9)

        assert completed.returncode == 0, completed.stderr
        assert completed.stdout == "10,11\n"

    def test_should_not_match_a_branch_that_only_shares_a_prefix_with_another_pr_branch(
        self, tmp_path
    ):
        plan = _write_plan(
            tmp_path,
            _plan_with_breakdown(
                _pr_entry(
                    "PR-10. [Done] Omicron consumer fork",
                    "**Tasks**: 12",
                    f"**Branch**: `{BRANCH_PR10}`",
                ),
                _pr_entry(
                    "PR-1. [Done] BKO API key",
                    "**Tasks**: 14",
                    f"**Branch**: `{BRANCH_PR1}`",
                ),
            ),
        )

        completed = run_python_cli(SCRIPT, plan, BRANCH_PR1)

        assert completed.returncode == 0, completed.stderr
        assert completed.stdout == "14\n"

    def test_should_ignore_a_pr_entry_written_inside_a_fenced_code_block(
        self, tmp_path
    ):
        fenced_example = (
            "```md\n"
            + _pr_entry(
                "PR-99. Example entry",
                "**Tasks**: 99",
                f"**Branch**: `{BRANCH_PR9}`",
            )
            + "```\n\n"
        )
        plan = _write_plan(
            tmp_path,
            _plan_with_breakdown(
                fenced_example,
                _pr_entry(
                    "PR-9. Rho child and fork",
                    "**Tasks**: 10, 11",
                    f"**Branch**: `{BRANCH_PR9}`",
                ),
            ),
        )

        completed = run_python_cli(SCRIPT, plan, BRANCH_PR9)

        assert completed.returncode == 0, completed.stderr
        assert completed.stdout == "10,11\n"


class TestFallbackToEveryTask:
    def test_should_print_nothing_and_succeed_when_no_pr_entry_names_the_branch(
        self, tmp_path
    ):
        plan = _write_plan(
            tmp_path,
            _plan_with_breakdown(
                _pr_entry(
                    "PR-9. Rho child and fork",
                    "**Tasks**: 10, 11",
                    f"**Branch**: `{BRANCH_PR9}`",
                ),
                _pr_entry("PR-11. Script CNPJs by brand", "**Tasks**: 15", "**Branch**:"),
            ),
        )

        completed = run_python_cli(SCRIPT, plan, "feat/nope")

        assert completed.returncode == 0, completed.stderr
        assert completed.stdout == ""

    def test_should_print_nothing_and_succeed_for_an_empty_branch_name_while_several_pr_entries_have_no_branch_yet(
        self, tmp_path
    ):
        plan = _write_plan(
            tmp_path,
            _plan_with_breakdown(
                _pr_entry("PR-11. Script CNPJs by brand", "**Tasks**: 15", "**Branch**:"),
                _pr_entry("PR-12. Script agreements by CNPJ", "**Tasks**: 16", "**Branch**:"),
            ),
        )

        completed = run_python_cli(SCRIPT, plan, "")

        assert completed.returncode == 0, completed.stderr
        assert completed.stdout == ""

    def test_should_print_nothing_and_succeed_when_the_plan_has_no_pr_breakdown(
        self, tmp_path
    ):
        plan = _write_plan(tmp_path, PLAN_INTRO)

        completed = run_python_cli(SCRIPT, plan, BRANCH_PR1)

        assert completed.returncode == 0, completed.stderr
        assert completed.stdout == ""


class TestFailures:
    def test_should_fail_naming_both_pr_headings_when_two_pr_entries_name_the_same_branch(
        self, tmp_path
    ):
        plan = _write_plan(
            tmp_path,
            _plan_with_breakdown(
                _pr_entry(
                    "PR-9. Rho child and fork",
                    "**Tasks**: 10, 11",
                    f"**Branch**: `{BRANCH_PR9}`",
                ),
                _pr_entry(
                    "PR-25. contractMerge2 on v2 SKU routes",
                    "**Tasks**: 29",
                    f"**Branch**: `{BRANCH_PR9}`",
                ),
            ),
        )

        completed = run_python_cli(SCRIPT, plan, BRANCH_PR9)

        assert completed.returncode != 0
        assert completed.stdout == ""
        assert "PR-9. Rho child and fork" in completed.stderr
        assert "PR-25. contractMerge2 on v2 SKU routes" in completed.stderr

    @pytest.mark.parametrize(
        "tasks_line", ["", "**Tasks**:", "**Tasks**: 2, broken"], ids=["missing", "empty", "partial"]
    )
    def test_should_fail_naming_the_pr_heading_when_the_matching_entry_lists_no_task_ids(
        self, tmp_path, tasks_line
    ):
        plan = _write_plan(
            tmp_path,
            _plan_with_breakdown(
                _pr_entry(
                    "PR-6. [Done] Controller wiring for Omicron",
                    tasks_line,
                    f"**Branch**: `{BRANCH_PR9}`",
                ),
            ),
        )

        completed = run_python_cli(SCRIPT, plan, BRANCH_PR9)

        assert completed.returncode != 0
        assert completed.stdout == ""
        assert "PR-6. [Done] Controller wiring for Omicron" in completed.stderr

    def test_should_fail_naming_the_path_when_the_plan_file_does_not_exist(
        self, tmp_path
    ):
        missing_plan = tmp_path / "plan_missing.md"

        completed = _run(missing_plan, BRANCH_PR9)

        assert completed.returncode != 0
        assert completed.stdout == ""
        assert str(missing_plan) in completed.stderr

import importlib.util
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

import plan_tasks_cli_support as support

CANONICAL_GRAMMAR = (
    "  canonical grammar: '**Depends on**: none', or a bare '**Depends on**:'"
    " line followed by either a lone '- none' bullet or one '- Task N' bullet"
    " per dependency (never both)"
)


def write_plan(tmp_path, name, body):
    return support.write_plan(tmp_path, name, "Task Breakdown", body)


def run_script(tmp_path, *args):
    return support.run_cli(tmp_path, "parse-task-dependencies.py", *args)


@pytest.fixture
def parse_task_dependencies(monkeypatch):
    spec = importlib.util.spec_from_file_location(
        "parse-task-dependencies", support.SCRIPTS_DIR / "parse-task-dependencies.py"
    )
    return support.load_cli_module(spec, monkeypatch).main


def test_help_shows_how_to_list_task_dependencies(parse_task_dependencies, capsys):
    assert parse_task_dependencies(["--help"]) == 0
    assert "  read-plan-tasks.py task-dependencies <plan-file>" in capsys.readouterr().out.splitlines()


class TestAppendixTaskBreakdown:
    def test_should_read_task_entries_from_a_task_breakdown_under_the_appendix_heading(
        self, tmp_path, parse_task_dependencies, capsysbinary
    ):
        path = tmp_path / "appendix.md"
        path.write_text(
            "## PR Breakdown\n\n### PR-1. Slice\n\n**Tasks**: [Task 1], [Task 2]\n\n"
            "# Appendix\n\n## Task Breakdown\n\n"
            "### 1. First task\n\n**Depends on**:\n- none\n\n"
            "### 2. Second task\n\n**Depends on**:\n- Task 1\n",
            encoding="utf-8",
        )

        status = parse_task_dependencies([str(path)])
        captured = capsysbinary.readouterr()

        assert status == 0, captured.err
        assert captured.out.rstrip(b"\n") == b"Task 1\t\nTask 2\tTask 1"


class TestEdges:
    def test_should_keep_dependencies_separated_by_blank_lines_until_the_next_field(self, tmp_path):
        plan = write_plan(tmp_path, "spaced-edges", (
            "### 1. First task\n\n**Depends on**: none\n\n"
            "### 2. Second task\n\n**Depends on**: none\n\n"
            "### 3. Third task\n\n**Depends on**: none\n\n"
            "### 4. Fourth task\n\n**Depends on**:\n"
            "- Task 1\n\n- Task 2\n \t\n- Task 3\n\n"
            "**Verification**:\n- Task 9"
        ))

        result = run_script(tmp_path, plan)

        assert result.returncode == 0
        assert result.stdout.rstrip("\n").splitlines()[-1] == "Task 4\tTask 1,Task 2,Task 3"

    def test_should_print_one_edge_line_per_task_for_none_and_task_bullets(self, tmp_path):
        plan = write_plan(tmp_path, "edges", """\
### 1. First task

**Depends on**: none

### 2. Second task

**Depends on**:
- Task 1

### 3. Third task

**Depends on**:
- Task 1
- Task 2""")

        result = run_script(tmp_path, plan)

        assert result.returncode == 0
        assert result.stdout.rstrip("\n") == "Task 1\t\nTask 2\tTask 1\nTask 3\tTask 1,Task 2"

    def test_should_read_a_lone_none_bullet_as_no_dependencies(self, tmp_path):
        plan = write_plan(tmp_path, "none-bullet", """\
### 1. First task

**Depends on**:
- none

### 2. Second task

**Depends on**:
- Task 1""")

        result = run_script(tmp_path, plan)

        assert result.returncode == 0
        assert result.stdout.rstrip("\n") == "Task 1\t\nTask 2\tTask 1"

    def test_should_print_an_edge_line_for_a_task_that_declares_no_depends_on_field(self, tmp_path):
        plan = write_plan(tmp_path, "no-field", "### 1. First task\n\nJust a description.")

        result = run_script(tmp_path, plan)

        assert result.stdout.rstrip("\n") == "Task 1\t"


class TestMalformedDependsOn:
    def test_should_reject_a_none_bullet_listed_before_a_task_bullet(self, tmp_path):
        plan = write_plan(tmp_path, "none-then-task", """\
### 1. First task

**Depends on**: none

### 2. Second task

**Depends on**:
- none
- Task 1""")

        result = run_script(tmp_path, plan)

        assert result.returncode == 1
        assert result.stdout == ""
        assert result.stderr.rstrip("\n") == (
            f"error: unparsable **Depends on** field in: Task 2\n{CANONICAL_GRAMMAR}"
        )

    def test_should_reject_a_none_bullet_listed_after_a_task_bullet(self, tmp_path):
        plan = write_plan(tmp_path, "task-then-none", """\
### 1. First task

**Depends on**: none

### 2. Second task

**Depends on**:
- Task 1
- none""")

        assert run_script(tmp_path, plan).returncode == 1

    def test_should_name_every_task_with_an_inline_reference_or_a_bare_field_with_no_bullet(
        self, tmp_path, parse_task_dependencies, capsysbinary
    ):
        plan = write_plan(tmp_path, "malformed", """\
### 1. First task

**Depends on**: none

### 2. Second task

**Depends on**: Task 1

### 3. Third task

**Depends on**:

Prose that is not a bullet.""")

        assert parse_task_dependencies([str(plan)]) == 1
        assert capsysbinary.readouterr().err.decode().rstrip("\n") == (
            f"error: unparsable **Depends on** field in: Task 2, Task 3\n{CANONICAL_GRAMMAR}"
        )

    def test_should_report_a_blank_line_between_depends_on_and_its_bullet_as_a_plan_finding(self, tmp_path):
        plan = write_plan(tmp_path, "blank-before-bullet", """\
### 1. First task

**Depends on**:

- none

### 2. Second task

**Depends on**:
- Task 1""")

        result = run_script(tmp_path, plan)

        assert result.returncode == 1
        assert result.stderr.rstrip("\n") == (
            f"error: unparsable **Depends on** field in: Task 1\n{CANONICAL_GRAMMAR}"
        )


class TestUnreadablePlans:
    def test_should_error_when_the_section_has_no_task_entries(self, tmp_path):
        plan = write_plan(tmp_path, "no-entries", "Nothing here is a task heading.")

        result = run_script(tmp_path, plan)

        assert result.returncode == 1
        assert result.stderr.rstrip("\n") == (
            "error: Task Breakdown section found but no task entries could be parsed from it"
        )

    def test_should_report_a_missing_section_when_the_plan_has_no_task_breakdown_heading(self, tmp_path):
        plan = tmp_path / "no-section.md"
        plan.write_text(
            "## Overview\n\nSome prose.\n\n## Risks\n\n### 1. Not a task\n",
            encoding="utf-8",
        )

        result = run_script(tmp_path, plan)

        assert result.returncode == 1
        assert result.stderr.rstrip("\n") == (
            "error: Task Breakdown section missing: the plan has no '## Task Breakdown' heading"
        )

    def test_should_exit_2_when_the_plan_file_is_missing(self, tmp_path):
        assert run_script(tmp_path, tmp_path / "absent.md").returncode == 2

    def test_should_exit_2_when_no_plan_file_is_given(self, tmp_path):
        assert run_script(tmp_path).returncode == 2

import os
import subprocess
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "parse-task-dependencies.py"

CANONICAL_GRAMMAR = (
    "  canonical grammar: '**Depends on**: none', or a bare '**Depends on**:'"
    " line followed by either a lone '- none' bullet or one '- Task N' bullet"
    " per dependency (never both)"
)


def write_plan(tmp_path, name, body):
    path = tmp_path / f"{name}.md"
    path.write_text(f"## Task Breakdown\n\n{body}\n", encoding="utf-8")
    return path


def run_script(tmp_path, *args):
    home = tmp_path / "home"
    home.mkdir(exist_ok=True)
    env = {"PATH": os.environ["PATH"], "LC_ALL": "C", "HOME": str(home)}
    return subprocess.run(
        [str(SCRIPT), *map(str, args)],
        capture_output=True,
        text=True,
        env=env,
    )


class TestEdges:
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

    def test_should_name_every_task_with_an_inline_reference_or_a_bare_field_with_no_bullet(self, tmp_path):
        plan = write_plan(tmp_path, "malformed", """\
### 1. First task

**Depends on**: none

### 2. Second task

**Depends on**: Task 1

### 3. Third task

**Depends on**:

Prose that is not a bullet.""")

        result = run_script(tmp_path, plan)

        assert result.returncode == 1
        assert result.stderr.rstrip("\n") == (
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

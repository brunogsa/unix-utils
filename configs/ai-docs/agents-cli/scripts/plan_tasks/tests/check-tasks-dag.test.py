import os
import subprocess
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "check-tasks-dag.py"


def write_plan(tmp_path, name, body):
    path = tmp_path / f"{name}.md"
    path.write_text(f"## Task Breakdown\n\n{body}\n", encoding="utf-8")
    return path


def run_script(tmp_path, plan_path):
    home = tmp_path / "home"
    home.mkdir(exist_ok=True)
    env = {"PATH": os.environ["PATH"], "LC_ALL": "C", "HOME": str(home)}
    return subprocess.run(
        [str(SCRIPT), str(plan_path)],
        capture_output=True,
        text=True,
        env=env,
    )


class TestValidGraphs:
    def test_should_pass_when_every_task_dependency_resolves_to_a_real_non_cyclic_task_id(self, tmp_path):
        plan = write_plan(tmp_path, "happy-resolves", """\
### 1. [Done] First task

**Depends on**: none

### 2. New second task

**Depends on**:
- Task 1

### 3. New third task

**Depends on**:
- Task 1
- Task 2""")

        assert run_script(tmp_path, plan).returncode == 0

    def test_should_pass_when_no_task_declares_a_dependency(self, tmp_path):
        plan = write_plan(tmp_path, "independent", """\
### 1. New first task

**Depends on**: none

### 2. New second task

**Depends on**: none

### 3. New third task

**Depends on**: none""")

        assert run_script(tmp_path, plan).returncode == 0

    def test_should_accept_a_bare_depends_on_followed_by_a_lone_none_bullet_as_no_dependencies(self, tmp_path):
        plan = write_plan(tmp_path, "none-bullet", """\
### 1. New first task

**Depends on**:
- none

### 2. New second task

**Depends on**:
- Task 1""")

        assert run_script(tmp_path, plan).returncode == 0

    def test_should_pass_when_a_task_depends_on_an_early_task_of_a_very_long_task_breakdown(self, tmp_path):
        head = (
            "### 1. Wire the gate\n\n**Depends on**: none\n\n"
            "### 2. Report the diffs\n\n**Depends on**:\n- Task 1\n\n"
        )
        rest = "".join(
            f"### {i}. Ship rollout slice {i}\n\n**Depends on**: none\n\n"
            for i in range(3, 50001)
        )
        plan = write_plan(tmp_path, "long-breakdown", (head + rest).rstrip("\n"))

        assert run_script(tmp_path, plan).returncode == 0


class TestMalformedDependsOn:
    def test_should_reject_a_none_bullet_listed_before_a_task_bullet_under_the_same_depends_on(self, tmp_path):
        plan = write_plan(tmp_path, "none-then-task", """\
### 1. New first task

**Depends on**: none

### 2. New second task

**Depends on**:
- none
- Task 1""")

        result = run_script(tmp_path, plan)

        assert result.returncode == 1
        assert "Task 2" in result.stderr

    def test_should_reject_a_none_bullet_listed_after_a_task_bullet_under_the_same_depends_on(self, tmp_path):
        plan = write_plan(tmp_path, "task-then-none", """\
### 1. New first task

**Depends on**: none

### 2. New second task

**Depends on**:
- Task 1
- none""")

        result = run_script(tmp_path, plan)

        assert result.returncode == 1
        assert "Task 2" in result.stderr

    def test_should_reject_a_task_that_names_its_dependencies_inline_instead_of_as_task_bullets(self, tmp_path):
        plan = write_plan(tmp_path, "inline-deps", """\
### 1. New first task

**Depends on**: none

### 2. New second task

**Depends on**: Task 1""")

        result = run_script(tmp_path, plan)

        assert result.returncode == 1
        assert "Task 2" in result.stderr
        assert "- Task N" in result.stderr

    def test_should_reject_a_task_whose_depends_on_opens_with_a_bare_colon_and_lists_no_task_bullet(self, tmp_path):
        plan = write_plan(tmp_path, "bare-colon", """\
### 1. New first task

**Depends on**:

### 2. New second task

**Depends on**: none""")

        result = run_script(tmp_path, plan)

        assert result.returncode == 1
        assert "Task 1" in result.stderr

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
        assert "unparsable **Depends on** field in: Task 1" in result.stderr


class TestBrokenGraphs:
    def test_should_detect_a_two_task_cycle_when_task_1_and_task_2_depend_on_each_other(self, tmp_path):
        plan = write_plan(tmp_path, "cycle", """\
### 1. New first task

**Depends on**:
- Task 2

### 2. New second task

**Depends on**:
- Task 1""")

        result = run_script(tmp_path, plan)

        assert result.returncode == 1
        assert result.stderr != ""

    def test_should_detect_a_dangling_reference_to_a_task_absent_from_the_task_breakdown(self, tmp_path):
        plan = write_plan(tmp_path, "dangling", """\
### 1. New first task

**Depends on**: none

### 2. New second task

**Depends on**:
- Task 9""")

        result = run_script(tmp_path, plan)

        assert result.returncode == 1
        assert result.stderr != ""

    def test_should_detect_a_duplicate_label_when_two_tasks_share_the_same_task_number(self, tmp_path):
        plan = write_plan(tmp_path, "duplicate", """\
### 1. New first task

**Depends on**: none

### 1. New duplicate task

**Depends on**: none""")

        result = run_script(tmp_path, plan)

        assert result.returncode == 1
        assert result.stderr != ""

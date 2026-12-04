import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import plan_tasks_cli_support as support

ANNOTATED_DESIGN = """\
```
describe("thing", () => {
  // Happy cases
  it("should accept a valid path");   // T1
  // Failure scenarios
  it("should reject a missing path");   // T2
  it("should reject an empty path");   // T1 T2
});
```"""

ANNOTATED_TASKS = """\
### 1. Wire the gate

No Tests (planned) bullet needed - the T1 annotations on the it() lines above already name this task.

### 2. Add validation

No Tests (planned) bullet needed - the T2 annotations on the it() lines above already name this task."""

LIST_FORM_DESIGN = """\
```
describe("thing", () => {
  // Happy cases
  it("should accept a valid path");
});
```"""


def write_plan(tmp_path, name, design_body, task_body):
    path = tmp_path / f"{name}.md"
    path.write_text(
        f"# Plan: {name}\n\n## Test Design\n\n{design_body}\n\n## Task Breakdown\n\n{task_body}\n",
        encoding="utf-8",
    )
    return path


def run_script(tmp_path, plan_path, task_number):
    return support.run_cli(tmp_path, "extract-planned-tests-for-task.py", plan_path, task_number)


def titles(result):
    return result.stdout.rstrip("\n")


class TestAnnotatedForm:
    def test_should_print_the_bare_titles_annotated_with_the_tasks_number(self, tmp_path):
        plan = write_plan(tmp_path, "annotated-filter", ANNOTATED_DESIGN, ANNOTATED_TASKS)

        result = run_script(tmp_path, plan, "1")

        assert titles(result) == "should accept a valid path\nshould reject an empty path"
        assert result.returncode == 0

    def test_should_print_only_the_titles_annotated_with_a_different_tasks_number(self, tmp_path):
        plan = write_plan(tmp_path, "annotated-filter-other-task", ANNOTATED_DESIGN, ANNOTATED_TASKS)

        result = run_script(tmp_path, plan, "2")

        assert titles(result) == "should reject a missing path\nshould reject an empty path"

    def test_should_print_nothing_when_no_test_design_title_carries_the_tasks_number(self, tmp_path):
        tasks = ANNOTATED_TASKS + """

### 3. Update the changelog

No Tests (planned) bullet needed - this task has no annotated it() at all."""
        plan = write_plan(tmp_path, "annotated-no-match", ANNOTATED_DESIGN, tasks)

        result = run_script(tmp_path, plan, "3")

        assert titles(result) == ""
        assert result.returncode == 0

    def test_should_print_a_parameterized_title_written_without_a_cases_list_when_it_carries_the_tasks_number(self, tmp_path):
        plan = write_plan(tmp_path, "annotated-bare-it-each", """\
```
describe("SchoolSyncConsumer", () => {
  // Failure scenarios
  it.each("should not record the sync when the use case rethrows: %s");   // T1
  it("should ack the message after publishing the error callback");   // T2
});
```""", """\
### 1. Route errors in the base consumer

No Tests (planned) bullet needed - the T1 annotation above names this task.

### 2. Ack business errors

No Tests (planned) bullet needed - the T2 annotation above names this task.""")

        result = run_script(tmp_path, plan, "1")

        assert titles(result) == "should not record the sync when the use case rethrows: %s"

    def test_should_keep_printing_plain_titles_around_a_parameterized_one_in_test_design_order(self, tmp_path):
        plan = write_plan(tmp_path, "annotated-it-around-bare-it-each", """\
```
describe("SchoolSyncConsumer", () => {
  // Failure scenarios
  it("should throw the mapping error to the base consumer");   // T1
  it.each("should not record the sync when the use case rethrows: %s");   // T1
  it("should ack the message after publishing the error callback");   // T1
});
```""", """\
### 1. Route errors in the base consumer

No Tests (planned) bullet needed - the T1 annotations above name this task.""")

        result = run_script(tmp_path, plan, "1")

        assert titles(result) == (
            "should throw the mapping error to the base consumer\n"
            "should not record the sync when the use case rethrows: %s\n"
            "should ack the message after publishing the error callback"
        )


class TestListForm:
    def test_should_print_cleaned_titles_for_a_tasks_planned_test_list(self, tmp_path):
        plan = write_plan(tmp_path, "list-form-titles", LIST_FORM_DESIGN, """\
### 1. Wire the gate

**Tests (planned)**:
- "should accept a valid path"
- "should reject a missing path"   [on-demand]""")

        result = run_script(tmp_path, plan, "1")

        assert titles(result) == "should accept a valid path\nshould reject a missing path"

    def test_should_print_nothing_when_a_tasks_planned_tests_are_explicitly_n_a(self, tmp_path):
        plan = write_plan(tmp_path, "list-form-n-a", LIST_FORM_DESIGN, """\
### 1. Wire the gate

**Tests (planned)**: N/A - documentation-only edit.""")

        result = run_script(tmp_path, plan, "1")

        assert titles(result) == ""
        assert result.returncode == 0

    def test_should_fail_when_the_planned_tests_bullet_is_missing(self, tmp_path):
        plan = write_plan(tmp_path, "list-form-missing-bullet", LIST_FORM_DESIGN, """\
### 1. Wire the gate

Some prose with no Tests (planned) bullet at all.""")

        assert run_script(tmp_path, plan, "1").returncode == 1

    def test_should_print_the_planned_titles_when_the_task_body_runs_very_long_after_the_planned_tests_bullet(self, tmp_path):
        prose = "\n".join(
            f"Rollout note {i}: the legacy consumer keeps draining its backlog meanwhile."
            for i in range(1, 3001)
        )
        tasks = (
            '### 1. Wire the gate\n\n**Tests (planned)**:\n- "should accept a valid path"\n\n'
            f"**Notes**:\n\n{prose}"
        )
        plan = write_plan(tmp_path, "list-form-long-body", LIST_FORM_DESIGN, tasks)

        result = run_script(tmp_path, plan, "1")

        assert titles(result) == "should accept a valid path"


def test_should_fail_when_the_requested_task_heading_is_missing(tmp_path):
    plan = write_plan(tmp_path, "missing-task-heading", LIST_FORM_DESIGN, """\
### 1. Wire the gate

**Tests (planned)**:
- "should accept a valid path\"""")

    assert run_script(tmp_path, plan, "9").returncode == 1

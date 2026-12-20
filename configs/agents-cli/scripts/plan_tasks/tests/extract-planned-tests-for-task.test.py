import importlib.util
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

import plan_tasks_cli_support as support

CRITERIA = """\
### UTAC-1: Paths are checked
<details>
<summary>Scenario</summary>

- **Given** a path
- **When** the checker runs
- **Then** it answers

</details>

**Automated tests**

- `src/check.test.ts`
  - `it("should accept a valid path"); // T1`
  - `it("should reject a missing path"); // T2`
  - `it("should reject an empty path"); // T1`

<details>
<summary>Proofs</summary>

- Test output from the path checker.
  - **Planned Evidence Score** - 4/7. Run the checker on a path.
  - **Required Score for category 'Harness, skills & docs'** - 2/7.

</details>
"""

TASKS = """\
### 1. Wire the gate

**Depends on**:
- none

### 2. Add validation

**Depends on**:
- Task 1
"""


def write_plan(tmp_path, criteria=CRITERIA, tasks=TASKS):
    path = tmp_path / "plan.md"
    path.write_text(
        f"# Plan\n\n## Testable Acceptance Criteria\n\n{criteria}\n# Appendix\n\n## Task Breakdown\n\n{tasks}",
        encoding="utf-8",
    )
    return path


@pytest.fixture
def planned_tests_cli(monkeypatch, capsys):
    script = support.SCRIPTS_DIR / "extract-planned-tests-for-task.py"
    spec = importlib.util.spec_from_file_location("extract-planned-tests-for-task", script)
    return support.load_cli(spec, monkeypatch=monkeypatch, capsys=capsys)


@pytest.fixture
def planned_tests(tmp_path, planned_tests_cli):
    def run(task_number, **plan_parts):
        plan = write_plan(tmp_path, **plan_parts)
        return planned_tests_cli(plan, task_number)

    return run


class TestPlannedTests:
    def test_should_print_the_titles_of_the_test_leaves_tagged_with_the_task_in_document_order(self, planned_tests):
        result = planned_tests("1")

        assert result.stdout == "should accept a valid path\nshould reject an empty path\n"
        assert result.returncode == 0

    def test_should_print_only_the_titles_tagged_with_a_different_task_for_that_task(self, planned_tests):
        assert planned_tests("2").stdout == "should reject a missing path\n"

    def test_should_print_nothing_when_no_test_leaf_carries_the_tasks_tag(self, planned_tests):
        result = planned_tests("2", criteria=CRITERIA.replace("// T2", "// T1"))

        assert result.stdout == ""
        assert result.returncode == 0

    def test_should_not_match_task_1_against_a_leaf_tagged_t12(self, planned_tests):
        result = planned_tests("1", criteria=CRITERIA.replace("// T2", "// T12"))

        assert "should reject a missing path" not in result.stdout

    def test_should_fail_when_the_requested_task_heading_is_missing(self, planned_tests):
        result = planned_tests("9")

        assert result.returncode == 1
        assert "### 9." in result.stderr

    def test_should_fail_naming_a_test_leaf_that_carries_no_task_tag(self, planned_tests):
        result = planned_tests("1", criteria=CRITERIA.replace(" // T2", ""))

        assert result.returncode == 1
        assert "should reject a missing path" in result.stderr

    def test_should_exit_2_when_the_task_number_is_no_positive_integer(self, planned_tests):
        assert planned_tests("one").returncode == 2

    @pytest.mark.parametrize("flag", ["-h", "--help"])
    def test_should_print_usage_without_a_plan(self, planned_tests_cli, flag):
        result = planned_tests_cli(flag)

        assert result.returncode == 0
        assert "extract-planned-tests-for-task.py <plan-path> <task-N>" in result.stdout
        assert result.stderr == ""

    def test_should_exit_2_when_the_plan_file_is_missing(self, tmp_path):
        result = support.run_cli(tmp_path, "extract-planned-tests-for-task.py", tmp_path / "absent.md", "1")

        assert result.returncode == 2

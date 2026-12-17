import sys
from pathlib import Path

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

**Proofs**

- The tests above (step 4 of 7): the checker is run on a path.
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


def run_script(tmp_path, task_number, **plan_parts):
    return support.run_cli(tmp_path, "extract-planned-tests-for-task.py", write_plan(tmp_path, **plan_parts), task_number)


class TestPlannedTests:
    def test_should_print_the_titles_of_the_test_leaves_tagged_with_the_task_in_document_order(self, tmp_path):
        result = run_script(tmp_path, "1")

        assert result.stdout == "should accept a valid path\nshould reject an empty path\n"
        assert result.returncode == 0

    def test_should_print_only_the_titles_tagged_with_a_different_task_for_that_task(self, tmp_path):
        assert run_script(tmp_path, "2").stdout == "should reject a missing path\n"

    def test_should_print_nothing_when_no_test_leaf_carries_the_tasks_tag(self, tmp_path):
        result = run_script(tmp_path, "2", criteria=CRITERIA.replace("// T2", "// T1"))

        assert result.stdout == ""
        assert result.returncode == 0

    def test_should_not_match_task_1_against_a_leaf_tagged_t12(self, tmp_path):
        result = run_script(tmp_path, "1", criteria=CRITERIA.replace("// T2", "// T12"))

        assert "should reject a missing path" not in result.stdout

    def test_should_fail_when_the_requested_task_heading_is_missing(self, tmp_path):
        result = run_script(tmp_path, "9")

        assert result.returncode == 1
        assert "### 9." in result.stderr

    def test_should_fail_naming_a_test_leaf_that_carries_no_task_tag(self, tmp_path):
        result = run_script(tmp_path, "1", criteria=CRITERIA.replace(" // T2", ""))

        assert result.returncode == 1
        assert "should reject a missing path" in result.stderr

    def test_should_exit_2_when_the_task_number_is_no_positive_integer(self, tmp_path):
        assert run_script(tmp_path, "one").returncode == 2

    def test_should_exit_2_when_the_plan_file_is_missing(self, tmp_path):
        result = support.run_cli(tmp_path, "extract-planned-tests-for-task.py", tmp_path / "absent.md", "1")

        assert result.returncode == 2

import sys
from pathlib import Path

import pytest

PLAN_TASKS = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(PLAN_TASKS.parent), str(PLAN_TASKS)]

from plan_tasks import plan_criteria, pr_criteria


def test_only_declared_criteria_are_read_from_unfenced_task_fields():
    plan = """\
## Implementation Approach
### 9. Preview task

## Task Breakdown
### 1. Validate the plan
**Testable Acceptance criteria**:
- Covers UTAC-2 and DTAC-10 through examples that mention UTAC-8.

* Covers UTAC-12.

```markdown
## Another section
### 10. Example task
- Covers UTAC-99.
```

**Proofs**:
- Covers DTAC-3.

### 2. Document the validation
**Testable Acceptance criteria**:
- The documentation has no independent criterion.

### 3. Link the validation guide
**Proofs**:
- Covers UTAC-16.

## Review
### 4. Review the plan
**Testable Acceptance criteria**:
- Covers UTAC-22.
"""

    assert plan_criteria.read_task_details(plan.splitlines()) == (
        {1, 2, 3},
        {1: {"UTAC-2", "UTAC-12", "DTAC-10"}, 2: set()},
    )


@pytest.mark.parametrize("heading", ["###", "####", "#####"])
def test_without_a_spec_the_plan_supplies_user_and_delivery_titles(tmp_path, heading):
    plan = tmp_path / "plan_validation.md"
    plan.write_text(
        "## Testable Acceptance Criteria\n"
        f"{heading} UTAC-{2}: Explain invalid values\n"
        f"{heading} DTAC-{10}: Verify the validation path in CI\n",
        encoding="utf-8",
    )

    assert pr_criteria.read_criterion_titles(plan) == {
        "UTAC-2": "Explain invalid values",
        "DTAC-10": "Verify the validation path in CI",
    }


@pytest.mark.parametrize("spec_heading,plan_heading", [("###", "###"), ("####", "####"), ("####", "#####")])
def test_with_a_spec_the_spec_supplies_user_titles_and_the_plan_supplies_delivery_titles(
    tmp_path, spec_heading, plan_heading
):
    plan = tmp_path / "plan_validation.md"
    plan.write_text(
        "## Testable Acceptance Criteria\n"
        f"{plan_heading} UTAC-2: Reject invalid values\n"
        f"{plan_heading} UTAC-8: Reject invalid fields\n"
        f"{plan_heading} DTAC-10: Verify the validation path in CI\n",
        encoding="utf-8",
    )
    spec = tmp_path / "spec_validation.md"
    spec.write_text(
        "## Testable Acceptance Criteria\n"
        f"{spec_heading} UTAC-2: Explain invalid values\n"
        "```markdown\n"
        f"{spec_heading} UTAC-5: Example criterion\n"
        "```\n"
        f"{spec_heading} UTAC-12: Preserve accepted values\n",
        encoding="utf-8",
    )

    assert pr_criteria.read_criterion_titles(plan, spec) == {
        "UTAC-2": "Explain invalid values",
        "UTAC-12": "Preserve accepted values",
        "DTAC-10": "Verify the validation path in CI",
    }


def test_user_criteria_sort_before_delivery_criteria_and_each_group_sorts_numerically():
    assert pr_criteria.sorted_criteria(["DTAC-2", "UTAC-12", "DTAC-10", "UTAC-2"]) == [
        "UTAC-2",
        "UTAC-12",
        "DTAC-2",
        "DTAC-10",
    ]

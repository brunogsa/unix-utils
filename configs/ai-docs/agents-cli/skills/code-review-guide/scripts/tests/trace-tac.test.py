"""Tests for trace-tac.py (traces each user or delivery criterion to
its PR, tasks and tests)."""
import json
import subprocess
import sys
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "trace-tac.py"

SPEC = """# Spec: Widget export

## Acceptance criteria

### UTAC-1: Export streams a CSV

The operator gets a CSV file.

### UTAC-2: Empty batch yields header-only CSV

An empty batch still downloads.

### UTAC-3: Over-cap batch is rejected

A batch above the row cap gets a 413.
"""

DELIVERY_TITLE = "Export keeps the batch row cap in one constant"

PLAN_TEMPLATE = """# Plan: Widget export

## Testable Acceptance Criteria

{plan_criteria}

## Test Design

{design}

## Task Breakdown

### 1. Stream the CSV writer

**Depends on**: none

**Tests (planned)**:
{task_1_tests}

### 2. Reject over-cap batches

**Depends on**: Task 1

**Tests (planned)**:
- "should answer 413 when the batch exceeds the row cap"

## PR Breakdown

{pr_breakdown}

## Open Questions

None.

# Appendix

## Task Details

<details>
<summary>Task 1 - Stream the CSV writer</summary>

**Testable Acceptance criteria**:
- UTAC-1
- UTAC-2

</details>

<details>
<summary>Task 2 - Reject over-cap batches</summary>

**Testable Acceptance criteria**:
- UTAC-3
- DTAC-1

</details>
"""

DELIVERY_ENTRY = f"### DTAC-1: {DELIVERY_TITLE}\n"

PLAN_ONLY_ENTRIES = """### UTAC-1: Export streams a CSV

### UTAC-2: Empty batch yields header-only CSV

### UTAC-3: Over-cap batch is rejected

""" + DELIVERY_ENTRY

ANNOTATED_DESIGN = """```
describe("WidgetExportUseCase", () => {
  it("should stream a CSV file when the operator requests an export");  // UTAC-1 T1
  it("should answer 413 when the batch exceeds the row cap");  // UTAC-3 T2
});
```"""

STACKED_BREAKDOWN = """### PR-1. [ ] Widget export streaming

**Tasks**: 1

**Branch**: `feat/widget-export-stream`

### PR-2. [ ] Widget export row cap

**Tasks**: 2

**Depends on**: PR-1

**Branch**: `feat/widget-export-cap`"""

STREAM_TEST_TITLE = "should stream a CSV file when the operator requests an export"


def write_plan(directory, *, design, task_1_tests, pr_breakdown, plan_criteria=DELIVERY_ENTRY):
    plan = directory / "plan_widget.md"
    plan.write_text(
        PLAN_TEMPLATE.format(
            design=design,
            task_1_tests=task_1_tests,
            pr_breakdown=pr_breakdown,
            plan_criteria=plan_criteria,
        ),
        encoding="utf-8",
    )
    return plan


def write_file(root, relative, text):
    path = root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def build_stacked_repo(tmp_path):
    """UTAC-1 is proven by the plan's annotated title, UTAC-2 by one
    test citing its id and one quoting its title, UTAC-3 by
    nothing a test file holds."""
    spec = tmp_path / "spec_widget.md"
    spec.write_text(SPEC, encoding="utf-8")
    plan = write_plan(tmp_path, design=ANNOTATED_DESIGN, task_1_tests="- covered in Test Design", pr_breakdown=STACKED_BREAKDOWN)
    repo = tmp_path / "repo"
    write_file(repo, "tests/export.test.ts", "\n".join([
        'describe("WidgetExportUseCase", () => {',
        f'  it("{STREAM_TEST_TITLE}", () => {{}});',
        '  it("UTAC-30 keeps the archive download working", () => {});',
        "});",
    ]))
    write_file(repo, "tests/empty-batch.spec.ts", "\n".join([
        "// empty batches",
        'describe("UTAC-2 empty batch download", () => {',
        "});",
    ]))
    write_file(repo, "tests/test_empty.py", "\n".join([
        "",
        "def test_empty_batch_yields_header_only_csv():",
        "    assert True",
    ]))
    write_file(repo, "src/notes.ts", 'it("UTAC-3 over-cap batch is rejected", () => {});\n')
    return spec, plan, repo


def run(*args):
    return subprocess.run([sys.executable, str(SCRIPT), *map(str, args)], capture_output=True, text=True)


def test_traces_a_delivery_criterion_to_the_pr_and_tests_that_cover_it(tmp_path):
    spec, plan, repo = build_stacked_repo(tmp_path)
    write_file(repo, "tests/row-cap.test.ts", 'it("DTAC-1 reads the row cap from one constant", () => {});\n')

    result = run(spec, plan, "--repo", repo, "--tac", "DTAC-1")

    assert json.loads(result.stdout) == [{
        "ac": "DTAC-1",
        "title": DELIVERY_TITLE,
        "pr": "PR-2",
        "tasks": [2],
        "tests": [{"file": "tests/row-cap.test.ts", "line": 1, "name": "DTAC-1 reads the row cap from one constant"}],
        "status": "covered",
    }]
    assert result.returncode == 0


def test_traces_a_delivery_criterion_under_its_title_from_the_plan(tmp_path):
    spec, plan, repo = build_stacked_repo(tmp_path)
    write_file(repo, "tests/row-cap.test.ts", f'it("{DELIVERY_TITLE}", () => {{}});\n')

    result = run(spec, plan, "--repo", repo)

    rows = {row["ac"]: row for row in json.loads(result.stdout)}
    assert rows["DTAC-1"]["title"] == DELIVERY_TITLE
    assert rows["DTAC-1"]["status"] == "covered"
    assert [row["ac"] for row in json.loads(result.stdout)] == ["UTAC-3", "UTAC-1", "UTAC-2", "DTAC-1"]
    assert result.returncode == 1


def test_traces_a_plan_only_plans_criteria_with_no_spec_argument(tmp_path):
    plan = write_plan(
        tmp_path,
        design=ANNOTATED_DESIGN,
        task_1_tests="- covered in Test Design",
        pr_breakdown=STACKED_BREAKDOWN,
        plan_criteria=PLAN_ONLY_ENTRIES,
    )
    repo = tmp_path / "repo"
    write_file(repo, "tests/export.test.ts", f'it("{STREAM_TEST_TITLE}", () => {{}});\n')

    result = run(plan, "--repo", repo, "--tac", "UTAC-1")

    assert json.loads(result.stdout) == [{
        "ac": "UTAC-1",
        "title": "Export streams a CSV",
        "pr": "PR-1",
        "tasks": [1],
        "tests": [{"file": "tests/export.test.ts", "line": 1, "name": STREAM_TEST_TITLE}],
        "status": "covered",
    }]
    assert result.returncode == 0


def test_traces_every_user_criterion_to_its_pr_tasks_and_tests_listing_uncovered_first(tmp_path):
    spec, plan, repo = build_stacked_repo(tmp_path)

    result = run(spec, plan, "--repo", repo)

    rows = json.loads(result.stdout)
    assert [row for row in rows if row["ac"].startswith("UTAC")] == [
        {"ac": "UTAC-3", "title": "Over-cap batch is rejected", "pr": "PR-2", "tasks": [2], "tests": [], "status": "uncovered"},
        {
            "ac": "UTAC-1",
            "title": "Export streams a CSV",
            "pr": "PR-1",
            "tasks": [1],
            "tests": [{"file": "tests/export.test.ts", "line": 2, "name": STREAM_TEST_TITLE}],
            "status": "covered",
        },
        {
            "ac": "UTAC-2",
            "title": "Empty batch yields header-only CSV",
            "pr": "PR-1",
            "tasks": [1],
            "tests": [
                {"file": "tests/empty-batch.spec.ts", "line": 2, "name": "UTAC-2 empty batch download"},
                {"file": "tests/test_empty.py", "line": 2, "name": "test_empty_batch_yields_header_only_csv"},
            ],
            "status": "covered",
        },
    ]
    assert result.returncode == 1


def test_reads_a_task_test_list_when_the_test_design_carries_no_criterion_tags(tmp_path):
    spec = tmp_path / "spec_widget.md"
    spec.write_text(SPEC, encoding="utf-8")
    plan = write_plan(
        tmp_path,
        design="N/A - the tests are listed per task.",
        task_1_tests=f'- "{STREAM_TEST_TITLE}"',
        pr_breakdown="Single PR.",
    )
    repo = tmp_path / "repo"
    write_file(repo, "export.test.js", f'test("{STREAM_TEST_TITLE}", () => {{}});\n')

    result = run(spec, plan, "--repo", repo, "--tac", "UTAC-1")

    assert json.loads(result.stdout) == [{
        "ac": "UTAC-1",
        "title": "Export streams a CSV",
        "pr": "PR-1",
        "tasks": [1],
        "tests": [{"file": "export.test.js", "line": 1, "name": STREAM_TEST_TITLE}],
        "status": "covered",
    }]
    assert result.returncode == 0


def test_exits_1_when_the_one_selected_tac_has_no_test(tmp_path):
    spec, plan, repo = build_stacked_repo(tmp_path)

    result = run(spec, plan, "--repo", repo, "--tac", "UTAC-3")

    assert [row["ac"] for row in json.loads(result.stdout)] == ["UTAC-3"]
    assert result.returncode == 1


def test_exits_1_when_the_selected_tac_is_not_in_the_spec(tmp_path):
    spec, plan, repo = build_stacked_repo(tmp_path)

    result = run(spec, plan, "--repo", repo, "--tac", "UTAC-9")

    assert result.returncode == 1
    assert "UTAC-9" in result.stderr


def test_exits_1_naming_a_missing_plan(tmp_path):
    spec, _, repo = build_stacked_repo(tmp_path)
    missing_plan = tmp_path / "plan_missing.md"

    result = run(spec, missing_plan, "--repo", repo)

    assert result.returncode == 1
    assert str(missing_plan) in result.stderr


def test_exits_2_on_a_usage_error(tmp_path):
    spec, plan, _ = build_stacked_repo(tmp_path)

    assert run().returncode == 2
    assert run(spec, plan, "--tac").returncode == 2
    assert run(spec, plan, "--unknown").returncode == 2

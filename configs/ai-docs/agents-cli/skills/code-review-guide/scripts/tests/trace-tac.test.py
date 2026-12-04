"""Tests for trace-tac.py (traces each spec TAC to its PR, tasks and tests)."""
import json
import subprocess
import sys
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "trace-tac.py"

SPEC = """# Spec: Widget export

## Acceptance criteria

### AC-1: Export streams a CSV

The operator gets a CSV file.

### AC-2: Empty batch yields header-only CSV

An empty batch still downloads.

### AC-3: Over-cap batch is rejected

A batch above the row cap gets a 413.
"""

PLAN_TEMPLATE = """# Plan: Widget export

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
- AC-1
- AC-2

</details>

<details>
<summary>Task 2 - Reject over-cap batches</summary>

**Testable Acceptance criteria**:
- AC-3

</details>
"""

ANNOTATED_DESIGN = """```
describe("WidgetExportUseCase", () => {
  it("should stream a CSV file when the operator requests an export");  // AC-1 T1
  it("should answer 413 when the batch exceeds the row cap");  // AC-3 T2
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


def write_plan(directory, *, design, task_1_tests, pr_breakdown):
    plan = directory / "plan_widget.md"
    plan.write_text(
        PLAN_TEMPLATE.format(design=design, task_1_tests=task_1_tests, pr_breakdown=pr_breakdown),
        encoding="utf-8",
    )
    return plan


def write_file(root, relative, text):
    path = root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def build_stacked_repo(tmp_path):
    """AC-1 is proven by the plan's annotated title, AC-2 by one
    test citing its id and one quoting its title, AC-3 by nothing
    a test file holds."""
    spec = tmp_path / "spec_widget.md"
    spec.write_text(SPEC, encoding="utf-8")
    plan = write_plan(tmp_path, design=ANNOTATED_DESIGN, task_1_tests="- covered in Test Design", pr_breakdown=STACKED_BREAKDOWN)
    repo = tmp_path / "repo"
    write_file(repo, "tests/export.test.ts", "\n".join([
        'describe("WidgetExportUseCase", () => {',
        f'  it("{STREAM_TEST_TITLE}", () => {{}});',
        '  it("AC-30 keeps the archive download working", () => {});',
        "});",
    ]))
    write_file(repo, "tests/empty-batch.spec.ts", "\n".join([
        "// empty batches",
        'describe("AC-2 empty batch download", () => {',
        "});",
    ]))
    write_file(repo, "tests/test_empty.py", "\n".join([
        "",
        "def test_empty_batch_yields_header_only_csv():",
        "    assert True",
    ]))
    write_file(repo, "src/notes.ts", 'it("AC-3 over-cap batch is rejected", () => {});\n')
    return spec, plan, repo


def run(*args):
    return subprocess.run([sys.executable, str(SCRIPT), *map(str, args)], capture_output=True, text=True)


def test_traces_every_tac_to_its_pr_tasks_and_tests_listing_uncovered_first(tmp_path):
    spec, plan, repo = build_stacked_repo(tmp_path)

    result = run(spec, plan, "--repo", repo)

    assert json.loads(result.stdout) == [
        {"ac": "AC-3", "title": "Over-cap batch is rejected", "pr": "PR-2", "tasks": [2], "tests": [], "status": "uncovered"},
        {
            "ac": "AC-1",
            "title": "Export streams a CSV",
            "pr": "PR-1",
            "tasks": [1],
            "tests": [{"file": "tests/export.test.ts", "line": 2, "name": STREAM_TEST_TITLE}],
            "status": "covered",
        },
        {
            "ac": "AC-2",
            "title": "Empty batch yields header-only CSV",
            "pr": "PR-1",
            "tasks": [1],
            "tests": [
                {"file": "tests/empty-batch.spec.ts", "line": 2, "name": "AC-2 empty batch download"},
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

    result = run(spec, plan, "--repo", repo, "--tac", "AC-1")

    assert json.loads(result.stdout) == [{
        "ac": "AC-1",
        "title": "Export streams a CSV",
        "pr": "PR-1",
        "tasks": [1],
        "tests": [{"file": "export.test.js", "line": 1, "name": STREAM_TEST_TITLE}],
        "status": "covered",
    }]
    assert result.returncode == 0


def test_exits_1_when_the_one_selected_tac_has_no_test(tmp_path):
    spec, plan, repo = build_stacked_repo(tmp_path)

    result = run(spec, plan, "--repo", repo, "--tac", "AC-3")

    assert [row["ac"] for row in json.loads(result.stdout)] == ["AC-3"]
    assert result.returncode == 1


def test_exits_1_when_the_selected_tac_is_not_in_the_spec(tmp_path):
    spec, plan, repo = build_stacked_repo(tmp_path)

    result = run(spec, plan, "--repo", repo, "--tac", "AC-9")

    assert result.returncode == 1
    assert "AC-9" in result.stderr


def test_exits_1_naming_a_missing_plan(tmp_path):
    spec, _, repo = build_stacked_repo(tmp_path)
    missing_plan = tmp_path / "plan_missing.md"

    result = run(spec, missing_plan, "--repo", repo)

    assert result.returncode == 1
    assert str(missing_plan) in result.stderr


def test_exits_2_on_a_usage_error(tmp_path):
    spec, plan, _ = build_stacked_repo(tmp_path)

    assert run(spec).returncode == 2
    assert run(spec, plan, "--tac").returncode == 2
    assert run(spec, plan, "--unknown").returncode == 2

"""Tests for trace-tac.py (traces each user or delivery
criterion to its PR, tasks and tests)."""
import importlib.util
import json
import re
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

pytest_plugins = ["checkout_roots"]

SCRIPT = Path(__file__).resolve().parent.parent / "trace-tac.py"
CLI_SCRIPT = SCRIPT.parent.parent / SCRIPT.name if SCRIPT.parent.name == "mutants" else SCRIPT
SCRIPT_SPEC = importlib.util.spec_from_file_location("trace-tac", SCRIPT)
if SCRIPT_SPEC is None or SCRIPT_SPEC.loader is None:
    raise ImportError(f"cannot load {SCRIPT}")
TRACE_TAC = importlib.util.module_from_spec(SCRIPT_SPEC)
TRACE_TAC.__file__ = str(CLI_SCRIPT)
SCRIPT_SPEC.loader.exec_module(TRACE_TAC)


def test_help_describes_tracing_criteria_to_task_breakdown(capsys):
    assert TRACE_TAC.main(["--help"]) == 0

    captured = capsys.readouterr()
    assert "trace each Testable Acceptance Criterion" in captured.out
    assert "Task Breakdown" in captured.out
    assert "`#### UTAC-<n>: <title>`" in captured.out
    assert "`##### UTAC-<n>: <title>`" in captured.out
    assert "`##### DTAC-<n>: <title>`" in captured.out
    assert captured.err == ""

SPEC = """# Spec: Widget export

## Acceptance criteria

#### UTAC-1: Export streams a CSV

The operator gets a CSV file.

#### UTAC-2: Empty batch yields header-only CSV

An empty batch still downloads.

#### UTAC-3: Over-cap batch is rejected

A batch above the row cap gets a 413.
"""
STREAM_ID, EMPTY_ID, CAP_ID = re.findall(r"^#### (\S+): ", SPEC, re.MULTILINE)

DELIVERY_TITLE = "Export keeps the batch row cap in one constant"

STREAM_TEST_TITLE = "should stream a CSV file when the operator requests an export"
CAP_TEST_TITLE = "should answer 413 when the batch exceeds the row cap"
EMPTY_TEST_TITLE = "should download a header-only CSV for an empty batch"
DELIVERY_TEST_TITLE = "should read the row cap from one constant"

PLAN_TEMPLATE = f"""# Plan: Widget export

## Testable Acceptance Criteria

##### UTAC-1: Export streams a CSV

**Automated tests**

- `tests/export.test.ts`
  - `it("{STREAM_TEST_TITLE}"); // T1`

##### UTAC-2: Empty batch yields header-only CSV

**Automated tests**

- `tests/empty.test.ts`
  - `it("{EMPTY_TEST_TITLE}"); // T1`

##### UTAC-3: Over-cap batch is rejected

**Automated tests**

- `tests/cap.test.ts`
  - `it("{CAP_TEST_TITLE}"); // T2`

##### DTAC-1: {DELIVERY_TITLE}

**Automated tests**

- `tests/row-cap.test.ts`
  - `it("{DELIVERY_TEST_TITLE}"); // T2`

## PR Breakdown

PR_BREAKDOWN

## Open Questions

None.

# Appendix

## Task Breakdown

### 1. Stream the CSV writer

**Depends on**: none

**Testable Acceptance criteria**:
- Covers UTAC-1 and UTAC-2 through the 2 tests tagged T1.

### 2. Reject over-cap batches

**Depends on**: Task 1

**Testable Acceptance criteria**:
- Covers UTAC-3 and DTAC-1 through the 2 tests tagged T2.
"""

STACKED_BREAKDOWN = """### PR-1. [ ] Widget export streaming

**Tasks**: [Task 1]

**Branch**: `feat/widget-export-stream`

### PR-2. [ ] Widget export row cap

**Tasks**: [Task 2]

**Depends on**: PR-1

**Branch**: `feat/widget-export-cap`"""


def write_plan(directory, *, pr_breakdown):
    plan = directory / "plan_widget.md"
    plan.write_text(PLAN_TEMPLATE.replace("PR_BREAKDOWN", pr_breakdown), encoding="utf-8")
    return plan


def write_file(root, relative, text):
    path = root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def build_stacked_repo(tmp_path):
    """UTAC-1 is proven by the plan's planned title, UTAC-2 by
    one test citing its id and one quoting its title, UTAC-3 by
    nothing a test file holds."""
    spec = tmp_path / "spec_widget.md"
    spec.write_text(SPEC, encoding="utf-8")
    plan = write_plan(tmp_path, pr_breakdown=STACKED_BREAKDOWN)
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


@pytest.fixture
def run(capsys):
    def trace(*args):
        status = TRACE_TAC.main(list(map(str, args)))
        stdout, stderr = capsys.readouterr()
        return SimpleNamespace(returncode=status, stdout=stdout, stderr=stderr)

    return trace


class TestCheckoutIsolation:
    def test_criteria_count_only_tests_in_the_selected_checkout(self, tmp_path, run, selected_checkouts):
        selected, _, roots = selected_checkouts
        repo = roots[selected]
        sibling = roots["shipping" if selected == "invoice" else "invoice"]
        spec = tmp_path / "spec_widget.md"
        spec.write_text(SPEC)
        plan = write_plan(tmp_path, pr_breakdown=STACKED_BREAKDOWN)
        write_file(repo, "tests/local.test.ts", f'it("{STREAM_ID} exports local rows", () => {{}});\n')
        write_file(repo, "tests/suite.ts", f'it("{STREAM_ID} exports totals", () => {{}});\n')
        (repo / "tests/alias.test.ts").symlink_to("suite.ts")
        write_file(sibling, "tests/other.test.ts", f'it("{STREAM_ID} exports other rows", () => {{}});\n')
        (repo / "tests/foreign.test.ts").symlink_to(sibling / "tests/other.test.ts")

        result = run(spec, plan, "--repo", repo, "--tac", STREAM_ID)

        criterion, = json.loads(result.stdout)
        assert criterion["tests"] == [
            {"file": "tests/alias.test.ts", "line": 1, "name": f"{STREAM_ID} exports totals"},
            {"file": "tests/local.test.ts", "line": 1, "name": f"{STREAM_ID} exports local rows"},
        ]


def test_trace_criteria_to_the_selected_checkouts_tests_from_each_root_without_counting_sibling_tests(
    tmp_path, run, selected_checkouts
):
    name, isolated, roots = selected_checkouts
    spec = tmp_path / "spec_widget.md"
    spec.write_text(SPEC)
    plan = write_plan(tmp_path, pr_breakdown=STACKED_BREAKDOWN)
    for label, root in [*roots.items(), (name, isolated)]:
        write_file(root, f"tests/{label}.test.ts", f'it("{STREAM_ID} exports {label}", () => {{}});\n')
    write_file(roots["shipping"], "tests/cap.test.ts", f'it("{CAP_TEST_TITLE}", () => {{}});\n')
    if name == "shipping":
        write_file(isolated, "tests/cap.test.ts", f'it("{CAP_TEST_TITLE}", () => {{}});\n')

    baseline = run(spec, plan, "--repo", isolated)
    result = run(spec, plan, "--repo", roots[name])

    assert baseline.returncode == result.returncode == 1
    criteria = {row["ac"]: row for row in json.loads(baseline.stdout)}
    assert criteria[STREAM_ID]["tests"] == [
        {"file": f"tests/{name}.test.ts", "line": 1, "name": f"{STREAM_ID} exports {name}"}
    ]
    assert criteria[CAP_ID]["status"] == ("covered" if name == "shipping" else "uncovered")
    assert json.loads(result.stdout) == json.loads(baseline.stdout)


def test_traces_a_delivery_criterion_to_the_pr_and_tests_that_cover_it(tmp_path, run):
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


def test_traces_a_delivery_criterion_under_its_title_from_the_plan(tmp_path, run):
    spec, plan, repo = build_stacked_repo(tmp_path)
    write_file(repo, "tests/row-cap.test.ts", f'it("{DELIVERY_TITLE}", () => {{}});\n')

    result = run(spec, plan, "--repo", repo)

    rows = {row["ac"]: row for row in json.loads(result.stdout)}
    assert rows["DTAC-1"]["title"] == DELIVERY_TITLE
    assert rows["DTAC-1"]["status"] == "covered"
    assert [row["ac"] for row in json.loads(result.stdout)] == ["UTAC-3", "UTAC-1", "UTAC-2", "DTAC-1"]
    assert result.returncode == 1


def test_traces_a_plan_only_plans_criteria_with_no_spec_argument(tmp_path, run):
    plan = write_plan(tmp_path, pr_breakdown=STACKED_BREAKDOWN)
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


def test_traces_every_user_criterion_to_its_pr_tasks_and_tests_listing_uncovered_first(tmp_path, run):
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


def test_a_single_pr_plan_maps_every_criterion_to_pr_1(tmp_path, run):
    plan = write_plan(tmp_path, pr_breakdown="Single PR.")
    repo = tmp_path / "repo"
    write_file(repo, "export.test.js", f'test("{STREAM_TEST_TITLE}", () => {{}});\n')

    result = run(plan, "--repo", repo, "--tac", "UTAC-1")

    assert json.loads(result.stdout) == [{
        "ac": "UTAC-1",
        "title": "Export streams a CSV",
        "pr": "PR-1",
        "tasks": [1],
        "tests": [{"file": "export.test.js", "line": 1, "name": STREAM_TEST_TITLE}],
        "status": "covered",
    }]
    assert result.returncode == 0


def test_a_leaf_planned_under_one_criterion_does_not_prove_another(tmp_path, run):
    plan = write_plan(tmp_path, pr_breakdown=STACKED_BREAKDOWN)
    repo = tmp_path / "repo"
    write_file(repo, "export.test.js", f'test("{CAP_TEST_TITLE}", () => {{}});\n')

    result = run(plan, "--repo", repo)

    statuses = {row["ac"]: row["status"] for row in json.loads(result.stdout)}
    assert statuses == {"UTAC-1": "uncovered", "UTAC-2": "uncovered", "UTAC-3": "covered", "DTAC-1": "uncovered"}


def test_exits_1_when_the_one_selected_tac_has_no_test(tmp_path, run):
    spec, plan, repo = build_stacked_repo(tmp_path)

    result = run(spec, plan, "--repo", repo, "--tac", "UTAC-3")

    assert [row["ac"] for row in json.loads(result.stdout)] == ["UTAC-3"]
    assert result.returncode == 1


def test_exits_1_when_the_selected_tac_is_not_in_the_spec(tmp_path, run):
    spec, plan, repo = build_stacked_repo(tmp_path)

    result = run(spec, plan, "--repo", repo, "--tac", "UTAC-9")

    assert result.returncode == 1
    assert "UTAC-9" in result.stderr


def test_exits_1_naming_a_missing_plan(tmp_path, run):
    spec, _, repo = build_stacked_repo(tmp_path)
    missing_plan = tmp_path / "plan_missing.md"

    result = run(spec, missing_plan, "--repo", repo)

    assert result.returncode == 1
    assert str(missing_plan) in result.stderr


def test_exits_1_naming_the_automated_tests_trees_when_the_plan_has_an_unclosed_fence(tmp_path, run):
    plan = write_plan(tmp_path, pr_breakdown=STACKED_BREAKDOWN)
    plan.write_text(plan.read_text(encoding="utf-8") + "\n```\nunclosed\n", encoding="utf-8")

    result = run(plan, "--repo", tmp_path)

    assert result.returncode == 1
    assert "Automated tests trees" in result.stderr
    assert "Test Design" not in result.stderr


def test_exits_2_on_a_usage_error(tmp_path, run):
    spec, plan, _ = build_stacked_repo(tmp_path)

    assert run(spec, plan, "--tac").returncode == 2
    assert run(spec, plan, "--unknown").returncode == 2


def test_cli_exits_2_with_usage_when_no_plan_is_given(child_process_env):
    result = subprocess.run(
        [sys.executable, str(CLI_SCRIPT)],
        capture_output=True,
        encoding="utf-8",
        env=child_process_env({"PYTHONUTF8": "1"}),
    )

    assert result.returncode == 2
    assert "usage: trace-tac.py" in result.stderr

"""Blackbox CLI tests for the read-plan-tasks dispatcher.

Each plan is written to tmp_path, and each run gets an
allowlisted environment with a private HOME, so no inherited
credential or user configuration reaches the plan readers.
"""

import os
import subprocess
import sys
from pathlib import Path

import pytest


DISPATCHER = Path(__file__).resolve().parents[1] / "read-plan-tasks.py"
PLAN_READERS = Path(__file__).resolve().parents[1] / "plan_tasks"
IMPLEMENT_SCRIPTS = Path(__file__).resolve().parents[2] / "skills" / "implement" / "scripts"
PORTED_SCRIPTS = (
    PLAN_READERS / "check-pr-dag.py",
    PLAN_READERS / "check-pr-task-projection.py",
    PLAN_READERS / "check-tasks-dag.py",
    PLAN_READERS / "extract-design-tests.py",
    PLAN_READERS / "extract-planned-tests-for-task.py",
    PLAN_READERS / "get-pr-tasks.py",
    PLAN_READERS / "parse-pr-breakdown.py",
    PLAN_READERS / "parse-task-dependencies.py",
    PLAN_READERS / "plan-section.py",
    IMPLEMENT_SCRIPTS / "check-pr-dependencies-ready.py",
    IMPLEMENT_SCRIPTS / "need-git-checkout.py",
    IMPLEMENT_SCRIPTS / "resolve-task-order.py",
)
OPERATIONS = (
    "pr-breakdown|pr-tasks|task-dependencies|planned-tests|design-tests|section"
    "|validate|validate-prs|validate-tasks|validate-projection"
)

VALID_TASKS = """\
## Task Breakdown

### 1. Export the plan PRs to Linear

**Depends on**: none

### 2. Recompose the existing PR body

**Depends on**:
- Task 1
"""

CYCLIC_TASKS = """\
## Task Breakdown

### 1. Export the plan PRs to Linear

**Depends on**:
- Task 2

### 2. Recompose the existing PR body

**Depends on**:
- Task 1
"""

VALID_PRS = """\
## PR Breakdown

1. **PR-1** - Linear export. Tasks: 1, 2. Depends on: none.
"""

CYCLIC_PRS = """\
## PR Breakdown

1. **PR-1** - Linear export. Tasks: 1. Depends on: PR-2.
2. **PR-2** - PR body. Tasks: 2. Depends on: PR-1.
"""

DANGLING_PRS = """\
## PR Breakdown

1. **PR-1** - Linear export. Tasks: 1, 2. Depends on: PR-9.
"""


@pytest.fixture
def run_dispatcher(tmp_path, child_process_env):
    home = tmp_path / "home"
    home.mkdir(exist_ok=True)
    environment = child_process_env({
        "PATH": os.pathsep.join((str(Path(sys.executable).parent), os.defpath)),
        "LC_ALL": "C",
        "HOME": str(home),
    })
    def run(*args):
        return subprocess.run(
            [str(DISPATCHER), *args], cwd=tmp_path, env=environment,
            stdin=subprocess.DEVNULL, capture_output=True, text=True,
            check=False, timeout=60,
        )

    return run


def write_plan(tmp_path, *sections):
    plan = tmp_path / "plan_widget.md"
    plan.write_text("# Plan\n\n" + "\n".join(sections), encoding="utf-8")
    return plan


def test_should_print_usage_and_exit_two_when_no_operation_is_named(run_dispatcher):
    result = run_dispatcher()
    assert (result.returncode, result.stdout) == (2, "")
    assert result.stderr == f"usage: read-plan-tasks.py {{{OPERATIONS}}} [arguments...]\n"


def test_should_print_usage_and_exit_two_for_an_unknown_operation(run_dispatcher):
    result = run_dispatcher("pr-dependencies", "plan_widget.md")
    assert (result.returncode, result.stdout) == (2, "")
    assert result.stderr == f"usage: read-plan-tasks.py {{{OPERATIONS}}} [arguments...]\n"


def test_should_forward_an_operations_arguments_and_output(tmp_path, run_dispatcher):
    plan = write_plan(tmp_path, VALID_TASKS, VALID_PRS)
    result = run_dispatcher("pr-tasks", str(plan), "PR-1")
    assert (result.returncode, result.stdout, result.stderr) == (0, "1, 2\n", "")


NEW_SHAPE_PLAN = """\
# Plan

## Testable Acceptance Criteria

### UTAC-1: Plan PRs export to Linear
<details>
<summary>Scenario</summary>

- **Given** a plan
- **When** it is exported
- **Then** one issue per PR exists

</details>

**Automated tests**

- `scripts/tests/export.test.py`
  - `it("writes one issue per plan PR"); // T1`

**Proofs**

- The test above (step 4 of 7): the export runs on a plan.

## PR Breakdown

### PR-1. Linear export

**Tasks**: [Task 1], [Task 2]

**Depends on**: none

[Task 1]: #1-export-the-plan-prs-to-linear
[Task 2]: #2-recompose-the-existing-pr-body

# Appendix

## Task Breakdown

### 1. Export the plan PRs to Linear

**Depends on**: none

**Testable Acceptance criteria**:
- Covers UTAC-1 through the 1 test tagged T1.

### 2. Recompose the existing PR body

**Depends on**:
- Task 1

**Testable Acceptance criteria**:
- Covers UTAC-1 through the 1 test tagged T1.
"""


@pytest.mark.parametrize("operation", ["validate-tasks", "validate-projection", "validate-prs"])
def test_should_pass_the_new_shape_plan_fixture_for_each_validate_operation(tmp_path, run_dispatcher, operation):
    plan = tmp_path / "plan_widget.md"
    plan.write_text(NEW_SHAPE_PLAN, encoding="utf-8")

    result = run_dispatcher(operation, str(plan))

    assert (result.returncode, result.stderr) == (0, "")
    assert result.stdout.startswith("OK:")


def test_should_validate_the_task_graph_then_the_pr_graph_then_their_projection(tmp_path, run_dispatcher):
    plan = write_plan(tmp_path, VALID_TASKS, VALID_PRS)
    result = run_dispatcher("validate", str(plan))
    assert (result.returncode, result.stderr) == (0, "")
    assert [line.split(",")[0] for line in result.stdout.splitlines()] == [
        "OK: 2 task label(s)",
        "OK: 1 PR label(s)",
        "OK: 2 task(s) across 1 PR(s)",
    ]


def test_should_stop_validating_at_a_task_graph_cycle_before_reading_the_pr_graph(tmp_path, run_dispatcher):
    plan = write_plan(tmp_path, CYCLIC_TASKS, CYCLIC_PRS)
    result = run_dispatcher("validate", str(plan))
    assert (result.returncode, result.stdout) == (1, "")
    assert "cyclic task dependency" in result.stderr
    assert "PR" not in result.stderr


def test_should_stop_validating_at_a_dangling_pr_reference_before_checking_the_projection(
    tmp_path, run_dispatcher,
):
    plan = write_plan(tmp_path, VALID_TASKS, DANGLING_PRS)
    result = run_dispatcher("validate", str(plan))
    assert result.returncode == 1
    assert result.stdout.startswith("OK: 2 task label(s)")
    assert "OK: 1 PR label(s)" not in result.stdout
    assert "dangling PR reference" in result.stderr
    assert "projection" not in result.stderr


def test_should_end_validation_with_the_task_gates_own_exit_code_when_the_plan_cannot_be_read(
    tmp_path, run_dispatcher,
):
    plan = write_plan(tmp_path, VALID_TASKS, VALID_PRS, "~~~\nnever closed\n")
    opener_line = plan.read_text(encoding="utf-8").splitlines().index("~~~") + 1
    result = run_dispatcher("validate", str(plan))
    assert (result.returncode, result.stdout) == (2, "")
    assert result.stderr == f"error: unclosed code fence opened at line {opener_line} in {plan}\n"


@pytest.mark.parametrize("flag", ["--help", "-h"])
def test_should_print_its_usage_line_and_exit_zero_when_asked_for_help_with_a_flag(run_dispatcher, flag):
    result = run_dispatcher(flag)
    assert (result.returncode, result.stderr) == (0, "")
    assert f"usage: read-plan-tasks.py {{{OPERATIONS}}} [arguments...]\n" in result.stdout


@pytest.mark.parametrize("gate", ["validate-tasks", "validate-prs"])
def test_should_not_describe_a_graph_gate_as_checking_only_cycles_since_it_also_rejects_duplicates_and_dangling_references(
    run_dispatcher, gate
):
    result = run_dispatcher("--help")
    gate_line = next(line for line in result.stdout.splitlines() if line.startswith(f"  {gate} "))
    assert "cycles" not in gate_line


@pytest.mark.parametrize("flag", ["--help", "-h"])
@pytest.mark.parametrize("script", PORTED_SCRIPTS, ids=lambda script: script.name)
def test_should_print_its_usage_and_exit_zero_when_a_ported_script_is_asked_for_help_with_a_flag(
    tmp_path, script, flag
):
    result = subprocess.run(
        [str(script), flag],
        cwd=tmp_path,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        check=False,
        timeout=60,
    )
    assert (result.returncode, result.stderr) == (0, "")
    usage_lines = result.stdout.partition("\nUsage:\n")[2]
    assert f"  {script.name} " in usage_lines

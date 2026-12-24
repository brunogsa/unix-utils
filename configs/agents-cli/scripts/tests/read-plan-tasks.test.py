import importlib.util
import os
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

SCRIPTS = Path(__file__).resolve().parents[1]
CHECKOUT_SCRIPTS = SCRIPTS.parent if SCRIPTS.name == "mutants" else SCRIPTS
sys.path.insert(0, str(CHECKOUT_SCRIPTS / "tests"))
run_python_cli = importlib.import_module("python_cli").run_python_cli
DISPATCHER = CHECKOUT_SCRIPTS / "read-plan-tasks.py"
PLAN_READERS = CHECKOUT_SCRIPTS / "plan_tasks"
IMPLEMENT_SCRIPTS = CHECKOUT_SCRIPTS.parent / "skills" / "implement" / "scripts"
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


LINKED_TASKS = """\
## Task Breakdown

### 8. Read the export

<details>
<summary>Details</summary>

**Dependencies**:

- none

</details>

### 11. [Gate] Verify the snapshot

<details>
<summary>Details</summary>

**Dependencies**:

- [Task 8. Read the export](#task-8)

</details>

### 15. Write 2 reports

<details>
<summary>Details</summary>

**Dependencies**:

- [Task 8. Read the export](#task-8)

- [Task 11. Verify the snapshot](#task-11)

**Verification**:

- [Task 15. Write 2 reports](#task-15)

</details>

### 16. Publish

<details>
<summary>Details</summary>

**Dependencies**:

- [Task 15. Write 2 reports](#task-15)

</details>
"""

LINKED_PRS = """\
## PR Breakdown

### PR-4. Export

<details>
<summary>Details</summary>

**Tasks**:

- [Task 8. Read the export](#task-8)

**Dependencies**:

- none

**Branch**: `export`

</details>

### PR-9. Publish

<details>
<summary>Details</summary>

**Deliverable**:

Report on PR-2. Depends on: legacy fields.

**Tasks**:

- [Task 15. Write 2 reports](#task-15)
- [Task 16. Publish](#task-16)

**Dependencies**:

- [PR-4. Export](#pr-4)
- [Task 11. Verify the snapshot](#task-11)

**Tests**:

- [PR-8. Compare](#tests-8)

**Branch**:

`publish`

</details>
"""


@pytest.fixture
def dispatcher_environment(tmp_path, child_process_env):
    home = tmp_path / "home"
    home.mkdir(exist_ok=True)
    return child_process_env({
        "PATH": os.pathsep.join((str(Path(sys.executable).parent), os.defpath)),
        "LC_ALL": "C",
        "HOME": str(home),
    })


@pytest.fixture
def run_dispatcher(tmp_path, dispatcher_environment):
    def run(*args):
        return subprocess.run(
            [str(DISPATCHER), *args], cwd=tmp_path, env=dispatcher_environment,
            stdin=subprocess.DEVNULL, capture_output=True, text=True,
            check=False, timeout=60,
        )

    return run


@pytest.fixture
def dispatch_in_process(tmp_path, dispatcher_environment, monkeypatch, capfd):
    spec = importlib.util.spec_from_file_location("read-plan-tasks", SCRIPTS / DISPATCHER.name)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    module.__file__ = str(DISPATCHER)
    monkeypatch.setitem(sys.modules, spec.name, module)
    spec.loader.exec_module(module)

    def run_child(arguments, *, executable=None):
        return subprocess.run(
            arguments, executable=executable, cwd=tmp_path, env=dispatcher_environment,
            stdin=subprocess.DEVNULL, check=False, timeout=60,
        )

    def exec_without_replacing_pytest(path, arguments):
        result = run_child(arguments, executable=path)
        raise SystemExit(result.returncode)

    monkeypatch.setattr(module, "os", SimpleNamespace(execv=exec_without_replacing_pytest))
    monkeypatch.setattr(module, "subprocess", SimpleNamespace(run=run_child))

    def run(*args):
        try:
            status = module.main(list(args))
        except SystemExit as exit_error:
            assert isinstance(exit_error.code, int)
            status = exit_error.code
        output = capfd.readouterr()
        return subprocess.CompletedProcess(args, status, output.out, output.err)

    return run


def write_plan(tmp_path, *sections):
    plan = tmp_path / "plan_widget.md"
    plan.write_text("# Plan\n\n" + "\n".join(sections), encoding="utf-8")
    return plan


def test_should_print_usage_and_exit_two_when_no_operation_is_named(dispatch_in_process):
    result = dispatch_in_process()
    assert (result.returncode, result.stdout) == (2, "")
    assert result.stderr == f"usage: read-plan-tasks.py {{{OPERATIONS}}} [arguments...]\n"


def test_should_print_usage_and_exit_two_for_an_unknown_operation(dispatch_in_process):
    result = dispatch_in_process("pr-dependencies", "plan_widget.md")
    assert (result.returncode, result.stdout) == (2, "")
    assert result.stderr == f"usage: read-plan-tasks.py {{{OPERATIONS}}} [arguments...]\n"


def test_should_forward_an_operations_arguments_and_output(tmp_path, dispatch_in_process):
    plan = write_plan(tmp_path, VALID_TASKS, VALID_PRS)
    result = dispatch_in_process("pr-tasks", str(plan), "PR-1")
    assert (result.returncode, result.stdout, result.stderr) == (0, "1, 2\n", "")


NEW_SHAPE_PLAN = """\
# Plan

## Testable Acceptance Criteria

### User Testable Acceptance Criteria

<details>
<summary>Criteria copied from the spec</summary>

#### Happy Path

##### UTAC-1: Plan PRs export to Linear
<details>
<summary>Scenario in Gherkin</summary>

- **Given** a plan
- **When** it is exported
- **Then** one issue per PR exists

</details>

<details>
<summary>Automated tests</summary>

- `scripts/tests/export.test.py`
  - `it("writes one issue per plan PR"); // T1`

</details>

<details>
<summary>Proofs</summary>

- Test output from the plan exporter.
  - **Planned Evidence Score** - 4/7. Run the exporter on a plan.
  - **Required Score for category 'Harness, skills & docs'** - 2/7.

</details>

</details>

### Delivery Testable Acceptance Criteria

#### Failure Scenarios

- **F1:** An issue already exists.

##### DTAC-1: Skip duplicate issues
**Covers:** F1

<details>
<summary>Automated tests</summary>

- `scripts/tests/export.test.py`
  - `it("skips a PR linked to an issue"); // T2`

</details>

## PR Breakdown

### PR-1. Linear export

**Tasks**: [Task 1], [Task 2]

**Depends on**: none

[Task 1]: #1-export-the-plan-prs-to-linear
[Task 2]: #2-skip-existing-issues

# Appendix

## Task Breakdown

### 1. Export the plan PRs to Linear

**Depends on**: none

**Testable Acceptance criteria**:
- Covers UTAC-1 through the 1 test tagged T1.

### 2. Skip existing issues

**Depends on**:
- Task 1

**Testable Acceptance criteria**:
- Covers DTAC-1 through the 1 test tagged T2.
"""


def test_should_list_tests_for_copied_user_and_delivery_criteria_in_plan_order(tmp_path, run_dispatcher):
    plan = tmp_path / "plan_widget.md"
    plan.write_text(NEW_SHAPE_PLAN, encoding="utf-8")

    result = run_dispatcher("design-tests", str(plan))

    assert result.returncode == 0, result.stderr
    assert result.stdout.splitlines() == [
        "writes one issue per plan PR\tscripts/tests/export.test.py\tUTAC-1\tT1",
        "skips a PR linked to an issue\tscripts/tests/export.test.py\tDTAC-1\tT2",
    ]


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


def test_linked_tasks_preserve_dependency_order_and_gate_tasks(tmp_path, run_dispatcher):
    plan = write_plan(tmp_path, LINKED_TASKS, LINKED_PRS)
    result = run_dispatcher("task-dependencies", str(plan))
    assert result.returncode == 0, result.stderr
    assert result.stdout.splitlines() == [
        "Task 8\t", "Task 11\tTask 8", "Task 15\tTask 8,Task 11", "Task 16\tTask 15",
    ]


def test_linked_prs_read_only_shipped_tasks_and_pr_dependencies(tmp_path, run_dispatcher):
    plan = write_plan(tmp_path, LINKED_TASKS, LINKED_PRS)
    result = run_dispatcher("pr-breakdown", str(plan))
    assert result.returncode == 0, result.stderr
    assert result.stdout.splitlines() == ["PR-4\t8\t\texport", "PR-9\t15, 16\tPR-4\tpublish"]
    assert run_dispatcher("pr-tasks", str(plan), "PR-9").stdout == "15, 16\n"


def test_linked_prs_preserve_the_projection_across_sparse_numbers(tmp_path, run_dispatcher):
    plan = write_plan(tmp_path, LINKED_TASKS, LINKED_PRS)
    result = run_dispatcher("validate", str(plan))
    assert result.returncode == 0, result.stderr
    assert "4 task(s) across 2 PR(s)" in result.stdout


def test_linked_prs_need_the_pr_dependency_even_if_the_gate_remains(tmp_path, run_dispatcher):
    prs = LINKED_PRS.replace("- [PR-4. Export](#pr-4)", "")
    result = run_dispatcher("validate", str(write_plan(tmp_path, LINKED_TASKS, prs)))
    assert result.returncode == 1
    assert "Task 15 in PR-9 depends on Task 8" in result.stderr


@pytest.mark.parametrize("label", ["Task 8. Read the export", "PR-4. Export"])
def test_mismatched_dependency_targets_never_dispatch(tmp_path, run_dispatcher, label):
    plan = write_plan(tmp_path, LINKED_TASKS, LINKED_PRS)
    source = plan.read_text()
    anchor = "task-8" if label.startswith("Task") else "pr-4"
    plan.write_text(source.replace(f"[{label}](#{anchor})", f"[{label}](#pr-7)"))
    result = run_dispatcher("validate", str(plan))
    assert result.returncode == 1
    assert "link" in result.stderr


@pytest.mark.parametrize("command", [("pr-breakdown",), ("pr-tasks", "PR-9")])
def test_bad_pr_links_are_distinct_from_an_absent_pr(tmp_path, run_dispatcher, command):
    prs = LINKED_PRS.replace("(#pr-4)", "(#pr-7)")
    plan = write_plan(tmp_path, LINKED_TASKS, prs)
    result = run_dispatcher(command[0], str(plan), *command[1:])
    assert result.returncode == 2
    assert "link target" in result.stderr


def test_should_stop_validating_at_a_task_graph_cycle_before_reading_the_pr_graph(tmp_path, dispatch_in_process):
    plan = write_plan(tmp_path, CYCLIC_TASKS, CYCLIC_PRS)
    result = dispatch_in_process("validate", str(plan))
    assert (result.returncode, result.stdout) == (1, "")
    assert "cyclic task dependency" in result.stderr
    assert "PR" not in result.stderr


def test_should_stop_validating_at_a_dangling_pr_reference_before_checking_the_projection(
    tmp_path, dispatch_in_process,
):
    plan = write_plan(tmp_path, VALID_TASKS, DANGLING_PRS)
    result = dispatch_in_process("validate", str(plan))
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
    dispatch_in_process, gate
):
    result = dispatch_in_process("--help")
    gate_line = next(line for line in result.stdout.splitlines() if line.startswith(f"  {gate} "))
    assert "cycles" not in gate_line


@pytest.mark.parametrize("flag", ["--help", "-h"])
@pytest.mark.parametrize("script", PORTED_SCRIPTS, ids=lambda script: script.name)
def test_should_print_its_usage_and_exit_zero_when_a_ported_script_is_asked_for_help_with_a_flag(
    tmp_path, script, flag
):
    if flag == "--help":
        result = subprocess.run(
            [str(script), flag],
            cwd=tmp_path,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            check=False,
            timeout=60,
        )
    else:
        result = run_python_cli(script, flag, cwd=tmp_path)
    assert (result.returncode, result.stderr) == (0, "")
    usage_lines = result.stdout.partition("\nUsage:\n")[2]
    assert f"  {script.name} " in usage_lines

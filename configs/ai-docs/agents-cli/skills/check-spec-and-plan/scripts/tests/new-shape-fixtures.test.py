"""Blackbox CLI tests: a new-shape spec/plan pair, with every
AI-only section after a literal `# Appendix` line, still reads
through every location-agnostic gate.

check-coverage-checklists.py and check-ac-task-consistency.py
are absent: both read fields the reshape moved into the
Appendix, and their own suites cover that.

Usage:
  pytest scripts/tests/new-shape-fixtures.test.py
"""

import json
import os
import subprocess
import sys
from pathlib import Path

from child_process_env import with_coverage_collector_variables

SDD_SCRIPTS = Path(__file__).parent.parent
AGENTS_CLI = SDD_SCRIPTS.parent.parent.parent
READ_PLAN_TASKS = AGENTS_CLI / "scripts" / "read-plan-tasks.py"
STOP_HOOK = AGENTS_CLI / "hooks" / "check-spec-and-plan-coverage.py"
PLAN_FILE = AGENTS_CLI / "scripts" / "tests" / "fixtures" / "plan_widget.md"

SPEC_TEXT = """# Spec: Widget export

## Background / Context

The widget export button never worked for large batches.

## Goals and Success Metrics / KPIs

Export completes for batches up to 10k rows.

## Context Diagram

N/A - no new external integration.

## User Stories

- As an operator, I want to export a large widget batch so that I can share it offline.

## Non-Functional and Technical Requirements

1. Performance: export completes under 30s for 10k rows.

## Testable Acceptance Criteria

#### Happy path

### UTAC-1: When the operator requests an export, the system shall stream the file
<details>
<summary>Scenario</summary>

- **Given** a batch of widgets
- **When** the operator clicks export
- **Then** the system streams a CSV file

</details>

#### Corner cases

### UTAC-2: When the batch is empty, the system shall return an empty file
<details>
<summary>Scenario</summary>

- **Given** an empty batch
- **When** the operator clicks export
- **Then** the system returns a header-only CSV

</details>

#### Failure modes

### UTAC-3: If the batch exceeds the row cap, then the system shall reject the export
<details>
<summary>Scenario</summary>

- **Given** a batch above the row cap
- **When** the operator clicks export
- **Then** the system returns a 413 error

</details>

## Open Questions

N/A - no open question; the row cap is fixed at 10k.

# Appendix

## Coverage Checklists

### Boundary checklist

**DECISION:** Skip boundary checklist because this fixture only probes section placement.

### Failure category checklist

**DECISION:** Skip failure-category checklist because this fixture only probes section placement.

## Functional Decisions

<details>
<summary><strong>DECISION:</strong> stream instead of buffer</summary>

- **DECISION:** __Chose__ `streaming CSV writer`, __because__ `bounded memory use`
  - __Discarded__ **`buffer then write`**: `unbounded memory on 10k rows`

</details>
"""


def write_spec(directory):
    spec = directory / "spec_widget.md"
    spec.write_text(SPEC_TEXT)
    return spec


def run(tmp_path, *args, cwd=None, stdin=None):
    home = tmp_path / "home"
    home.mkdir(exist_ok=True)
    return subprocess.run(
        [str(arg) for arg in args],
        capture_output=True,
        text=True,
        cwd=cwd,
        input=stdin,
        env=with_coverage_collector_variables({"PATH": os.environ["PATH"], "HOME": str(home)}),
    )


def test_should_pass_open_questions_on_both_new_shape_docs(tmp_path):
    spec = write_spec(tmp_path)
    result = run(tmp_path, SDD_SCRIPTS / "check-open-questions.py", PLAN_FILE, spec)
    assert result.returncode == 0, result.stdout + result.stderr


def test_should_pass_ac_coverage_on_the_new_shape_pair(tmp_path):
    spec = write_spec(tmp_path)
    result = run(tmp_path, SDD_SCRIPTS / "check-ac-coverage.py", PLAN_FILE, spec)
    assert result.returncode == 0, result.stdout + result.stderr
    assert "all 3 spec ACs are annotated" in result.stdout + result.stderr


def test_should_pass_tasks_dag_on_the_new_shape_plan(tmp_path):
    result = run(tmp_path, READ_PLAN_TASKS, "validate-tasks", PLAN_FILE)
    assert result.returncode == 0, result.stdout + result.stderr


def test_should_pass_pr_dag_on_the_new_shape_plan(tmp_path):
    result = run(tmp_path, READ_PLAN_TASKS, "validate-prs", PLAN_FILE)
    assert result.returncode == 0, result.stdout + result.stderr


def test_should_pass_test_distribution_on_the_new_shape_plan(tmp_path):
    result = run(tmp_path, SDD_SCRIPTS / "check-test-distribution.py", PLAN_FILE)
    assert result.returncode == 0, result.stdout + result.stderr


def test_should_parse_the_new_shape_pr_breakdown_row(tmp_path):
    result = run(tmp_path, READ_PLAN_TASKS, "pr-breakdown", PLAN_FILE)
    assert result.returncode == 0, result.stdout + result.stderr
    assert "PR-1\t1, 2" in result.stdout + result.stderr


def install_checker(tmp_path):
    claude_dir = tmp_path / "home" / ".claude"
    claude_dir.mkdir(parents=True)
    (claude_dir / "scripts").symlink_to(AGENTS_CLI / "scripts")


def test_should_not_block_the_stop_hook_on_a_clean_new_shape_pair(tmp_path):
    install_checker(tmp_path)
    write_spec(tmp_path)
    (tmp_path / "plan_widget.md").write_text(PLAN_FILE.read_text())
    result = run(tmp_path, sys.executable, STOP_HOOK, cwd=tmp_path, stdin="{}")
    assert result.returncode == 0, result.stderr
    assert result.stdout + result.stderr == ""


def test_should_block_the_stop_hook_when_an_ac_loses_its_test_design_annotation(tmp_path):
    install_checker(tmp_path)
    write_spec(tmp_path)
    drifted = PLAN_FILE.read_text().replace("// UTAC-3 T2", "// T2", 1)
    (tmp_path / "plan_widget.md").write_text(drifted)
    result = run(tmp_path, sys.executable, STOP_HOOK, cwd=tmp_path, stdin="{}")
    assert json.loads(result.stdout)["decision"] == "block"

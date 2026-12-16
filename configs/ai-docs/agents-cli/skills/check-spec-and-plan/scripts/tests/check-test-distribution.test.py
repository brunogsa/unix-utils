"""Blackbox CLI tests for check-test-distribution.py.

Fixtures: each case writes a plan to tmp_path from its Test
Design and Task Breakdown bodies, and runs the checker with a
private HOME and LC_ALL=C. The stub-tree cases copy the checker
next to a stub read-plan-tasks whose design-tests status the
case picks.

Usage:
  pytest scripts/tests/check-test-distribution.test.py
"""

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from child_process_env import with_coverage_collector_variables

SCRIPT = Path(__file__).parent.parent / "check-test-distribution.py"
REAL_PLAN_READER = SCRIPT.resolve().parents[3] / "scripts" / "read-plan-tasks"

DISTRIBUTED_TITLE = "should report every designed test as distributed when the two regions agree"
ORPHAN_TITLE = "should report the orphan title when a designed test reaches no task"

MATCHING_DESIGN = f"""```
// scripts/tests/check-test-distribution.test.py
describe("checkTestDistribution", () => {{
  // Happy cases
  it("{DISTRIBUTED_TITLE}");
  // Failure scenarios
  it("{ORPHAN_TITLE}");
}});
```"""


def annotated_design(distributed_note, orphan_note):
    return (
        "```\n"
        'describe("checkTestDistribution", () => {\n'
        "  // Happy cases\n"
        f'  it("{DISTRIBUTED_TITLE}");{distributed_note}\n'
        "  // Failure scenarios\n"
        f'  it("{ORPHAN_TITLE}");{orphan_note}\n'
        "});\n"
        "```"
    )


ONE_IT_DESIGN = (
    "```\n"
    'describe("checkTestDistribution", () => {\n'
    "  // Happy cases\n"
    f'  it("{DISTRIBUTED_TITLE}");   // T1\n'
    "});\n"
    "```"
)

LONG_PROSE = "\n".join(
    f"Rollout note {i}: the legacy consumer keeps draining its backlog meanwhile." for i in range(1, 3001)
)
LONG_BREAKDOWN = "\n\n".join(f"### {i}. Ship rollout slice {i}" for i in range(1, 50001))

NA_REASON = "N/A - no spec, and no executable behavior."
NA_TERRAFORM = "N/A - no spec, terraform-only change."
DOC_ONLY_TASK = "### 1. Rewrite the note-taking rules\n\n**Tests (planned)**: N/A - documentation-only edit."
NO_FIELD_TASK = "### 1. Add the dashboard widgets\n\n**Depends on**: none"
TWO_BARE_TASKS = "### 1. Wire the gate\n\n### 2. Report the diffs"


def plan_text(name, design_body, task_body):
    return f"# Plan: {name}\n\n## Test Design\n\n{design_body}\n\n## Task Breakdown\n\n{task_body}\n"


def run_script(tmp_path, script, plan):
    home = tmp_path / "home"
    home.mkdir(exist_ok=True)
    env = with_coverage_collector_variables({"PATH": os.environ["PATH"], "LC_ALL": "C", "HOME": str(home)})
    return subprocess.run([str(script), str(plan)], capture_output=True, text=True, env=env)


def write_plan(tmp_path, design_body, task_body):
    path = tmp_path / "plan.md"
    path.write_text(plan_text("fixture", design_body, task_body))
    return path


CASES = [
    ("it_should_pass_when_the_test_design_section_is_the_n_a_escape_with_a_reason", NA_REASON, DOC_ONLY_TASK, 0, None),
    (
        "it_should_pass_when_the_test_design_is_the_n_a_escape_and_a_task_has_no_tests_planned_field",
        NA_TERRAFORM,
        NO_FIELD_TASK,
        0,
        None,
    ),
    (
        "it_should_fail_when_the_test_design_body_starts_with_n_a_x_rather_than_the_escape",
        "N/Ax - a typo, not the template escape.",
        DOC_ONLY_TASK,
        1,
        None,
    ),
    (
        "it_should_fail_when_the_test_design_is_the_n_a_escape_but_a_task_still_plans_a_real_test",
        NA_REASON,
        DOC_ONLY_TASK
        + "\n\n### 2. Add the deduplication helper\n\n**Tests (planned)**:\n"
        + f'- "checkTestDistribution > happy > {DISTRIBUTED_TITLE}"',
        1,
        DISTRIBUTED_TITLE,
    ),
    (
        "it_should_fail_when_the_test_design_lists_real_titles_but_every_task_is_n_a",
        MATCHING_DESIGN,
        "### 1. Wire the gate\n\n**Tests (planned)**: N/A - documentation-only edit.\n\n"
        "### 2. Report the diffs\n\n**Tests (planned)**: N/A - documentation-only edit.",
        1,
        DISTRIBUTED_TITLE,
    ),
    (
        "it_should_fail_when_the_test_design_body_is_prose_with_no_titles_and_no_escape",
        "We will figure out the test list once the refactor settles.",
        "### 1. Ship the thing\n\n**Tests (planned)**: N/A - documentation-only edit.",
        1,
        None,
    ),
    (
        "it_should_pass_when_every_designed_test_appears_in_a_tasks_planned_test_list",
        MATCHING_DESIGN,
        f'### 1. Wire the gate\n\n**Tests (planned)**:\n- "checkTestDistribution > happy > {DISTRIBUTED_TITLE}"\n\n'
        f'### 2. Report the diffs\n\n**Tests (planned)**:\n- "checkTestDistribution > failure > {ORPHAN_TITLE}"',
        0,
        None,
    ),
    (
        "it_should_pass_in_annotated_form_when_every_it_carries_a_t_token_naming_a_real_task",
        annotated_design("   // T1", "   // T2"),
        "### 1. Wire the gate\n\n"
        "No Tests (planned) bullet needed - the T1 annotation on the it() above already names this task.\n\n"
        "### 2. Report the diffs\n\n"
        "No Tests (planned) bullet needed - the T2 annotation on the it() above already names this task.",
        0,
        None,
    ),
    (
        "it_should_fail_in_annotated_form_when_an_it_carries_no_t_token",
        annotated_design("   // T1", ""),
        TWO_BARE_TASKS,
        1,
        ORPHAN_TITLE,
    ),
    (
        "it_should_fail_in_annotated_form_when_a_t_token_names_a_task_the_task_breakdown_never_defines",
        annotated_design("   // T1", "   // T9"),
        TWO_BARE_TASKS,
        1,
        "T9",
    ),
    (
        "it_should_pass_in_annotated_form_when_a_t_token_names_an_early_task_of_a_very_long_task_breakdown",
        ONE_IT_DESIGN,
        LONG_BREAKDOWN,
        0,
        None,
    ),
    (
        "it_should_pass_when_the_test_design_is_the_n_a_escape_followed_by_a_very_long_explanation",
        NA_REASON + "\n\n" + LONG_PROSE,
        DOC_ONLY_TASK,
        0,
        None,
    ),
    (
        "it_should_fail_when_the_test_design_is_the_n_a_escape_but_a_task_with_a_very_long_body_still_plans_a_real_test",
        NA_REASON,
        '### 1. Add the deduplication helper\n\n**Tests (planned)**:\n- "should drop a repeated event id"\n\n'
        "**Notes**:\n\n" + LONG_PROSE,
        1,
        None,
    ),
]


@pytest.mark.parametrize(
    ("design_body", "task_body", "expected_exit", "needle"), [c[1:] for c in CASES], ids=[c[0] for c in CASES]
)
def test_check_test_distribution(tmp_path, design_body, task_body, expected_exit, needle):
    result = run_script(tmp_path, SCRIPT, write_plan(tmp_path, design_body, task_body))
    assert result.returncode == expected_exit, result.stderr
    if needle is not None:
        assert needle in result.stderr


def test_should_fail_when_the_plan_has_no_test_design_section_at_all(tmp_path):
    plan = tmp_path / "no-design-section.md"
    plan.write_text(
        "# Plan: no design section\n\n## Task Breakdown\n\n### 1. Ship the thing\n\n"
        "**Tests (planned)**: N/A - documentation-only edit.\n"
    )
    assert run_script(tmp_path, SCRIPT, plan).returncode == 1


def test_should_fail_when_a_task_lists_a_test_absent_from_the_test_design_section(tmp_path):
    tasks = (
        f'### 1. Wire the gate\n\n**Tests (planned)**:\n- "checkTestDistribution > happy > {DISTRIBUTED_TITLE}"\n\n'
        "### 2. Report the diffs\n\n**Tests (planned)**:\n"
        '- "checkTestDistribution > failure > should shout loudly when a title was never designed"'
    )
    result = run_script(tmp_path, SCRIPT, write_plan(tmp_path, MATCHING_DESIGN, tasks))
    assert result.returncode == 1
    assert result.stderr != ""


def build_stub_tree(tmp_path, design_tests_status, executable=True):
    tree = tmp_path / "stub-tree"
    script_dir = tree / "skills" / "check-spec-and-plan" / "scripts"
    script_dir.mkdir(parents=True)
    (tree / "scripts").mkdir()
    shutil.copy2(SCRIPT, script_dir)
    status_file = tree / "design-tests-status"
    status_file.write_text(f"{design_tests_status}\n")
    stub = tree / "scripts" / "read-plan-tasks"
    stub.write_text(
        f"#!{sys.executable}\n"
        "import os, sys\n"
        "if sys.argv[1:2] == ['design-tests']:\n"
        "    print('STUB-EXTRACTOR-DIAGNOSTIC', file=sys.stderr)\n"
        f"    sys.exit(int(open({str(status_file)!r}).read()))\n"
        f"os.execv({str(REAL_PLAN_READER)!r}, [{str(REAL_PLAN_READER)!r}, *sys.argv[1:]])\n"
    )
    stub.chmod(0o755 if executable else 0o644)
    return script_dir / SCRIPT.name


def test_should_keep_the_extractors_status_and_diagnostic_when_its_failure_is_not_a_missing_section(tmp_path):
    script = build_stub_tree(tmp_path, 2)
    result = run_script(tmp_path, script, write_plan(tmp_path, NA_TERRAFORM, NO_FIELD_TASK))
    assert result.returncode == 2
    assert "STUB-EXTRACTOR-DIAGNOSTIC" in result.stderr


def test_should_read_the_n_a_escape_when_the_extractor_reports_no_test_titles(tmp_path):
    script = build_stub_tree(tmp_path, 1)
    result = run_script(tmp_path, script, write_plan(tmp_path, NA_TERRAFORM, NO_FIELD_TASK))
    assert result.returncode == 0
    assert result.stderr == ""


def test_should_exit_two_when_the_extractor_cannot_be_executed(tmp_path):
    script = build_stub_tree(tmp_path, 1, executable=False)
    result = run_script(tmp_path, script, write_plan(tmp_path, NA_TERRAFORM, NO_FIELD_TASK))
    assert result.returncode == 2
    assert "read-plan-tasks" in result.stderr

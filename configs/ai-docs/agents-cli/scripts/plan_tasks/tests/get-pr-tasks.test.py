import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import plan_tasks_cli_support as support


def write_plan(tmp_path, name, body):
    return support.write_plan(tmp_path, name, "PR Breakdown", body)


def run_script(tmp_path, plan_path, pr_label):
    return support.run_cli(tmp_path, "get-pr-tasks.py", plan_path, pr_label)


def test_should_resolve_a_pr_label_to_its_listed_task_id_list(tmp_path):
    plan = write_plan(tmp_path, "happy", """\
1. **PR-1** - Naming and validators. Tasks: 1, 2, 3. Depends on: none.
2. **PR-2** - Worktree hygiene. Tasks: 4. Depends on: none.
3. **PR-3** - Core loop. Tasks: 5, 6, 7. Depends on: PR-1, PR-2.""")

    result = run_script(tmp_path, plan, "PR-3")

    assert result.returncode == 0
    assert result.stdout.rstrip("\n") == "5, 6, 7"


def test_should_print_a_prs_task_numbers_from_a_tasks_line_written_as_shortcut_links(tmp_path):
    plan = write_plan(tmp_path, "shortcut-links", """\
### PR-1. Naming and validators

**Tasks**: [Task 1], [Task 2], [Task 3]

### PR-2. Core loop

**Tasks**: [Task 5]

[Task 1]: #1-naming
[Task 2]: #2-validators
[Task 3]: #3-core
[Task 5]: #5-loop""")

    result = run_script(tmp_path, plan, "PR-1")

    assert result.returncode == 0
    assert result.stdout.rstrip("\n") == "1, 2, 3"


def test_should_resolve_a_pr_label_that_lists_a_single_task(tmp_path):
    plan = write_plan(tmp_path, "corner-single-task", """\
1. **PR-1** - First slice. Tasks: 1. Depends on: none.
2. **PR-2** - Second slice. Tasks: 4. Depends on: none.""")

    result = run_script(tmp_path, plan, "PR-2")

    assert result.returncode == 0
    assert result.stdout.rstrip("\n") == "4"


def test_should_error_when_the_requested_pr_label_is_absent_from_the_pr_breakdown(tmp_path):
    plan = write_plan(tmp_path, "absent-label", """\
1. **PR-1** - First slice. Tasks: 1. Depends on: none.
2. **PR-2** - Second slice. Tasks: 2. Depends on: PR-1.""")

    result = run_script(tmp_path, plan, "PR-9")

    assert result.returncode == 1
    assert result.stderr != ""

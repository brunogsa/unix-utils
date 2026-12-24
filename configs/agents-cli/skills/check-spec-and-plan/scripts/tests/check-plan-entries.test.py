import importlib.util
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
CLI = HERE.parent / "check-plan-entries.py"
PLAN = HERE / "fixtures/gate-task/plan_gate.md"
DESCRIPTION = "Add the streaming CSV writer and wire the happy/corner paths."


@pytest.fixture
def check(checker_from_spec, tmp_path):
    script = importlib.util.spec_from_file_location("check_plan_entries", CLI)
    run = checker_from_spec(script)
    path = tmp_path / "plan.md"

    def changed(*edits):
        document = PLAN.read_text(encoding="utf-8")
        for old, new in edits:
            assert old in document
            document = document.replace(old, new, 1)
        path.write_text(document, encoding="utf-8")
        return run(path)

    return changed


def test_complete_linked_plan_passes(run_checker_subprocess):
    result = run_checker_subprocess(CLI, PLAN)
    assert result.returncode == 0, result.stdout + result.stderr


@pytest.mark.parametrize(
    "old, replacement, message",
    [
        ("<details>\n<summary>Review PR", "<details open>\n<summary>Review PR", "details"),
        ("<details>\n<summary>Review task", "<summary>Review task", "details"),
        ("## PR Breakdown", "## PR Breakdown\n<details>", "details"),
        ("**Deliverable**:", "**Change**:", "Deliverable"),
        ("**Rollback**:", "**Rollback**: undo", "Rollback"),
        ("**Launch strategy**:", "**Tasks**:", "Tasks"),
        ("**Dependencies**:\n\n- none", "**Dependencies**:\n\nnone", "Dependencies"),
        ("- [Task 1. Stream the CSV writer](#task-1)", "- Task 1", "Tasks"),
        ("[Task 1. Stream the CSV writer]", "[Task 1. Stop the CSV writer]", "Tasks"),
        ("[Task 1. Stream the CSV writer]", "[Task 1]", "Tasks"),
        ("#task-2)", "#task-1)", "Tasks"),
        ("#task-2)", "#2-add-the-row-cap-setting)", "Tasks"),
        ("#pr-1)", "#pr-1---widget-export-streaming)", "Dependencies"),
        ("#task-3)", "#task-1)", "Dependencies"),
        ("#pr-1)", "#pr-4)", "Dependencies"),
        ('<a id="pr-2"></a>', "", "#pr-2"),
        ('<a id="task-4"></a>', "", "#task-4"),
        ("[Gate]", "[Task]", "Dependencies"),
        ("[UTAC-1: When", "[UTAC-1: While", "Acceptance criteria"),
        ("#utac-1)", "#utac-3)", "Acceptance criteria"),
        ("#utac-1)", "#user-tests-1)", "Acceptance criteria"),
        ('<a id="utac-1"></a>', '<a id="utac-1"></a>\n<a id="utac-1"></a>', "duplicate anchor"),
        ('<a id="utac-1"></a>', "", "Acceptance criteria"),
        ("#user-tests-2)", "#user-proofs-2)", "Tests"),
        ("#user-proofs-2)", "#user-proofs-3)", "Proofs"),
        ("#user-tests-2)", "#task-4)", "Tests"),
        ("#user-proofs-2)", "#task-review)", "Proofs"),
        ("- [Export proof 2](#user-proofs-2)", "- Proof follows.", "Proofs"),
        ("- `npm test", "`npm test", "Verification"),
        (DESCRIPTION, "Step one.\n\nStep two.\n\nStep three.", "Brief Description"),
        (DESCRIPTION, "- Step one.", "Brief Description"),
        (DESCRIPTION, "1) A.\n2) B.", "Brief Description"),
        (DESCRIPTION, "1.\tA.\n2.\tB.", "Brief Description"),
        (DESCRIPTION, "Run. Test. Check. Revert. Repeat.", "Brief Description"),
        (DESCRIPTION, "test " * 65, "Brief Description"),
        ("**Brief Description**:\n\n", "**Brief Description**: ", "Brief Description"),
    ],
)
def test_rejects_invalid_entry_with_diagnostic(check, old, replacement, message):
    result = check((old, replacement))
    assert result.returncode == 1, result.stderr
    assert message in result.stdout


def test_accepts_two_short_paragraphs_and_nested_verification(check):
    result = check(
        (DESCRIPTION, "Run. Test. Check. Revert.\n\n" + "word " * 64),
        ("- `npm test -- widget-export`", "- Check exports.\n  - `npm test -- widget-export`"),
    )
    assert result.returncode == 0, result.stdout


@pytest.mark.parametrize("markers", ["[Done]", "[Doing][Feature]", "[Blocked] [Task]", "[Refactor]"])
def test_task_titles_exclude_status_and_type_markers(check, markers):
    result = check(("### 1. Stream the CSV writer", f"### 1. {markers} Stream the CSV writer"))
    assert result.returncode == 0, result.stdout


def test_evidence_links_can_point_to_criteria_tasks_and_review_requirements(check):
    result = check(
        ("[Gate]", "[Done][Gate]"),
        ('<a id="user-tests-1"></a>\n<details>\n<summary>Automated tests</summary>',
         '<details>\n<summary>Automated tests</summary>\n\n<a id="user-tests-1"></a>'),
        ("#user-tests-2)", "#task-2)"),
        ("#user-proofs-2)", "#task-review)"),
        ("## Open Questions", "## Task review\n\nVerify each task.\n\n## Open Questions"),
    )
    assert result.returncode == 0, result.stdout


def test_only_explicit_refactor_splits_can_reference_the_original_tasks(check):
    empty_tasks = ("- [Task 4. Reject over-cap batches](#task-4)", "- none")
    assert check(empty_tasks).returncode == 1
    split = ("[ ] Widget export row cap", "[Done] Forced refactors split out of PR-1")
    assert check(empty_tasks, split, ("#user-tests-3)", "#task-1)")).returncode == 0
    assert check(empty_tasks, split, ("#user-tests-3)", "#task-999)")).returncode == 1


@pytest.mark.parametrize("body", [
    "- none\n\nKeep the queue paused.",
    "Check before starting.\n\n- [Task 1. Stream the CSV writer](#task-1) requires M01 T8.\n"
    "- [PR-1. Widget export streaming](#pr-1) requires M01 PR-4 and all applicable M01 PR-5 repairs.",
])
def test_milestone_accepts_local_links_or_none_with_context(check, body):
    metadata = "Milestone: M02\n\n## Executive Summary"
    section = f"## Entry requirements\n\n{body}\n\n## PR Breakdown"
    result = check(("## Executive Summary", metadata), ("## PR Breakdown", section))
    assert result.returncode == 0, result.stdout


@pytest.mark.parametrize("section", [
    "",
    "## Entry requirements\n",
    "## Entry requirements\n\nNo prerequisites.",
    "## Entry requirements\n\n- none\n\n## Entry requirements\n\n- none",
    "## Entry requirements\n\n- none\n- [Task 1](#task-1) requires M01 T7.",
    "## Entry requirements\n\n- Task 1 requires M01 T7.",
    "## Entry requirements\n\n- [Task 1](#task-9) requires M01 T7.",
    "## Entry requirements\n\n- [PR-1](#pr-2) requires M01 PR-5.",
    "## Entry requirements\n\n- [Task 1](#task-1) requires M01.",
    "## Entry requirements\n\n- [Task 1](#task-1) requires T7.",
    "## Entry requirements\n\n- [Task 1](#task-1) requires M02 T4.",
])
def test_milestone_needs_a_single_valid_entry_requirements_section(check, section):
    result = check(
        ("## Executive Summary", "Milestone: M02\n\n## Executive Summary"),
        ("## PR Breakdown", f"{section}\n\n## PR Breakdown"),
    )
    assert result.returncode == 1
    assert "Entry requirements" in result.stdout


def test_ordinary_plan_ignores_milestone_examples_after_the_metadata(check):
    result = check(("## PR Breakdown", "Milestone: example\n\n## PR Breakdown"))
    assert result.returncode == 0, result.stdout


def test_file_errors_are_distinct_from_format_errors(tmp_path, run_checker_subprocess):
    result = run_checker_subprocess(CLI, tmp_path / "missing.md")
    assert result.returncode == 2
    assert "missing.md" in result.stderr

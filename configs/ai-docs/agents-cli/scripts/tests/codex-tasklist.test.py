import importlib
from pathlib import Path

import pytest


@pytest.fixture
def tasklist(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1]))
    return importlib.import_module("codex_tasklist")


@pytest.mark.parametrize(
    "prerequisite",
    [
        pytest.param("", id="missing prerequisite"),
        pytest.param("### 2. [#17][Task] Provision\n**Status**: pending\n", id="pending prerequisite"),
        pytest.param("### 2. [#17][Task] Provision\n**Status**: canceled\n", id="canceled prerequisite"),
        pytest.param("### 2. [#17][Task] Provision\n**Blocked by**: #11\n", id="dependency cycle"),
    ],
)
def test_tasklist_renders_lock_until_all_prerequisites_complete(tasklist, prerequisite):
    dependent = "### 1. [#11][Task] Deploy\n\n**Status**: pending\n\n**Blocked by**: #3, #17\n\n"
    completed = "### ✓ 3. [Task] Build\n**Status**: completed\n\n"

    rows = tasklist.tasklist_preview_rows(dependent + completed + prerequisite)

    assert "🔒11" in rows[0]


def test_tasklist_parses_and_navigates_a_locked_heading(tasklist):
    markdown = (
        "# Tasklist\n\n"
        "### 🔒 1. [Task] Deploy\n\n**Blocked by**: #14\n\n"
    )

    assert tasklist.tasklist_preview_rows(markdown)[1] == "🔒 1. [Task] Deploy"
    assert tasklist.first_task_line(markdown) == 3


def test_tasklist_uses_prerequisite_state_over_an_old_lock_marker(tasklist):
    markdown = (
        "### 🔒 1. [Task] Deploy\n**Blocked by**: #14, #8\n\n"
        "### ✓ 2. [#14][Task] Provision\n**Status**: completed\n\n"
        "### ✓ 8. [Task] Prepare artifacts\n**Status**: done\n"
    )

    assert tasklist.tasklist_preview_rows(markdown)[1] == "◻ 1. [Task] Deploy"


def test_tasklist_ignores_a_dependency_example_in_the_description(tasklist):
    markdown = "### 1. [Task] Document the format\n\nUsage example\n\n**Blocked by**: #17\n"

    assert tasklist.tasklist_preview_rows(markdown)[1] == "◻ 1. [Task] Document the format"


def test_tasklist_lists_unblocked_work_then_dependency_layers(tasklist):
    markdown = (
        "### 🔒 1. [#11][Task] Deploy\n**Blocked by**: #12\n\n"
        "### 🔒 2. [#12][Task] Stage\n**Blocked by**: #14\n\n"
        "### ◼ 3. [#13][Task] Monitor previous deploy\n**Status**: in_progress\n\n"
        "### 4. [#14][Task] Build\n"
    )

    assert tasklist.tasklist_preview_rows(markdown) == [
        "4 tasks (4 open, 0 done) · ◼ 13, 14, 🔒12, 🔒11",
        "◼ 3. [#13][Task] Monitor previous deploy",
    ]
    assert tasklist.first_task_line(markdown) == 7


@pytest.mark.parametrize(
    "unavailable",
    [
        pytest.param("", id="missing"),
        pytest.param("### 5. [#77][Task] Provision\n**Status**: dropped\n", id="dropped"),
        pytest.param("### 5. [#77][Task] Provision\n**Blocked by**: #1\n", id="cycle"),
    ],
)
def test_tasklist_lists_unschedulable_work_after_the_runnable_chain(tasklist, unavailable):
    markdown = (
        "### 🔒 1. [Task] Verify infrastructure\n**Status**: in_progress\n**Blocked by**: #77\n\n"
        "### 🔒 2. [Task] Verify deployment\n**Blocked by**: #1\n\n"
        "### 🔒 3. [Task] Run local verification\n**Blocked by**: #4\n\n"
        "### 4. [Task] Build\n\n"
    ) + unavailable

    rows = tasklist.tasklist_preview_rows(markdown)

    assert rows[0].partition(" · ")[2].removesuffix(" …") == "4, 🔒3, 🔒1, 🔒2"
    assert rows[1] == "◻ 4. [Task] Build"
    assert tasklist.first_task_line(markdown) == 11

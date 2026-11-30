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

    assert rows[1] == "🔒 1. [#11][Task] Deploy"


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

from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from supervision import activation, publication_plan
from supervision.checkpoint import CheckpointError
from supervision.publication_plan import publication_parents


ORDERS = (
    "## PR Breakdown\n"
    "1. **PR-1** - Orders. Tasks: 1. Depends on: none. Branch: `feature/orders`.\n"
)


@pytest.fixture(autouse=True)
def approved_checkout(tmp_path, monkeypatch):
    library = Path(publication_plan.__file__).resolve().parents[1]
    checkout = next(folder for folder in library.parents if folder.name == "agents-cli")
    if library.parent != checkout:
        parser = checkout / "scripts/plan_tasks/parse-pr-breakdown.py"
        monkeypatch.setattr(publication_plan, "PARSER", parser)
    monkeypatch.setattr(activation, "STATE_ROOT", tmp_path / "supervision")
    revision = "a" * 40

    def installed(pin, *, publication_plan=False):
        return pin == (revision + "\n").encode()

    monkeypatch.setattr(activation, "_matches_installation", installed)
    assert activation.set_approval(revision=revision, activate=True)


def test_requires_parser_approval_even_when_supervision_is_active(monkeypatch):
    def supervisor_only(pin, *, publication_plan=False):
        return not publication_plan

    monkeypatch.setattr(activation, "_matches_installation", supervisor_only)
    assert activation.is_active()
    with pytest.raises(CheckpointError, match="verify_plan_parser"):
        publication_parents(content=ORDERS, label="PR-1", tasks=["1"])


def test_independent_pr_has_no_parents():
    assert publication_parents(content=ORDERS, label="PR-1", tasks=["1"]) == {}


def test_returns_branches_in_dependency_order_excluding_gate_tasks():
    plan = """## PR Breakdown
### PR-1. Orders
**Branch**: `feature/orders`
**Tasks**:
- [Task 1](#task-1)
**Dependencies**:
- none
### PR-2. Payments
**Branch**: `feature/payments`
**Tasks**:
- [Task 2](#task-2)
**Dependencies**:
- none
### PR-3. Receipts
**Tasks**:
- [Task 4](#task-4)
- [Task 5](#task-5)
**Dependencies**:
- [PR-2](#pr-2)
- [Task 3](#task-3)
- [PR-1](#pr-1)
"""
    parents = publication_parents(content=plan, label="PR-3", tasks=["5", "4"])
    assert list(parents.items()) == [("PR-2", "feature/payments"), ("PR-1", "feature/orders")]


def test_ignores_fenced_examples_and_entries_outside_the_breakdown():
    plan = (
        "## Examples\n```md\n## PR Breakdown\n```\n"
        + ORDERS
        + "2. **PR-2** - Receipts. Tasks: [Task 2], [Task 3]. Depends on: PR-1.\n"
        "## Appendix\n1. **PR-1** - Old orders. Branch: `old/orders`.\n"
    )
    parents = publication_parents(content=plan, label="PR-2", tasks=["2", "3"])
    assert parents == {"PR-1": "feature/orders"}


@pytest.mark.parametrize(("content", "reason"), [
    ("## Tasks\n", "expected_one_pr_breakdown"),
    (ORDERS + ORDERS, "expected_one_pr_breakdown"),
    (ORDERS + "## Notes\n```md\n", "unclosed_plan_fence"),
    (ORDERS + "2. **PR-1** - Payments. Tasks: 2.\n", "duplicate_pr_label"),
])
def test_rejects_ambiguous_plans(content, reason):
    with pytest.raises(CheckpointError, match=reason):
        publication_parents(content=content, label="PR-1", tasks=["1"])


def test_rejects_a_task_link_to_a_different_task():
    plan = """## PR Breakdown
### PR-1. Orders
**Tasks**:
- [Task 1](#task-2)
**Dependencies**:
- none
"""
    with pytest.raises(ValueError, match="invalid_pr_breakdown"):
        publication_parents(content=plan, label="PR-1", tasks=["1"])


@pytest.mark.parametrize("tasks", [["2"], ["1", "2"], ["1", "1"]])
def test_rejects_different_extra_or_repeated_tasks(tasks):
    with pytest.raises(CheckpointError, match="plan_task_mismatch"):
        publication_parents(content=ORDERS, label="PR-1", tasks=tasks)


@pytest.mark.parametrize("dependencies", ["PR-1, PR-1", "PR-2"])
def test_rejects_repeated_parents_and_self_dependencies(dependencies):
    plan = ORDERS + f"2. **PR-2** - Receipts. Tasks: 2. Depends on: {dependencies}.\n"
    with pytest.raises(CheckpointError, match="invalid_parents"):
        publication_parents(content=plan, label="PR-2", tasks=["2"])


def test_rejects_a_parent_missing_from_the_breakdown():
    plan = ORDERS + "2. **PR-2** - Receipts. Tasks: 2. Depends on: PR-3.\n"
    with pytest.raises(KeyError, match="PR-3"):
        publication_parents(content=plan, label="PR-2", tasks=["2"])


def test_rejects_a_requested_pr_missing_from_the_breakdown():
    with pytest.raises(KeyError, match="PR-2"):
        publication_parents(content=ORDERS, label="PR-2", tasks=["2"])

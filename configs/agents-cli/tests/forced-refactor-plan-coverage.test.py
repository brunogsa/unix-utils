import runpy
import subprocess
import sys
from pathlib import Path

import pytest


SKILLS = Path(__file__).resolve().parents[1] / "skills"
CHECKER = SKILLS / "check-spec-and-plan/scripts/check-ac-task-consistency.py"
SPLITTER = SKILLS / "implement/scripts/split-forced-refactors.py"


def check_coverage(plan):
    return subprocess.run([sys.executable, str(CHECKER), str(plan)], capture_output=True, text=True, timeout=60)


@pytest.fixture
def split_plan(tmp_path, monkeypatch):
    original = (CHECKER.parent / "tests/fixtures/gate-task/plan_gate.md").read_text()
    with monkeypatch.context() as context:
        context.setattr(sys, "path", sys.path.copy())
        splitter = runpy.run_path(str(SPLITTER))
        branches = splitter["SplitBranches"]("refactor", "feature")
        text, label = splitter["get_plan_with_refactor_entry"](original, "PR-2", branches)
    assert label == "PR-3"
    path = tmp_path / "plan_split.md"
    path.write_text(text)
    return path


def test_forced_refactor_preserves_the_source_pr_coverage_without_claiming_tasks(split_plan):
    result = check_coverage(split_plan)
    assert result.returncode == 0, result.stderr
    assert "3 PR coverage lists checked" in result.stdout


def test_identical_split_links_cannot_mask_a_wrong_test_on_the_feature(split_plan):
    split_plan.write_text(split_plan.read_text().replace("#user-tests-3", "#user-tests-1"))
    result = check_coverage(split_plan)
    assert result.returncode == 1, result.stderr
    assert "PR-2 **Tests** has unrelated link #user-tests-1" in result.stderr


@pytest.mark.parametrize(
    ("before", "after", "failure"),
    [
        ("#user-tests-3", "#task-4", "Tests"),
        ("#utac-3", "#utac-1", "Acceptance criteria"),
        ("#user-proofs-3", "#user-proofs-1", "Proofs"),
        ("split out of PR-2", "split out of PR-1", "PR-1"),
        ("split out of PR-2", "split out of PR-90", "PR-90"),
        ("Forced refactors split out of PR-2", "Another PR", "Acceptance criteria"),
    ],
)
def test_refactor_links_must_come_from_the_feature_that_depends_on_it(split_plan, before, after, failure):
    prefix, heading, split = split_plan.read_text().partition("### PR-3.")
    assert before in split
    split_plan.write_text(prefix + heading + split.replace(before, after))
    result = check_coverage(split_plan)
    assert result.returncode == 1, result.stderr
    assert "PR-3" in result.stderr
    assert failure in result.stderr

"""Tests for injected_defects.py - a merge-time or CI catch
settled as an injected defect.

The defect is charged to the run that wrote the fixed lines.

Fixtures: throwaway git repos under tmp_path, never the real
repo's history. The git helpers come from the defect_blame
tests.
"""

import importlib
import sys
from pathlib import Path

SCRIPTS = Path(__file__).parent.parent
sys.path.insert(0, str(SCRIPTS))
sys.path.insert(0, str(Path(__file__).parent))

blame_tests = importlib.import_module("test_defect_blame")
injected_defects = importlib.import_module("injected_defects")

isolated_git = blame_tests.isolated_git
IMPLEMENT_RUN = blame_tests.IMPLEMENT_RUN
commit_file = blame_tests.commit_file
make_repo = blame_tests.make_repo
numbered = blame_tests.numbered


def test_should_charge_one_injected_defect_to_the_run_whose_commit_last_wrote_the_fixed_lines_when_a_teammate_s_pr_comment_after_an_implement_run_said_done_leads_to_a_behavior_changing_fix(
        tmp_path):
    repo = make_repo(tmp_path / "repo")
    written_by_implement = numbered("retry", 1, 60)
    commit_file(repo, "src/retry-policy.ts", written_by_implement,
                "retry policy", IMPLEMENT_RUN)
    fixed = written_by_implement.copy()
    fixed[56] = "retry line 57 fixed;"
    fix = commit_file(repo, "src/retry-policy.ts", fixed,
                      "fix the retry count")
    catch = injected_defects.Catch(fix=fix, behavior_changing=True)

    charges = injected_defects.settle_catch(repo, catch)

    assert charges == {IMPLEMENT_RUN: 1}

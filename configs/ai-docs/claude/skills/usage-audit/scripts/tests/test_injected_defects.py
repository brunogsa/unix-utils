"""Tests for injected_defects.py - a merge-time or CI catch
settled as an injected defect.

The defect is charged to the run that wrote the fixed lines.

Fixtures: throwaway git repos under tmp_path, never the real
repo's history. The git helpers come from the defect_blame
tests.
"""

import importlib
import sys
from datetime import datetime, timezone
from pathlib import Path

SCRIPTS = Path(__file__).parent.parent
sys.path.insert(0, str(SCRIPTS))
sys.path.insert(0, str(Path(__file__).parent))

blame_tests = importlib.import_module("test_defect_blame")
defect_blame = importlib.import_module("defect_blame")
injected_defects = importlib.import_module("injected_defects")
review_runs = importlib.import_module("review_runs")

isolated_git = blame_tests.isolated_git
ADDRESS_RUN_B = blame_tests.ADDRESS_RUN_B
IMPLEMENT_RUN = blame_tests.IMPLEMENT_RUN
commit_file = blame_tests.commit_file
make_repo = blame_tests.make_repo
numbered = blame_tests.numbered

SETTLED_AT = datetime(2026, 11, 24, 12, 0, tzinfo=timezone.utc)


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


def test_should_charge_one_injected_defect_to_the_run_whose_commit_last_wrote_the_fixed_lines_and_append_one_learning_store_record_with_the_failure_s_content_when_a_ci_failure_on_a_pr_is_fixed_by_a_behavior_changing_change(
        tmp_path):
    repo = make_repo(tmp_path / "repo")
    mapper = numbered("map", 1, 150)
    commit_file(repo, "src/order-mapper.ts", mapper, "map orders",
                ADDRESS_RUN_B)
    fixed = mapper.copy()
    fixed[132] = "map line 133 fixed;"
    fix = commit_file(repo, "src/order-mapper.ts", fixed,
                      "fix the order mapping")
    failure = injected_defects.CiFailure(
        words="order mapper: expected total 1058.33 but got 1058.32",
        pr_url="https://github.com/example-org/shop/pull/412",
        failing_sha="7d1e5c93b0a4f2e86c1d3a9b5e7f0c2d4a6b8e10",
        check_run_ids=[9418273650])
    catch = injected_defects.Catch(fix=fix, behavior_changing=True,
                                   failure=failure)
    learning_folder = tmp_path / "learning"
    counts_path = tmp_path / "review-counts.json"
    store = review_runs.learning_store()

    charges = injected_defects.settle_catch(
        repo, catch, learning_folder=learning_folder, now=SETTLED_AT)
    defect_blame.record_defects(counts_path, charges)

    assert charges == {ADDRESS_RUN_B: 1}
    [record] = store.read_learning_records(
        learning_folder / "2026-11-24.jsonl")
    assert record == {
        "failure": failure.words, "pr_url": failure.pr_url,
        "failing_sha": failure.failing_sha, "check_run_ids": [9418273650],
        "skills": ["address-pr-comments"]}
    counts_text = counts_path.read_text()
    for kept_out in (failure.words, failure.pr_url, failure.failing_sha,
                     "9418273650"):
        assert kept_out not in counts_text

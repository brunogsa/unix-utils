"""Tests for injected_defects.py - a merge-time or CI catch
settled as an injected defect.

The defect is charged to the run that wrote the fixed lines.

Fixtures: throwaway git repos under tmp_path, never the real
repo's history. The git helpers come from the defect_blame
tests.
"""

import importlib
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

SCRIPTS = Path(__file__).parent.parent
sys.path.insert(0, str(SCRIPTS))
sys.path.insert(0, str(Path(__file__).parent))

blame_tests = importlib.import_module("test_defect_blame")
defect_blame = importlib.import_module("defect_blame")
github_reader = importlib.import_module("github_reader")
injected_defects = importlib.import_module("injected_defects")
review_baseline = importlib.import_module("review_baseline")
review_runs = importlib.import_module("review_runs")

isolated_git = blame_tests.isolated_git
ADDRESS_RUN_B = blame_tests.ADDRESS_RUN_B
IMPLEMENT_RUN = blame_tests.IMPLEMENT_RUN
WATCH_PR_RUN = blame_tests.WATCH_PR_RUN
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


def test_should_count_one_injected_defect_against_that_implement_run_when_the_developer_catches_a_defect_in_an_implement_run_s_committed_lines_while_its_nested_ci_watch_still_runs(
        tmp_path):
    repo = make_repo(tmp_path / "repo")
    poller = numbered("poll", 1, 100)
    commit_file(repo, "src/payment-poller.ts", poller, "payment poller",
                IMPLEMENT_RUN)
    watched = poller.copy()
    watched[9] = "poll line 10 by the nested watch run;"
    commit_file(repo, "src/payment-poller.ts", watched,
                "fix a CI failure", WATCH_PR_RUN)
    fixed = watched.copy()
    fixed[87] = "poll line 88 fixed;"
    fix = commit_file(repo, "src/payment-poller.ts", fixed,
                      "fix the polling interval")
    catch = injected_defects.Catch(fix=fix, behavior_changing=True)

    charges = injected_defects.settle_catch(repo, catch)

    assert charges == {IMPLEMENT_RUN: 1}


def test_should_charge_that_watch_pr_run_and_the_report_should_show_its_row_with_no_cap_yet_when_a_watch_pr_auto_fix_commit_s_lines_get_a_behavior_changing_fix(
        tmp_path):
    repo = make_repo(tmp_path / "repo")
    loader = numbered("load", 1, 40)
    commit_file(repo, "src/ci-config-loader.ts", loader, "config loader",
                IMPLEMENT_RUN)
    auto_fixed = loader.copy()
    auto_fixed[21] = "load line 22 by the watch run;"
    commit_file(repo, "src/ci-config-loader.ts", auto_fixed,
                "fix a CI failure", WATCH_PR_RUN)
    fixed = auto_fixed.copy()
    fixed[21] = "load line 22 fixed;"
    fix = commit_file(repo, "src/ci-config-loader.ts", fixed,
                      "fix the loaded value")
    catch = injected_defects.Catch(fix=fix, behavior_changing=True)
    counts_path = tmp_path / "review-counts.json"
    baseline = {"skills": review_baseline.skill_baselines(
        {}, ["watch-pr"], lambda *_: None)}

    charges = injected_defects.settle_catch(repo, catch)
    defect_blame.record_defects(counts_path, charges)
    report_lines = review_baseline.baseline_lines(baseline, {}, {})

    assert charges == {WATCH_PR_RUN: 1}
    counts = review_runs.learning_store().read_counts(counts_path)
    assert counts == {WATCH_PR_RUN.run_id: {"injected_defects": 1}}
    assert report_lines == [
        "backfill baseline watch-pr: no cap - 0 direct runs in the backfill"]


def test_should_still_count_one_injected_defect_charged_to_the_run_that_wrote_the_lines_the_finding_cites_if_a_valid_ai_finding_is_skipped(
        tmp_path):
    repo = make_repo(tmp_path / "repo")
    writer = numbered("write", 1, 120)
    commit_file(repo, "src/batch-writer.ts", writer, "batch writer",
                IMPLEMENT_RUN)
    finding = injected_defects.SkippedFinding(
        path="src/batch-writer.ts", first_line=90, last_line=94,
        behavior_changing=True)

    charges = injected_defects.settle_skipped_finding(repo, finding)

    assert charges == {IMPLEMENT_RUN: 1}


def test_should_count_no_injected_defect_if_a_skipped_finding_proposes_a_change_with_no_behavior_change(
        tmp_path):
    repo = make_repo(tmp_path / "repo")
    labels = numbered("label", 1, 70)
    commit_file(repo, "src/label-printer.ts", labels, "label printer",
                IMPLEMENT_RUN)
    finding = injected_defects.SkippedFinding(
        path="src/label-printer.ts", first_line=30, last_line=33,
        behavior_changing=False)

    charges = injected_defects.settle_skipped_finding(repo, finding)

    assert charges == {}


def test_should_count_one_injected_defect_per_charged_run_if_several_catches_are_resolved_by_one_fix(
        tmp_path):
    repo = make_repo(tmp_path / "repo")
    totals = numbered("total", 1, 100)
    commit_file(repo, "src/order-totals.ts", totals, "order totals",
                IMPLEMENT_RUN)
    fixed = totals.copy()
    fixed[41] = "total line 42 fixed;"
    fixed[42] = "total line 43 fixed;"
    fix = commit_file(repo, "src/order-totals.ts", fixed,
                      "fix the order totals")
    catches = [
        injected_defects.Catch(fix=fix, behavior_changing=True),
        injected_defects.Catch(fix=fix, behavior_changing=True)]

    charges = injected_defects.settle_catches(repo, catches)

    assert charges == {IMPLEMENT_RUN: 1}


def test_should_still_count_one_injected_defect_for_a_valid_finding_skipped_for_ambiguity_whose_proposed_change_passes_the_behavior_change_test(
        tmp_path):
    repo = make_repo(tmp_path / "repo")
    discounts = numbered("discount", 1, 110)
    commit_file(repo, "src/discount-rules.ts", discounts,
                "discount rules", IMPLEMENT_RUN)
    finding = injected_defects.SkippedFinding(
        path="src/discount-rules.ts", first_line=75, last_line=78,
        behavior_changing=True)

    charges = injected_defects.settle_skipped_finding(repo, finding)

    assert charges == {IMPLEMENT_RUN: 1}


def test_should_count_no_injected_defect_if_a_fix_changes_no_behavior(
        tmp_path):
    repo = make_repo(tmp_path / "repo")
    commented = numbered("note", 1, 30)
    commit_file(repo, "src/notes.ts", commented, "notes", IMPLEMENT_RUN)
    renamed = commented.copy()
    renamed[11] = "note line 12 renamed;"
    rename_fix = commit_file(repo, "src/notes.ts", renamed,
                             "rename a comment")
    rename_catch = injected_defects.Catch(
        fix=rename_fix, behavior_changing=False)
    rerun_catch = injected_defects.Catch(
        fix=None, behavior_changing=False)

    charges = (injected_defects.settle_catch(repo, rename_catch)
               + injected_defects.settle_catch(repo, rerun_catch))

    assert charges == {}


def test_should_count_no_injected_defect_if_a_defect_is_caught_by_the_writing_run_s_own_in_run_check(
        tmp_path):
    repo = make_repo(tmp_path / "repo")
    syncer = numbered("sync", 1, 90)
    commit_file(repo, "src/inventory-sync.ts", syncer, "inventory sync",
                IMPLEMENT_RUN)
    fixed = syncer.copy()
    fixed[44] = "sync line 45 fixed by the run's own green check;"
    fix = commit_file(repo, "src/inventory-sync.ts", fixed,
                      "fix a failing check", IMPLEMENT_RUN)
    catch = injected_defects.Catch(fix=fix, behavior_changing=True)

    charges = injected_defects.settle_catch(repo, catch)

    assert charges == {}


def test_should_count_no_injected_defect_if_the_developer_steers_code_a_run_has_not_committed_yet(
        tmp_path):
    repo = make_repo(tmp_path / "repo")
    steered = numbered("route", 1, 50)
    steered[19] = "route line 20 as the developer steered;"
    commit_file(repo, "src/route-planner.ts", steered, "route planner",
                IMPLEMENT_RUN)
    catch = injected_defects.Catch(fix=None, behavior_changing=True)

    charges = injected_defects.settle_catch(repo, catch)

    assert charges == {}


def test_should_count_no_injected_defect_and_a_catch_before_the_merge_should_be_settled_at_the_merge_capture_judging_by_the_catch_time_in_utc_if_a_catch_comes_after_the_pr_merges(
        tmp_path):
    repo = make_repo(tmp_path / "repo")
    stock = numbered("stock", 1, 80)
    stock_fix = stock.copy()
    stock_fix[63] = "stock line 64 fixed;"
    written = commit_file(repo, "src/stock-sync.ts", stock, "stock sync",
                          IMPLEMENT_RUN)
    fix = commit_file(repo, "src/stock-sync.ts", stock_fix,
                      "fix the stock count")
    merged_at = datetime(2026, 11, 3, 18, 2, 11, tzinfo=timezone.utc)

    def finding_caught_at(caught_at):
        return injected_defects.SkippedFinding(
            path="src/stock-sync.ts", first_line=64, last_line=64,
            behavior_changing=True, caught_at=caught_at)

    after_merge_fix = injected_defects.settle_catch(
        repo, injected_defects.Catch(
            fix=fix, behavior_changing=True,
            caught_at="2026-11-03T18:05:00Z"),
        merged_at=merged_at)
    after_merge_finding = injected_defects.settle_skipped_finding(
        repo, finding_caught_at("2026-11-03T18:05:00Z"),
        revision=written, merged_at=merged_at)
    before_merge_in_local_time = injected_defects.settle_skipped_finding(
        repo, finding_caught_at("2026-11-03T15:01:50-03:00"),
        revision=written, merged_at=merged_at)
    same_second_as_merge = injected_defects.settle_skipped_finding(
        repo, finding_caught_at("2026-11-03T18:02:11.400Z"),
        revision=written, merged_at=merged_at)

    assert after_merge_fix == {}
    assert after_merge_finding == {}
    assert before_merge_in_local_time == {IMPLEMENT_RUN: 1}
    assert same_second_as_merge == {IMPLEMENT_RUN: 1}


def test_should_record_it_as_unclassified_never_as_no_defect_if_the_behavior_change_test_cannot_classify_a_catch(
        tmp_path):
    repo = make_repo(tmp_path / "repo")
    tax = numbered("tax", 1, 90)
    commit_file(repo, "src/tax-rules.ts", tax, "tax rules", IMPLEMENT_RUN)
    fixed = tax.copy()
    fixed[66] = "tax line 67 fixed;"
    fix = commit_file(repo, "src/tax-rules.ts", fixed, "fix the tax rule")
    catches = [injected_defects.Catch(fix=fix, behavior_changing=None)]

    counted = injected_defects.settle_catches(repo, catches)
    unclassified = injected_defects.unclassified_runs(repo, catches)

    assert counted == {}
    assert unclassified == {IMPLEMENT_RUN: 1}


def test_should_list_it_unclassified_final_and_never_counted_if_a_pre_merge_catch_has_no_fix_in_the_pr_no_proposed_change_and_no_cited_lines(
        tmp_path):
    repo = make_repo(tmp_path / "repo")
    retry = numbered("retry", 1, 80)
    commit_file(repo, "src/retry-policy.ts", retry, "retry policy",
                IMPLEMENT_RUN)
    merged_at = datetime(2026, 11, 3, 18, 2, 11, tzinfo=timezone.utc)
    fragile = injected_defects.Catch(
        fix=None, behavior_changing=None,
        caught_at="2026-11-03T17:30:00Z")
    steered = injected_defects.Catch(
        fix=None, behavior_changing=True,
        caught_at="2026-11-03T17:31:00Z")
    cited = injected_defects.Catch(
        fix=None, behavior_changing=None, cited_lines=(57, 57),
        caught_at="2026-11-03T17:32:00Z")
    after_merge = injected_defects.Catch(
        fix=None, behavior_changing=None,
        caught_at="2026-11-03T18:05:00Z")
    catches = [fragile, steered, cited, after_merge]

    listed = injected_defects.unclassified_catches(
        catches, merged_at=merged_at)
    counted = injected_defects.settle_catches(
        repo, catches, merged_at=merged_at)

    assert listed == [fragile]
    assert counted == {}


def test_should_charge_each_defect_once_when_the_capture_runs_twice_over_the_same_merged_pr(
        tmp_path):
    repo = make_repo(tmp_path / "repo")
    invoice = numbered("invoice", 1, 260)
    commit_file(repo, "src/invoice-sync.ts", invoice, "invoice sync",
                IMPLEMENT_RUN)
    fixed = invoice.copy()
    fixed[213] = "invoice line 214 fixed;"
    fix = commit_file(repo, "src/invoice-sync.ts", fixed,
                      "fix the invoice sync")
    catches = [injected_defects.Catch(fix=fix, behavior_changing=True)]
    counts_path = tmp_path / "review-counts.json"

    for _ in range(2):
        defect_blame.record_defects(
            counts_path, injected_defects.settle_catches(repo, catches))

    counts = review_runs.learning_store().read_counts(counts_path)
    assert counts == {IMPLEMENT_RUN.run_id: {"injected_defects": 1}}


def test_should_append_a_ci_failure_s_learning_record_again_on_a_second_capture_only_when_its_merge_record_was_never_written(
        tmp_path):
    repo = make_repo(tmp_path / "repo")
    invoice = numbered("invoice", 1, 260)
    commit_file(repo, "src/invoice-sync.ts", invoice, "invoice sync",
                IMPLEMENT_RUN)
    fixed = invoice.copy()
    fixed[213] = "invoice line 214 fixed;"
    fix = commit_file(repo, "src/invoice-sync.ts", fixed,
                      "fix the invoice sync")
    failure = injected_defects.CiFailure(
        words="invoice sync: total off by one cent",
        pr_url="https://github.com/example-org/shop/pull/418",
        failing_sha="3c9e1a7d5b0f4826a1c3e5d7f9b2a4c6e8d0f123",
        check_run_ids=[9418273777])
    catch = injected_defects.Catch(fix=fix, behavior_changing=True,
                                   failure=failure)
    store = review_runs.learning_store()

    def capture(learning_folder, merge_recorded):
        return injected_defects.settle_catch(
            repo, catch, learning_folder=learning_folder,
            now=SETTLED_AT, merge_recorded=merge_recorded)

    merged_folder = tmp_path / "merged"
    capture(merged_folder, merge_recorded=False)
    merged_again = capture(merged_folder, merge_recorded=True)
    crashed_folder = tmp_path / "crashed"
    capture(crashed_folder, merge_recorded=False)
    retried = capture(crashed_folder, merge_recorded=False)

    merged_records = store.read_learning_records(
        merged_folder / "2026-11-24.jsonl")
    crashed_records = store.read_learning_records(
        crashed_folder / "2026-11-24.jsonl")
    assert merged_again == {IMPLEMENT_RUN: 1}
    assert len(merged_records) == 1
    assert retried == {IMPLEMENT_RUN: 1}
    assert [record["check_run_ids"] for record in crashed_records] == [
        [9418273777], [9418273777]]


def test_should_charge_no_injected_defect_for_a_pr_comment_s_finding_that_ends_invalid_a_skipped_other_than_a_deferral_or_no_outcome_even_when_its_proposed_change_passes_the_behavior_change_test(
        tmp_path):
    repo = make_repo(tmp_path / "repo")
    retry = numbered("retry", 1, 90)
    written = commit_file(repo, "src/retry-policy.ts", retry,
                          "retry policy", IMPLEMENT_RUN)
    comment_urls = {
        line: f"https://github.com/example-org/shop/pull/5#c{line}"
        for line in (57, 64, 71, 80)}
    replies = [
        {"names": comment_urls[57], "at": 1, "outcome": "INVALID"},
        {"names": comment_urls[64], "at": 1, "outcome": "SKIPPED"},
        {"names": comment_urls[80], "at": 1, "outcome": "SKIPPED",
         "deferral": True}]

    def charges_for(line, author_kind="teammate"):
        comment = {"url": comment_urls[line], "author_kind": author_kind}
        finding = injected_defects.SkippedFinding(
            path="src/retry-policy.ts", first_line=line,
            last_line=line, behavior_changing=True)
        return injected_defects.settle_comment_finding(
            repo, comment, finding, replies, revision=written)

    teammates = sum((charges_for(line) for line in (57, 64, 71, 80)),
                    start=Counter())
    bot_skipped = charges_for(64, author_kind="bot")
    bot_without_outcome = charges_for(71, author_kind="bot")

    assert teammates == {IMPLEMENT_RUN: 1}
    assert charges_for(80) == {IMPLEMENT_RUN: 1}
    assert bot_skipped == {IMPLEMENT_RUN: 1}
    assert bot_without_outcome == {IMPLEMENT_RUN: 1}


def test_should_make_the_reads_grow_with_the_check_runs_that_ended_since_the_last_checkpoint_not_with_the_number_of_prs_and_no_session_start_wait_on_them_when_ci_failures_are_perceived():
    since = datetime(2026, 11, 24, 12, 0, tzinfo=timezone.utc)

    def reads_with(pr_count):
        paths = []

        def runner(path):
            paths.append(path)
            if "/jobs" in path:
                return 200, {"jobs": [
                    {"id": 9418273650, "conclusion": "failure"},
                    {"id": 9418273651, "conclusion": "success"}]}
            if "/actions/runs" in path:
                return 200, {"workflow_runs": [{
                    "id": 7001, "head_sha": "7d1e5c93b0a4",
                    "updated_at": "2026-11-24T12:30:00Z",
                    "pull_requests": [{"number": 418}]}]}
            raise AssertionError(
                f"read {path} for {pr_count} PRs with no ended run")

        failures = injected_defects.read_failed_check_runs(
            repo="example-org/shop", since=since, runner=runner)
        return paths, failures

    paths_with_120, failures_with_120 = reads_with(120)
    paths_with_10, failures_with_10 = reads_with(10)

    assert len(paths_with_120) == len(paths_with_10) == 2
    assert failures_with_120 == failures_with_10 == [{
        "pr_number": 418, "failing_sha": "7d1e5c93b0a4",
        "check_run_ids": [9418273650]}]


def test_should_count_a_ci_failure_that_ended_after_the_checkpoint_even_when_its_run_was_created_before_it_and_leave_out_one_that_ended_before_it():
    since = datetime(2026, 11, 24, 12, 0, tzinfo=timezone.utc)
    runs = [
        {"id": 7001, "created_at": "2026-11-24T11:00:00Z",
         "updated_at": "2026-11-24T12:30:00Z"},
        {"id": 7002, "created_at": "2026-11-24T09:00:00Z",
         "updated_at": "2026-11-24T11:30:00Z"},
        {"id": 7003, "created_at": "2026-11-24T12:10:00Z",
         "updated_at": "2026-11-24T12:20:00Z"},
    ]

    def runner(path):
        if "/jobs" in path:
            return 200, {"jobs": [
                {"id": 9418273650, "conclusion": "failure"}]}
        created_from = parse_qs(urlsplit(path).query)["created"][0]
        floor = github_reader.parse_utc_text(created_from.removeprefix(">="))
        return 200, {"workflow_runs": [
            {**run, "head_sha": "7d1e5c93b0a4",
             "pull_requests": [{"number": run["id"] - 6583}]}
            for run in runs
            if github_reader.parse_utc_text(run["created_at"]) >= floor]}

    failures = injected_defects.read_failed_check_runs(
        repo="example-org/shop", since=since, runner=runner)

    assert [failure["pr_number"] for failure in failures] == [418, 420]

#!/usr/bin/env python3
# backfill-review-measures.py - Backfill the review measures.
#
# Usage:
#   backfill-review-measures.py
#   backfill-review-measures.py --help
#
# stdin: none
# stdout: one line per source not read or problem absorbed
# exit: 0 when every source was read, 1 when one was not

import argparse
import importlib
import importlib.util
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPTS_DIR))

review_baseline = importlib.import_module("review_baseline")
review_comment_catches = importlib.import_module("review_comment_catches")
review_runs = importlib.import_module("review_runs")
review_measures_report = importlib.import_module("review_measures_report")

CAPTURE_SCRIPT_NAME = "capture-review-measures.py"
BACKFILL_DAYS = 90


def load_capture_module():
    spec = importlib.util.spec_from_file_location(
        "capture_review_measures", SCRIPTS_DIR / CAPTURE_SCRIPT_NAME)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def p90_minutes(field, values):
    """The report's percentile, rounded as it rounds minutes."""
    percentile = review_measures_report._percentile(
        values, review_baseline.PERCENTILE)
    return review_measures_report._shown_value(field, percentile)


def read_every_transcript(readers, transcript_reads):
    """readers whose changed_transcripts answers every
    transcript, never only the changed ones, and records each
    answer in transcript_reads."""
    def every_transcript(since):
        paths = readers.changed_transcripts(since=None)
        transcript_reads.append(paths)
        return paths

    return readers._replace(changed_transcripts=every_transcript)


def read_recent_merges(readers, now):
    """readers whose search_prs searches since the floor and
    whose is_counted_pr counts only the PRs merged on or after
    the floor's UTC date. The search's updated qualifier alone
    would let in an older merge updated recently, and an
    unmerged PR has no merge date to place in the window. Every
    found PR still takes the review runs linked to it, so a run
    on a PR still open is not lost."""
    floor = now - timedelta(days=BACKFILL_DAYS)

    def is_merged_since_floor(pr):
        return (pr["merged_at"] is not None
                and datetime.fromtimestamp(pr["merged_at"], timezone.utc).date()
                >= floor.date())

    return readers._replace(
        search_prs=lambda repo, since: readers.search_prs(repo=repo, since=floor),
        is_counted_pr=is_merged_since_floor)


def footed_review_runs(*, capture, pr, runner, known_review_ids):
    """One pr-review run per submitted review of the PR with an
    inline comment carrying the pr-review footer, skipping the
    reviews whose id is in known_review_ids. A run has no
    transcript, so it starts and ends when the review was
    submitted."""
    pull_path = f"repos/{capture.owner_and_repo_of(pr)}/pulls/{pr['number']}"
    comment_pages = capture.read_github_pages(
        runner=runner, path=f"{pull_path}/comments", params={})
    footed_review_ids = {
        str(comment["pull_request_review_id"])
        for comments in comment_pages for comment in comments
        if review_comment_catches.carries_pr_review_footer(comment)}
    runs = []
    for page in capture.read_github_pages(
            runner=runner, path=capture.pr_reviews_path(pr), params={}):
        for review in page:
            if review["submitted_at"] is None or str(review["id"]) in known_review_ids:
                continue
            if str(review["id"]) in footed_review_ids:
                moment = capture.parse_ts(review["submitted_at"])
                runs.append(review_runs.Run(
                    start=moment, end=moment, done_marker_found=True,
                    catch_end=moment, skill=capture.PR_REVIEW_SKILL,
                    review_id=str(review["id"])))
    return runs


def read_footed_review_runs(readers, runner, capture):
    """readers whose runs_for_pr also answers a pr-review run
    for each submitted review whose inline comment carries the
    footer, which the transcripts never saw."""
    def runs_with_footed_reviews(*, pr):
        runs = readers.runs_for_pr(pr=pr)
        known_review_ids = {run.review_id for run in runs}
        return runs + footed_review_runs(
            capture=capture, pr=pr, runner=runner,
            known_review_ids=known_review_ids)

    return readers._replace(runs_for_pr=runs_with_footed_reviews)


def main(*, stores=None, readers=None, repos_path=None,
         now=None, runner=None):
    """Run the capture over every transcript, then write the
    baseline when every source was read; returns the exit
    code. The keyword arguments are for tests; each defaults to
    the real store, readers, list, clock and GitHub runner."""
    capture = load_capture_module()
    stores = stores or capture.default_stores()
    now = now or datetime.now(timezone.utc)
    runner = runner or capture.gh_runner
    readers = capture.with_default_readers(
        readers or capture.default_readers(), stores.run_values_folder)
    transcript_reads = []
    exit_code = capture.main(
        [], stores=stores, repos_path=repos_path, now=now,
        readers=read_footed_review_runs(
            read_recent_merges(
                read_every_transcript(readers, transcript_reads), now),
            runner, capture))
    if exit_code == 0 and transcript_reads:
        run_values = review_runs.read_run_values(
            Path(stores.run_values_folder) / review_runs.RUN_VALUES_FILE_NAME)
        review_baseline.write_baseline(
            review_baseline.baseline_path(stores.counts_path),
            oldest_date=review_baseline.oldest_transcript_date(
                path for paths in transcript_reads for path in paths),
            skills=review_baseline.skill_baselines(
                run_values, capture.REVIEW_SKILLS, p90_minutes))
    return exit_code


if __name__ == "__main__":
    argparse.ArgumentParser(
        description="Backfill the review measures.").parse_args()
    sys.exit(main())

"""The review rounds of a PR (how many of its quality-gate runs
had at least one leg finish), and its applied quality-gate
fixes."""

import importlib
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]
                       / "improve-from-user" / "scripts"))

learning_sources = importlib.import_module("learning_sources")
review_comment_catches = importlib.import_module("review_comment_catches")
QUALITY_GATE_SKILL = importlib.import_module(
    "review_transcript_runs").QUALITY_GATE_SKILL


def is_finished_leg_of(gate_run, run):
    """True when run is another skill's run whose done marker
    sits inside the quality-gate run's time span. A run that
    crashed before its marker has done_marker_found False."""
    return (
        run.skill != QUALITY_GATE_SKILL
        and run.done_marker_found
        and gate_run.start is not None and gate_run.end is not None
        and run.start is not None and run.end is not None
        and gate_run.start <= run.start and run.end <= gate_run.end)


def count_applied_fixes(records, commit_shas):
    """The number of APPLIED outcome records written by a
    quality-gate run whose fix commit is among commit_shas.

    commit_shas is None when the PR's commit list could not be
    read; the count is then None, so a caller leaves it out and
    never stores a 0."""
    if commit_shas is None:
        return None
    sha_set = set(commit_shas)
    return sum(
        1 for record in records
        if record.get("written_by") == QUALITY_GATE_SKILL
        and record.get("outcome") == review_comment_catches.APPLIED_OUTCOME
        and record.get("sha") in sha_set)


def outcome_records_reader(learning_folder):
    """A reader taking (pr) and returning the outcome records
    the learning folder's day files hold for that PR, or None
    when the folder is missing, so the PR's applied fixes stay
    unavailable rather than 0."""
    records_by_pr_key = {}

    def read_store_once():
        """Group the store's records by PR key on the first
        call, so N PRs read each day file once."""
        if records_by_pr_key:
            return
        for day_file in sorted(Path(learning_folder).glob("*.jsonl")):
            for record in learning_sources.read_day_file(day_file)[0]:
                records_by_pr_key.setdefault(
                    learning_sources.pr_of(record), []).append(record)

    def outcome_records_for_pr(*, pr):
        if learning_folder is None or not Path(learning_folder).is_dir():
            return None
        read_store_once()
        return [
            record
            for record in records_by_pr_key.get(
                learning_sources.pr_key(pr["url"]), [])
            if learning_sources.same_pr(
                learning_sources.pr_reference(record), pr["url"])]
    return outcome_records_for_pr


def count_review_rounds(runs):
    """The number of quality-gate runs in runs with at least one
    finished leg."""
    gate_runs = [run for run in runs if run.skill == QUALITY_GATE_SKILL]
    return sum(
        1 for gate_run in gate_runs
        if any(is_finished_leg_of(gate_run, run) for run in runs))

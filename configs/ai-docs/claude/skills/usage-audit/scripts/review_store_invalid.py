"""Invalid suggestions per review skill and PR, read from the
learning store's address-skill outcome records.

An address skill writes one outcome record per finding. A record
whose outcome is INVALID and whose raised_by names an AI review
skill is one invalid suggestion of that skill. The records name
the skill in raised_by and the outcome in outcome, so each is
turned into the finding shape count_invalid_suggestions reads.
"""

import importlib
import sys
from pathlib import Path

LEARNING_SCRIPTS = (Path(__file__).resolve().parents[2]
                    / "improve-from-user" / "scripts")
sys.path.insert(0, str(LEARNING_SCRIPTS))

learning_sources = importlib.import_module("learning_sources")
learning_store = importlib.import_module("learning_store")
review_comment_catches = importlib.import_module("review_comment_catches")


def as_finding(record):
    """The record in the finding shape count_invalid_suggestions
    reads: an AI finding of the skill that raised it."""
    return {
        "author_kind": review_comment_catches.AI_AUTHOR_KIND,
        "body": "",
        "run_skill": record["raised_by"],
        "finding_outcome": record.get("outcome"),
    }


def _ai_review_findings(records):
    """One finding per (skill, finding_id): a finding's later
    records (change landed, landing date) repeat its outcome. A
    record with no finding_id counts alone."""
    findings = {}
    for position, record in enumerate(records):
        if record.get("raised_by") not in learning_store.REVIEW_SKILLS:
            continue
        key = (record["raised_by"],
               record.get("finding_id") or f"record-{position}")
        findings.setdefault(key, as_finding(record))
    return list(findings.values())


def read_invalid_by_pr(learning_folder):
    """{PR key: {review skill: invalid suggestions}} over the
    store's day files, for each PR that has any outcome record
    (its dict is empty when none of them is an invalid AI
    suggestion). None when there is no learning folder, so the
    caller reports the count as unavailable, never as 0."""
    if learning_folder is None or not Path(learning_folder).is_dir():
        return None
    records_by_pr = {}
    for day_file in sorted(Path(learning_folder).glob("*.jsonl")):
        records, _, _ = learning_sources.read_day_file(day_file)
        for record in records:
            pr = learning_sources.pr_of(record)
            if pr is not None:
                records_by_pr.setdefault(pr, []).append(record)
    return {
        pr: review_comment_catches.count_invalid_suggestions(
            _ai_review_findings(records))
        for pr, records in records_by_pr.items()}


def invalid_for_pr(invalid_by_pr, pr_url):
    """The {skill: count} of the PR at pr_url, or None when the
    store was not read or holds no record of that PR."""
    if invalid_by_pr is None or pr_url is None:
        return None
    return invalid_by_pr.get(learning_sources.pr_key(pr_url))

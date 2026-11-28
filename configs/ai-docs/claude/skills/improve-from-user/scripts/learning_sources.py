"""The learnings the learning store holds, each on the AI side
or the human side.

list_learnings reads the day files through learning_store and
keeps each record the queue rule turns into a learning. This
module owns the rule; the store owns the file format.
"""

from pathlib import Path

import learning_store

SOURCE_AI = "AI"
SOURCE_HUMAN = "human"
OUTCOME_APPLIED = "APPLIED"
OUTCOME_INVALID = "INVALID"
DEVELOPER = "developer"

# An AI-reviewer finding with no developer note teaches only
# at these severities; a Nit needs a note to teach.
UNNOTED_SEVERITIES = ("Important", "Recommended")


def has_developer_note(record):
    """True when the record holds a developer note with at
    least one visible character."""
    note = record.get("developer_note")
    return isinstance(note, str) and bool(note.strip())


def is_ai_reviewer_finding(record):
    return record.get("raised_by") in learning_store.REVIEW_SKILLS


def is_teammate_comment(record):
    """True when the record was raised by a person other than
    the developer, such as a teammate's PR comment."""
    raised_by = record.get("raised_by")
    return (bool(raised_by) and raised_by != DEVELOPER
            and not is_ai_reviewer_finding(record))


def is_queued_ai_finding(record):
    """True for an unnoted AI-reviewer finding that was applied
    at a teaching severity, or that the judge ruled invalid
    (a lesson on the reviewer's precision)."""
    if not is_ai_reviewer_finding(record):
        return False
    outcome = record.get("outcome")
    is_applied_at_teaching_severity = (
        outcome == OUTCOME_APPLIED
        and record.get("severity") in UNNOTED_SEVERITIES)
    return is_applied_at_teaching_severity or outcome == OUTCOME_INVALID


def learning_source(record):
    """SOURCE_HUMAN for a record carrying a developer note or
    an addressed teammate comment, SOURCE_AI for an unnoted
    AI-reviewer finding the queue rule keeps, and None for a
    record with no learning."""
    if has_developer_note(record):
        return SOURCE_HUMAN
    if is_teammate_comment(record) and record.get("outcome") == OUTCOME_APPLIED:
        return SOURCE_HUMAN
    return SOURCE_AI if is_queued_ai_finding(record) else None


def to_learning(record, source):
    return {
        "finding_id": record.get("finding_id"),
        "source": source,
        "severity": record.get("severity"),
        "severity_source": record.get("severity_source"),
        "outcome": record.get("outcome"),
        "note": record.get("developer_note"),
        "evidence": record.get("evidence"),
        "raised_by": record.get("raised_by"),
        "pr": record.get("pr"),
        "captured_at": record.get("captured_at"),
    }


def list_learnings(folder, *, pr=None):
    """The learnings in the store's day files, oldest day
    first. With pr, only those of records written for that
    PR."""
    learnings = []
    for day_file in sorted(Path(folder).glob("*.jsonl")):
        for record in learning_store.read_learning_records(day_file):
            source = learning_source(record)
            if source and (pr is None or record.get("pr") == pr):
                learnings.append(to_learning(record, source))
    return learnings

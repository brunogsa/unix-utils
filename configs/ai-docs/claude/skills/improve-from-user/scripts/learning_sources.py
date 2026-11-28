"""The learnings the learning store holds, each on the AI side
or the human side.

list_learnings reads the day files through learning_store and
keeps each record the queue rule turns into a learning. This
module owns the rule; the store owns the file format.
"""

import re
from pathlib import Path

import learning_store

SOURCE_AI = "AI"
SOURCE_HUMAN = "human"
SOURCE_CI = "CI"
OUTCOME_APPLIED = "APPLIED"
OUTCOME_INVALID = "INVALID"
OUTCOME_SKIPPED = "SKIPPED"
DEVELOPER = "developer"
BOT_LOGIN_SUFFIX = "[bot]"
TARGET_JUDGE = "judge"
TARGET_PRIMARY_REVIEWER = "primary reviewer"
KIND_UNPLANNED_TEST = "unplanned_test"

# The address skills write a deferral as SKIPPED with a reason
# that opens with this prefix.
DEFERRED_REASON_PREFIX = "deferred:"

# quality-gate writes this count into the finding id when a
# finding came from a leg that ran several times.
AGREEMENT_PATTERN = re.compile(r"found by (\d+) of (\d+) runs")

# Zero-width characters that show nothing, so a note made only
# of them and spaces reads as empty.
INVISIBLE_CHARACTERS = {ord(each): None for each in "​‌‍⁠﻿"}

# An AI-reviewer finding with no developer note teaches only
# at these severities; a Nit needs a note to teach.
UNNOTED_SEVERITIES = ("Important", "Recommended")


def has_developer_note(record):
    """True when the record holds a developer note with at
    least one visible character; a zero-width space is not one,
    though str.strip() keeps it."""
    note = record.get("developer_note")
    return isinstance(note, str) and bool(
        note.translate(INVISIBLE_CHARACTERS).strip())


def is_ai_reviewer_finding(record):
    raised_by = record.get("raised_by")
    return (raised_by in learning_store.REVIEW_SKILLS
            or is_bot_login(raised_by))


def is_bot_login(login):
    """True for a GitHub App login, which GitHub ends with
    '[bot]'. An AI review bot posting under a person's own
    account has an ordinary login and reads as that person."""
    return isinstance(login, str) and login.endswith(BOT_LOGIN_SUFFIX)


def is_teammate_comment(record):
    """True when the record was raised by a person other than
    the developer, such as a teammate's PR comment."""
    raised_by = record.get("raised_by")
    return (bool(raised_by) and raised_by != DEVELOPER
            and not is_ai_reviewer_finding(record))


def is_unplanned_test(record):
    """True for the record test-sdd or implement writes for a
    test the plan did not list. It needs no severity or note:
    the test itself shows what the spec and plan missed."""
    return record.get("kind") == KIND_UNPLANNED_TEST


def is_escaped_comment(record):
    """True for the record the capture writes for a teammate's
    comment that escaped the review: the comment's words and
    the proof key of the thread it came from."""
    return "proof_key" in record and "comment" in record


def is_ci_failure(record):
    """True for the record written when a behavior-changing CI
    failure is charged to an agent-written commit; it names the
    failed check runs."""
    return "check_run_ids" in record


def pr_of(record):
    """The PR a record was written for: an outcome record's
    `pr`, or the `pr_url` of a capture or CI-failure record."""
    return record.get("pr") or record.get("pr_url")


def note_of(record):
    """The words that carry the lesson: the developer's note,
    else the escaped comment, else the CI failure's content."""
    return (record.get("developer_note") or record.get("comment")
            or record.get("failure"))


def is_deferral(record):
    """True when the finding ended SKIPPED with a reason that
    opens with 'deferred:', whoever decided it."""
    reason = record.get("reason")
    return (record.get("outcome") == OUTCOME_SKIPPED
            and isinstance(reason, str)
            and reason.startswith(DEFERRED_REASON_PREFIX))


def is_queued_ai_finding(record):
    """True for an unnoted AI-reviewer finding that was applied
    or deferred at a teaching severity, or that the judge ruled
    invalid (a lesson on the reviewer's precision), or that the
    developer overruled the judge on (a lesson for the judge,
    at any severity)."""
    if not is_ai_reviewer_finding(record):
        return False
    if record.get("overruled"):
        return True
    outcome = record.get("outcome")
    yields_applied_learning = (
        (outcome == OUTCOME_APPLIED or is_deferral(record))
        and record.get("severity") in UNNOTED_SEVERITIES)
    return yields_applied_learning or outcome == OUTCOME_INVALID


def learning_source(record):
    """SOURCE_HUMAN for a record carrying a developer note or
    an addressed teammate comment, SOURCE_AI for an unnoted
    AI-reviewer finding the queue rule keeps, and None for a
    record with no learning. A CI-failure record is SOURCE_CI
    and an escaped comment is SOURCE_HUMAN."""
    if is_ci_failure(record):
        return SOURCE_CI
    if is_escaped_comment(record):
        return SOURCE_HUMAN
    if is_unplanned_test(record):
        return SOURCE_AI
    if has_developer_note(record):
        return SOURCE_HUMAN
    if is_teammate_comment(record) and record.get("outcome") == OUTCOME_APPLIED:
        return SOURCE_HUMAN
    return SOURCE_AI if is_queued_ai_finding(record) else None


def agreement_of(record):
    """The 'found by <m> of <N> runs' count a multi-run review
    wrote into the finding id, or None for a one-run finding."""
    match = AGREEMENT_PATTERN.search(record.get("finding_id") or "")
    return match.group(0) if match else None


def is_low_agreement(agreement):
    """True when only one of several runs found it."""
    match = AGREEMENT_PATTERN.search(agreement) if agreement else None
    if match is None:
        return False
    found, runs = match.groups()
    return found == "1" and runs != "1"


def aimed_at(record, source, agreement):
    """Who the learning teaches: the judge when the developer
    overruled its ruling, the primary reviewer when one of
    several runs alone found an AI-source finding, else None."""
    if record.get("overruled"):
        return [TARGET_JUDGE]
    if is_unplanned_test(record):
        return record.get("target_phases")
    if source == SOURCE_AI and is_low_agreement(agreement):
        return [TARGET_PRIMARY_REVIEWER]
    return None


def to_learning(record, source):
    agreement = agreement_of(record)
    learning = {
        "agreement": agreement,
        "aimed_at": aimed_at(record, source, agreement),
        "finding_id": record.get("finding_id"),
        "source": source,
        "severity": record.get("severity"),
        "severity_source": record.get("severity_source"),
        "outcome": record.get("outcome"),
        "learning_outcome": record.get("learning_outcome"),
        "note": note_of(record),
        "evidence": record.get("evidence"),
        "raised_by": record.get("raised_by"),
        "pr": pr_of(record),
        "proof_key": record.get("proof_key"),
        "catch_position": record.get("catch_position"),
        "captured_at": record.get("captured_at"),
    }
    if is_unplanned_test(record):
        learning["test_path"] = record.get("test_path")
        learning["test_title"] = record.get("test_title")
    return learning


def list_learnings(folder, *, pr=None):
    """The learnings in the store's day files, oldest day
    first. With pr, only those of records written for that
    PR."""
    learnings = []
    for day_file in sorted(Path(folder).glob("*.jsonl")):
        for record in learning_store.read_learning_records(day_file):
            source = learning_source(record)
            if source and (pr is None or pr_of(record) == pr):
                learnings.append(to_learning(record, source))
    return learnings

"""The learnings the learning store holds, each on the AI side
or the human side.

list_learnings reads the day files and keeps each record the
queue rule turns into a learning, naming each line it cannot
read instead of raising. This module owns the rule; the store
owns the file format.
"""

import json
import re
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "scripts"))

import learning_store

SOURCE_AI = "AI"
SOURCE_HUMAN = "human"
SOURCE_CI = "CI"
OUTCOME_APPLIED = "APPLIED"
OUTCOME_INVALID = "INVALID"
OUTCOME_SKIPPED = "SKIPPED"
LEARNING_OUTCOME_LANDED = "change landed"
DEVELOPER = "developer"
BOT_LOGIN_SUFFIX = "[bot]"
TARGET_JUDGE = "judge"
TARGET_PRIMARY_REVIEWER = "primary reviewer"
KIND_UNPLANNED_TEST = "unplanned_test"
KIND_CLAIM = "claim"

# The address skills write a deferral as SKIPPED with a reason
# that opens with this prefix.
DEFERRED_REASON_PREFIX = "deferred:"

# quality-gate writes this count into the finding id when a
# finding came from a leg that ran several times.
AGREEMENT_PATTERN = re.compile(r"found by (\d+) of (\d+) runs")

# A record names the finding it was written for by one of these.
FINDING_IDENTITY_KEYS = (
    "finding_id", "proof_key", "check_run_ids", "test_path")

# Fields a record may carry that a learning passes on as they
# are; None for a record written before they existed.
CARRIED_RECORD_FIELDS = (
    "landed_at", "pre_existing", "feedback_text", "session_id",
    "repo", "branch", "original_finding", "answer", "reviewed_commit",
    "review_id", "comment_id", "resolution", "decided_by", "finding_author_kind")

# Zero-width characters that show nothing, so a note made only
# of them and spaces reads as empty.
INVISIBLE_CHARACTERS = {ord(each): None for each in "​‌‍⁠﻿"}

# An AI-reviewer finding with no developer note teaches only
# at these severities (compared in lowercase, since some
# writers store the severity in another letter case); a Nit
# needs a note to teach.
UNNOTED_SEVERITIES = ("important", "recommended")

# Historical records carry only the finding raiser's review
# skill name, including names since renamed
# (docs-and-logging-review is now docs-review).
LEGACY_AI_REVIEWERS = frozenset({
    "correctness-review", "security-review", "testing-review",
    "docs-review", "docs-and-logging-review", "agents-md-review", "proof-review",
    "refactor-check", "sdd-test-review", "compare-plan-and-tests", "scout-review",
})


def has_developer_note(record):
    """True when the record holds a developer note with at
    least one visible character; a zero-width space is not one,
    though str.strip() keeps it."""
    note = record.get("developer_note")
    return isinstance(note, str) and bool(
        note.translate(INVISIBLE_CHARACTERS).strip())


def is_ai_reviewer_finding(record):
    raised_by = record.get("raised_by")
    if record.get("finding_author_kind") == "human":
        return False
    return (record.get("finding_author_kind") == "ai"
            or raised_by in learning_store.REVIEW_SKILLS
            or raised_by in LEGACY_AI_REVIEWERS or is_bot_login(raised_by))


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


PR_URL_NUMBER = re.compile(r"/pull/(\d+)")


def pr_key(reference):
    """One key for a PR named by its number or its URL: the PR
    number, so an outcome record's `pr` and a capture record's
    `pr_url` for the same PR agree. A reference that names no
    number is kept as it is. The key drops the repository, since
    an outcome record's number carries none."""
    if isinstance(reference, str):
        found = PR_URL_NUMBER.search(reference)
        if found:
            return int(found.group(1))
        if reference.isdigit():
            return int(reference)
    return reference


PR_URL_REPO = re.compile(r"github\.com/([^/\s]+/[^/\s]+)/pull/\d+")


def repo_of_pr_url(reference):
    """The lowercase owner/repo a PR URL names; None for a bare
    number or any reference with no URL."""
    found = PR_URL_REPO.search(reference) if isinstance(
        reference, str) else None
    return found.group(1).lower() if found else None


def same_pr(first, second):
    """True when two PR references name one PR: the same number,
    and the same owner/repo when both are URLs. A bare number
    names no repo, so it matches that number in any repo."""
    if pr_key(first) != pr_key(second):
        return False
    first_repo, second_repo = repo_of_pr_url(first), repo_of_pr_url(second)
    return not (first_repo and second_repo and first_repo != second_repo)


def group_by_same_pr(items, reference_of):
    """[(reference, items)] with one entry per PR, in the order
    each PR first appears. Items group when same_pr says they
    name one PR, so a PR named by number in one item and by URL
    in another lists once, while another repo's PR with the same
    number stays apart. A group's reference is its first URL,
    so the repo is kept when any item names it."""
    groups = []
    for item in items:
        reference = reference_of(item)
        group = next((each for each in groups
                      if same_pr(each[0], reference)), None)
        if group is None:
            groups.append([reference, [item]])
            continue
        group[1].append(item)
        if repo_of_pr_url(group[0]) is None:
            group[0] = reference
    return [tuple(group) for group in groups]


def pr_reference(record):
    """The PR as the record names it: an outcome record's `pr`,
    or the `pr_url` of a capture or CI-failure record."""
    return record.get("pr") or record.get("pr_url")


def pr_of(record):
    """The key of the PR a record was written for."""
    return pr_key(pr_reference(record))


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
    severity = record.get("severity")
    is_teaching_severity = (
        isinstance(severity, str)
        and severity.casefold() in UNNOTED_SEVERITIES)
    yields_applied_learning = (
        (outcome == OUTCOME_APPLIED or is_deferral(record))
        and is_teaching_severity)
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


def is_low_agreement(record):
    """True when only one of several runs found it."""
    match = AGREEMENT_PATTERN.search(record.get("finding_id") or "")
    return bool(match) and int(match[1]) == 1 and int(match[2]) > 1


def aimed_at(record, source):
    """Who the learning teaches: the judge when the developer
    overruled its ruling, the primary reviewer when one of
    several runs alone found an AI-source finding, else None."""
    if record.get("overruled"):
        return [TARGET_JUDGE]
    if is_unplanned_test(record):
        return record.get("target_phases")
    if source == SOURCE_AI and is_low_agreement(record):
        return [TARGET_PRIMARY_REVIEWER]
    return None


def to_learning(record, source):
    learning = {
        "agreement": agreement_of(record),
        "aimed_at": aimed_at(record, source),
        "finding_id": record.get("finding_id"),
        "source": source,
        "severity": record.get("severity"),
        "severity_source": record.get("severity_source"),
        "outcome": record.get("outcome"),
        "learning_outcome": record.get("learning_outcome"),
        "note": note_of(record),
        "evidence": record.get("evidence"),
        "raised_by": record.get("raised_by"),
        "pr": pr_reference(record),
        "proof_key": record.get("proof_key"),
        "catch_position": record.get("catch_position"),
        "captured_at": record.get("captured_at"),
    }
    learning.update(
        {field: record.get(field) for field in CARRIED_RECORD_FIELDS})
    if is_unplanned_test(record):
        learning["test_path"] = record.get("test_path")
        learning["test_title"] = record.get("test_title")
    return learning


def missing_field(record):
    """The name of the field the batch run reads that the record
    lacks or holds unreadably, or None when it is readable. Only
    an AI review finding needs a severity."""
    if not isinstance(record, dict):
        return "a JSON object"
    captured_at = record.get("captured_at")
    captured = None
    if isinstance(captured_at, str):
        try:
            captured = datetime.fromisoformat(captured_at)
        except ValueError:
            pass
    if captured is None or captured.tzinfo is None:
        return "captured_at with a UTC offset"
    if not any(key in record for key in FINDING_IDENTITY_KEYS):
        return "a finding identity"
    if is_ai_reviewer_finding(record) and not record.get("severity"):
        return "severity"
    return None


def read_json_lines(path, *, skip_blank):
    """Yield (number, value, unreadable) for each line of a
    JSONL file: the parsed value, or a {"path", "line",
    "reason"} for a line that does not parse.

    Lines are streamed and end only at a newline, so a raw
    U+2028 inside a message stays in its line. A file that
    cannot be opened or decoded raises OSError or
    UnicodeDecodeError."""
    with open(path, encoding="utf-8", newline="\n") as lines:
        for number, line in enumerate(lines, 1):
            if skip_blank and not line.strip():
                continue
            try:
                yield number, json.loads(line), None
            except json.JSONDecodeError as error:
                yield number, None, {
                    "path": str(path), "line": number,
                    "reason": f"cannot parse: {error}"}


def is_claim(record):
    """True for the record a batch run writes to hold a
    cluster's learnings while it awaits approval."""
    return isinstance(record, dict) and record.get("kind") == KIND_CLAIM


def read_day_file(day_file):
    """(records, claims, unreadable) of one day file: each
    readable record, each claim record apart from them, and a
    {"path", "line", "reason"} for each line, or the whole file,
    that cannot be read."""
    records, claims, unreadable = [], [], []
    try:
        for number, record, bad in read_json_lines(
                day_file, skip_blank=False):
            missing = None if bad or is_claim(record) \
                else missing_field(record)
            if bad:
                unreadable.append(bad)
            elif is_claim(record):
                claims.append(record)
            elif missing:
                unreadable.append({"path": str(day_file),
                                   "line": number,
                                   "reason": f"lacks {missing}"})
            else:
                records.append(record)
    except (OSError, UnicodeDecodeError) as error:
        return [], [], [{"path": str(day_file), "line": None,
                         "reason": f"cannot read: {error}"}]
    return records, claims, unreadable


def group_by(items, key_of):
    """{key_of(item): its items}, in the order each key first
    appears."""
    groups = {}
    for item in items:
        groups.setdefault(key_of(item), []).append(item)
    return groups


def read_store(folder):
    """(records, claims, unreadable) over every day file of the
    store, oldest day first."""
    records, claims, unreadable = [], [], []
    for day_file in sorted(Path(folder).glob("*.jsonl")):
        day_records, day_claims, bad = read_day_file(day_file)
        records.extend(day_records)
        claims.extend(day_claims)
        unreadable.extend(bad)
    return records, claims, unreadable


def list_learnings(folder, *, pr=None):
    """(learnings, unreadable) over the store's day files,
    oldest day first; with pr, only the learnings of records
    written for that PR. Unreadable holds a {"path", "line",
    "reason"} for each line or file that could not be read."""
    captures, unreadable = pending_review_feedback(folder)
    records, _, bad_days = read_store(folder)
    unreadable.extend(bad_days)
    recorded_ids = {r.get("finding_id") for r in records}
    records.extend(r for r in captures if r["finding_id"] not in recorded_ids)
    learnings = []
    for record in records:
        source = learning_source(record)
        if source and (
                pr is None or same_pr(pr_reference(record), pr)):
            learnings.append(to_learning(record, source))
    return learnings, unreadable


def pending_review_feedback(folder):
    """Recover the human's words even when the draft changes
    before verification."""
    records, unreadable = [], []
    for path in sorted((Path(folder) / "draft-feedback").glob("*.json")):
        try:
            receipt = json.loads(path.read_text())
            if receipt["state"] != "captured":
                continue
            required = ("finding_id", "pr", "original_finding", "feedback_text", "captured_at")
            if any(not receipt.get(field) for field in required):
                raise ValueError("incomplete draft feedback")
            record = dict(receipt, outcome="captured", resolution=None, answer=None,
                          developer_note=receipt["feedback_text"], raised_by="developer")
            records.append(record)
        except (OSError, ValueError, KeyError, TypeError) as error:
            unreadable.append({"path": str(path), "line": None, "reason": str(error)})
    return records, unreadable


def list_claims(folder):
    """The claim records over the store's day files, oldest day
    first."""
    return read_store(folder)[1]

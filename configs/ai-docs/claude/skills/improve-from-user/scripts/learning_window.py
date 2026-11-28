"""The batch window of /improve-from-user.

read_window lists the learnings the batch run may propose: those
no run has decided yet. A learning captured before the window
opens is reported apart and stays queued, since it carries no
outcome. It only reads the learning store.
"""

import json
import math
from datetime import datetime, timedelta, timezone
from pathlib import Path

import learning_dedupe
import learning_sources
import learning_store

SECONDS_PER_DAY = 86400

# A record names the finding it was written for by one of these.
FINDING_IDENTITY_KEYS = (
    "finding_id", "proof_key", "check_run_ids", "test_path")


def captured_before(learning, cutoff):
    """True when the learning names a capture time earlier than
    cutoff; a learning with no capture time never is."""
    captured_at = learning.get("captured_at")
    if not captured_at:
        return False
    return datetime.fromisoformat(captured_at) < cutoff


def missing_field(record):
    """The name of the field the batch run reads that the record
    lacks or holds unreadably, or None when it is readable. Only
    an AI review finding needs a severity."""
    if not isinstance(record, dict):
        return "a JSON object"
    captured_at = record.get("captured_at")
    try:
        captured = datetime.fromisoformat(captured_at)
    except (TypeError, ValueError):
        captured = None
    if captured is None or captured.tzinfo is None:
        return "captured_at with a UTC offset"
    if not any(key in record for key in FINDING_IDENTITY_KEYS):
        return "a finding identity"
    if learning_sources.is_ai_reviewer_finding(record) and not record.get(
            "severity"):
        return "severity"
    return None


def read_day_file(day_file):
    """(records, unreadable) of one day file: each readable
    record, and a {"path", "line", "reason"} for each line, or
    the whole file, that cannot be read."""
    records, unreadable = [], []
    try:
        for number, record, bad in read_json_lines(
                day_file, skip_blank=False):
            missing = None if bad else missing_field(record)
            if bad:
                unreadable.append(bad)
            elif missing:
                unreadable.append({"path": str(day_file),
                                   "line": number,
                                   "reason": f"lacks {missing}"})
            else:
                records.append(record)
    except (OSError, UnicodeDecodeError) as error:
        return [], [{"path": str(day_file), "line": None,
                     "reason": f"cannot read: {error}"}]
    return records, unreadable


def read_learnings(folder, *, pr=None):
    """(learnings, unreadable) over the store's day files,
    oldest day first; with pr, only the learnings of records
    written for that PR."""
    learnings, unreadable = [], []
    for day_file in sorted(Path(folder).glob("*.jsonl")):
        records, bad = read_day_file(day_file)
        unreadable.extend(bad)
        for record in records:
            source = learning_sources.learning_source(record)
            is_of_pr = pr is None or learning_sources.pr_of(record) == pr
            if source and is_of_pr:
                learnings.append(
                    learning_sources.to_learning(record, source))
    return learnings, unreadable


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


def read_transcript(path):
    """The unreadable entries of one session transcript: a
    {"path", "line", "reason"} for each line that does not
    parse, or one with no line when the file cannot be read."""
    unreadable = []
    try:
        for _, _, bad in read_json_lines(path, skip_blank=True):
            if bad:
                unreadable.append(bad)
    except (OSError, UnicodeDecodeError) as error:
        return [{"path": str(path), "line": None,
                 "reason": f"cannot read: {error}"}]
    return unreadable


def failure_text(unreadable):
    places = [f"{each['path']}:{each['line']}" if each["line"]
              else each["path"] for each in unreadable]
    return "unreadable learning sources: " + ", ".join(places)


def oldest_modified(transcripts):
    """When the oldest listed transcript was last written, or
    None when none of them can be stat-ed."""
    times = []
    for transcript in transcripts:
        try:
            times.append(Path(transcript).stat().st_mtime)
        except OSError:
            continue
    if not times:
        return None
    return datetime.fromtimestamp(min(times), timezone.utc)


def unread_span_days(*, weeks, now, transcripts):
    """Whole days of the window older than the oldest listed
    transcript, rounded up; 0 when the transcripts cover it all
    or the window has no start. When no listed transcript can
    be read, every day of the window counts as unread."""
    if weeks is None:
        return 0
    window_start = now - timedelta(weeks=weeks)
    oldest_transcript = oldest_modified(transcripts)
    if oldest_transcript is None:
        return math.ceil(
            (now - window_start).total_seconds() / SECONDS_PER_DAY)
    gap = oldest_transcript - window_start
    return max(0, math.ceil(gap.total_seconds() / SECONDS_PER_DAY))


def unread_span_failure(span_days, transcripts):
    if oldest_modified(transcripts) is None:
        return (f"no transcript was read, so all {span_days} days "
                f"of the window are unreadable")
    return (f"{span_days} days of the window are older than the "
            f"oldest transcript and unreadable")


def write_failure_text(marks):
    findings = ", ".join(
        f"{mark.get('finding_id')} ({mark.get('pr_url')})"
        for mark in marks)
    return f"capture write failed for: {findings}"


def write_failure_texts(folder):
    """The failure texts of the capture write failures: one for
    the unresolved marks, or the error naming a mark file that
    cannot be read, since its failure cannot be told apart."""
    try:
        marks = learning_store.unresolved_write_failures(folder)
    except learning_store.StoreError as error:
        return [str(error)]
    return [write_failure_text(marks)] if marks else []


def read_window(folder, *, pr=None, weeks=None, now=None,
                transcripts=()):
    """{"queued": the undecided learnings inside the window,
    "outside_window": the undecided ones captured before it,
    "complete": True when the store was read whole,
    "unreadable": the records, files or listed transcripts
    that could not be read}. A missing store is complete
    False with a "failure" text, never an empty window. An
    unreadable, cut-off or
    field-missing record is complete False too, its "failure"
    names it, and every readable learning is still listed.

    A window older than the oldest listed transcript still runs
    unclamped; completeness fails and "unread_span_days" counts
    the days. With weeks set and no listed transcript readable,
    the whole window counts as unread. A capture write that
    failed and is neither reported nor acknowledged fails
    completeness too.

    With no weeks, the window holds every learning. A learning
    that carries a "learning_outcome" was decided by an earlier
    batch run and is in neither queued list; an "outcome" from
    the address skill alone does not decide it. "not_queued"
    holds the older records a later record of the same defect
    replaced."""
    now = now or datetime.now(timezone.utc)
    if not Path(folder).is_dir():
        return {"queued": [], "outside_window": [], "complete": False,
                "failure": f"learning store {folder} is missing"}
    learnings, unreadable = read_learnings(folder, pr=pr)
    for transcript in transcripts:
        unreadable.extend(read_transcript(transcript))
    merged = learning_dedupe.merge_learnings(learnings)
    undecided = [each for each in merged["queued"]
                 if not each.get("learning_outcome")]
    window = {"queued": undecided, "outside_window": [],
              "not_queued": merged["not_queued"],
              "unreadable": unreadable}
    failures = [failure_text(unreadable)] if unreadable else []
    span_days = unread_span_days(
        weeks=weeks, now=now, transcripts=transcripts)
    if span_days:
        window["unread_span_days"] = span_days
        failures.append(unread_span_failure(span_days, transcripts))
    failures.extend(write_failure_texts(folder))
    window["complete"] = not failures
    if failures:
        window["failure"] = "; ".join(failures)
    if weeks is not None:
        cutoff = now - timedelta(weeks=weeks)
        outside = [each for each in undecided
                   if captured_before(each, cutoff)]
        window["outside_window"] = outside
        window["queued"] = [each for each in undecided
                            if each not in outside]
    return window

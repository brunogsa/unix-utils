"""The batch window of /improve-from-user.

read_window lists the learnings the batch run may propose: those
no run has decided yet. A learning captured before the window
opens is reported apart and stays queued, since it carries no
outcome. It reads the learning store and the session
transcripts, and writes nothing.
"""

from __future__ import annotations

import importlib
import json
import math
import os
import sys
import typing
from collections.abc import Iterable
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
SKILL_SCRIPTS = SCRIPT_DIR.parent if SCRIPT_DIR.name == "mutants" else SCRIPT_DIR
SHARED_ROOT = SKILL_SCRIPTS.parents[2]
sys.path.insert(0, str(SHARED_ROOT / "scripts"))
sys.path.insert(0, str(SHARED_ROOT / "lib" / "review" / "scripts"))

import github_reader
import learning_dedupe
import learning_sources
import learning_store
from codex_subagents import parse_rollout_metadata

usage_report_codex = importlib.import_module("usage_report_codex")

SECONDS_PER_DAY = 86400
CLAIM_HOURS = 24
LANDED_OUTCOME = learning_sources.LEARNING_OUTCOME_LANDED

def captured_before(learning, cutoff):
    """True when the learning names a capture time earlier than
    cutoff; a learning with no capture time never is."""
    captured_at = learning.get("captured_at")
    if not captured_at:
        return False
    return datetime.fromisoformat(captured_at) < cutoff


def split_by_window(undecided, *, weeks, now):
    """(inside, outside) of the window; with no weeks, all
    inside."""
    if weeks is None:
        return undecided, []
    cutoff = now - timedelta(weeks=weeks)
    outside = [each for each in undecided
               if captured_before(each, cutoff)]
    inside = [each for each in undecided if each not in outside]
    return inside, outside


def unreadable_transcript_lines(path):
    """The unreadable entries of one session transcript: a
    {"path", "line", "reason"} for each line that does not
    parse, or one with no line when the file cannot be read."""
    unreadable = []
    try:
        for _, _, bad in learning_sources.read_json_lines(
                path, skip_blank=True):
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


def finding_key(learning):
    """What names one learning: its finding id and proof key. An
    escape has no finding id, so its proof key tells it from the
    other escapes; a finding has no proof key."""
    proof_key = learning.get("proof_key")
    finding_id = learning.get("finding_id")
    if proof_key and learning.get("feedback_text"):
        finding_id = json.dumps([finding_id, learning["feedback_text"]])
    return (finding_id,
            tuple(proof_key) if proof_key else None)


def claim_clusters(folder, clusters, *, session_id, now):
    """Append one claim record per cluster awaiting approval,
    naming each learning's finding key and expiring 24 hours
    after now. A claim holds its learnings out of other batch
    runs until it expires; it takes no lock."""
    stamp = github_reader.utc_text(now)
    expires = now + timedelta(hours=CLAIM_HOURS)
    for cluster in clusters:
        learning_store.append_record(folder, {
            "kind": learning_sources.KIND_CLAIM,
            "finding_keys": [list(finding_key(each)) for each in cluster],
            "session_id": session_id,
            "claimed_at": stamp,
            "expires_at": github_reader.utc_text(expires),
        }, now=now)


def closed_claim_keys(learnings):
    """The (session id, finding key) pairs the batch run of that
    session decided: a record carrying a learning_outcome and
    the run's session id."""
    return {(each["session_id"], finding_key(each))
            for each in learnings
            if each.get("learning_outcome") and each.get("session_id")}


def unexpired_claimed_keys(claims, now, closed_keys):
    """The finding keys named by a claim whose expiry is after
    now, less each one the claiming run's own outcome record
    decided (closed_keys). A claim records no reader, so every
    other unexpired claim counts as another run's."""
    claimed = set()
    for claim in claims:
        if datetime.fromisoformat(claim["expires_at"]) <= now:
            continue
        for finding_id, proof_key in claim["finding_keys"]:
            key = (finding_id, tuple(proof_key) if proof_key else None)
            if (claim["session_id"], key) not in closed_keys:
                claimed.add(key)
    return claimed


def split_held(undecided, claimed_keys):
    """(held, free): the learnings whose finding key is claimed,
    and the rest."""
    held = [each for each in undecided
            if finding_key(each) in claimed_keys]
    free = [each for each in undecided if each not in held]
    return held, free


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


def normalized_text(text):
    return " ".join(text.split())


def rollout_user_texts(path):
    with open(path, encoding="utf-8") as handle:
        records = (usage_report_codex.parse_rollout_line(path, line)[1]
                   for line in handle if line.strip())
        first_record = next(records, {})
        metadata = parse_rollout_metadata(first_record)
        if first_record.get("type") != "session_meta" or metadata.thread_id is None:
            raise usage_report_codex.CodexLayoutError(path, "no session_meta id")
        return metadata.thread_id, list(user_event_texts(path, records, metadata))


def user_event_texts(path, records, metadata):
    seen_item_ids = set()
    history_start = metadata.history_start_ordinal or 1
    for index, record in enumerate(records, 2):
        if record.get("ordinal", index) < history_start or record["type"] != "event_msg":
            continue
        item_id, text = user_event_text(path, record["payload"], metadata.thread_id)
        if text is None or item_id in seen_item_ids:
            continue
        if item_id is not None:
            seen_item_ids.add(item_id)
        yield text


def user_event_text(path, payload, session_id):
    if payload.get("type") == "user_message":
        text = payload.get("message")
        if not isinstance(text, str):
            raise usage_report_codex.CodexLayoutError(path, "user_message requires text")
        return None, text
    item = payload.get("item")
    is_completed_user_message = (
        payload.get("type") == "item_completed"
        and payload.get("thread_id") == session_id
        and isinstance(item, dict)
        and item.get("type") == "UserMessage"
    )
    if is_completed_user_message:
        return completed_user_text(path, item)
    return None, None


def completed_user_text(path, item):
    item_id = item.get("id")
    content = item.get("content")
    if not isinstance(item_id, str) or not isinstance(content, list):
        raise usage_report_codex.CodexLayoutError(
            path, "completed UserMessage requires an id and content list")
    texts = []
    for part in content:
        if not isinstance(part, dict) or part.get("type") != "text":
            continue
        text = part.get("text")
        if not isinstance(text, str):
            raise usage_report_codex.CodexLayoutError(
                path, "completed UserMessage text must be a string")
        texts.append(text)
    return item_id, "\n".join(texts) or None


def codex_transcript_items(sessions_root, *, since_epoch=None):
    """The user messages of every Codex rollout under
    sessions_root, as {"transcript_path", "session_id", "text"}
    items. A missing folder holds no Codex sessions. With
    since_epoch, a rollout last written before it is skipped
    unread, since it holds no message inside the window."""
    items = []
    for path in usage_report_codex.iter_rollout_paths(sessions_root):
        if since_epoch is not None and os.path.getmtime(path) < since_epoch:
            continue
        session_id, texts = rollout_user_texts(path)
        items.extend({"transcript_path": path, "session_id": session_id,
                      "text": text} for text in texts)
    return items


def item_session_id(item):
    """The session an item belongs to: the id it carries
    (a rollout file name also holds a timestamp), else
    its transcript file's stem."""
    return item.get("session_id") or Path(item["transcript_path"]).stem


def unmatched_items(transcript_items, learnings):
    """The transcript items that restate no stored learning: an
    item is a stored learning when its session id (see
    item_session_id) is the learning's session id and its text,
    spacing normalized, equals the learning's feedback text,
    normalized alike."""
    stored = {
        (each["session_id"], normalized_text(each["feedback_text"]))
        for each in learnings
        if each.get("session_id") and each.get("feedback_text")}
    return [item for item in transcript_items
            if (item_session_id(item),
                normalized_text(item["text"])) not in stored]


def split_by_pr(learnings, pr):
    """(of that PR, of every other PR); with no pr, all are of
    it. A PR named by number or URL matches either form."""
    if pr is None:
        return learnings, []
    mine = [each for each in learnings
            if learning_sources.same_pr(each["pr"], pr)]
    return mine, [each for each in learnings if each not in mine]


def leftovers_by_pr(others):
    """The undecided learnings of other PRs, one
    {"pr": key, "learnings": [...]} per PR, so one PR named by
    its number in one record and by its URL in another lists
    once. Nothing is written, so they stay queued."""
    merged = learning_dedupe.merge_learnings(others)["queued"]
    undecided = [each for each in merged
                 if not each.get("learning_outcome")]
    groups = learning_sources.group_by_same_pr(
        undecided, lambda each: each["pr"])
    return [{"pr": learning_sources.pr_key(reference),
             "learnings": learnings}
            for reference, learnings in groups]


class _TranscriptOptions(typing.TypedDict, total=False):
    transcripts: Iterable[str | Path]
    transcript_items: Iterable[dict[str, Any]]


def read_window(folder, *, pr=None, weeks=None, now=None,
                **transcript_options: typing.Unpack[_TranscriptOptions]):
    """{"queued": the undecided learnings inside the window,
    "outside_window": the undecided ones captured before it,
    "awaiting_fix_pr": the undecided pre-existing ones, held
    apart whatever their capture time until their own fix PR
    records the same finding without the mark,
    "unmatched_transcript_items": the given transcript_items
    ({"transcript_path", "text"}) that restate no stored
    learning, whatever its state (queued, outside the window,
    awaiting its fix PR or decided); a matched item drops out,
    "held_by_another_run": the undecided learnings named by an
    unexpired claim, left queued and out of the lists above,
    "leftovers": with pr set, the undecided learnings of every
    other PR, one {"pr", "learnings"} per PR, left queued,
    "decided": the latest learnings that carry a
    learning_outcome,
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
    for argument in transcript_options:
        if argument not in _TranscriptOptions.__annotations__:
            raise TypeError(f"read_window() got an unexpected keyword argument {argument!r}")
    transcripts = transcript_options.get("transcripts", ())
    transcript_items = transcript_options.get("transcript_items", ())
    now = now or datetime.now(timezone.utc)
    if not Path(folder).is_dir():
        return {"queued": [], "outside_window": [],
                "awaiting_fix_pr": [], "decided": [],
                "held_by_another_run": [], "leftovers": [],
                "complete": False,
                "unmatched_transcript_items": list(transcript_items),
                "failure": f"learning store {folder} is missing"}
    learnings, unreadable = learning_sources.list_learnings(folder)
    learnings, others = split_by_pr(learnings, pr)
    for transcript in transcripts:
        unreadable.extend(unreadable_transcript_lines(transcript))
    merged = learning_dedupe.merge_learnings(learnings)
    undecided = [each for each in merged["queued"]
                 if not each.get("learning_outcome")]
    decided = [each for each in merged["queued"]
               if each.get("learning_outcome")]
    held, undecided = split_held(undecided, unexpired_claimed_keys(
        learning_sources.list_claims(folder), now,
        closed_claim_keys(learnings + others)))
    awaiting = [each for each in undecided if each.get("pre_existing")]
    proposable = [each for each in undecided if each not in awaiting]
    queued, outside = split_by_window(proposable, weeks=weeks, now=now)
    window: dict[str, Any] = {"queued": queued, "outside_window": outside,
              "awaiting_fix_pr": awaiting, "decided": decided,
              "held_by_another_run": held,
              "leftovers": leftovers_by_pr(others),
              "not_queued": merged["not_queued"],
              "unmatched_transcript_items": unmatched_items(
                  transcript_items, learnings + others),
              "unreadable": unreadable}
    window.update(_window_completeness(
        folder=folder, unreadable=unreadable, transcripts=transcripts,
        weeks=weeks, now=now))
    return window


def _window_completeness(*, folder, unreadable, transcripts, weeks, now):
    completeness: dict[str, bool | int | str] = {}
    failures = [failure_text(unreadable)] if unreadable else []
    span_days = unread_span_days(
        weeks=weeks, now=now, transcripts=transcripts)
    if span_days:
        completeness["unread_span_days"] = span_days
        failures.append(unread_span_failure(span_days, transcripts))
    failures.extend(write_failure_texts(folder))
    completeness["complete"] = not failures
    if failures:
        completeness["failure"] = "; ".join(failures)
    return completeness


def landed_without_date(decided):
    """The decided learnings that record a landed change but no
    landing date."""
    return [each for each in decided
            if each["learning_outcome"] == LANDED_OUTCOME
            and not each.get("landed_at")]


def completeness_counts(window):
    """The counts of what read_window listed: "queued",
    "decided", "outside_window", "awaiting_fix_pr", "leftovers",
    "held_by_another_run", "landed_without_date" and
    "unmatched_transcript_items", and "items" (the others but
    the undated count, summed, so a chat line restating a
    stored learning counts once), plus
    "complete" and "failure". A landed learning with no landing
    date fails completeness and its finding id is named in the
    failure, whatever the window's own completeness."""
    undated = landed_without_date(window.get("decided", []))
    queued = len(window["queued"])
    decided = len(window.get("decided", []))
    outside_window = len(window["outside_window"])
    awaiting_fix_pr = len(window["awaiting_fix_pr"])
    unmatched = len(window["unmatched_transcript_items"])
    held = len(window.get("held_by_another_run", []))
    leftovers = sum(len(group["learnings"])
                    for group in window.get("leftovers", []))
    counts: dict[str, object] = {
        "queued": queued,
        "decided": decided,
        "outside_window": outside_window,
        "awaiting_fix_pr": awaiting_fix_pr,
        "landed_without_date": len(undated),
        "leftovers": leftovers,
        "held_by_another_run": held,
        "unmatched_transcript_items": unmatched}
    counts["items"] = (queued + decided + outside_window
                       + awaiting_fix_pr + leftovers + held + unmatched)
    failures = [window["failure"]] if window.get("failure") else []
    if undated:
        failures.append("landed without a landing date: " + ", ".join(
            str(each.get("finding_id")) for each in undated))
    counts["complete"] = window["complete"] and not undated
    if failures:
        counts["failure"] = "; ".join(failures)
    return counts

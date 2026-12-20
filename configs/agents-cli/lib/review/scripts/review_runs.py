"""Review run bounds and minutes, read from transcripts."""

import importlib
import json
import re
import sys
from collections import namedtuple
from pathlib import Path

from usage_report_core import (
    is_human_message, iter_records, iter_text_payloads, parse_ts)

IDLE_GAP_MINUTES = 30
SECONDS_PER_MINUTE = 60
BACKGROUND_NOTICE_PREFIX = "<task-notification"
ASK_USER_QUESTION_TOOL = "AskUserQuestion"
RUN_VALUES_FILE_NAME = "run-values.json"
STORE_SCRIPTS = Path(__file__).resolve().parents[3] / "scripts"

# Run values a run carries only when its verdict file was read.
OPTIONAL_RUN_VALUES = (
    "extra_run_yield", "finding_counts", "drops",
    "catches", "mode", "changed_lines", "inner_leg")
VERDICT_RUN_VALUES = ("finding_counts", "drops")

Minutes = namedtuple("Minutes", "developer harness")
Run = namedtuple(
    "Run", "start end done_marker_found catch_end skill review_id "
    "finding_counts drops",
    defaults=(None, None, None, None, None))


def is_background_notice(content):
    """A background agent's notice: it arrives as a user record
    but is no message the developer typed."""
    return any(text.lstrip().startswith(BACKGROUND_NOTICE_PREFIX)
               for text in iter_text_payloads(content))


def records_once(paths):
    """The records of a transcript path or a list of them, each
    uuid read once.

    A resumed or forked session copies its parent's records,
    uuid and all, into its own file. A record with no uuid is
    always kept."""
    if isinstance(paths, (str, Path)):
        paths = [paths]
    seen_uuids = set()
    for path in paths:
        for record in iter_records(path):
            uuid = record.get("uuid")
            if uuid in seen_uuids:
                continue
            if uuid is not None:
                seen_uuids.add(uuid)
            yield record


def tool_block_ids(content, block_type, id_key, tool_name=None):
    """The ids of the content blocks of one type, for one tool
    name when given."""
    if not isinstance(content, list):
        return []
    return [block[id_key] for block in content
            if isinstance(block, dict) and block.get("type") == block_type
            and (tool_name is None or block.get("name") == tool_name)]


def turn_gaps(path, start, end):
    """Seconds from each turn end to the developer's next typed
    message, for messages typed inside [start, end].

    An AskUserQuestion wait counts the same way: from the
    question's tool call to the tool result carrying the answer.

    A subagent's entries (isSidechain) are no turn of the
    developer's conversation, and a transcript writes them out
    of time order, so they are skipped."""
    gaps = []
    last_turn_end = None
    asked_at = {}
    for record in records_once(path):
        epoch = conversation_epoch(record, start, end)
        if epoch is None:
            continue
        content = (record.get("message") or {}).get("content")
        if record.get("type") == "assistant":
            last_turn_end = epoch
            asked_at.update(question_calls(content, epoch))
        elif record.get("type") != "user":
            continue
        elif is_human_message(record, content):
            if last_turn_end is not None:
                gaps.append(epoch - last_turn_end)
            last_turn_end = None
        else:
            gaps.extend(answered_waits(content, epoch, asked_at))
    return gaps


def conversation_epoch(record, start, end):
    """The record's time when it belongs to the developer's
    conversation inside [start, end], else None."""
    if record.get("isSidechain"):
        return None
    epoch = parse_ts(record.get("timestamp"))
    if epoch is None or not start <= epoch <= end:
        return None
    content = (record.get("message") or {}).get("content")
    return None if is_background_notice(content) else epoch


def question_calls(content, epoch):
    """The AskUserQuestion tool calls of an assistant record,
    each id mapped to the time it was asked."""
    return {question_id: epoch for question_id in tool_block_ids(
        content, "tool_use", "id", ASK_USER_QUESTION_TOOL)}


def answered_waits(content, epoch, asked_at):
    """Seconds each question in this tool-result record waited,
    forgetting the questions it answers."""
    return [epoch - asked_at.pop(answered_id)
            for answered_id in tool_block_ids(
                content, "tool_result", "tool_use_id")
            if answered_id in asked_at]


def run_minutes(path, start, end):
    """Developer minutes: the gaps of 30 minutes or less.

    Harness minutes: the run's length minus every gap, idle
    ones too."""
    gaps = turn_gaps(path, start, end)
    idle_limit = IDLE_GAP_MINUTES * SECONDS_PER_MINUTE
    developer_seconds = sum(gap for gap in gaps if gap <= idle_limit)
    harness_seconds = (end - start) - sum(gaps)
    return Minutes(
        developer_seconds / SECONDS_PER_MINUTE,
        harness_seconds / SECONDS_PER_MINUTE)


def done_marker_pattern(skill):
    """The done marker line of a skill: its name, then the
    optional keys run=, scope= and review= in that order.

    pr-review prints review=<id>, so a review whose every
    finding the developer deleted is still recognised."""
    return re.compile(
        rf"^<!-- claude-done: {re.escape(skill)}"
        r"( run=\S+)?( scope=\S+)?( review=\S+)? -->$",
        re.MULTILINE)


def dated_record_texts(path):
    """The time and text payloads of each transcript record that
    carries a timestamp.

    A record with no timestamp, such as a stored copy of an API
    request replaying earlier text, can bound no run, so it is
    skipped."""
    for record in iter_records(path):
        epoch = parse_ts(record.get("timestamp"))
        if epoch is not None:
            content = (record.get("message") or {}).get("content")
            yield epoch, list(iter_text_payloads(content))


def first_marker_match(texts, marker):
    """The first done-marker match among texts, else None."""
    return next((match for text in texts
                 if (match := marker.search(text))), None)


def find_runs(path, skill, submitted_at=None):
    """Every run of skill in a transcript, in start order: a run
    starts at the record that invokes it and ends at the next
    record carrying its done marker. A run with no marker yet
    comes last.

    Minutes stop at that end. Catches stop at catch_end: the
    time the review was submitted when given, else the end."""
    marker = done_marker_pattern(skill)
    runs = []
    start = None
    for epoch, texts in dated_record_texts(path):
        if start is None:
            if any(f"/{skill}" in text for text in texts):
                start = epoch
        elif match := first_marker_match(texts, marker):
            catch_end = epoch if submitted_at is None else submitted_at
            review_key = match.group(3)
            review_id = review_key.split("=", 1)[1] if review_key else None
            runs.append(Run(start, epoch, True, catch_end, skill, review_id))
            start = None
    if start is not None:
        runs.append(Run(start, None, False, None, skill))
    return runs


def find_run(path, skill, submitted_at=None):
    """The first run of skill in a transcript; a Run with no
    start when the skill never ran."""
    runs = find_runs(path, skill, submitted_at)
    return runs[0] if runs else Run(None, None, False, None, skill)


sys.path.insert(0, str(STORE_SCRIPTS))
learning_store_module = importlib.import_module("learning_store")


def learning_store():
    return learning_store_module


def read_run_values(path):
    text = learning_store().read_text_or_empty(path)
    return json.loads(text) if text else {}


def run_money_value(transcript, start, end):
    """The run's own money, as a values dict.

    The money reader prices messages in [start, end), so the
    end moves one second on to take in the run's last message.
    A span with no priced message saves nothing, so the report
    reads "unavailable" and never a 0."""
    group_runs = importlib.import_module("group_runs")
    money = group_runs.transcript_money(transcript, start, end + 1)
    return {"money_usd": money} if money > 0 else {}


def capture_run_values(folder, pr_url, runs):
    """Save the end and minutes of each run with a readable
    transcript.

    A run ends at its done marker once the transcript carries
    it, else at the judged end the caller passes, saved with
    no_done_marker set.

    A run whose transcript is gone keeps its saved values."""
    path = Path(folder) / RUN_VALUES_FILE_NAME
    saved = read_run_values(path)
    pr_runs = saved.setdefault(pr_url, {})
    for run in runs:
        transcript = Path(run["transcript"])
        if not transcript.exists():
            continue
        transcript_runs = find_runs(transcript, run["skill"])
        marked_run = next(
            (found for found in transcript_runs if found.start == run["start"]),
            Run(None, None, False, None, run["skill"]))
        end = marked_run.end if marked_run.done_marker_found else run["end"]
        minutes = run_minutes(transcript, run["start"], end)
        old_key = f"{transcript.name}:{run['skill']}"
        run_key = f"{old_key}:{run['start']}"

        # Values an earlier capture saved under the old key
        # belong to the transcript's first run; move them.
        is_first_run = bool(transcript_runs) and transcript_runs[0].start == run["start"]
        old_values = pr_runs.pop(old_key, None) if is_first_run else None
        previous = pr_runs.get(run_key) or old_values or {}

        # A verdict file deleted after an earlier capture read
        # it leaves this run with no counts, and an extra-run
        # yield left out as unreadable; keep the saved ones.
        kept = {name: value for name, value in previous.items()
                if name in VERDICT_RUN_VALUES}
        saved_yield = previous.get("extra_run_yield")
        new_yield = run.get("extra_run_yield") or {}
        if saved_yield and not saved_yield.get("left_out") and new_yield.get("left_out"):
            run = {**run, "extra_run_yield": saved_yield}
        pr_runs[run_key] = {
            **kept,
            "skill": run["skill"],
            "start": run["start"],
            "end": end,
            "review_id": marked_run.review_id,
            "no_done_marker": not marked_run.done_marker_found,
            "developer_minutes": minutes.developer,
            "harness_minutes": minutes.harness,
            **run_money_value(transcript, run["start"], end),
            **{name: run[name] for name in OPTIONAL_RUN_VALUES if name in run},
        }
    text = json.dumps(saved, sort_keys=True) + "\n"
    learning_store().replace_whole_file(path, text)


def pr_record(folder, pr_url):
    """The saved run values of a PR, one entry per run."""
    saved = read_run_values(Path(folder) / RUN_VALUES_FILE_NAME)
    return list(saved.get(pr_url, {}).values())

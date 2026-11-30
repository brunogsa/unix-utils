"""The two passes of the intent step: the first writes the PR
text, the tickets and the stack parents' tickets; the second
writes the Linear project and Jira epic of those tickets."""

import json
import sys
import time
from functools import partial
from pathlib import Path

from issue_context.fetchers import LOG_PREFIX, TRACKER_LINEAR
from issue_context.intent_fetch import (
    FetchTarget,
    RecordedFetch,
    epic_file,
    fetch_ticket,
    jira_epic_key,
    merge_refs,
    project_file,
    run_phase,
)
from issue_context.intent_files import (
    FETCHED_TICKETS_FILE,
    pr_markdown,
    read_failed_sources,
    read_fetched_tickets,
    replace_failed_sources,
    write_broken_refs,
    write_intent_file,
)

ROLE_LINKED_TICKET = "linked ticket"
ROLE_STACK_PARENT = "stack parent"
ROLE_FOLLOW_UP = "follow-up"


def run_intent_step(
    intent_dir, manifest, timeout_seconds, deadline_seconds,
    commentable_lines=None,
):
    """Write the PR's intent sources as .md files there.

    Every ticket is fetched on one pool, then every project and
    epic on another. A ref the PR itself links that no tracker
    knows also gets a broken-refs.md finding.

    Returns the failures it tolerated: a stack-parent ticket
    whose fetch failed. Any other failure raises
    IntentFetchError, and every failure lands in
    failed-sources.json first."""
    failures = []
    deadline_at = time.monotonic() + deadline_seconds
    try:
        broken_keys = _fetch_sources(
            intent_dir, manifest, timeout_seconds, deadline_at, failures
        )
    finally:
        replace_failed_sources(intent_dir, failures)
    write_broken_refs(intent_dir, broken_keys, commentable_lines)
    return failures


def _fetch_sources(
    intent_dir, manifest, timeout_seconds, deadline_at, failures
):
    """Save the PR text and tickets; return the linked keys no
    tracker knows."""
    write_intent_file(
        intent_dir, "pr.md", pr_markdown(manifest["pr"], "PR title")
    )
    tickets = [tuple(t) for t in manifest.get("tickets", [])]
    for number, parent in enumerate(manifest.get("parents", []), start=1):
        write_intent_file(
            intent_dir, f"parent-{number}.md",
            pr_markdown(parent, "Parent PR title"),
        )
        tickets += [tuple(t) for t in parent.get("tickets", [])]
    linked_keys = {key for _, key in merge_refs(manifest.get("tickets", []))}
    ticket_jobs = {
        key: RecordedFetch(
            partial(fetch_ticket, tracker, key, timeout_seconds),
            FetchTarget(
                ROLE_LINKED_TICKET if key in linked_keys
                else ROLE_STACK_PARENT,
                key,
            ),
            failures, key not in linked_keys,
        )
        for tracker, key in merge_refs(tickets)
    }
    broken_keys = []
    trackers_by_key = {}
    for key, fetched in run_phase(ticket_jobs, deadline_at).items():
        if fetched is None:
            continue
        snippet, resolved = fetched
        if snippet is None:
            print(f"{LOG_PREFIX} {key} not found, no intent file",
                  file=sys.stderr)
            if key in linked_keys:
                broken_keys.append(key)
            continue
        write_intent_file(intent_dir, f"ticket-{key}.md", snippet)
        trackers_by_key[key] = resolved
    write_intent_file(
        intent_dir, FETCHED_TICKETS_FILE, json.dumps(trackers_by_key)
    )
    return broken_keys


def run_follow_ups_step(intent_dir, timeout_seconds, deadline_seconds):
    """Write the Linear project and Jira epic of each ticket.

    Reads the tickets the first pass saved in intent_dir. Any
    failure raises IntentFetchError, after it is appended to
    failed-sources.json with the role follow-up."""
    deadline_at = time.monotonic() + deadline_seconds
    trackers_by_key = read_fetched_tickets(intent_dir)
    failures = read_failed_sources(intent_dir)
    jobs = {}
    for key, tracker in trackers_by_key.items():
        if tracker == TRACKER_LINEAR:
            label = f"project of {key}"
            job = partial(project_file, key, timeout_seconds)
        else:
            snippet = (Path(intent_dir) / f"ticket-{key}.md").read_text(
                encoding="utf-8"
            )
            epic_key = jira_epic_key(snippet)
            if epic_key is None:
                continue
            label = f"epic {epic_key}"
            job = partial(epic_file, epic_key, timeout_seconds)
        jobs[label] = RecordedFetch(
            job, FetchTarget(ROLE_FOLLOW_UP, label), failures, False
        )
    try:
        written_files = run_phase(jobs, deadline_at).values()
        for written in written_files:
            if written is not None:
                write_intent_file(intent_dir, *written)
    finally:
        replace_failed_sources(intent_dir, failures)

"""Fetch the sources of the intent step on a thread pool: the
tickets, a Linear project, a Jira epic. A fetch that fails is
recorded with its role."""

import json
import re
import time
from concurrent.futures import FIRST_EXCEPTION, ThreadPoolExecutor
from concurrent.futures import wait as futures_wait
from typing import NamedTuple

from issue_context.fetchers import (
    ABORT,
    JIRA_COMMAND,
    LINEAR_COMMAND,
    LINEAR_FLAGS,
    TRACKER_JIRA,
    TRACKER_LINEAR,
    TRACKER_UNKNOWN,
    kill_active_fetchers,
    run_fetcher_full,
    skip_reason,
)

POOL_WORKERS = 4
INTENT_ATTEMPTS = 2
INTENT_LOOKUP_ORDER = (TRACKER_LINEAR, TRACKER_JIRA)
DEADLINE_ERROR = "deadline passed before this ref finished"

# A fetcher's stderr that names one of these means the tracker
# never answered (rate limit, auth, server or network error),
# so it is a harness failure, not proof the ticket does not
# exist.
#
# A status code must not be part of a ticket key like ABC-503.
TRANSIENT_ERROR = re.compile(
    r"(?<![-\w])(429|401|403|5\d\d)(?![-\w])|rate.?limit|"
    r"timed? ?out|connection|unauthori[sz]ed|forbidden",
    re.IGNORECASE,
)

# The Jira helper prints the ticket's parent as this line, in
# the header above the description.
#
# Only a plain key is captured: ticket text is attacker-
# controlled and the key names a file.
EPIC_LINE = re.compile(
    r"^\*\*Epic\*\*: ([A-Z][A-Z0-9]+-[0-9]+)(?=\s|$)", re.MULTILINE
)
DESCRIPTION_HEADING = "### Description"

# Every key that names a file or reaches a tracker command.
ISSUE_KEY = re.compile(r"[A-Z][A-Z0-9]{1,9}-[0-9]{1,7}")


class IntentFetchError(Exception):
    """A harness failure of the intent step: a timeout, an
    unwritable file or an unreadable tracker answer. A ticket
    the trackers simply do not know is no such failure."""


class IntentFetchAborted(IntentFetchError):
    """A fetch stopped because another one already failed, so it
    is no failure of its own."""


class FetchTarget(NamedTuple):
    """What a fetch is for: the role it plays and the ref it
    fetches, as failed-sources.json records them."""

    role: str
    ref: str


def _run_with_one_retry(command, key, timeout_seconds):
    """Return stdout or None on a miss; a timeout or a transient
    tracker error is retried once and then raised naming the
    ticket."""
    failure = ""
    for _ in range(INTENT_ATTEMPTS):
        stdout, did_time_out, stderr = run_fetcher_full(
            command, timeout_seconds
        )
        if ABORT.is_set():
            raise IntentFetchAborted(f"{key} fetch aborted")
        if did_time_out:
            failure = f"timed out after {timeout_seconds:g}s"
        elif stdout is None and TRANSIENT_ERROR.search(stderr):
            failure = f"answered: {stderr.strip().splitlines()[-1]}"
        else:
            return stdout
    raise IntentFetchError(
        f"{key} {failure} ({INTENT_ATTEMPTS} attempts)"
    )


def _jira_command(key):
    return [*JIRA_COMMAND, key]


def _linear_command(key):
    return [*LINEAR_COMMAND, key, *LINEAR_FLAGS]


def fetch_ticket(tracker, key, timeout_seconds):
    """Return (snippet, resolved tracker), or (None, None) when
    every tracker asked answers not found.

    A tracker that cannot be asked leaves the key unanswered, so
    that raises instead of counting as not found.
    """
    candidates = (
        INTENT_LOOKUP_ORDER if tracker == TRACKER_UNKNOWN else (tracker,)
    )
    skipped = []
    for candidate in candidates:
        reason = skip_reason(candidate)
        if reason is not None:
            skipped.append(reason)
            continue
        build = _jira_command if candidate == TRACKER_JIRA else _linear_command
        snippet = _run_with_one_retry(build(key), key, timeout_seconds)
        if snippet is not None:
            return snippet, candidate
    if skipped:
        raise IntentFetchError(
            f"{key} not found and could not be asked everywhere: "
            + "; ".join(skipped)
        )
    return None, None


def _linear_project(key, timeout_seconds):
    """Return the ticket's Linear project as markdown, or None
    when it has none."""
    raw = _run_with_one_retry(
        [*LINEAR_COMMAND, key, "--json"], key, timeout_seconds
    )
    if raw is None:
        return None, None
    try:
        project = json.loads(raw).get("project")
    except (ValueError, AttributeError) as error:
        raise IntentFetchError(
            f"{key} returned unreadable Linear JSON: {error}"
        ) from error
    if not project:
        return None, None
    name = project.get("name") or "unnamed project"
    body = project.get("description") or ""
    return name, f"# Linear project: {name}\n\n{body}\n"


def jira_epic_key(snippet):
    header = snippet.split(DESCRIPTION_HEADING)[0]
    match = EPIC_LINE.search(header)
    if match and ISSUE_KEY.fullmatch(match.group(1)):
        return match.group(1)
    return None


def _slug(text):
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def project_file(key, timeout_seconds):
    """Return (file name, markdown) of the ticket's Linear
    project, or None when it has none."""
    name, text = _linear_project(key, timeout_seconds)
    return None if name is None else (f"project-{_slug(name)}.md", text)


def epic_file(epic_key, timeout_seconds):
    """Return (file name, markdown) of a Jira epic, or None when
    Jira does not know it."""
    epic, _ = fetch_ticket(TRACKER_JIRA, epic_key, timeout_seconds)
    return None if epic is None else (f"epic-{epic_key}.md", epic)


def merge_refs(refs):
    """Return [(tracker, key)] with one entry per key, where a
    named tracker wins over an unknown one.

    Keys are uppercased, since a branch name spells them in
    lowercase.
    """
    trackers_by_key = {}
    for tracker, raw_key in refs:
        key = raw_key.upper()
        known = trackers_by_key.get(key)
        if known is None or (
            known == TRACKER_UNKNOWN and tracker != TRACKER_UNKNOWN
        ):
            trackers_by_key[key] = tracker
    return [(tracker, key) for key, tracker in trackers_by_key.items()]


class RecordedFetch:
    """A fetch whose failure is recorded with its role.

    Calling it runs the fetch. A tolerated failure returns None
    instead of raising. record_stall() records the fetch as
    unfinished at the deadline and returns whether that is
    tolerated."""

    def __init__(self, job, target, failures, is_tolerated):
        self._job = job
        self._target = target
        self._failures = failures
        self._is_tolerated = is_tolerated

    def _record(self, error):
        self._failures.append(
            {"role": self._target.role, "ref": self._target.ref,
             "error": error}
        )

    def __call__(self):
        try:
            return self._job()
        except IntentFetchAborted:
            raise
        except IntentFetchError as error:
            self._record(str(error))
            if not self._is_tolerated:
                raise
            return None

    def record_stall(self):
        self._record(DEADLINE_ERROR)
        return self._is_tolerated


def run_phase(jobs, deadline_at):
    """Run {label: callable} on the pool and return {label:
    result}. The first failure stops every running fetch and
    raises IntentFetchError.

    When the deadline passes, every unfinished fetch is stopped
    and recorded as failed. If all of them are tolerated, their
    labels map to None; otherwise IntentFetchError is raised."""
    executor = ThreadPoolExecutor(max_workers=POOL_WORKERS)
    futures = {executor.submit(job): label for label, job in jobs.items()}
    try:
        done, pending = futures_wait(
            futures, timeout=max(deadline_at - time.monotonic(), 0),
            return_when=FIRST_EXCEPTION,
        )
        for future in done:
            failure = future.exception()
            if failure is not None:
                raise failure
        if pending:
            kill_active_fetchers()
            unfinished = sorted(futures[f] for f in pending)

            # A list, so every stall is recorded.
            tolerated = [jobs[label].record_stall() for label in unfinished]
            if not all(tolerated):
                raise IntentFetchError(
                    "deadline passed before these refs finished: "
                    + ", ".join(unfinished)
                )
            executor.shutdown(wait=False, cancel_futures=True)
            results = {futures[future]: future.result() for future in done}
            return {**results, **dict.fromkeys(unfinished)}
    except BaseException:
        kill_active_fetchers()
        executor.shutdown(wait=False, cancel_futures=True)
        raise
    executor.shutdown()
    return {futures[future]: future.result() for future in done}

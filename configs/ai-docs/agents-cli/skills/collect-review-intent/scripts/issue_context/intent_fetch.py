"""Fetch the sources of the intent step on a thread pool: the
tickets, a Linear project, a Jira epic. A fetch that fails is
recorded with its role."""

import json
import re
import time
from concurrent.futures import FIRST_EXCEPTION, ThreadPoolExecutor
from concurrent.futures import wait as futures_wait
from typing import Callable, NamedTuple, TypeVar, overload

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

NOT_FOUND = re.compile(
    r"^(?:(?:Error|Failed to view issue):[ \t]*)?"
    r"(?:HTTP 404(?: Not Found)?|"
    r"Issue(?: (?P<leading_key>[A-Z][A-Z0-9]+-[0-9]+))? "
    r"(?:not found|does not exist)(?:: (?P<trailing_key>[A-Z][A-Z0-9]+-[0-9]+))?)\.?$",
    re.IGNORECASE | re.MULTILINE,
)
ANSI_COLOR = re.compile(r"\x1b\[[\d;]*m")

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

_Decoded = TypeVar("_Decoded")


class IntentFetchError(Exception):
    """A harness failure of the intent step: a timeout, an
    unwritable file or an unreadable tracker answer. A ticket
    the trackers simply do not know is no such failure."""


class FetchTarget(NamedTuple):
    """What a fetch is for: the role it plays and the ref it
    fetches, as failed-sources.json records them."""

    role: str
    ref: str


def _is_not_found(stderr, key):
    clean = ANSI_COLOR.sub("", stderr)
    for line in clean.splitlines():
        miss = NOT_FOUND.fullmatch(line.strip())
        if miss and all(
            ref is None or ref.upper() == key
            for ref in miss.groups()
        ):
            return True
    return False


@overload
def _run_with_one_retry(command, key, timeout_seconds, decode: None = None) -> str | None: ...


@overload
def _run_with_one_retry(
    command, key, timeout_seconds, decode: Callable[[str], _Decoded]
) -> _Decoded | None: ...


def _run_with_one_retry(command, key, timeout_seconds, decode=None):
    """Retry an unavailable or invalid response once."""
    failure = ""
    for _ in range(INTENT_ATTEMPTS):
        try:
            return _fetch_attempt(
                command=command, key=key, timeout_seconds=timeout_seconds,
                decode=decode,
            )
        except (OSError, UnicodeError, IntentFetchError) as error:
            failure = str(error)
    raise IntentFetchError(
        f"{key} {failure} ({INTENT_ATTEMPTS} attempts)"
    )


def _fetch_attempt(*, command, key, timeout_seconds, decode):
    stdout, did_time_out, stderr = run_fetcher_full(command, timeout_seconds)
    if ABORT.is_set():
        return None
    if did_time_out:
        raise IntentFetchError(f"timed out after {timeout_seconds:g}s")
    if stdout is not None:
        return stdout if decode is None else decode(stdout)
    if _is_not_found(stderr, key):
        return None
    raise IntentFetchError(stderr.strip() or "fetch failed without a diagnostic")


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
    unavailable = []
    for candidate in candidates:
        reason = skip_reason(candidate)
        if reason is not None:
            unavailable.append(reason)
            continue
        build = _jira_command if candidate == TRACKER_JIRA else _linear_command
        try:
            snippet = _run_with_one_retry(build(key), key, timeout_seconds)
        except IntentFetchError as error:
            unavailable.append(str(error))
            continue
        if snippet is not None:
            return snippet, candidate
    if unavailable:
        raise IntentFetchError(
            f"{key} unavailable: " + "; ".join(unavailable)
        )
    return None, None


def _decode_linear_project(raw):
    try:
        project = json.loads(raw).get("project")
    except (ValueError, AttributeError) as error:
        raise IntentFetchError(
            f"unreadable Linear JSON: {error}"
        ) from error
    if project is None:
        return None
    if not isinstance(project, dict):
        raise IntentFetchError("unreadable Linear JSON: expected a project object")
    for field in ("name", "description"):
        value = project.get(field)
        if value is not None and not isinstance(value, str):
            raise IntentFetchError(
                f"unreadable Linear JSON: expected project {field} to be text"
            )
    return project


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
    project = _run_with_one_retry(
        [*LINEAR_COMMAND, key, "--json"], key, timeout_seconds,
        decode=_decode_linear_project,
    )
    if not project:
        return None
    name = project.get("name") or "unnamed project"
    body = project.get("description") or ""
    return f"project-{_slug(name)}.md", f"# Linear project: {name}\n\n{body}\n"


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
    """Carry the fetch's target so its result can be logged."""

    def __init__(self, job, target):
        self._job = job
        self._target = target

    def failure(self, error):
        return {
            "role": self._target.role, "ref": self._target.ref,
            "error": str(error),
        }

    def __call__(self):
        try:
            return self._job()
        except IntentFetchError as error:
            return error


def run_phase(jobs, deadline_at, failures):
    """Keep successful reads and log failures and timeouts."""
    executor = ThreadPoolExecutor(max_workers=POOL_WORKERS)
    futures = {executor.submit(job): label for label, job in jobs.items()}
    try:
        done, pending = futures_wait(
            futures, timeout=max(deadline_at - time.monotonic(), 0),
            return_when=FIRST_EXCEPTION,
        )
        if pending:
            kill_active_fetchers()
        results = {}
        for future, label in futures.items():
            result = (
                future.result() if future in done
                else IntentFetchError(DEADLINE_ERROR)
            )
            if isinstance(result, IntentFetchError):
                failures.append(jobs[label].failure(result))
            else:
                results[label] = result
        return results
    except BaseException:
        kill_active_fetchers()
        raise
    finally:
        executor.shutdown(wait=False, cancel_futures=True)

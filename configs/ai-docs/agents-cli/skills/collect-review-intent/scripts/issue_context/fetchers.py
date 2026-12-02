"""Run the Jira and Linear fetchers as child processes, and
fetch the snippet of one issue reference (the stdin mode)."""

import os
import shutil
import signal
import subprocess
import threading

LOG_PREFIX = "issue-context:"

TRACKER_JIRA = "jira"
TRACKER_LINEAR = "linear"
TRACKER_UNKNOWN = "unknown"
TRACKERS = (TRACKER_JIRA, TRACKER_LINEAR, TRACKER_UNKNOWN)

# A bare key can belong to either tracker and both use the
# same ABC-123 shape, so only a lookup tells them apart.
UNKNOWN_LOOKUP_ORDER = (TRACKER_JIRA, TRACKER_LINEAR)

SKIP_JIRA_UNSET = "JIRA_URL unset"
SKIP_JIRA_NO_CREDENTIALS = "JIRA_EMAIL or JIRA_API_TOKEN unset"
SKIP_LINEAR_MISSING = "linear CLI not installed"

# The helper is an existing bash function, so it is sourced
# rather than executed; the key arrives as $1, never spliced in.
JIRA_COMMAND = [
    "bash", "-c",
    'source "$HOME/unix-utils/configs/ai-docs/agents-cli/scripts/jira/'
    'fetch-jira-review-context.sh" && '
    'fetch-jira-review-context "$1"',
    "_",
]
LINEAR_COMMAND = ["linear", "issue", "view"]
LINEAR_FLAGS = ["--no-comments", "--no-pager", "--no-download"]

# Fetchers running now, so a failed or overdue phase can stop
# them all.
_ACTIVE_PROCESSES = set()
_ACTIVE_LOCK = threading.Lock()
ABORT = threading.Event()


def parse_references(text):
    """Return [(tracker, key)] or raise ValueError on a bad
    line."""
    references = []
    for line in text.splitlines():
        if not line.strip():
            continue
        parts = line.split()
        if len(parts) != 2 or parts[0] not in TRACKERS:
            raise ValueError(
                f"expected '<jira|linear|unknown> <KEY>', got: {line!r}"
            )
        references.append((parts[0], parts[1]))
    return references


def run_fetcher_full(command, timeout_seconds):
    """Return (stdout, did_time_out, stderr).

    stdout is None on a miss or an error.

    The fetcher gets its own process group so a timeout kills
    its children too; otherwise one would hold the pipe open.
    """

    # Register the child before the deadline handler lists it.
    with _ACTIVE_LOCK:
        if ABORT.is_set():
            return None, False, "aborted"
        process = subprocess.Popen(
            command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
            stderr=subprocess.PIPE, text=True, start_new_session=True,
        )
        _ACTIVE_PROCESSES.add(process)
    try:
        stdout, stderr = process.communicate(timeout=timeout_seconds)
    except subprocess.TimeoutExpired:
        _kill_process(process)
        process.communicate()
        return None, True, ""
    finally:
        with _ACTIVE_LOCK:
            _ACTIVE_PROCESSES.discard(process)
    if process.returncode != 0 or not stdout.strip():
        return None, False, stderr
    return stdout, False, stderr


def _run_fetcher(command, timeout_seconds):
    """Return (stdout or None on a miss, did_time_out)."""
    stdout, did_time_out, _ = run_fetcher_full(command, timeout_seconds)
    return stdout, did_time_out


def kill_active_fetchers():
    """Stop every running fetcher and keep new ones from
    starting."""
    ABORT.set()
    with _ACTIVE_LOCK:
        running = list(_ACTIVE_PROCESSES)
    for process in running:
        _kill_process(process)


def _kill_process(process):
    try:
        os.killpg(process.pid, signal.SIGKILL)
    except (ProcessLookupError, PermissionError):
        # macOS answers EPERM for a group that already died.
        pass


def skip_reason(tracker):
    """Return why a tracker cannot be queried, or None if it
    can."""
    if tracker == TRACKER_JIRA and not os.environ.get("JIRA_URL"):
        return SKIP_JIRA_UNSET
    has_credentials = os.environ.get("JIRA_EMAIL") and os.environ.get(
        "JIRA_API_TOKEN"
    )
    if tracker == TRACKER_JIRA and not has_credentials:
        return SKIP_JIRA_NO_CREDENTIALS
    if tracker == TRACKER_LINEAR and shutil.which("linear") is None:
        return SKIP_LINEAR_MISSING
    return None


def _fetch_from(tracker, key, timeout_seconds):
    if tracker == TRACKER_JIRA:
        return _run_fetcher([*JIRA_COMMAND, key], timeout_seconds)
    command = [*LINEAR_COMMAND, key, *LINEAR_FLAGS]
    return _run_fetcher(command, timeout_seconds)


def fetch_reference(tracker, key, timeout_seconds):
    """Return (snippet or None, one-line outcome for stderr)."""
    candidates = (
        UNKNOWN_LOOKUP_ORDER if tracker == TRACKER_UNKNOWN else (tracker,)
    )
    tried = []
    skipped = []
    for candidate in candidates:
        reason = skip_reason(candidate)
        if reason is not None:
            skipped.append((candidate, reason))
            continue
        snippet, did_time_out = _fetch_from(candidate, key, timeout_seconds)
        if snippet is not None:
            return snippet, f"{LOG_PREFIX} fetched {candidate} {key}"
        note = f" (timed out after {timeout_seconds:g}s)"
        tried.append(candidate + (note if did_time_out else ""))
    return None, _describe_miss(tracker, key, tried, skipped)


def _describe_miss(tracker, key, tried, skipped):
    if not tried:
        reasons = "; ".join(reason for _, reason in skipped)
        return f"{LOG_PREFIX} {tracker} skipped for {key} ({reasons})"
    line = f"{LOG_PREFIX} {key} not found (tried {', '.join(tried)})"
    for skipped_tracker, reason in skipped:
        line += f"; {skipped_tracker} skipped: {reason}"
    return line

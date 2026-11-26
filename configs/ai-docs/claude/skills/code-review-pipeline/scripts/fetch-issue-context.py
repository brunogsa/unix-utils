#!/usr/bin/env python3
# fetch-issue-context.py - Fetch the review context of each
# Jira or Linear issue reference and print it as markdown.
#
# Usage:
#   extract-issue-refs.py < text | fetch-issue-context.py;
#
#   fetch-issue-context.py [--timeout S] --intent-dir DIR \
#     (--manifest FILE [--commentable-lines FILE] |
#      --follow-ups-only) [--deadline S]
#
# stdin: "<jira|linear|unknown> <KEY>" lines
# stdout: the fetched markdown, in input order
# stderr: one "issue-context: ..." outcome line per reference
# exit: 0 all fetched or no input, 1 any miss, 2 bad input/flag.
#
# --intent-dir reads no stdin and prints no markdown; it writes
# .md files under DIR on a 4-thread pool and exits 3 on a
# timeout, a transient tracker error that repeats or a write
# failure.
#
# A fetch still running when the --deadline passes counts as
# failed, so it exits 3 too, unless only stack-parent tickets
# are unfinished.
#
# A failed fetch is recorded in DIR/failed-sources.json as
# {role, ref, error}, role being "linked ticket", "stack
# parent" or "follow-up".
#
# When only stack-parent tickets failed, the other sources
# are still written and the exit is 4.
#
# The first pass fetches the PR text, the tickets and the stack
# parents' tickets, never a Linear project or Jira epic.
#
# --follow-ups-only is the second pass. It fetches those for the
# tickets the first pass saved, appends a failure to
# failed-sources.json and exits 3, or 2 with no first pass.

import argparse
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import threading
import time
from concurrent.futures import FIRST_EXCEPTION, ThreadPoolExecutor
from concurrent.futures import wait as futures_wait
from functools import partial
from pathlib import Path

DEFAULT_TIMEOUT_SECONDS = 30
DEFAULT_DEADLINE_SECONDS = 540
POOL_WORKERS = 4
INTENT_ATTEMPTS = 2
EXIT_HARNESS_FAILURE = 3
EXIT_STACK_PARENT_FAILURE = 4

FAILED_SOURCES_FILE = "failed-sources.json"
FETCHED_TICKETS_FILE = "fetched-tickets.json"
ROLE_LINKED_TICKET = "linked ticket"
ROLE_STACK_PARENT = "stack parent"
ROLE_FOLLOW_UP = "follow-up"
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

# Fetchers running now, so a failed or overdue phase can stop
# them all.
_ACTIVE_PROCESSES = set()
_ACTIVE_LOCK = threading.Lock()
_ABORT = threading.Event()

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
LOG_PREFIX = "issue-context:"

BROKEN_REFS_FILE = "broken-refs.md"
BROKEN_REF_SEVERITY = "🟡 [Recommended]"

TRACKER_JIRA = "jira"
TRACKER_LINEAR = "linear"
TRACKER_UNKNOWN = "unknown"
TRACKERS = (TRACKER_JIRA, TRACKER_LINEAR, TRACKER_UNKNOWN)

# A bare key can belong to either tracker and both use the
# same ABC-123 shape, so only a lookup tells them apart.
UNKNOWN_LOOKUP_ORDER = (TRACKER_JIRA, TRACKER_LINEAR)
INTENT_LOOKUP_ORDER = (TRACKER_LINEAR, TRACKER_JIRA)

SKIP_JIRA_UNSET = "JIRA_URL unset"
SKIP_JIRA_NO_CREDENTIALS = "JIRA_EMAIL or JIRA_API_TOKEN unset"
SKIP_LINEAR_MISSING = "linear CLI not installed"

# The helper is an existing bash function, so it is sourced
# rather than executed; the key arrives as $1, never spliced in.
JIRA_COMMAND = [
    "bash", "-c",
    'source "$HOME/.claude/skills/jira-cli/scripts/'
    'fetch-jira-review-context.sh" && '
    'fetch-jira-review-context "$1"',
    "_",
]
LINEAR_COMMAND = ["linear", "issue", "view"]
LINEAR_FLAGS = ["--no-comments", "--no-pager", "--no-download"]


def _positive_float(raw):
    value = float(raw)
    if value <= 0:
        raise argparse.ArgumentTypeError("must be greater than 0")
    return value


def _build_parser():
    parser = argparse.ArgumentParser(
        prog="fetch-issue-context.py",
        description="Fetch Jira/Linear issue context for each "
        "'<tracker> <KEY>' line on stdin and print it as markdown.",
    )
    parser.add_argument(
        "--timeout", type=_positive_float,
        default=DEFAULT_TIMEOUT_SECONDS,
        help="seconds each fetcher may run "
        f"(default {DEFAULT_TIMEOUT_SECONDS})",
    )
    parser.add_argument(
        "--deadline", type=_positive_float,
        default=DEFAULT_DEADLINE_SECONDS,
        help="seconds the whole --intent-dir step may run "
        f"(default {DEFAULT_DEADLINE_SECONDS})",
    )
    parser.add_argument(
        "--intent-dir", metavar="DIR",
        help="write the PR's intent sources as .md files in DIR "
        "instead of printing snippets; needs --manifest or "
        "--follow-ups-only",
    )
    parser.add_argument(
        "--manifest", metavar="FILE",
        help="JSON with pr {title, body, branch}, tickets "
        "[[tracker, KEY]] and parents [{title, body, tickets}]",
    )
    parser.add_argument(
        "--follow-ups-only", action="store_true",
        help="second pass: with --intent-dir, fetch only the Linear "
        "project and Jira epic of the tickets the first pass saved",
    )
    parser.add_argument(
        "--commentable-lines", metavar="FILE",
        help="commentable-lines.txt; its first line anchors the "
        "broken-ref finding in broken-refs.md",
    )
    return parser


def _parse_references(text):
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


def _run_fetcher_full(command, timeout_seconds):
    """Return (stdout, did_time_out, stderr).

    stdout is None on a miss or an error.

    The fetcher gets its own process group so a timeout kills
    its children too; otherwise one would hold the pipe open.
    """
    if _ABORT.is_set():
        return None, False, "aborted"
    process = subprocess.Popen(
        command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
        stderr=subprocess.PIPE, text=True, start_new_session=True,
    )
    with _ACTIVE_LOCK:
        _ACTIVE_PROCESSES.add(process)
    try:
        stdout, stderr = process.communicate(timeout=timeout_seconds)
    except subprocess.TimeoutExpired:
        os.killpg(process.pid, signal.SIGKILL)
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
    stdout, did_time_out, _ = _run_fetcher_full(command, timeout_seconds)
    return stdout, did_time_out


def _kill_active_fetchers():
    """Stop every running fetcher and keep new ones from
    starting."""
    _ABORT.set()
    with _ACTIVE_LOCK:
        running = list(_ACTIVE_PROCESSES)
    for process in running:
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except (ProcessLookupError, PermissionError):
            # macOS answers EPERM for a group that already died.
            pass


def _skip_reason(tracker):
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
        reason = _skip_reason(candidate)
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


class IntentFetchError(Exception):
    """A harness failure of the intent step: a timeout, an
    unwritable file or an unreadable tracker answer. A ticket
    the trackers simply do not know is no such failure."""


class IntentFetchAborted(IntentFetchError):
    """A fetch stopped because another one already failed, so it
    is no failure of its own."""


def _run_with_one_retry(command, key, timeout_seconds):
    """Return stdout or None on a miss; a timeout or a transient
    tracker error is retried once and then raised naming the
    ticket."""
    failure = ""
    for _ in range(INTENT_ATTEMPTS):
        stdout, did_time_out, stderr = _run_fetcher_full(
            command, timeout_seconds
        )
        if _ABORT.is_set():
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


def _fetch_ticket(tracker, key, timeout_seconds):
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
        reason = _skip_reason(candidate)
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


def _jira_epic_key(snippet):
    header = snippet.split(DESCRIPTION_HEADING)[0]
    match = EPIC_LINE.search(header)
    if match and ISSUE_KEY.fullmatch(match.group(1)):
        return match.group(1)
    return None


def _slug(text):
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def _write_intent_file(intent_dir, name, text):
    root = Path(intent_dir)
    path = root / name
    try:
        root.mkdir(parents=True, exist_ok=True)
        if path.resolve().parent != root.resolve():
            raise IntentFetchError(
                f"{name} would land outside {root}"
            )
        path.write_text(text, encoding="utf-8")
    except OSError as error:
        raise IntentFetchError(f"cannot write {path}: {error}") from error


def _pr_markdown(pr, heading):
    lines = [f"# {heading}: {pr.get('title') or ''}", "",
             pr.get("body") or ""]
    if pr.get("branch"):
        lines += ["", f"Branch: {pr['branch']}"]
    return "\n".join(lines) + "\n"


def _project_file(key, timeout_seconds):
    """Return (file name, markdown) of the ticket's Linear
    project, or None when it has none."""
    name, text = _linear_project(key, timeout_seconds)
    return None if name is None else (f"project-{_slug(name)}.md", text)


def _epic_file(epic_key, timeout_seconds):
    """Return (file name, markdown) of a Jira epic, or None when
    Jira does not know it."""
    epic, _ = _fetch_ticket(TRACKER_JIRA, epic_key, timeout_seconds)
    return None if epic is None else (f"epic-{epic_key}.md", epic)


def _first_commentable_line(path):
    """Return the first line of commentable-lines.txt, or None
    when there is no file or it lists nothing."""
    if not path:
        return None
    try:
        lines = Path(path).read_text(encoding="utf-8").splitlines()
    except OSError:
        return None
    return next((line.strip() for line in lines if line.strip()), None)


def _broken_ref_finding(key, anchor):
    return (
        f"## {BROKEN_REF_SEVERITY} {key}\n\n"
        f"Anchor: {anchor or 'none (no commentable line)'}\n\n"
        f"**{BROKEN_REF_SEVERITY}**\n\n"
        f"Este comentário diz respeito ao PR como um todo. "
        f"Não encontrei ou não tenho acesso ao ticket {key} que o PR "
        f"referencia.\n\n"
        f"**Sugestão**\n\n"
        f"Confira se a chave está correta e se o tracker está "
        f"acessível.\n\n"
        f"**Trade-off de não fazer**\n\n"
        f"- [-] O contexto de negócio do ticket fica fora da "
        f"revisão.\n\n"
        f"- [+] Nenhuma mudança no PR.\n"
    )


def _write_broken_refs(intent_dir, keys, commentable_lines):
    """Write one PT-BR finding per linked ref nobody knows."""
    if not keys:
        return
    anchor = _first_commentable_line(commentable_lines)
    text = "\n".join(_broken_ref_finding(key, anchor) for key in keys)
    _write_intent_file(intent_dir, BROKEN_REFS_FILE, text)


def _merge_refs(refs):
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


def _run_phase(jobs, deadline_at):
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
            _kill_active_fetchers()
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
        _kill_active_fetchers()
        executor.shutdown(wait=False, cancel_futures=True)
        raise
    executor.shutdown()
    return {futures[future]: future.result() for future in done}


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
        _replace_failed_sources(intent_dir, failures)
    _write_broken_refs(intent_dir, broken_keys, commentable_lines)
    return failures


class _RecordedFetch:
    """A fetch whose failure is recorded with its role.

    Calling it runs the fetch. A tolerated failure returns None
    instead of raising. record_stall() records the fetch as
    unfinished at the deadline and returns whether that is
    tolerated."""

    def __init__(self, job, role, ref, failures, is_tolerated):
        self._job = job
        self._role = role
        self._ref = ref
        self._failures = failures
        self._is_tolerated = is_tolerated

    def _record(self, error):
        self._failures.append(
            {"role": self._role, "ref": self._ref, "error": error}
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


def _recorded(job, role, ref, failures, is_tolerated):
    """Wrap a fetch so its failure is recorded with its role."""
    return _RecordedFetch(job, role, ref, failures, is_tolerated)


def _replace_failed_sources(intent_dir, failures):
    path = Path(intent_dir) / FAILED_SOURCES_FILE
    if failures:
        _write_intent_file(
            intent_dir, FAILED_SOURCES_FILE,
            json.dumps(failures, indent=2) + "\n",
        )
    elif path.exists():
        path.unlink()


def _fetch_sources(
    intent_dir, manifest, timeout_seconds, deadline_at, failures
):
    """Save the PR text and tickets; return the linked keys no
    tracker knows."""
    _write_intent_file(
        intent_dir, "pr.md", _pr_markdown(manifest["pr"], "PR title")
    )
    tickets = [tuple(t) for t in manifest.get("tickets", [])]
    for number, parent in enumerate(manifest.get("parents", []), start=1):
        _write_intent_file(
            intent_dir, f"parent-{number}.md",
            _pr_markdown(parent, "Parent PR title"),
        )
        tickets += [tuple(t) for t in parent.get("tickets", [])]
    linked_keys = {key for _, key in _merge_refs(manifest.get("tickets", []))}
    ticket_jobs = {
        key: _recorded(
            partial(_fetch_ticket, tracker, key, timeout_seconds),
            ROLE_LINKED_TICKET if key in linked_keys else ROLE_STACK_PARENT,
            key, failures, key not in linked_keys,
        )
        for tracker, key in _merge_refs(tickets)
    }
    broken_keys = []
    trackers_by_key = {}
    for key, fetched in _run_phase(ticket_jobs, deadline_at).items():
        if fetched is None:
            continue
        snippet, resolved = fetched
        if snippet is None:
            print(f"{LOG_PREFIX} {key} not found, no intent file",
                  file=sys.stderr)
            if key in linked_keys:
                broken_keys.append(key)
            continue
        _write_intent_file(intent_dir, f"ticket-{key}.md", snippet)
        trackers_by_key[key] = resolved
    _write_intent_file(
        intent_dir, FETCHED_TICKETS_FILE, json.dumps(trackers_by_key)
    )
    return broken_keys


def run_follow_ups_step(intent_dir, timeout_seconds, deadline_seconds):
    """Write the Linear project and Jira epic of each ticket.

    Reads the tickets the first pass saved in intent_dir. Any
    failure raises IntentFetchError, after it is appended to
    failed-sources.json with the role follow-up."""
    deadline_at = time.monotonic() + deadline_seconds
    trackers_by_key = _read_fetched_tickets(intent_dir)
    failures = _read_failed_sources(intent_dir)
    jobs = {}
    for key, tracker in trackers_by_key.items():
        if tracker == TRACKER_LINEAR:
            label = f"project of {key}"
            job = partial(_project_file, key, timeout_seconds)
        else:
            snippet = (Path(intent_dir) / f"ticket-{key}.md").read_text(
                encoding="utf-8"
            )
            epic_key = _jira_epic_key(snippet)
            if epic_key is None:
                continue
            label = f"epic {epic_key}"
            job = partial(_epic_file, epic_key, timeout_seconds)
        jobs[label] = _recorded(job, ROLE_FOLLOW_UP, label, failures, False)
    try:
        written_files = _run_phase(jobs, deadline_at).values()
        for written in written_files:
            if written is not None:
                _write_intent_file(intent_dir, *written)
    finally:
        _replace_failed_sources(intent_dir, failures)


def _read_fetched_tickets(intent_dir):
    path = Path(intent_dir) / FETCHED_TICKETS_FILE
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise ValueError(
            f"no first pass in {intent_dir}: cannot read {path}: {error}"
        ) from error


def _read_failed_sources(intent_dir):
    path = Path(intent_dir) / FAILED_SOURCES_FILE
    if not path.exists():
        return []
    return json.loads(path.read_text(encoding="utf-8"))


def _load_manifest(path):
    try:
        manifest = json.loads(Path(path).read_text(encoding="utf-8"))
        manifest["pr"]
        _check_manifest_keys(manifest)
    except (OSError, ValueError, KeyError, TypeError) as error:
        raise ValueError(f"unreadable manifest {path}: {error}") from error
    return manifest


def _check_manifest_keys(manifest):
    """Raise ValueError naming the first ticket entry that is
    not a [tracker, plain issue key] pair."""
    lists = [manifest.get("tickets", [])]
    lists += [p.get("tickets", []) for p in manifest.get("parents", [])]
    for tracker, key in (entry for tickets in lists for entry in tickets):
        if tracker not in TRACKERS or not ISSUE_KEY.fullmatch(key.upper()):
            raise ValueError(f"not a plain issue key: {key!r}")


def _main_follow_ups(args):
    try:
        run_follow_ups_step(args.intent_dir, args.timeout, args.deadline)
    except ValueError as error:
        print(f"fetch-issue-context.py: {error}", file=sys.stderr)
        sys.exit(2)
    except IntentFetchError as error:
        print(f"fetch-issue-context.py: intent-fetch failed: {error}",
              file=sys.stderr)
        sys.exit(EXIT_HARNESS_FAILURE)
    sys.exit(0)


def _main_intent(args):
    if args.follow_ups_only:
        _main_follow_ups(args)
    if not args.manifest:
        print("fetch-issue-context.py: --intent-dir needs --manifest",
              file=sys.stderr)
        sys.exit(2)
    try:
        manifest = _load_manifest(args.manifest)
    except ValueError as error:
        print(f"fetch-issue-context.py: {error}", file=sys.stderr)
        sys.exit(2)
    try:
        tolerated = run_intent_step(
            args.intent_dir, manifest, args.timeout, args.deadline,
            args.commentable_lines,
        )
    except IntentFetchError as error:
        print(f"fetch-issue-context.py: intent-fetch failed: {error}",
              file=sys.stderr)
        sys.exit(EXIT_HARNESS_FAILURE)
    for failure in tolerated:
        print(f"fetch-issue-context.py: {failure['role']} "
              f"{failure['ref']} failed: {failure['error']}",
              file=sys.stderr)
    sys.exit(EXIT_STACK_PARENT_FAILURE if tolerated else 0)


def main():
    args = _build_parser().parse_args()
    if args.intent_dir:
        _main_intent(args)
    try:
        references = _parse_references(sys.stdin.read())
    except ValueError as error:
        print(f"fetch-issue-context.py: {error}", file=sys.stderr)
        sys.exit(2)

    snippets = []
    has_miss = False
    for tracker, key in references:
        snippet, outcome = fetch_reference(tracker, key, args.timeout)
        print(outcome, file=sys.stderr)
        if snippet is None:
            has_miss = True
        else:
            snippets.append(snippet.rstrip("\n"))

    if snippets:
        print("\n\n".join(snippets))
    sys.exit(1 if has_miss else 0)


if __name__ == "__main__":
    main()

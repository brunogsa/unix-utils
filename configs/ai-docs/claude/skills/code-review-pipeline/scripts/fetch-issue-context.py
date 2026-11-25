#!/usr/bin/env python3
# fetch-issue-context.py - Fetch the review context of each
# Jira or Linear issue reference and print it as markdown.
#
# Usage:
#   fetch-issue-context.py [--timeout SECONDS]
#   extract-issue-refs.py < text | fetch-issue-context.py
#   fetch-issue-context.py --intent-dir DIR --manifest FILE
#
# stdin: "<jira|linear|unknown> <KEY>" lines
# stdout: the fetched markdown, in input order
# stderr: one "issue-context: ..." outcome line per reference
# exit: 0 all fetched or no input, 1 any miss, 2 bad input/flag
#
# --intent-dir reads no stdin and prints no markdown; it writes
# .md files under DIR and exits 3 on a timeout or write failure.

import argparse
import json
import os
import re
import shutil
import signal
import subprocess
import sys
from pathlib import Path

DEFAULT_TIMEOUT_SECONDS = 30
INTENT_ATTEMPTS = 2
EXIT_HARNESS_FAILURE = 3

# The Jira helper prints the ticket's parent as this line.
EPIC_LINE = re.compile(r"^\*\*Epic\*\*: (\S+)", re.MULTILINE)
LOG_PREFIX = "issue-context:"

TRACKER_JIRA = "jira"
TRACKER_LINEAR = "linear"
TRACKER_UNKNOWN = "unknown"
TRACKERS = (TRACKER_JIRA, TRACKER_LINEAR, TRACKER_UNKNOWN)

# A bare key can belong to either tracker and both use the same
# ABC-123 shape, so only a lookup tells them apart: Jira first.
UNKNOWN_LOOKUP_ORDER = (TRACKER_JIRA, TRACKER_LINEAR)

SKIP_JIRA_UNSET = "JIRA_URL unset"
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
        "--intent-dir", metavar="DIR",
        help="write the PR's intent sources as .md files in DIR "
        "instead of printing snippets; needs --manifest",
    )
    parser.add_argument(
        "--manifest", metavar="FILE",
        help="JSON with pr {title, body, branch}, tickets "
        "[[tracker, KEY]] and parents [{title, body, tickets}]",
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


def _run_fetcher(command, timeout_seconds):
    """Return (stdout, did_time_out). stdout is None on a miss.

    The fetcher gets its own process group so a timeout kills
    its children too; otherwise one would hold the pipe open.
    """
    process = subprocess.Popen(
        command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL, text=True, start_new_session=True,
    )
    try:
        stdout, _ = process.communicate(timeout=timeout_seconds)
    except subprocess.TimeoutExpired:
        os.killpg(process.pid, signal.SIGKILL)
        process.communicate()
        return None, True
    if process.returncode != 0 or not stdout.strip():
        return None, False
    return stdout, False


def _skip_reason(tracker):
    """Return why a tracker cannot be queried, or None if it
    can."""
    if tracker == TRACKER_JIRA and not os.environ.get("JIRA_URL"):
        return SKIP_JIRA_UNSET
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


def _run_with_one_retry(command, key, timeout_seconds):
    """Return stdout or None on a miss; a timeout is retried
    once and then raised naming the ticket."""
    for _ in range(INTENT_ATTEMPTS):
        stdout, did_time_out = _run_fetcher(command, timeout_seconds)
        if not did_time_out:
            return stdout
    raise IntentFetchError(
        f"{key} timed out after {timeout_seconds:g}s "
        f"({INTENT_ATTEMPTS} attempts)"
    )


def _jira_command(key):
    return [*JIRA_COMMAND, key]


def _linear_command(key):
    return [*LINEAR_COMMAND, key, *LINEAR_FLAGS]


def _fetch_ticket(tracker, key, timeout_seconds):
    """Return (snippet, resolved tracker), or (None, None) when
    no tracker knows the key."""
    candidates = (
        UNKNOWN_LOOKUP_ORDER if tracker == TRACKER_UNKNOWN else (tracker,)
    )
    for candidate in candidates:
        if _skip_reason(candidate) is not None:
            continue
        build = _jira_command if candidate == TRACKER_JIRA else _linear_command
        snippet = _run_with_one_retry(build(key), key, timeout_seconds)
        if snippet is not None:
            return snippet, candidate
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
    match = EPIC_LINE.search(snippet)
    return match.group(1) if match else None


def _slug(text):
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def _write_intent_file(intent_dir, name, text):
    path = Path(intent_dir) / name
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    except OSError as error:
        raise IntentFetchError(f"cannot write {path}: {error}") from error


def _pr_markdown(pr, heading):
    lines = [f"# {heading}: {pr.get('title') or ''}", "",
             pr.get("body") or ""]
    if pr.get("branch"):
        lines += ["", f"Branch: {pr['branch']}"]
    return "\n".join(lines) + "\n"


def _write_ticket_intent(intent_dir, tracker, key, timeout_seconds):
    snippet, resolved = _fetch_ticket(tracker, key, timeout_seconds)
    if snippet is None:
        print(f"{LOG_PREFIX} {key} not found, no intent file",
              file=sys.stderr)
        return
    _write_intent_file(intent_dir, f"ticket-{key}.md", snippet)
    if resolved == TRACKER_LINEAR:
        name, text = _linear_project(key, timeout_seconds)
        if name is not None:
            _write_intent_file(
                intent_dir, f"project-{_slug(name)}.md", text
            )
        return
    epic_key = _jira_epic_key(snippet)
    if epic_key is not None:
        epic, _ = _fetch_ticket(TRACKER_JIRA, epic_key, timeout_seconds)
        if epic is not None:
            _write_intent_file(intent_dir, f"epic-{epic_key}.md", epic)


def run_intent_step(intent_dir, manifest, timeout_seconds):
    """Write the PR's intent sources as .md files there."""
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
    for tracker, key in dict.fromkeys(tickets):
        _write_ticket_intent(intent_dir, tracker, key, timeout_seconds)


def _load_manifest(path):
    try:
        manifest = json.loads(Path(path).read_text(encoding="utf-8"))
        manifest["pr"]
    except (OSError, ValueError, KeyError, TypeError) as error:
        raise ValueError(f"unreadable manifest {path}: {error}") from error
    return manifest


def _main_intent(args):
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
        run_intent_step(args.intent_dir, manifest, args.timeout)
    except IntentFetchError as error:
        print(f"fetch-issue-context.py: intent-fetch failed: {error}",
              file=sys.stderr)
        sys.exit(EXIT_HARNESS_FAILURE)
    sys.exit(0)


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

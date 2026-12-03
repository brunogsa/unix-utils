#!/usr/bin/env python3
# extract-issue-refs.py - List the Jira and Linear issue
# references found in free text (a PR title, then its body).
#
# Usage:
#   extract-issue-refs.py [--known-prefixes-only]
#   printf '%s\n%s\n' "$title" "$body" | extract-issue-refs.py
#
# stdin: free text
# stdout: "<jira|linear|unknown> <KEY>" per issue, URLs first.
#
# env: EXTRACT_ISSUE_REFS_LISTING_TIMEOUT_SECONDS, seconds each
# key listing may run (default 30).
#
# stderr: a usage message on a bad flag, or a failed key
# listing.
#
# exit: 0 on valid input (even with no keys), 2 on a bad flag or
# a bad listing timeout, 3 when --known-prefixes-only cannot
# list a tracker's keys

import argparse
import json
import math
import os
import re
import shutil
import subprocess
import sys

LISTING_TIMEOUT_ENV = "EXTRACT_ISSUE_REFS_LISTING_TIMEOUT_SECONDS"
DEFAULT_LISTING_TIMEOUT_SECONDS = 30
EXIT_LISTING_FAILURE = 3

# The Jira helper is sourced, never executed; it lists every
# project the token can see.
JIRA_LISTING_COMMAND = [
    "bash", "-c",
    'source "$HOME/unix-utils/configs/ai-docs/agents-cli/scripts/jira/jira.sh" && '
    'jira-api-request GET "/rest/api/3/project"',
]

# 2-10 characters of project prefix, then 1-7 issue digits.
PREFIX = re.compile(r"[A-Z][A-Z0-9]{1,9}")
KEY_BODY = r"[A-Z][A-Z0-9]{1,9}-[0-9]{1,7}"

# Bare keys are uppercase only and must not touch a neighbouring
# letter or digit.
#
# "abcPROJ-123" and "PROJ-12345678" are rejected, while
# "feat/PROJ-123-fix" and "(PROJ-123)" are accepted.
BARE_KEY = re.compile(rf"(?<![A-Za-z0-9])({KEY_BODY})(?![A-Za-z0-9])")

# Keys inside URLs are matched case-insensitively.
LINEAR_URL_KEY = re.compile(
    rf"https?://linear\.app/[^/\s]+/issue/({KEY_BODY})(?![0-9])",
    re.IGNORECASE,
)

# Jira Cloud and self-hosted both serve issues at /browse/<KEY>.
#
# The URL body must not contain another http(s)://
# to prevent quadratic rescans: if it did, each
# anchor in text like "http://http://..." would
# rescan the entire remainder from every anchor.
JIRA_URL_KEY = re.compile(
    rf"https?://(?:(?!https?://)[^\s)\]>])*?/browse/({KEY_BODY})(?![0-9])",
    re.IGNORECASE,
)

TRACKER_JIRA = "jira"
TRACKER_LINEAR = "linear"
TRACKER_UNKNOWN = "unknown"


def _build_parser():
    parser = argparse.ArgumentParser(
        prog="extract-issue-refs.py",
        description="List Jira and Linear issue references in stdin text.",
    )
    parser.add_argument(
        "--known-prefixes-only", action="store_true",
        help="keep a bare key only when its prefix is a Linear team "
        "key or a Jira project key (each listed once per run)",
    )
    return parser


class KeyListingError(Exception):
    """A tracker's key listing failed, so no bare key can be
    judged."""


def _listing_timeout_seconds(parser):
    raw = os.environ.get(LISTING_TIMEOUT_ENV)
    if raw is None:
        return DEFAULT_LISTING_TIMEOUT_SECONDS
    try:
        seconds = float(raw)
    except ValueError:
        seconds = math.nan
    if not (math.isfinite(seconds) and seconds > 0):
        parser.error(f"{LISTING_TIMEOUT_ENV} must be a positive number of seconds; got {raw!r}")
    return seconds


def _run_listing(command, label, *, timeout_seconds):
    try:
        done = subprocess.run(
            command, capture_output=True, text=True,
            timeout=timeout_seconds, stdin=subprocess.DEVNULL,
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        raise KeyListingError(f"{label} failed: {error}") from error
    if done.returncode != 0:
        detail = done.stderr.strip() or f"exit {done.returncode}"
        raise KeyListingError(f"{label} failed: {detail}")
    return done.stdout


def _linear_team_keys(*, timeout_seconds):
    """Return the Linear team keys, or an empty set when the
    linear CLI is not installed."""
    if shutil.which("linear") is None:
        return set()
    out = _run_listing(["linear", "team", "list"], "linear team list",
                       timeout_seconds=timeout_seconds)
    firsts = (line.replace("|", " ").split()[:1] for line in out.splitlines())
    return {first[0] for first in firsts if first and PREFIX.fullmatch(first[0])}


def _jira_project_keys(*, timeout_seconds):
    if not os.environ.get("JIRA_URL"):
        raise KeyListingError(
            "jira project list failed: JIRA_URL unset"
        )
    out = _run_listing(JIRA_LISTING_COMMAND, "jira project list",
                       timeout_seconds=timeout_seconds)
    try:
        return {project["key"] for project in json.loads(out)}
    except (ValueError, KeyError, TypeError) as error:
        raise KeyListingError(
            f"jira project list returned unreadable JSON: {error}"
        ) from error


def keep_known_prefixes(refs, *, timeout_seconds):
    """Drop each bare key whose prefix neither tracker lists.

    Jira's projects are listed only when Linear's teams leave a
    prefix unexplained."""
    prefixes = {key.split("-")[0] for tracker, key in refs
                if tracker == TRACKER_UNKNOWN}
    if not prefixes:
        return refs
    known = _linear_team_keys(timeout_seconds=timeout_seconds)
    if not prefixes <= known:
        known |= _jira_project_keys(timeout_seconds=timeout_seconds)
    return [
        (tracker, key) for tracker, key in refs
        if tracker != TRACKER_UNKNOWN or key.split("-")[0] in known
    ]


def _find_matches(text):
    """Return (position, key, tracker) for every key mention."""
    matches = []
    for pattern, tracker in (
        (LINEAR_URL_KEY, TRACKER_LINEAR),
        (JIRA_URL_KEY, TRACKER_JIRA),
        (BARE_KEY, TRACKER_UNKNOWN),
    ):
        for match in pattern.finditer(text):
            matches.append((match.start(1), match.group(1).upper(), tracker))
    return sorted(matches)


def extract_refs(text):
    """Return [(tracker, key)], one per key, with a URL's
    tracker winning over a bare mention. Tracker-certain refs
    come before unknown ones; each group keeps first-appearance
    order."""
    trackers_by_key = {}
    for _, key, tracker in _find_matches(text):
        known = trackers_by_key.get(key)
        is_upgrade = known == TRACKER_UNKNOWN and tracker != TRACKER_UNKNOWN
        if known is None or is_upgrade:
            trackers_by_key[key] = tracker
    refs = [(tracker, key) for key, tracker in trackers_by_key.items()]
    url_backed = [ref for ref in refs if ref[0] != TRACKER_UNKNOWN]
    bare = [ref for ref in refs if ref[0] == TRACKER_UNKNOWN]
    return url_backed + bare


def main():
    parser = _build_parser()
    args = parser.parse_args()
    refs = extract_refs(sys.stdin.read())
    if args.known_prefixes_only:
        timeout_seconds = _listing_timeout_seconds(parser)
        try:
            refs = keep_known_prefixes(refs, timeout_seconds=timeout_seconds)
        except KeyListingError as error:
            print(f"extract-issue-refs.py: {error}", file=sys.stderr)
            sys.exit(EXIT_LISTING_FAILURE)
    for tracker, key in refs:
        print(f"{tracker} {key}")


if __name__ == "__main__":
    main()

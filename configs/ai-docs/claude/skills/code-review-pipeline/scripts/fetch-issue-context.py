#!/usr/bin/env python3
# fetch-issue-context.py - Fetch the review context of each
# Jira or Linear issue reference and print it as markdown.
#
# The fetching, the intent files and the two intent passes
# live in the sibling issue_context package; this file is the
# CLI.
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
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from issue_context.fetchers import fetch_reference, parse_references
from issue_context.intent_fetch import IntentFetchError
from issue_context.intent_files import load_manifest
from issue_context.intent_steps import run_follow_ups_step, run_intent_step

DEFAULT_TIMEOUT_SECONDS = 30
DEFAULT_DEADLINE_SECONDS = 540
EXIT_HARNESS_FAILURE = 3
EXIT_STACK_PARENT_FAILURE = 4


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
        manifest = load_manifest(args.manifest)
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
        references = parse_references(sys.stdin.read())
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

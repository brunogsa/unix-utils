#!/usr/bin/env python3
# check-auto-solve-fetch-candidates.py - check that the
#   address-pr-comments auto-solve fetch pass listed every
#   review thread the judge must rule, and no other.
#
# Usage:
#   check-auto-solve-fetch-candidates.py --threads <file> \
#     --candidates <file> --me <login> [--by ...] [--in ...]
#   check-auto-solve-fetch-candidates.py --help
#
# stdin: none.
#
# stdout: one "<thread_id>: missing from candidates" line per
#   expected thread candidates.json leaves out, and one
#   "<thread_id>: not a candidate" line per listed thread the
#   rules leave out.
#
#   Nothing when candidates.json holds exactly the expected
#   threads.
#
# exit: 0 candidates match, 1 at least one line printed,
#   2 an unreadable or misshaped threads or candidates file
import argparse
import json
import re
import sys
from pathlib import Path
from typing import NoReturn

# A marked note, as self-ai-gate.md defines it: a line whose
# first token, after blanks and a list marker, starts with
# AI! or AI?, or with AI: (the colon required on the alias).
MARKER_LINE = re.compile(r"^\s*(?:(?:[-*+]|\d+[.)])\s+)?ai[!?:]", re.IGNORECASE | re.MULTILINE)

# The start shared by both address-pr-comments reply signatures:
# the plain one in reply-patterns.md and the --auto-solve one in
# auto-solve-judge.md.
#
# A signed reply is the only proof that a resolved thread was
# handled, since a reviewer may resolve it before the skill
# replied.
SKILL_REPLY_SIGNATURE_PREFIX = "_via Claude Code (`address-pr-comments"


def fail(message) -> NoReturn:
    print(f"check-auto-solve-fetch-candidates: {message}", file=sys.stderr)
    sys.exit(2)


def load_json(path, description):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError) as error:
        fail(f"cannot read {description} {path}: {error}")
    except json.JSONDecodeError as error:
        fail(f"{description} {path} is not JSON: {error}")


def load_threads(path):
    response = load_json(path, "threads file")
    try:
        threads = response["data"]["repository"]["pullRequest"]["reviewThreads"]["nodes"]
    except (KeyError, TypeError):
        threads = None
    if not isinstance(threads, list):
        fail(f"threads file {path} holds no data.repository.pullRequest.reviewThreads.nodes list")
    return threads


def load_candidate_ids(path):
    candidates = load_json(path, "candidates file")
    is_thread_list = isinstance(candidates, list) and all(
        isinstance(candidate, dict) and isinstance(candidate.get("thread_id"), str)
        for candidate in candidates
    )
    if not is_thread_list:
        fail(f"candidates file {path} must hold a JSON list of objects with a thread_id")
    return [candidate["thread_id"] for candidate in candidates]


def get_author(comment):
    return (comment.get("author") or {}).get("login")


def is_marked_note_of(comment, me):
    return get_author(comment) == me and bool(MARKER_LINE.search(comment.get("body") or ""))


def is_kept_by_filters(first_comment, by_logins, in_paths):
    is_owned = not by_logins or get_author(first_comment) in by_logins
    path = first_comment.get("path") or ""
    is_under_path = not in_paths or any(path.startswith(prefix) for prefix in in_paths)
    return is_owned and is_under_path


def has_skill_reply(comments):
    return any(SKILL_REPLY_SIGNATURE_PREFIX in (comment.get("body") or "") for comment in comments)


def is_candidate(thread, me, by_logins, in_paths):
    comments = thread["comments"]["nodes"]
    if not comments:
        return False
    if thread["isResolved"] and has_skill_reply(comments):
        return False
    if not is_kept_by_filters(comments[0], by_logins, in_paths):
        return False
    latest = max(enumerate(comments), key=lambda pair: (pair[1]["createdAt"], pair[0]))[1]
    is_answered_by_me = get_author(latest) == me
    has_my_marker = any(is_marked_note_of(comment, me) for comment in comments)
    return not is_answered_by_me and not has_my_marker


def list_problems(expected_ids, candidate_ids):
    listed = set(candidate_ids)
    expected = set(expected_ids)
    missing = [f"{thread_id}: missing from candidates" for thread_id in expected_ids
               if thread_id not in listed]
    extra = [f"{thread_id}: not a candidate" for thread_id in candidate_ids
             if thread_id not in expected]
    return missing + extra


def main():
    parser = argparse.ArgumentParser(
        description="Check that the auto-solve fetch pass listed in candidates.json every "
        "review thread that is unresolved, or resolved with no address-pr-comments reply in "
        "it, not last answered by --me and holding no marked note of --me's, after the by and "
        "in filters, and no other thread.",
    )
    parser.add_argument("--threads", required=True, type=Path,
                        help="raw gh api graphql response of the review-threads query")
    parser.add_argument("--candidates", required=True, type=Path,
                        help="JSON list of candidate threads, each with a thread_id")
    parser.add_argument("--me", required=True, help="the PR author's gh login")
    parser.add_argument("--by", nargs="+", default=[], metavar="LOGIN",
                        help="keep only threads whose first comment is by one of these")
    parser.add_argument("--in", dest="in_paths", nargs="+", default=[], metavar="PATH",
                        help="keep only threads whose path starts with one of these")
    arguments = parser.parse_args()

    threads = load_threads(arguments.threads)
    candidate_ids = load_candidate_ids(arguments.candidates)
    try:
        expected_ids = [
            thread["id"] for thread in threads
            if is_candidate(thread, arguments.me, set(arguments.by), arguments.in_paths)
        ]
    except (KeyError, TypeError, AttributeError) as error:
        fail(f"threads file {arguments.threads} holds a misshaped thread: {error!r}")

    problems = list_problems(expected_ids, candidate_ids)
    for problem in problems:
        print(problem)
    sys.exit(1 if problems else 0)


if __name__ == "__main__":
    main()

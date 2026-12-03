#!/usr/bin/env python3
"""Check eligibility and full thread transcripts."""

import argparse
import json
import sys
from pathlib import Path

SKILL_SIGNATURES = {
    f"_via {vendor} (`address-pr-comments`)_"
    for vendor in ("Claude Code", "Codex")
} | {
    f"_via {vendor} (`address-pr-comments --auto`, juiz automático)_"
    for vendor in ("Claude Code", "Codex")
}
AWAITING_AUTHOR_DECISION = "<!-- address-pr-comments: awaiting-author-decision -->"
FINAL_ANSWER = "<!-- address-pr-comments: final-answer -->"


def get_author(comment):
    return (comment["author"] or {}).get("login")


def normalize_comment(comment):
    comment_id = comment.get("fullDatabaseId") or comment.get("databaseId")
    if comment_id is None:
        comment_id = comment["id"]
    fields = {
        "id": comment_id,
        "author": get_author(comment),
        "created_at": comment["createdAt"],
        "url": comment["url"],
        "body": comment["body"],
    }
    has_id = type(comment_id) is int or isinstance(comment_id, str) and bool(comment_id)
    has_text = all(isinstance(fields[field], str) for field in ("created_at", "url", "body"))
    if not has_id or not has_text:
        raise ValueError("comment requires an ID, timestamp, URL and body")
    return fields


def complete_nodes(connection, *, label):
    if connection["pageInfo"]["hasNextPage"] is not False:
        raise ValueError(f"{label} are incomplete")
    nodes = connection["nodes"]
    if not isinstance(nodes, list):
        raise ValueError(f"{label} require a nodes list")
    return nodes


def load_threads(path):
    response = json.loads(path.read_text(encoding="utf-8"))
    if response.get("errors"):
        raise ValueError(f"{path} contains GraphQL errors")
    return complete_nodes(
        response["data"]["repository"]["pullRequest"]["reviewThreads"],
        label="thread discovery pages",
    )


def load_candidates(path):
    candidates = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(candidates, list):
        raise ValueError(f"candidates file {path} must hold a JSON list")
    comments_by_id = {}
    for candidate in candidates:
        thread_id = candidate["thread_id"]
        if not isinstance(thread_id, str) or not thread_id:
            raise ValueError(f"candidates file {path} contains a blank or invalid thread ID")
        if thread_id in comments_by_id:
            raise ValueError(f"{thread_id}: listed more than once in candidates")
        comments_by_id[thread_id] = candidate["comments"]
    return comments_by_id


def keeps_opening_comment(comment, *, by_logins, in_paths):
    is_owned = not by_logins or get_author(comment) in by_logins
    path = comment["path"] or ""
    is_under_path = not in_paths or any(path.startswith(prefix) for prefix in in_paths)
    return is_owned and is_under_path


def signed_reply_state(transcript, *, me):
    if len(transcript) < 2:
        return None
    comment = transcript[-1]
    lines = [line.rstrip() for line in comment["body"].splitlines() if line.strip()]
    if comment["author"] != me or len(lines) < 2 or lines[-1] not in SKILL_SIGNATURES:
        return None
    if not any(not line.startswith(("Trace: ", "<!--")) for line in lines[:-1]):
        return None
    if lines[-2] == AWAITING_AUTHOR_DECISION:
        return "awaiting_author_decision"
    if lines[-2] == FINAL_ANSWER:
        return "answered"
    return "legacy_signed_reply"


def open_thread_transcript(thread):
    thread_id = thread["id"]
    try:
        comments = complete_nodes(thread["comments"], label=f"{thread_id}: comment pages")
        if not comments:
            raise ValueError("an open review thread requires an opening comment")
        ordered_comments = sorted(comments, key=lambda comment: comment["createdAt"])
        transcript = [normalize_comment(comment) for comment in ordered_comments]
    except (KeyError, TypeError, AttributeError, ValueError) as error:
        raise ValueError(f"{thread_id}: {error}") from error
    comment_ids = {comment["id"] for comment in transcript}
    if len(comment_ids) != len(transcript):
        raise ValueError(f"{thread_id}: duplicate comment IDs across pages")
    return ordered_comments[0], transcript


def expected_selection(threads, *, me, by_logins, in_paths):
    transcripts = {}
    signed_replies = []
    seen_thread_ids = set()
    for thread in threads:
        thread_id = thread["id"]
        if not isinstance(thread_id, str) or not thread_id:
            raise ValueError("thread discovery contains a blank or invalid thread ID")
        if thread_id in seen_thread_ids:
            raise ValueError(f"{thread_id}: duplicate thread IDs across discovery pages")
        seen_thread_ids.add(thread_id)
        if thread["isResolved"] is True:
            continue
        if thread["isResolved"] is not False:
            raise ValueError(f"{thread_id}: isResolved must be a boolean")
        opening_comment, transcript = open_thread_transcript(thread)
        if not keeps_opening_comment(opening_comment, by_logins=by_logins, in_paths=in_paths):
            continue
        latest = transcript[-1]
        state = signed_reply_state(transcript, me=me)
        if state:
            signed_replies.append({"thread_id": thread_id, "url": latest["url"], "state": state})
            continue
        transcripts[thread_id] = transcript
    return transcripts, signed_replies


def list_problems(expected, *, actual):
    problems = []
    for thread_id, comments in expected.items():
        if thread_id not in actual:
            problems.append(f"{thread_id}: missing from candidates")
        elif actual[thread_id] != comments:
            problems.append(f"{thread_id}: comments differ from fetched history")
    problems.extend(f"{thread_id}: not a candidate" for thread_id in actual if thread_id not in expected)
    return problems


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--threads", required=True, type=Path,
                        help="GraphQL discovery and open-thread comment pages merged into one response")
    parser.add_argument("--candidates", required=True, type=Path,
                        help="JSON list of eligible threads, each with a thread_id and comments")
    parser.add_argument("--me", required=True, help="the authenticated GitHub login")
    parser.add_argument("--signed-replies-json", action="store_true",
                        help="print verified signed reply states after candidate validation")
    parser.add_argument("--by", nargs="+", default=[], metavar="LOGIN",
                        help="keep only threads whose first comment is by one of these")
    parser.add_argument("--in", dest="in_paths", nargs="+", default=[], metavar="PATH",
                        help="keep only threads whose path starts with one of these")
    arguments = parser.parse_args()

    try:
        threads = load_threads(arguments.threads)
        expected, signed_replies = expected_selection(
            threads, me=arguments.me, by_logins=set(arguments.by), in_paths=arguments.in_paths,
        )
    except (OSError, KeyError, TypeError, AttributeError, ValueError) as error:
        print(f"check-auto-solve-fetch-candidates: {arguments.threads}: {error}", file=sys.stderr)
        return 2

    try:
        actual = load_candidates(arguments.candidates)
    except (OSError, KeyError, TypeError, ValueError) as error:
        print(f"check-auto-solve-fetch-candidates: {arguments.candidates}: {error}", file=sys.stderr)
        return 2

    problems = list_problems(expected, actual=actual)
    for problem in problems:
        print(problem)
    if arguments.signed_replies_json and not problems:
        print(json.dumps(signed_replies))
    return int(bool(problems))


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
# comment_classifier.py - Judge a merged PR's comments with one
#   headless `claude -p` call.
#
# Usage:
#   import comment_classifier
#   comment_classifier.classify_comments(pr=pr, pages=pages)
#
# stdin: none
# stdout: none; classify_comments returns the filled pages,
#   or None when the PR stays unclassified
# exit: not a CLI

import json
import os
import stat
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "scripts"))

import claude_cli
from review_session_catches import JUDGED_FIELDS

CLASSIFIER_VERSION = 1
TIMEOUT_SECONDS = 300

# The reply is read as text, so the call needs no tools, MCP
# ones included: --strict-mcp-config with no --mcp-config
# loads no MCP server.
#
# Only the user's own settings load, so a project .claude/ in
# the scratch folder never contributes hooks.
CALL_ARGS = ("--tools", "", "--strict-mcp-config",
             "--setting-sources", "user")

# One fixed folder outside the repo, so the call's own
# transcripts can be told apart from real work. It sits under
# the user's home because a shared temp folder lets another
# local user plant project settings the call would load.
SCRATCH_FOLDER = Path.home() / ".cache" / "usage-audit" / "comment-classifier"
OWNER_ONLY_MODE = 0o700

# The CLI rejects a prompt past its context limit, and some bot
# comments run to 60,000 characters. A long bot summary carries
# most of its judged meaning in its opening, so each body is cut
# here in the prompt only.
MAX_BODY_CHARS = 4000
SHOWN_COMMENT_FIELDS = (
    "url", "body", "path", "cited_line", "in_reply_to_id")
PROMPT_INTRO = """\
Judge each comment of one merged pull request. Answer with JSON
only: {"comments": [{"url": ..., "changes_behavior": ...,
"names_stated_requirement": ..., "asks_new_requirement": ...,
"matches_ai_finding": ...}]}, one entry per comment url.

Each field is true, false, or null when you cannot decide it:
- changes_behavior: the comment asks for a change in what the
  code does, not in its style, naming or wording.
- names_stated_requirement: the comment says the code misses a
  requirement that the PR's spec or description already states.
- asks_new_requirement: the comment asks for behavior nobody
  asked for before.
- matches_ai_finding: the comment repeats a finding an AI
  reviewer already made on this PR.

Comments:
"""


def get_prompt_body(body):
    """The body as the prompt shows it: its first MAX_BODY_CHARS
    characters plus a marker naming how many were cut, or the
    body unchanged when it fits or is None."""
    if body is None or len(body) <= MAX_BODY_CHARS:
        return body
    cut_count = len(body) - MAX_BODY_CHARS
    return (body[:MAX_BODY_CHARS]
            + f"\n[... truncated, {cut_count} more characters]")


def get_shown_comment(comment):
    shown = {name: comment[name] for name in SHOWN_COMMENT_FIELDS}
    shown["body"] = get_prompt_body(comment["body"])
    return shown


def build_prompt(pages):
    shown = [
        get_shown_comment(comment)
        for page in pages if page is not None for comment in page]
    return PROMPT_INTRO + json.dumps(shown, indent=2)


def parse_judgments(reply):
    """The reply's judgments by comment url, or None when the
    reply is not the expected JSON object."""
    start, end = reply.find("{"), reply.rfind("}")
    if start < 0 or end < start:
        return None
    try:
        parsed = json.loads(reply[start:end + 1])
    except ValueError:
        return None
    entries = parsed.get("comments") if isinstance(parsed, dict) else None
    if not isinstance(entries, list):
        return None
    return {entry["url"]: entry for entry in entries
            if isinstance(entry, dict) and "url" in entry}


def fill_judged_fields(comment, judgments):
    """A copy of the comment with each judged field set to the
    reply's boolean; a missing, null or non-boolean value stays
    None, which counts as undecided downstream."""
    judgment = judgments.get(comment["url"], {})
    filled = dict(comment)
    for name in JUDGED_FIELDS:
        value = judgment.get(name)
        filled[name] = value if isinstance(value, bool) else None
    return filled


def is_scratch_folder_private():
    """True when the scratch folder exists as a real folder this
    user owns that no one else can write to, creating it
    owner-only when missing."""
    try:
        SCRATCH_FOLDER.mkdir(mode=OWNER_ONLY_MODE, parents=True, exist_ok=True)
        info = SCRATCH_FOLDER.lstat()
    except OSError:
        return False
    return (stat.S_ISDIR(info.st_mode) and info.st_uid == os.getuid()
            and not info.st_mode & (stat.S_IWGRP | stat.S_IWOTH))


def classify_comments(*, pr, pages):
    """The pages with each comment's judged fields filled, or
    None when the PR stays unclassified: the scratch folder is
    not private, the call timed out or exited non-zero, or the
    reply was not the expected JSON. A page that failed to load
    stays None in its place."""
    if not is_scratch_folder_private():
        return None
    try:
        reply = claude_cli.call_claude(
            build_prompt(pages), model=None, timeout=TIMEOUT_SECONDS,
            extra_args=CALL_ARGS, cwd=str(SCRATCH_FOLDER))
    except (subprocess.TimeoutExpired, RuntimeError, OSError):
        return None
    judgments = parse_judgments(reply)
    if judgments is None:
        return None
    return [None if page is None
            else [fill_judged_fields(comment, judgments) for comment in page]
            for page in pages]

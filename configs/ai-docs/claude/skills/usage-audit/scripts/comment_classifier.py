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
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "scripts"))

import claude_cli
from review_session_catches import JUDGED_FIELDS

CLASSIFIER_VERSION = 1
TIMEOUT_SECONDS = 300

# The reply is read as text, so the call needs no tools.
TOOLS_OFF_ARGS = ("--tools", "")

# One fixed folder outside the repo, so the call's own
# transcripts can be told apart from real work.
SCRATCH_FOLDER = Path(tempfile.gettempdir()) / "usage-audit-comment-classifier"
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


def build_prompt(pages):
    shown = [
        {name: comment[name] for name in SHOWN_COMMENT_FIELDS}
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


def classify_comments(*, pr, pages):
    """The pages with each comment's judged fields filled, or
    None when the PR stays unclassified: the call timed out or
    exited non-zero, or the reply was not the expected JSON. A
    page that failed to load stays None in its place."""
    SCRATCH_FOLDER.mkdir(parents=True, exist_ok=True)
    try:
        reply = claude_cli.call_claude(
            build_prompt(pages), model=None, timeout=TIMEOUT_SECONDS,
            extra_args=TOOLS_OFF_ARGS, cwd=str(SCRATCH_FOLDER))
    except (subprocess.TimeoutExpired, RuntimeError, OSError):
        return None
    judgments = parse_judgments(reply)
    if judgments is None:
        return None
    return [None if page is None
            else [fill_judged_fields(comment, judgments) for comment in page]
            for page in pages]

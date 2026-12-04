#!/usr/bin/env python3
import os
import re
import sys
import time
from pathlib import Path

from lib.hook_vendor_adapter import BLOCKING_EXIT_CODE, get_field_text, json_object_or_none

ALLOWED = 0
SEARCH_LIMIT = 6
WINDOW_SECONDS = 600
RESET_FLAG = "--reset"
UNSAFE_KEY_CHARACTERS = re.compile(r"[^A-Za-z0-9._-]")
FIELD_SEPARATOR = re.compile(rb"[ \t]+")
LEADING_NUMBER = re.compile(rb"[+-]?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?")

DENIAL = f"""Explore mandate: {{count}} Grep/Glob calls in this main session inside
{WINDOW_SECONDS} seconds, with no Agent dispatch between them.

A run that long is a search hunt, not a lookup, and CLAUDE.md mandates
delegating those:

  agent(subAgent=Explore, title=<what you are hunting for>)

Explore reads the files and returns only the conclusion, keeping every
intermediate match out of this session's context - the budget compactions
are rationed by.

If this genuinely is one targeted lookup, re-run it: the counter cleared
on this denial, so the next {SEARCH_LIMIT} searches go through.
"""


def get_state_dir():
    return Path(os.environ.get("TMPDIR") or "/tmp") / "claude-explore-mandate"


def get_session_key(payload):
    return UNSAFE_KEY_CHARACTERS.sub("", get_field_text(payload.get("session_id")))


def get_first_field_number(line):
    fields = FIELD_SEPARATOR.split(line.lstrip(b" \t"), maxsplit=1)
    number = LEADING_NUMBER.match(fields[0])
    return float(number.group()) if number else 0.0


def get_recent_stamps(state_file, cutoff):
    try:
        lines = state_file.read_bytes().split(b"\n")
    except OSError:
        return []
    return [line for line in lines if line and get_first_field_number(line) >= cutoff]


def remove_counter(state_file):
    try:
        state_file.unlink(missing_ok=True)
    except OSError:
        pass


def record_search_and_count_window(state_file):
    now = int(time.time())
    stamps = get_recent_stamps(state_file, now - WINDOW_SECONDS) + [str(now).encode()]
    try:
        state_file.write_bytes(b"".join(stamp + b"\n" for stamp in stamps))
    except OSError:
        return None
    return len(stamps)


def main(args, stdin=sys.stdin.buffer):
    payload = json_object_or_none(stdin.read().decode("utf-8", "replace")) or {}
    session_key = get_session_key(payload)
    if not session_key:
        return ALLOWED
    state_dir = get_state_dir()
    state_file = state_dir / f"{session_key}.log"
    if args[:1] == [RESET_FLAG]:
        remove_counter(state_file)
        return ALLOWED
    if get_field_text(payload.get("agent_id")):
        return ALLOWED
    try:
        state_dir.mkdir(parents=True, exist_ok=True)
    except OSError:
        return ALLOWED
    count = record_search_and_count_window(state_file)
    if count is None or count <= SEARCH_LIMIT:
        return ALLOWED
    remove_counter(state_file)
    sys.stderr.write(DENIAL.format(count=count))
    return BLOCKING_EXIT_CODE


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

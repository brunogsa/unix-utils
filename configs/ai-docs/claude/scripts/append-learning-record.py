#!/usr/bin/env python3
# append-learning-record.py - Append one outcome to the queue.
#
# Usage:
#   append-learning-record.py [--stamp <sha>]
#       [--learning-folder <dir>]
#   append-learning-record.py --help
#
# stdin: one outcome record as a JSON object
# stdout: nothing
# exit: 0 on success, 1 on a failed queue write, 2 on bad input

import argparse
import json
import subprocess
import sys
from pathlib import Path
from typing import NoReturn

import learning_store

DEFAULT_LEARNING_FOLDER = learning_store.DEFAULT_STORE_FOLDER
OWNED_KEYS = frozenset(
    {"commit_stamp", "frozen_code", "repo", "branch", "cwd"})
LEARNING_OUTCOME_KEY = "learning_outcome"
LANDED_AT_KEY = "landed_at"
PRE_EXISTING_KEY = "pre_existing"
FEEDBACK_TEXT_KEY = "feedback_text"
BAD_INPUT_EXIT_CODE = 2


def git_output(*args):
    """The stdout of git run in the current directory, or None
    when git is missing, the directory is no repo, or the repo
    has no such value."""
    try:
        result = subprocess.run(
            ["git", *args], capture_output=True, text=True)
    except OSError:
        return None
    output = result.stdout.strip()
    return output if result.returncode == 0 and output else None


def code_context(finding_stamp):
    """Where the outcome was recorded. Each git value is None,
    never omitted, when the current directory has no repo."""
    return {
        "commit_stamp": finding_stamp,
        "frozen_code": git_output("rev-parse", "HEAD"),
        "repo": git_output("rev-parse", "--show-toplevel"),
        "branch": git_output("rev-parse", "--abbrev-ref", "HEAD"),
        "cwd": str(Path.cwd()),
    }


def parse_arguments():
    parser = argparse.ArgumentParser(
        description="Append one outcome record from stdin to the "
                    "learning queue.")
    parser.add_argument(
        "--stamp",
        help="the finding's own commit stamp; recorded as null "
             "when not given")
    parser.add_argument(
        "--learning-folder", type=Path, default=DEFAULT_LEARNING_FOLDER,
        help="the queue folder holding the day files")
    return parser.parse_args()


def exit_on_bad_input(message) -> NoReturn:
    print(message, file=sys.stderr)
    sys.exit(BAD_INPUT_EXIT_CODE)


def read_record():
    try:
        record = json.load(sys.stdin)
    except (json.JSONDecodeError, UnicodeDecodeError) as error:
        exit_on_bad_input(f"stdin is not one JSON record: {error}")
    if not isinstance(record, dict):
        exit_on_bad_input("stdin must hold one JSON object")
    caller_set_keys = sorted(OWNED_KEYS & record.keys())
    if caller_set_keys:
        exit_on_bad_input(
            f"stdin record must not set keys the script owns: "
            f"{', '.join(caller_set_keys)}")
    if LEARNING_OUTCOME_KEY in record:
        check_non_blank_text(
            LEARNING_OUTCOME_KEY, record[LEARNING_OUTCOME_KEY])
    if LANDED_AT_KEY in record:
        check_landing_date(record[LANDED_AT_KEY])
    if PRE_EXISTING_KEY in record:
        check_pre_existing_mark(record[PRE_EXISTING_KEY])
    if FEEDBACK_TEXT_KEY in record:
        check_non_blank_text(
            FEEDBACK_TEXT_KEY, record[FEEDBACK_TEXT_KEY])
    return record


def check_non_blank_text(field, value):
    """The readers treat any non-blank text as the developer's
    words and match it by prefix, so anything else is refused
    rather than stored."""
    if not isinstance(value, str) or not value.strip():
        exit_on_bad_input(
            f"stdin record field {field} must be "
            f"non-empty text; got {json.dumps(value)}")


def check_landing_date(landed_at):
    """Readers compare landing dates as UTC times, so only text
    in the store's UTC time format is kept."""
    is_utc_time = (isinstance(landed_at, str) and bool(
        learning_store.UTC_TIME_PATTERN.fullmatch(landed_at)))
    if not is_utc_time:
        exit_on_bad_input(
            f"stdin record field {LANDED_AT_KEY} must be a UTC "
            f"time ending in Z; got {json.dumps(landed_at)}")


def check_pre_existing_mark(pre_existing):
    """The mark means "this defect was already there", so a
    record without it omits the field; false is refused."""
    if pre_existing is not True:
        exit_on_bad_input(
            f"stdin record field {PRE_EXISTING_KEY} must be true "
            f"or absent; got {json.dumps(pre_existing)}")


def mark_write_failure(folder, record, error):
    """Leave the durable mark batch runs read; when the mark
    cannot be written either, say so, since the stderr line
    above is then the only trace."""
    try:
        learning_store.record_write_failure(folder, record, error)
    except learning_store.StoreError as mark_error:
        print(f"write-failure mark not left: {mark_error}",
              file=sys.stderr)


def main():
    arguments = parse_arguments()
    record = {**read_record(), **code_context(arguments.stamp)}
    try:
        learning_store.append_record(arguments.learning_folder, record)
    except learning_store.StoreError as error:
        print(f"learning queue write failed for finding "
              f"{record.get('finding_id')}: {error}", file=sys.stderr)
        mark_write_failure(arguments.learning_folder, record, error)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())

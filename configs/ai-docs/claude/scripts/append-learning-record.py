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

DEFAULT_LEARNING_FOLDER = (
    Path(__file__).resolve().parent.parent / "skills"
    / "improve-from-user" / "learning-store"
    / learning_store.LEARNING_FOLDER_NAME)
SHORT_STAMP_LENGTH = 7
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
    head = git_output("rev-parse", "HEAD")
    own_stamp = head[:SHORT_STAMP_LENGTH] if head else None
    return {
        "commit_stamp": finding_stamp or own_stamp,
        "frozen_code": head,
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
        help="the finding's own commit stamp; defaults to HEAD")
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
    except json.JSONDecodeError as error:
        exit_on_bad_input(f"stdin is not one JSON record: {error}")
    if not isinstance(record, dict):
        exit_on_bad_input("stdin must hold one JSON object")
    return record


def main():
    arguments = parse_arguments()
    record = {**read_record(), **code_context(arguments.stamp)}
    try:
        learning_store.append_record(arguments.learning_folder, record)
    except learning_store.StoreError as error:
        print(f"learning queue write failed for finding "
              f"{record.get('finding_id')}: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())

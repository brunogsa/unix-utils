#!/usr/bin/env python3
# claude-capture-staleness-hook.py - Warn when a capture source
# has gone over 3 days without a successful read.
#
# Usage:
#   claude-capture-staleness-hook.py [--help] < event.json
#
# stdin: SessionStart JSON, ignored
# stdout: one warning line per stale source, else nothing
# exit: 0 always, so a read error never fails the session start
#       (the error goes to stderr)

import importlib.util
import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

STALE_AFTER = timedelta(days=3)
USAGE = "usage: claude-capture-staleness-hook.py [--help] < sessionstart.json"

# Only tests set these two, to pin the clock and the folder.
NOW_VARIABLE = "CAPTURE_STALENESS_NOW"
POINTERS_FOLDER_VARIABLE = "CAPTURE_STALENESS_POINTERS_FOLDER"
CAPTURE_SCRIPT = (
    Path(__file__).resolve().parent.parent
    / "skills/usage-audit/scripts/capture-review-measures.py")


def load_capture_script():
    """Import the dash-named capture runner by file path."""
    spec = importlib.util.spec_from_file_location(
        "capture_review_measures", CAPTURE_SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def current_time(capture):
    pinned = os.environ.get(NOW_VARIABLE)
    if pinned is None:
        return datetime.now(timezone.utc)
    return datetime.strptime(pinned, capture.UTC_TIME_FORMAT).replace(
        tzinfo=timezone.utc)


def stale_warnings(capture):
    pinned_folder = os.environ.get(POINTERS_FOLDER_VARIABLE)
    pointers_folder = pinned_folder or capture.default_stores().pointers_folder
    now = current_time(capture)
    last_success = capture.read_last_success(pointers_folder)
    return [
        stale_warning(source, read_at)
        for source, read_at in sorted(last_success.items())
        if read_at is None or now - read_at > STALE_AFTER]


def stale_warning(source, read_at):
    if read_at is None:
        return (f"Capture source {source} has never been read "
                "successfully since its first capture")
    return (f"Capture source {source} is stale: last successful read "
            f"{read_at:%Y-%m-%d %H:%M}Z is over {STALE_AFTER.days} days old")


def main():
    if "--help" in sys.argv[1:]:
        print(USAGE)
        return 0
    try:
        warnings = stale_warnings(load_capture_script())
    except Exception as error:
        print(f"capture staleness check skipped: {error}", file=sys.stderr)
        return 0
    for warning in warnings:
        print(warning)
    return 0


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
# run-tmux-prompt.py - Prompt a tmux pane and await a marker.
#
# Usage:
#   run-tmux-prompt.py --target <pane> --marker <text>
#       [--timeout <s>] [--poll-interval <s>] <prompt>
#   run-tmux-prompt.py --help
#
# stdin: nothing.
#
# stdout: the pane's full history text, once the marker shows
#         more often than the prompt itself contains it
#         (on timeout: the last pane text read)
#
# exit: 0 when the marker appeared, 1 on timeout, 2 on bad input
#       or when tmux rejects the target

import argparse
import subprocess
import sys
import time

DEFAULT_TIMEOUT_SECONDS = 120.0
DEFAULT_POLL_INTERVAL_SECONDS = 1.0
ENTER_DELAY_SECONDS = 1
TIMEOUT_EXIT_CODE = 1
BAD_INPUT_EXIT_CODE = 2


def send_prompt(target, prompt):
    """Type the prompt as literal text, then press Enter in a
    second call after a pause, so the TUI does not swallow the
    newline of a single combined call."""
    subprocess.run(["tmux", "send-keys", "-t", target, "-l", prompt],
                   check=True)
    time.sleep(ENTER_DELAY_SECONDS)
    subprocess.run(["tmux", "send-keys", "-t", target, "Enter"], check=True)


def read_pane_text(target):
    """The pane's whole scrollback and screen as text."""
    result = subprocess.run(
        ["tmux", "capture-pane", "-p", "-S", "-", "-t", target],
        check=True, capture_output=True, text=True)
    return result.stdout


def wait_for_marker(target, marker, timeout_seconds, poll_interval_seconds,
                    echoed_count=0):
    """Poll the pane until the marker shows more than
    echoed_count times: the pane echoes the typed prompt,
    which may name the marker.

    Returns (found, last_text).
    """
    deadline = time.monotonic() + timeout_seconds
    while True:
        pane_text = read_pane_text(target)
        if pane_text.count(marker) > echoed_count:
            return True, pane_text
        if time.monotonic() >= deadline:
            return False, pane_text
        time.sleep(poll_interval_seconds)


def parse_args(argv):
    parser = argparse.ArgumentParser(
        description="Type a prompt into a tmux pane, press Enter, and "
                    "wait for a marker to appear in the pane.")
    parser.add_argument("--target", required=True,
                        help="tmux target pane, e.g. session:0.0")
    parser.add_argument("--marker", required=True,
                        help="text whose appearance ends the wait")
    parser.add_argument("--timeout", type=float,
                        default=DEFAULT_TIMEOUT_SECONDS,
                        help="seconds to wait for the marker")
    parser.add_argument("--poll-interval", type=float,
                        default=DEFAULT_POLL_INTERVAL_SECONDS,
                        help="seconds between pane reads")
    parser.add_argument("prompt", help="text to type into the pane")
    return parser.parse_args(argv)


def main(argv):
    args = parse_args(argv)
    try:
        send_prompt(args.target, args.prompt)
        found, pane_text = wait_for_marker(
            args.target, args.marker, args.timeout, args.poll_interval,
            echoed_count=args.prompt.count(args.marker))
    except subprocess.CalledProcessError as error:
        print(f"tmux failed for target {args.target!r}: {error}",
              file=sys.stderr)
        return BAD_INPUT_EXIT_CODE
    sys.stdout.write(pane_text)
    if not found:
        print(f"marker {args.marker!r} not seen within {args.timeout} s",
              file=sys.stderr)
        return TIMEOUT_EXIT_CODE
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

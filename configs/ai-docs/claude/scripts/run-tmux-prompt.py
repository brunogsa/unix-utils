#!/usr/bin/env python3
# run-tmux-prompt.py - Prompt a tmux pane and await a marker.
#
# Usage:
#   run-tmux-prompt.py --target <pane> --marker <text> <prompt>
#   run-tmux-prompt.py --help
#
# stdin: nothing
# stdout: nothing yet
# exit: 0 on success, 2 on bad input

import argparse
import subprocess
import sys
import time

ENTER_DELAY_SECONDS = 0.3


def send_prompt(target, prompt):
    """Type the prompt as literal text, then press Enter in a
    second call after a pause, so the TUI does not swallow the
    newline of a single combined call."""
    subprocess.run(["tmux", "send-keys", "-t", target, "-l", prompt],
                   check=True)
    time.sleep(ENTER_DELAY_SECONDS)
    subprocess.run(["tmux", "send-keys", "-t", target, "Enter"], check=True)


def parse_args(argv):
    parser = argparse.ArgumentParser(
        description="Type a prompt into a tmux pane, press Enter, and "
                    "wait for a marker to appear in the pane.")
    parser.add_argument("--target", required=True,
                        help="tmux target pane, e.g. session:0.0")
    parser.add_argument("--marker", required=True,
                        help="text whose appearance ends the wait")
    parser.add_argument("prompt", help="text to type into the pane")
    return parser.parse_args(argv)


def main(argv):
    args = parse_args(argv)
    send_prompt(args.target, args.prompt)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

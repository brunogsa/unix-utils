#!/usr/bin/env python3
"""Run any shell command in a new tmux pane, split, or window."""

import os
import re
import subprocess
import sys

HELP = """open-in-tmux - Run any shell command in a new tmux pane, split, or window.

Usage:
  open-in-tmux.py <mode> <command>

Modes:
  vertical     Side-by-side split of the caller's own pane ($TMUX_PANE),
               not the pane the user is currently viewing.
  horizontal   Stacked split of the caller's own pane (same targeting).
  window       New tmux window; leaves the current layout untouched.
  pane:<N>     Type the command into pane N via send-keys, keeping that
               pane's history and state.

Examples:
  open-in-tmux.py vertical "nvim +42 src/auth.ts"
  open-in-tmux.py horizontal "tail -f /tmp/build.log"
  open-in-tmux.py window "watch -n2 kubectl get pods"
  open-in-tmux.py pane:2 "tail -f /tmp/output.txt"

Exit codes:
  0  success
  1  invalid usage or mode, or tmux's own failure code
  2  not inside a tmux session (the command is printed on stdout)

Env:
  TMUX_DRY_RUN=1   print the tmux command instead of running it.
"""

PANE_OPENED_REMINDER = (
    "Pane opened. Wait for the user's next message before any further action. "
    "If they signal they edited the file, re-read it and diff-summarize the changes."
)

SPLIT_FLAGS = {"vertical": "-h", "horizontal": "-v"}


class UsageError(Exception):
    pass


def callers_directory():
    """The logical directory the caller sees, as bash's $PWD: a
    symlinked path stays the link, not its target."""
    logical = os.environ.get("PWD", "")
    physical = os.getcwd()
    if logical and os.path.isabs(logical) and os.path.exists(logical) and os.path.samefile(logical, physical):
        return logical
    return physical


def pane_number(mode):
    number = mode.removeprefix("pane:")
    if not re.fullmatch(r"[0-9]+", number):
        raise UsageError(f"Invalid pane number in '{mode}'. Expected pane:<digit>.")
    return number


def tmux_arguments(mode, command):
    """The tmux argv that opens command in the given mode."""
    if mode in SPLIT_FLAGS:
        # Target this script's own pane, since a split with no -t
        # lands in whichever pane the user is viewing, possibly
        # another window.
        own_pane = os.environ.get("TMUX_PANE", "")
        target = ["-t", own_pane] if own_pane else []
        return ["tmux", "split-window", SPLIT_FLAGS[mode], *target, "-c", callers_directory(), command]
    if mode == "window":
        return ["tmux", "new-window", "-c", callers_directory(), command]
    return ["tmux", "send-keys", "-t", pane_number(mode), command, "Enter"]


def validate_mode(mode):
    if mode in SPLIT_FLAGS or mode == "window":
        return
    if mode.startswith("pane:"):
        pane_number(mode)
        return
    raise UsageError(f"Invalid mode: '{mode}'. Expected vertical | horizontal | window | pane:<N>.")


def parse_arguments(arguments):
    if not arguments:
        raise UsageError("Missing <mode>.")
    mode, command = arguments[0], " ".join(arguments[1:])
    if not command:
        raise UsageError("Missing <command>.")
    validate_mode(mode)
    return mode, command


def run_tmux(argv):
    try:
        return subprocess.run(argv, check=False).returncode
    except FileNotFoundError:
        print("Error: tmux not found.", file=sys.stderr)
        return 127


def main(arguments):
    if arguments[:1] in (["-h"], ["--help"]):
        print(HELP, end="")
        return 0
    try:
        mode, command = parse_arguments(arguments)
    except UsageError as error:
        print(f"Error: {error}\nTry --help for usage.", file=sys.stderr)
        return 1

    if not os.environ.get("TMUX"):
        print("Warning: not inside a tmux session - cannot open a pane.", file=sys.stderr)
        print(command)
        return 2

    argv = tmux_arguments(mode, command)
    if os.environ.get("TMUX_DRY_RUN") == "1":
        print(" ".join(argv))
        return 0
    exit_code = run_tmux(argv)
    if exit_code != 0:
        return exit_code
    print(PANE_OPENED_REMINDER)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

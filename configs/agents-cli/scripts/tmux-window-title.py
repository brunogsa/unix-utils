#!/usr/bin/env python3
import os
import subprocess
import sys

from tmux_window_title import cli

COMMAND_NOT_FOUND = 127


def run_tmux(arguments):
    """Run one tmux call; a missing tmux binary reads as the
    shell's command-not-found exit, not as a crash."""
    try:
        completed = subprocess.run(
            ["tmux", *arguments], capture_output=True, check=False,
            encoding="utf-8", errors="surrogateescape",
        )
    except FileNotFoundError:
        return COMMAND_NOT_FOUND, "", "tmux-window-title: tmux: command not found\n"
    return completed.returncode, completed.stdout, completed.stderr


def _use_byte_preserving_streams():
    for stream in (sys.stdin, sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="surrogateescape")


def read_hook_input():
    if sys.stdin.isatty():
        return ""
    return sys.stdin.read()


def main(arguments):
    _use_byte_preserving_streams()
    invocation = cli.Invocation(
        env=os.environ, read_stdin=read_hook_input, out=sys.stdout, err=sys.stderr, run_tmux=run_tmux,
    )
    return cli.main(arguments, invocation)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

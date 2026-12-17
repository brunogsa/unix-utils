#!/usr/bin/env python3
"""Open a new tmux window in a repo running claude or codex with
a prompt file's contents as its first message."""

import os
import subprocess
import sys
from pathlib import Path

HELP = """Usage: lateral-session.py [--tool claude|codex] <repo-dir> <prompt-file>

Opens a new tmux window in <repo-dir> running claude or codex with the
contents of <prompt-file> as its first message.

Without --tool, the launcher detects the current CLI.

Exits 2 with a `lateral-session: refused` stderr prefix when $TMUX is
unset, <repo-dir> does not exist, the tool is unknown, or --tool has no
value; no window opens.

Fire-and-forget: no stdout, and tmux's exit code and stderr pass through
on failure.
"""

VALUE_FLAGS = ("--tool",)
TOOLS = ("claude", "codex")

# Hooks inherit the daemon's env, so a daemon-backed codex
# session tints or titles the wrong pane.
TOOL_COMMANDS = {"claude": "claude", "codex": "codex --no-daemon"}
GET_AGENT_VENDOR = Path(__file__).resolve().parents[3] / "scripts" / "get-agent-vendor.py"


class Refusal(Exception):
    pass


def parse_arguments(arguments):
    """The value flags as a dict, then the two positionals."""
    flags = {}
    remaining = list(arguments)
    while remaining and remaining[0] in VALUE_FLAGS:
        if len(remaining) < 2:
            raise Refusal(f"{remaining[0]} needs a value")
        flags[remaining[0]] = remaining[1]
        remaining = remaining[2:]
    positionals = remaining + ["", ""]
    return flags, positionals[0], positionals[1]


def current_tool():
    result = subprocess.run([sys.executable, str(GET_AGENT_VENDOR)], stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, text=True, check=False)
    output = result.stdout.rstrip("\n")
    if result.returncode != 0:
        raise Refusal(f"could not detect current tool; pass --tool claude or --tool codex ({output})")
    return output


def launch_window(repo_dir, prompt_file, tool):
    # `--` keeps a prompt starting with `-`
    # from being read as a tool option, and the prompt travels
    # by file path in the window's environment so its bytes
    # never pass through tmux quoting.
    command = f'{TOOL_COMMANDS[tool]} -- "$(cat "$LATERAL_PROMPT_FILE")"'
    try:
        os.execvp("tmux", ["tmux", "new-window", "-c", repo_dir, "-e", f"LATERAL_PROMPT_FILE={prompt_file}", command])
    except FileNotFoundError:
        print("lateral-session: tmux not found", file=sys.stderr)
        return 127


def prepared_launch(arguments):
    """Every check, returning what the window needs."""
    flags, repo_dir, prompt_file = parse_arguments(arguments)
    if not os.environ.get("TMUX"):
        raise Refusal("not inside tmux")
    if not os.path.isdir(repo_dir):
        raise Refusal(f"no such dir: {repo_dir}")
    tool = flags["--tool"] if "--tool" in flags else current_tool()
    if tool not in TOOLS:
        raise Refusal(f"unknown tool: {tool}")
    return repo_dir, prompt_file, tool


def main(arguments):
    if arguments[:1] in (["-h"], ["--help"]):
        print(HELP, end="")
        return 0
    try:
        repo_dir, prompt_file, tool = prepared_launch(arguments)
    except Refusal as refusal:
        print(f"lateral-session: refused - {refusal}", file=sys.stderr)
        return 2
    return launch_window(repo_dir, prompt_file, tool)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

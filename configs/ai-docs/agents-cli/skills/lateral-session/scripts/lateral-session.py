#!/usr/bin/env python3
"""Open a new tmux window in a repo running claude or codex with
a prompt file's contents as its first message."""

import os
import shutil
import subprocess
import sys
from pathlib import Path

HELP = """Usage: lateral-session.py [--tool claude|codex]
         [--handoff-dest <dir> --tasklist <file> --notes <file> --scratchpad <dir>]
         <repo-dir> <prompt-file>

Opens a new tmux window in <repo-dir> running claude or codex with the
contents of <prompt-file> as its first message.

Without --tool, the launcher detects the current CLI.

--handoff-dest copies the tasklist, the notes and the scratchpad into a
hand-off folder before the window opens: <dir>/tasklist.md,
<dir>/scratchpad/notes.md and <dir>/scratchpad/*. All three sources are
required. Symlinks inside the scratchpad are left out of the copy, and
stderr reports how many were skipped.

Exits 2 with a `lateral-session: refused` stderr prefix when $TMUX is
unset, <repo-dir> does not exist, the tool is unknown, a hand-off source
is missing, <dir>, <dir>/scratchpad, <dir>/tasklist.md or any entry
inside an existing <dir>/scratchpad is a symlink, or a value flag has
no value; no window
opens and nothing is copied.

Fire-and-forget: no stdout, and tmux's exit code and stderr pass through
on failure.
"""

VALUE_FLAGS = ("--tool", "--handoff-dest", "--tasklist", "--notes", "--scratchpad")
HANDOFF_DESTINATION_CHILDREN = ("scratchpad", "tasklist.md")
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


def check_handoff_sources(tasklist, notes, scratchpad):
    if not os.path.isfile(tasklist):
        raise Refusal(f"missing hand-off file: {tasklist or '<--tasklist not passed>'}")
    if not os.path.isfile(notes):
        raise Refusal(f"missing hand-off file: {notes or '<--notes not passed>'}")
    if not os.path.isdir(scratchpad):
        raise Refusal(f"missing hand-off scratchpad: {scratchpad or '<--scratchpad not passed>'}")


def symlink_skipper(skipped_paths):
    def ignore_symlinks(directory, names):
        symlink_names = {name for name in names if os.path.islink(os.path.join(directory, name))}
        skipped_paths.extend(os.path.join(directory, name) for name in symlink_names)
        return symlink_names
    return ignore_symlinks


def get_destination_scratchpad_symlinks(destination_scratchpad):
    return [os.path.join(directory, name)
            for directory, directory_names, file_names in os.walk(destination_scratchpad)
            for name in sorted(directory_names + file_names)
            if os.path.islink(os.path.join(directory, name))]


def copy_handoff(destination, *, tasklist, notes, scratchpad):
    if os.path.islink(destination):
        raise Refusal(f"hand-off destination is a symlink: {destination}")
    for child in HANDOFF_DESTINATION_CHILDREN:
        child_path = os.path.join(destination, child)
        if os.path.islink(child_path):
            raise Refusal(f"hand-off destination entry is a symlink: {child_path}")
    nested_symlinks = get_destination_scratchpad_symlinks(os.path.join(destination, "scratchpad"))
    if nested_symlinks:
        raise Refusal(f"hand-off destination entry is a symlink: {nested_symlinks[0]}")
    skipped_paths = []
    try:
        os.makedirs(os.path.join(destination, "scratchpad"), exist_ok=True)
        shutil.copy(tasklist, os.path.join(destination, "tasklist.md"))
        shutil.copytree(scratchpad, os.path.join(destination, "scratchpad"), dirs_exist_ok=True,
                        ignore=symlink_skipper(skipped_paths), copy_function=shutil.copy)
        shutil.copy(notes, os.path.join(destination, "scratchpad", "notes.md"))
    except OSError as error:
        print(error, file=sys.stderr)
        raise Refusal(f"hand-off copy failed into: {destination}") from error
    if skipped_paths:
        print(f"lateral-session: skipped {len(skipped_paths)} symlinks in the hand-off scratchpad", file=sys.stderr)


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
    """Every check and the hand-off copy, returning what the
    window needs."""
    flags, repo_dir, prompt_file = parse_arguments(arguments)
    if not os.environ.get("TMUX"):
        raise Refusal("not inside tmux")
    if not os.path.isdir(repo_dir):
        raise Refusal(f"no such dir: {repo_dir}")
    tool = flags["--tool"] if "--tool" in flags else current_tool()
    if tool not in TOOLS:
        raise Refusal(f"unknown tool: {tool}")
    destination = flags.get("--handoff-dest", "")
    if destination:
        sources = {"tasklist": flags.get("--tasklist", ""), "notes": flags.get("--notes", ""),
                   "scratchpad": flags.get("--scratchpad", "")}
        check_handoff_sources(**sources)
        copy_handoff(destination, **sources)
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

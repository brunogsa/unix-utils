#!/usr/bin/env python3
"""Open neovim's Diffview against a commit-ish in a vertical
tmux split of this session's own pane, through
open-in-tmux.py."""

import os
import shlex
import shutil
import subprocess
import sys
from pathlib import Path

HELP = """diffview-in-tmux - open neovim's Diffview against a commit-ish in a
vertical tmux split of this session's own pane, for branch/diff review.

Usage:
  diffview-in-tmux.py [<ref>]

<ref>  Any git commit-ish to diff the working tree against - branch, tag,
       SHA, HEAD~5, a `git merge-base` output. Omitted: the repo's base
       ref (origin/HEAD, then main, then master), the whole-branch diff.

What it does:
  Checks <ref> names a commit, finds the repo root, then opens a
  side-by-side pane running `nvim -c "DiffviewOpen <ref>"` in that root.
  The base order mirrors get_base_branch in ~/neovim/init.lua.

Exit codes:
  0  pane opened
  1  git missing, not a git work tree, ref names no commit, ref holds
     | or a newline (Vim would run the rest as a command), or no base
  2  not inside tmux (open-in-tmux.py prints the command on stdout)

Env:
  TMUX_DRY_RUN=1   forwarded to open-in-tmux.py: print the tmux command.
"""

OPEN_IN_TMUX = Path(__file__).resolve().parent / "open-in-tmux.py"


class DiffviewError(Exception):
    pass


def git_succeeds(*arguments):
    return subprocess.run(["git", *arguments], capture_output=True, check=False).returncode == 0


def git_output(*arguments):
    result = subprocess.run(["git", *arguments], capture_output=True, text=True, check=False)
    return result.stdout.strip() if result.returncode == 0 else ""


def base_ref():
    """origin's default branch as its remote-tracking ref, then
    local main, then local master.

    origin/main beats main because local main often lags it, so
    a diff against it also shows upstream commits the branch
    never made. A dangling origin/HEAD names no commit and falls
    through."""
    origin_head = git_output("symbolic-ref", "--short", "refs/remotes/origin/HEAD")
    if origin_head and git_succeeds("rev-parse", "--verify", "--quiet", f"{origin_head}^{{commit}}"):
        return origin_head
    for branch in ("main", "master"):
        if git_succeeds("rev-parse", "--verify", branch):
            return branch
    raise DiffviewError("could not detect base branch (origin/HEAD, main, or master).")


def diffview_command(arguments):
    """The pane command: cd to the repo root, then Diffview
    against the requested or base ref."""
    if shutil.which("git") is None:
        raise DiffviewError("git not found.")
    if not git_succeeds("rev-parse", "--is-inside-work-tree"):
        raise DiffviewError("not inside a git work tree.")
    ref = arguments[0] if arguments and arguments[0] else base_ref()
    if "|" in ref or "\n" in ref:
        raise DiffviewError(f"ref holds | or a newline, which Vim runs as a second command: {ref}")
    if not git_succeeds("rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}"):
        raise DiffviewError(f"ref does not resolve to a commit: {ref}")
    root = git_output("rev-parse", "--show-toplevel")
    if not root:
        raise DiffviewError("could not find repo root.")
    return f"cd {shlex.quote(root)} && nvim -c {shlex.quote('DiffviewOpen ' + ref)}"


def main(arguments):
    if arguments[:1] in (["-h"], ["--help"]):
        print(HELP, end="")
        return 0
    try:
        command = diffview_command(arguments)
    except DiffviewError as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1
    sys.stdout.flush()
    os.execv(sys.executable, [sys.executable, str(OPEN_IN_TMUX), "vertical", command])
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

#!/usr/bin/env python3
import glob
import importlib.util
import os
import re
import shlex
import subprocess
import sys
from pathlib import Path

from lib.hook_vendor_adapter import BLOCKING_EXIT_CODE, read_hook_call

LIB_DIR = Path(__file__).resolve().parent / "lib"
UNPARSEABLE = "__UNPARSEABLE__"
COMMAND_WRAPPERS = frozenset({"sudo", "command", "env", "nice", "nohup", "time", "xargs"})
ENV_ASSIGNMENT = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=")
REDIRECTIONS_TAKING_A_WORD = frozenset({">", ">>", "<", "2>", "2>>", "&>", "1>", ">&", "<<", "<<<"})
ATTACHED_REDIRECTION = re.compile(r"^\d*>>?$")
SHELL_EXPANSION = re.compile(r"[$`]")
GLOB_CHARACTERS = re.compile(r"[*?\[]")
RM_WORD_NOT_PART_OF_HYPHENATED_NAME = re.compile(r"(?<![\w-])rm(?![\w-])")
BLOCK_FOOTER = (
    "Tracked files are allowed (git restore); ignored paths like node_modules are allowed.\n"
    "For a genuinely unrecoverable target, use `trash` (trash-cli), or ask the user to confirm."
)


def print_help():
    print("""check-file-removal-recoverability.py - Block rm of files with no recoverable copy

Usage (Claude Code or Codex PreToolUse hook, Bash matcher):
  python3 check-file-removal-recoverability.py < payload.json

Each rm target is judged by the git repo that owns it:
  tracked, or ignored (node_modules, dist, .env.local)  allowed
  untracked and not ignored, or outside any repo        blocked
  a variable, substitution or unparseable rm            blocked

stdin: the PreToolUse JSON payload; tool_input.command holds the shell command
stderr: the blocked targets, when blocking
exit: 0 to allow, 2 to block (stdin that is no JSON object blocks too)""")


def load_lib_module(name):
    spec = importlib.util.spec_from_file_location(name.replace("-", "_"), LIB_DIR / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def git(args, cwd):
    return subprocess.run(["git", *args], cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)


def is_repo(cwd):
    return git(["rev-parse", "--is-inside-work-tree"], cwd).returncode == 0


def get_segments(command, shell_parser):
    pipelines = shell_parser.split_into_pipelines(command)
    return [stage for stages in pipelines for stage in stages]


def get_executable_and_args(segment):
    try:
        tokens = shlex.split(segment.strip(), comments=True)
    except ValueError:
        return UNPARSEABLE, []
    index = 0
    while index < len(tokens) and ENV_ASSIGNMENT.match(tokens[index]):
        index += 1
    while index < len(tokens) and tokens[index] in COMMAND_WRAPPERS:
        index += 1
    if index >= len(tokens):
        return None, []
    return os.path.basename(tokens[index]), tokens[index + 1:]


def get_positional_args(args):
    positional = []
    is_past_options = False
    is_redirect_target = False
    for arg in args:
        if is_redirect_target:
            is_redirect_target = False
        elif arg in REDIRECTIONS_TAKING_A_WORD:
            is_redirect_target = True
        elif ATTACHED_REDIRECTION.match(arg) or arg.startswith("&>"):
            continue
        elif not is_past_options and arg == "--":
            is_past_options = True
        elif is_past_options or not arg.startswith("-"):
            positional.append(arg)
    return positional


def get_removed_path(raw):
    # rm follows the final symlink only for a trailing `/`,
    # `.` or `..`; on a bare link name it removes the link,
    # so only the parent dirs resolve.
    name = os.path.basename(raw)
    if name in ("", ".", ".."):
        return os.path.realpath(raw)
    return os.path.join(os.path.realpath(os.path.dirname(raw)), name)


def get_directory_block(path):
    owner_dir, name = os.path.dirname(path), os.path.basename(path)
    status = git(["status", "--porcelain", "--", name], owner_dir)
    if status.returncode != 0:
        return f"no git repo could vouch for directory: {path}"
    if any(line.startswith("??") for line in status.stdout.splitlines()):
        return f"directory holds untracked (non-ignored) files with no git copy: {path}"
    return None


def get_file_block(path):
    owner_dir, name = os.path.dirname(path), os.path.basename(path)
    if git(["ls-files", "--error-unmatch", "--", name], owner_dir).returncode == 0:
        return None
    if git(["check-ignore", "-q", "--", name], owner_dir).returncode == 0:
        return None
    return f"untracked (non-ignored) file has no git copy: {path}"


def get_path_block(existing_path):
    # The repo owning the target answers, not the session cwd's
    # repo: git run from the cwd says "outside repository" for
    # another repo's path.
    path = get_removed_path(existing_path)
    if os.path.isdir(path) and not os.path.islink(path):
        return get_directory_block(path)
    return get_file_block(path)


def get_target_block(cwd, target):
    if SHELL_EXPANSION.search(target):
        return f"unresolved variable/command-substitution, cannot verify recoverability: {target}"
    joined = os.path.join(cwd, target)
    matches = glob.glob(joined) if GLOB_CHARACTERS.search(target) else [joined]
    existing = [match for match in matches if os.path.lexists(match)]
    return next((block for block in map(get_path_block, existing) if block), None)


def get_cd_destination(cwd, args):
    # The shell's cd folds `sym/..` lexically, unlike rm.
    targets = get_positional_args(args)
    destination = os.path.normpath(os.path.join(cwd, targets[0])) if targets else os.path.expanduser("~")
    return destination if os.path.isdir(destination) else cwd


def get_rm_blocks(cwd, args):
    if not is_repo(cwd):
        return [f"not inside a git repo, deletion is unrecoverable (cwd: {cwd})"]
    blocks = (get_target_block(cwd, target) for target in get_positional_args(args))
    return [block for block in blocks if block]


def get_blocks(command, cwd, shell_parser):
    blocks = []
    is_unparseable = False
    stripped = shell_parser.strip_heredoc_bodies(command)
    for segment in get_segments(stripped, shell_parser):
        executable, args = get_executable_and_args(segment)
        if executable == UNPARSEABLE:
            is_unparseable = True
        elif executable == "cd":
            cwd = get_cd_destination(cwd, args)
        elif executable == "rm":
            blocks.extend(get_rm_blocks(cwd, args))
    if is_unparseable and RM_WORD_NOT_PART_OF_HYPHENATED_NAME.search(stripped):
        blocks.append("could not parse an rm command safely (quoting?) - refusing to allow")
    return blocks


def main(args):
    if args == ["--help"]:
        print_help()
        return 0
    call = read_hook_call(sys.stdin)
    tool_input = call.payload.get("tool_input")
    command = tool_input.get("command") if isinstance(tool_input, dict) else None
    if not isinstance(command, str) or not command.strip():
        return 0
    blocks = get_blocks(command, os.getcwd(), load_lib_module("parse-shell-command"))
    if not blocks:
        return 0
    lines = ["rm guard blocked this command - these targets have no recoverable copy:"]
    lines += [f"  - {block}" for block in blocks]
    print("\n".join([*lines, BLOCK_FOOTER]), file=sys.stderr)
    return BLOCKING_EXIT_CODE


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

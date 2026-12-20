#!/usr/bin/env python3
# check-git-commands.py - Allow specific forms of literal
# git and git-hunk invocations in Bash and Zsh tool calls.
# Scratch repos: git init into an absolute directory, and git
# config writes of only the user.name and user.email keys.
#
# Usage:
#   check-git-commands.py < pretooluse.json
#
# stdin: PreToolUse JSON,
#   {"tool_input": {"command": ...}, "cwd": ...}
# stderr: the rule a blocked command broke and the allowed forms
# exit: 0 allow (malformed input included), 2 block

from __future__ import annotations

import importlib.util
import json
import os
import re
import shlex
import subprocess
import sys
from pathlib import Path

LIB_DIR = Path(__file__).resolve().parent / "lib"


def load_lib_module(name):
    spec = importlib.util.spec_from_file_location(name, LIB_DIR / f"{name}.py")
    if spec is None or spec.loader is None:
        raise ImportError(f"cannot load {name} from {LIB_DIR}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


chain_checks = load_lib_module("commit_chain_checks")
review_policy = load_lib_module("git_review_policy")
shell = load_lib_module("git_guard_shell")
forms = load_lib_module("git_guard_forms")
parse_args = shell.parse_args
FOOTER = "See the commit-standards skill."
GLOBALS_WITH_VALUE = {"-C", "-c", "--git-dir", "--work-tree", "--namespace"}
WHOLE_TREE_ADD_PATHS = {".", "./", "*"}
COMMIT_MESSAGE_OPTIONS = {"-m", "--message"}
COMMIT_CHAIN = ("git diff --cached --quiet && <step> [&& <step> ...] && git commit ...,"
                " each <step> one of: git add <paths> | git-hunk stage <ids> | git-hunk stage <id> -l <lines>")

# Deny texts name the trailer through this placeholder, which
# main() swaps for the calling tool's own trailer.
TRAILER_PLACEHOLDER = "<attribution-trailer>"
ATTRIBUTION_RULE = (f"git commit needs {TRAILER_PLACEHOLDER} as its own last -m,"
                    " or as the last paragraph of the -F file")

FORMS = {
    "commit": [f"git commit [-q] -m '<subject>' [-m '<body>'] -m '{TRAILER_PLACEHOLDER}'",
               f"git commit [-q] -m '<subject>' ... -m '{TRAILER_PLACEHOLDER}' -- <paths>"
               "   (commits only the named paths and leaves other staged files alone)",
               COMMIT_CHAIN,
               "(git-hunk has no -C and stages in the cwd's repository: a chain with a git-hunk step"
               " runs from the repository it commits)"],
    "push": ["git push [-u|--set-upstream] origin refs/heads/<branch>:refs/heads/<branch>",
             "git push origin '<full-oid>^{commit}:refs/heads/<branch>'",
             "git push --force-with-lease=refs/heads/<branch>:<full-expected-oid> origin <refspec>"],
    "reset": ["git reset [--soft|--mixed] [-q] [<ref>] [--] [<paths>]"],
    "clean": ["git clean -n|--dry-run [-d] [-x|-X] [-q]   (short clusters like -nd work)"],
    "checkout": ["git checkout <branch>  |  git checkout -b <branch> [<start>]",
                 "git checkout [<ref>] -- <paths>   (never the path .)"],
    "restore": ["git restore [--staged|-S] <paths>   (never the path .)"],
    "branch": ["git branch [-a|-r|-l|-v|-vv|--show-current|--merged|--no-merged|--contains|--sort=|--format=]",
               "git branch <name> [<start>]  |  git branch -d|--delete <names>"],
    "add": ["git add [--] <named paths>   (stage only named paths: never -A, --all, ., ./, :/, *,"
            " a parent path reaching the repository root, or -u / --update with no path)"],
    "worktree": ["git worktree add [-b <branch>] [--detach] <path> [<commit>]",
                 "git worktree list [--porcelain]  |  remove <path>  |  unlock <path>  |  prune [-n|--dry-run] [-v]"],
    "clone": ["git clone [--no-checkout] [--no-recurse-submodules] <https-url> [<directory>]",
              "git clone [--bare] <absolute local repo> <absolute directory>"
              "   (--no-checkout and --no-recurse-submodules also work)",
              "for PR review, use the isolated GitHub clone form in the pr-review skill"],
    "init": ["git init [-q|--quiet] [-b <branch>|--initial-branch=<branch>] [<absolute directory>]"],
    "config": ["git config get|list [--local|--global|--system] [--show-origin|--show-scope] [<key>]",
               "git config --get|--get-all|--get-regexp <key>  |  git config --list|-l",
               "git config [--local] user.name|user.email <value>   (no other key is writable)"],
}

# Every form above also runs in another directory through -C;
# a cd before git is blocked, so the message must name the way.
OTHER_DIRECTORY_FORM = "git -C <dir> <any form above>   (for another directory; never cd <dir> && git ...)"


class Blocked(Exception):
    """Raised by block(); main() adds the trailer, exits 2."""


def block(rule, subcommand: str | None = "commit"):
    forms = FORMS.get(subcommand, []) if subcommand else []
    allowed = ["Allowed forms:", *(f"  {form}" for form in forms), f"  {OTHER_DIRECTORY_FORM}"] if forms else []
    lines = [f"git guard: {rule}.", *allowed, FOOTER]
    raise Blocked("\n".join(lines))


def skip_globals(tokens, start):
    """Return the global options after a `git` token, and
    the index of its subcommand."""
    index = start
    while index < len(tokens) and tokens[index].startswith("-"):
        index += 2 if tokens[index] in GLOBALS_WITH_VALUE else 1
    return tokens[start:index], index


def get_commit_paths_rule(paths, base_dir):
    if paths is None:
        return None
    if not paths:
        return "git commit -- needs at least one named path"
    unsafe_path = next((path for path in paths if not pathspec_is_safe(path, base_dir)), None)
    if unsafe_path:
        return f"{unsafe_path} is not a named path inside the repository"
    return (chain_checks.get_gitignored_operand_rule(paths, base_dir)
            or chain_checks.get_non_executable_script_rule(paths, base_dir))


def check_commit(args, base_dir):
    args = [part for arg in args for part in (arg.split("=", 1) if arg.startswith("--message=") else [arg])]
    options, positionals, paths = parse_args(args, {"-q", "--"}, COMMIT_MESSAGE_OPTIONS | {"-F", "--file"})
    has_message = any(option in COMMIT_MESSAGE_OPTIONS for option in options)
    has_file = any(option in ("-F", "--file") for option in options)
    if positionals:
        return "git commit takes no pathspecs; stage with git add in the chain"
    paths_rule = get_commit_paths_rule(paths, base_dir)
    if paths_rule:
        return paths_rule
    if has_message == has_file:
        return "git commit needs -m messages or one -F file, not both or neither"
    gitignored_path = chain_checks.get_staged_gitignored_path(base_dir)
    if gitignored_path:
        return (f"{gitignored_path} is staged inside a gitignored runtime folder"
                " that holds work-repo data; unstage it")
    return None


def stages_cwd_or_more(path, base_dir):
    """True when a path, once normalized, is base_dir itself,
    the repository root, or anything above the root."""
    target = os.path.normpath(os.path.join(base_dir, path))
    relative = os.path.relpath(target, chain_checks.find_repo_root(base_dir))
    return target == base_dir or relative in (".", os.pardir) or relative.startswith(os.pardir + os.sep)


def pathspec_is_safe(path, base_dir):
    """True when a path names part of the tree, never the whole
    repository, its parent, or a pathspec pattern."""
    if path.startswith(":") or any(char in path for char in "*?["):
        return False
    return not stages_cwd_or_more(path, base_dir)


def check_checkout(args, base_dir):
    options, positionals, paths = parse_args(args, {"--"}, {"-b"})
    if paths is not None:
        is_path_form = not options and len(positionals) <= 1 and paths
        if is_path_form and all(pathspec_is_safe(path, base_dir) for path in paths):
            return None
        return "git checkout -- needs named paths, never the whole tree, a pattern, or an option"
    if len(positionals) > 1 or not (options or positionals):
        return "git checkout takes one branch, or -b <branch> [<start>]"
    if not all(pathspec_is_safe(name, base_dir) for name in positionals):
        return "git checkout takes a branch name, never a pathspec pattern or the whole tree"
    if not options and os.path.lexists(os.path.join(base_dir, positionals[0])):
        return (f"{positionals[0]} is a path here, and git checkout of a path discards its changes;"
                " use git restore <file> or git switch <branch>")
    return None


def check_restore(args, base_dir):
    _, positionals, _ = parse_args(args, {"--staged", "-S"})
    if not positionals or not all(pathspec_is_safe(path, base_dir) for path in positionals):
        return "git restore needs named paths, never the whole tree or a pattern"
    return None


def check_review_git(segment):
    subcommand, args, git_dir = read_git_segment(segment, None)
    violation = review_policy.get_review_git_violation(subcommand=subcommand, args=args, git_dir=git_dir)
    if violation:
        block(*violation)


def check_stash(args, base_dir):
    action, *options = args or [""]
    if action in {"list", "show"}:
        return review_policy.check_inspection_options(options)
    if action == "pop" and (not options or (len(options) == 1 and re.fullmatch(r"stash@\{\d+\}", options[0]))):
        return None
    if action == "push":
        _, positionals, paths = parse_args(options, {"--"}, {"-m", "--message"})
        if not positionals and (paths is None or (paths and all(pathspec_is_safe(p, base_dir) for p in paths))):
            return None
    return "git stash supports list, show, push [-m <message>] [-- <named paths>] and pop [<stash>]"


def check_add(args, base_dir):
    reason = get_broad_add_reason(args, base_dir)
    if reason:
        return f"git add must stage only named paths: {reason}"
    _, positionals, paths = parse_args(args, {"--", "-u", "--update"})
    if not (positionals or paths):
        return "git add must stage only named paths"
    return None


FORM_CHECKS = {
    **forms.FORM_CHECKS,
    "commit": check_commit, "checkout": check_checkout, "restore": check_restore,
    "add": check_add, "stash": check_stash,
}


def read_git_segment(segment, subcommand):
    """Return the subcommand, its args and the -C dir (or
    None) of a segment that starts with git.

    Blocks any global option other than one -C <dir>, and any
    word starting with ~ except a git commit -m message.
    """
    if not segment or segment[0] != "git":
        block("a guarded git command must run on its own, starting with the word git", subcommand)
    options, sub_index = skip_globals(segment, 1)
    if options and (len(options) != 2 or options[0] != "-C"):
        block(f"the only global option allowed is -C <dir>, not {options[0]}", subcommand)
    if sub_index >= len(segment):
        block("git needs a subcommand", subcommand)
    home_path = get_home_path_word(segment[1:], segment[sub_index])
    if home_path:
        block(f"{home_path} starts with ~, a home path the shell expands, while this guard cannot"
              " tell it from a quoted literal ~: write the absolute path", subcommand)
    return segment[sub_index], segment[sub_index + 1:], (options[1] if options else None)


def get_home_path_word(words, subcommand):
    """The first word starting with ~, or None.

    The guard checks each path against the cwd, so a ~ path it
    cannot expand looks missing and lets a discarding command
    through. A git commit -m message is text git stores, never
    a path, so it is skipped.
    """
    skipped_after = COMMIT_MESSAGE_OPTIONS if subcommand == "commit" else set()
    previous_words = [None, *words[:-1]]
    return next((word for word, previous in zip(words, previous_words)
                 if word.startswith("~") and previous not in skipped_after), None)


def check_form(subcommand, args, base_dir):
    try:
        if subcommand in FORM_CHECKS:
            rule = FORM_CHECKS[subcommand](args, base_dir)
        elif subcommand in review_policy.INSPECTION_COMMANDS:
            rule = review_policy.check_inspection_options(args)
        else:
            rule = f"git {subcommand} is outside the allowed forms"
    except ValueError as error:
        rule = f"{error} for git {subcommand}"
    if rule:
        block(rule, subcommand)


def read_staging_step(step, commit_dir):
    """Return the paths or hunk ids one staging step of the
    chain stages, and the -C dir it runs in.

    git-hunk takes no -C, so its step reports the commit's
    dir; check_chain then checks the cwd sits in that repo.
    Blocks a step outside the allowed forms."""
    if step[:2] == ["git-hunk", "stage"]:
        return chain_checks.get_hunk_stage_operands(step[2:]), commit_dir
    add_sub, staged, stage_dir = read_git_segment(step, "commit")
    if add_sub != "add" or any(path.startswith("-") for path in staged):
        block("each staging step of the chain must be git add <paths>, git-hunk stage <ids>"
              " or git-hunk stage <id> -l <lines>, never an option")
    return staged, stage_dir


def check_chain(segments, cwd):
    first, *steps, last = segments
    diff_sub, diff_args, diff_dir = read_git_segment(first, "commit")
    commit_sub, commit_args, commit_dir = read_git_segment(last, "commit")
    if (diff_sub, diff_args) != ("diff", ["--cached", "--quiet"]) or commit_sub != "commit":
        block("the chain must start with git diff --cached --quiet and end with git commit")
    chain_dir = os.path.normpath(os.path.join(cwd, commit_dir or "."))
    for step in steps:
        staged, stage_dir = read_staging_step(step, commit_dir)
        if not staged or any(arg.startswith("-") for arg in staged) or len({diff_dir, stage_dir, commit_dir}) != 1:
            block("the chain stages named paths or hunks, and every git step uses the same -C <dir>")
        if step[0] == "git":
            check_form("add", staged, chain_dir)
        rule = chain_checks.get_staging_step_rule(staged=staged, is_git_add=step[0] == "git",
                                                  cwd=cwd, chain_dir=chain_dir)
        if rule:
            block(rule)
    if "--" in commit_args:
        block("the chain stages with git add, so its commit names no paths")
    check_form("commit", commit_args, chain_dir)


def split_add_args(args):
    """Return the options and the paths of a git add's words."""
    options, paths, options_ended = [], [], False
    for arg in args:
        if options_ended or arg == "-" or not arg.startswith("-"):
            paths.append(arg)
        elif arg == "--":
            options_ended = True
        else:
            options.append(arg)
    return options, paths


def get_hidden_paths_reason(args, options):
    """Why an add takes paths its words do not show, or None."""
    if has_flag(options, "--pathspec-from-file", ""):
        return "--pathspec-from-file reads paths the command does not show"
    if any(arg.endswith("$") or "$(" in arg or "`" in arg for arg in args):
        return "a command substitution supplies paths the command does not show"
    if any("$" in arg for arg in args):
        return "the paths are hidden in a variable the command does not show"
    if "{}" in args:
        return "a {} placeholder stands for paths the command does not show"
    return None


def has_flag(options, long_name, letter):
    """Whether options hold the long flag, any prefix of it
    that git accepts as an abbreviation, or the short letter
    (an empty letter matches no short flag)."""
    long_options = [option.split("=", 1)[0] for option in options if option.startswith("--")]
    short_flags = [option for option in options if not option.startswith("--")]
    return (any(len(option) > 2 and long_name.startswith(option) for option in long_options)
            or bool(letter) and any(letter in flags for flags in short_flags))


def get_broad_add_reason(args, base_dir):
    """Why a git add stages more than named paths, or None."""
    options, paths = split_add_args(args)
    hidden_reason = get_hidden_paths_reason(args, options)
    if hidden_reason:
        return hidden_reason
    if has_flag(options, "--all", "A") or has_flag(options, "--no-ignore-removal", ""):
        return "-A and --all stage every change"
    if not paths and has_flag(options, "--update", "u"):
        return "-u and --update with no path stage every tracked change"
    for path in paths:
        if path.startswith(":"):
            return f"{path} is a magic pathspec, which can reach the whole tree"
        if any(char in path for char in "*?["):
            return f"{path} holds a glob character, and a glob can match the whole tree"
        if path in WHOLE_TREE_ADD_PATHS or stages_cwd_or_more(path, base_dir):
            return f"{path} stages the whole tree or reaches outside it"
    return None


def run_lib(args, cwd, vendor):
    env = {**os.environ, "CLAUDE_GIT_COMMIT_CWD": cwd, "CLAUDE_GIT_COMMIT_VENDOR": vendor}
    return subprocess.run([sys.executable, str(LIB_DIR / "check-commit-subject-length.py"), *args],
                          env=env, capture_output=True, text=True)


def check_commit_content(command, cwd, vendor):
    attribution = run_lib(["--attributed", command], cwd, vendor)
    if attribution.returncode != 0 or attribution.stdout.strip() != "attributed":
        block(ATTRIBUTION_RULE)
    subject = run_lib([command], cwd, vendor)
    if subject.returncode == 0 and subject.stdout.strip():
        block(subject.stdout.strip().rstrip("."))


def check(command, cwd, vendor):
    statements = shell.get_statements(command)
    if statements is None:
        if shell.LEADING_GIT.match(command):
            block("this command does not parse or shfmt is unavailable; run git directly", None)
        return
    source = command.encode()
    if not shell.find_invocation(statements, source):
        return
    segments = shell.chain_words(statements, source)
    if not segments or len(segments) == 2:
        block(f"a guarded git command runs alone; the only chain allowed is: {COMMIT_CHAIN}")
    if any(word is None for segment in segments for word in segment):
        block(shell.get_non_literal_word_rule(statements))
    base_dir = os.path.abspath(cwd or ".")
    if len(segments) > 1:
        if any(segment[0] == shell.ISOLATED_GIT_ENV[0] for segment in segments):
            block("isolated Git commands must run alone", None)
        check_chain(segments, base_dir)
        check_commit_content(" && ".join(shlex.join(segment) for segment in segments), base_dir, vendor)
        return
    check_standalone(segment=segments[0], base_dir=base_dir, vendor=vendor)


def check_standalone(*, segment, base_dir, vendor):
    if tuple(segment[:2]) == shell.ISOLATED_GIT_ENV:
        check_review_git(segment[2:])
        return
    if segment[0] == "git-hunk":
        if segment[1:] in (["-h"], ["--help"], ["-V"], ["--version"]) or segment[1:2] in (
            ["list"], ["show"], ["skills"],
        ):
            return
        block("git-hunk supports list, show and skills, and stages only in the commit chain", None)
    subcommand, args, git_dir = read_git_segment(segment, None)
    check_form(subcommand, args, os.path.normpath(os.path.join(base_dir, git_dir or ".")))
    if subcommand == "commit":
        check_commit_content(shlex.join(segment), base_dir, vendor)


def main():
    raw = sys.stdin.read()
    try:
        payload = json.loads(raw)
    except ValueError:
        return 0
    adapter = load_lib_module("hook_vendor_adapter")
    vendor = adapter.vendor_of(payload) if isinstance(payload, dict) else adapter.VENDOR_CLAUDE
    tool_input = payload.get("tool_input") if isinstance(payload, dict) else None
    command = tool_input.get("command") if isinstance(tool_input, dict) else None
    if isinstance(command, str) and command:
        try:
            check(command, payload.get("cwd"), vendor)
        except Blocked as blocked:
            trailer_hint = adapter.ATTRIBUTION_TRAILER_HINTS[vendor]
            print(str(blocked).replace(TRAILER_PLACEHOLDER, trailer_hint), file=sys.stderr)
            return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())

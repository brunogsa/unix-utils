#!/usr/bin/env python3
# claude-git-guard.py - Let a Bash command run a risky git
# subcommand only in a few fixed, allowlisted forms.
#
# Usage:
#   claude-git-guard.py < pretooluse.json
#
# stdin: PreToolUse JSON,
#   {"tool_input": {"command": ...}, "cwd": ...}
# stderr: the rule a blocked command broke and the allowed forms
# exit: 0 allow (malformed input included), 2 block

import importlib.util
import json
import os
import re
import shlex
import subprocess
import sys
from collections.abc import Set as AbstractSet
from itertools import dropwhile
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
plain_search = load_lib_module("plain_search")

FOOTER = "See the commit-standards skill."
GUARDED = ("commit", "push", "reset", "clean", "checkout", "restore", "branch", "worktree")
MAY_NAME_GIT = re.compile(r"\b(git|aigitcommit)\b")
UNPARSED_GUARDED = re.compile(r"\b(git\b.*?\b(" + "|".join(GUARDED) + r")|aigitcommit)\b", re.S)
GUARDED_WORD = re.compile(r"\b(" + "|".join(GUARDED) + r")\b")

# add stays out of GUARDED, which would block every narrow add,
# so a git add this guard cannot parse needs its own pattern.
UNPARSED_ADD = re.compile(r"\bgit\b.*?\badd\b", re.S)

# The only heredoc readers whose body is never run as code;
# any other reader keeps its body in the text the guard reads.
INERT_READER = re.compile(r"cat( >>? ?[\w./~-]+)?|tee( -a)? [\w./~-]+|git commit( [\w-]+)* -F -")
HEREDOC_START = re.compile(r"(?<!<)<<(?!<)")
HEREDOC_DELIMITER = re.compile(r"-?\s*(['\"]?)\w+\1")
REDIRECT_TO_FILE = re.compile(r"\s*(>>?\s*[\w./~-]+)?\s*")

# Ways to point git at config that defines an alias, so that
# an unguarded-looking `git p` runs `git push`.
ASSIGNMENT = re.compile(r"^[A-Za-z_]\w*=")
CONFIG_ROUTE = re.compile(r"alias\.|include(if)?\.|^(GIT_CONFIG\w*|HOME|XDG_CONFIG_HOME)=", re.I)

# A word the shell rewrites before running it: a variable, a
# substitution, or a glob or brace pattern.
REWRITTEN_CHARS = "$`*?[{"
GLOB_CHARS = "*?[{"
LITERAL_COMMANDS = {"git", "git-hunk"}
OPERATOR_CHARS = "();<>|&\n"
REDIRECT_OPERATORS = {"<", ">", ">>", "<<", "<<<", "<>", ">|", "&>", "&>>", ">&", "<&"}
WRAPPERS = {"sh", "bash", "zsh", "eval"}

# Commands that run a shell string given as an argument:
# su -c <string>, ssh <host> <string>, watch <string>,
# parallel <string>.
STRING_RUNNERS = {"su", "ssh", "watch", "parallel"}

# The only words that may precede a git add: NAME=value
# assignments and these option-less prefixes.
PLAIN_PREFIXES = {"env", "command", "time", "nice", "nohup"}
ENV_ASSIGNMENT = re.compile(r"[A-Za-z_][A-Za-z0-9_]*=")

# Commands that only print or search their words, so a git word
# after one is text and never runs.
TEXT_COMMANDS = {"echo", "printf", "grep", "egrep", "fgrep", "rg"}
TEXT_CARRIER = re.compile(r"(?<![|>])\|(?!\|)|<\(|>\(")
GLOBALS_WITH_VALUE = {"-C", "-c", "--git-dir", "--work-tree", "--namespace"}
WHOLE_TREE_ADD_PATHS = {".", "./", "*"}
COMMIT_MESSAGE_OPTIONS = {"-m", "--message"}
PROTECTED_BRANCHES = {"main", "master", "head"}
BRANCH_LISTING = {"-a", "--all", "-r", "--remotes", "-l", "--list", "-v", "-vv", "--verbose",
                  "--show-current", "--merged", "--no-merged", "--contains"}
COMMIT_CHAIN = ("git diff --cached --quiet && <step> [&& <step> ...] && git commit ...,"
                " each <step> one of: git add <paths> | git-hunk stage <ids> | git-hunk stage <id> -l <lines>")

# Deny texts name the trailer through this placeholder, which
# main() swaps for the calling tool's own trailer.
TRAILER_PLACEHOLDER = "<attribution-trailer>"
ATTRIBUTION_RULE = (f"git commit needs {TRAILER_PLACEHOLDER} as its own last -m,"
                    " or as the last paragraph of the -F file")

FORMS = {
    "commit": [f'git commit [-q] -m "<subject>" [-m "<body>"] -m "{TRAILER_PLACEHOLDER}"',
               "git commit [-q] -F <file>   (--message/--message=/--file also work; no other option)",
               COMMIT_CHAIN,
               "(git-hunk has no -C and stages in the cwd's repository: a chain with a git-hunk step"
               " runs from the repository it commits)"],
    "push": ["git push [-u|--set-upstream] [--force-with-lease] origin <branch>",
             "git push origin '<full-sha>^{commit}:refs/heads/<branch>'  (no options)"],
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


def tokenize(command, commenters="", punctuation_chars=OPERATOR_CHARS):
    """Split a command into shell words and operator tokens.

    Raises ValueError when the command does not parse.
    """
    lexer = shlex.shlex(command, posix=True, punctuation_chars=punctuation_chars)
    lexer.whitespace = " \t\r"
    lexer.whitespace_split = True
    lexer.commenters = commenters
    return list(lexer)


def dequote(text):
    return re.sub(r"[\"'\\]", "", text)


def is_operator(token):
    return all(char in OPERATOR_CHARS for char in token)


def split_segments(tokens):
    segments, operators, current = [], [], []
    for token in tokens:
        if is_operator(token):
            segments.append(current)
            operators.append(token)
            current = []
        else:
            current.append(token)
    return [*segments, current], operators


def is_git_word(token):
    return token == "git" or token.endswith("/git")


def skip_globals(tokens, start):
    """Return the global options after a `git` token, and
    the index of its subcommand."""
    index = start
    while index < len(tokens) and tokens[index].startswith("-"):
        index += 2 if tokens[index] in GLOBALS_WITH_VALUE else 1
    return tokens[start:index], index


def guarded_subcommands(tokens):
    found = []
    for index, token in enumerate(tokens):
        if is_git_word(token):
            _, sub_index = skip_globals(tokens, index + 1)
            if sub_index < len(tokens) and tokens[sub_index] in GUARDED:
                found.append(tokens[sub_index])
    return found


def names_guarded_git(text, strip_heredoc_bodies):
    try:
        return bool(guarded_subcommands(tokenize(strip_heredoc_bodies(text))))
    except ValueError:
        return bool(UNPARSED_GUARDED.search(text))


def parse_args(args, flags: AbstractSet[str] = frozenset(), valued: AbstractSet[str] = frozenset()):
    """Split args into options, positionals, and the paths
    after `--` (None when there is no `--`).

    Raises ValueError naming an option that is not listed.
    """
    options, positionals, index = [], [], 0
    while index < len(args):
        arg = args[index]
        if arg == "--" and "--" in flags:
            return options, positionals, args[index + 1:]
        if arg in valued and index + 1 < len(args):
            options.append(arg)
            index += 2
            continue
        if arg in flags:
            options.append(arg)
        elif arg.startswith("-") and arg != "-":
            raise ValueError(f"option {arg} is not allowed")
        else:
            positionals.append(arg)
        index += 1
    return options, positionals, None


def get_staged_gitignored_path(base_dir):
    """The first staged path inside a gitignored runtime
    folder, or None. A failed git call (no repo here) leaves
    nothing staged to read, and git commit fails there too."""
    staged = subprocess.run(["git", "-C", base_dir, "diff", "--cached", "--name-only", "-z"],
                            capture_output=True, text=True)
    if staged.returncode != 0:
        return None
    for path in filter(None, staged.stdout.split("\0")):
        if any(folder + "/" in f"/{path}/" for folder in chain_checks.GITIGNORED_FOLDERS):
            return path
    return None


def check_commit(args, base_dir):
    args = [part for arg in args for part in (arg.split("=", 1) if arg.startswith("--message=") else [arg])]
    options, positionals, _ = parse_args(args, {"-q"}, COMMIT_MESSAGE_OPTIONS | {"-F", "--file"})
    has_message = any(option in COMMIT_MESSAGE_OPTIONS for option in options)
    has_file = any(option in ("-F", "--file") for option in options)
    if positionals:
        return "git commit takes no pathspecs; stage with git add in the chain"
    if has_message == has_file:
        return "git commit needs -m messages or one -F file, not both or neither"
    gitignored_path = get_staged_gitignored_path(base_dir)
    if gitignored_path:
        return (f"{gitignored_path} is staged inside a gitignored runtime folder"
                " that holds work-repo data; unstage it")
    return None


def is_protected_branch(name):
    """True for main, master or HEAD under any spelling git
    resolves to them, and for any revision expression."""
    short = re.sub(r"^(refs/)?heads/", "", name)
    is_expression = short == "@" or "@{" in short or any(char in short for char in "^~")
    return is_expression or short.startswith("refs/") or short.casefold() in PROTECTED_BRANCHES


def is_full_object_id(source, base_dir):
    object_format = subprocess.run(
        ["git", "rev-parse", "--show-object-format"], cwd=base_dir,
        capture_output=True, text=True, check=False,
    )
    full_length = {"sha1": 40, "sha256": 64}.get(object_format.stdout.strip())
    return object_format.returncode == 0 and len(source) == full_length


def is_pinned_branch_push(refspec, base_dir):
    match = re.fullmatch(r"([0-9a-fA-F]{40}|[0-9a-fA-F]{64})\^\{commit\}:refs/heads/(.+)", refspec)
    if match is None:
        return False
    object_id, branch = match.groups()
    if branch.startswith(("+", "-")) or is_protected_branch(branch):
        return False
    if not is_full_object_id(object_id, base_dir):
        return False
    result = subprocess.run(
        ["git", "check-ref-format", f"refs/heads/{branch}"], cwd=base_dir,
        capture_output=True, check=False,
    )
    return result.returncode == 0


def check_push(args, base_dir):
    options, positionals, _ = parse_args(args, {"-u", "--set-upstream", "--force-with-lease"})
    if len(positionals) != 2 or positionals[0] != "origin":
        return "git push names exactly origin and one branch"
    branch = positionals[1]
    if ":" in branch and not options and is_pinned_branch_push(branch, base_dir):
        return None
    if ":" in branch or branch[0] in "+-" or is_protected_branch(branch):
        return f"git push may not push {branch}"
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


def check_reset(args, _base_dir):
    parse_args(args, {"--soft", "--mixed", "-q", "--"})
    return None


def check_clean(args, _base_dir):
    for arg in args:
        is_allowed_short = arg.startswith("-") and not arg.startswith("--") and set(arg[1:]) <= set("ndxXq")
        if arg.startswith("-") and arg != "--dry-run" and not is_allowed_short:
            return f"option {arg} is not allowed"
    is_dry_run = any(arg == "--dry-run" or (arg.startswith("-") and "n" in arg and arg[1] != "-") for arg in args)
    return None if is_dry_run else "git clean must be a dry run (-n or --dry-run)"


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


def check_branch(args, _base_dir):
    args = [arg for arg in args if not arg.startswith(("--sort=", "--format="))]
    parse_args(args, BRANCH_LISTING | {"-d", "--delete"})
    return None


# Each worktree action: its flags, its options taking a
# value, and the fewest and most positionals it accepts.
WORKTREE_ACTIONS = {
    "add": ({"--detach"}, {"-b"}, 1, 2),
    "list": ({"--porcelain"}, set(), 0, 0),
    "remove": (set(), set(), 1, 1),
    "unlock": (set(), set(), 1, 1),
    "prune": ({"-n", "--dry-run", "-v"}, set(), 0, 0),
}


def check_worktree(args, _base_dir):
    if not args or args[0] not in WORKTREE_ACTIONS:
        return "git worktree runs only add, list, remove, unlock or prune"
    flags, valued, fewest, most = WORKTREE_ACTIONS[args[0]]
    _, positionals, _ = parse_args(args[1:], flags, valued)
    return None if fewest <= len(positionals) <= most else f"wrong number of paths for git worktree {args[0]}"


FORM_CHECKS = {"commit": check_commit, "push": check_push, "reset": check_reset, "clean": check_clean,
               "checkout": check_checkout, "restore": check_restore, "branch": check_branch,
               "worktree": check_worktree}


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
        rule = FORM_CHECKS[subcommand](args, base_dir)
    except ValueError as error:
        rule = f"{error} for git {subcommand}"
    if rule:
        block(rule, subcommand)


def check_single(segment, first_guarded, cwd):
    subcommand, args, git_dir = read_git_segment(segment, first_guarded)
    if subcommand not in GUARDED:
        block(f"run git {first_guarded} on its own, not inside git {subcommand}", first_guarded)
    check_form(subcommand, args, os.path.normpath(os.path.join(cwd, git_dir or ".")))


def check_words_are_literal(tokens, text, subcommand):
    """Blocks a glob or brace pattern the shell would expand in
    any word of a guarded git command, since git would then get
    branches, paths or hunks the guard never saw.

    A second tokenize pass, with the glob characters as
    punctuation, splits an unquoted one out of its word, while a
    quoted or escaped one stays inside it. A word made only of
    glob characters reads the same either way, so it blocks.
    """
    glob_tokens = tokenize(text, punctuation_chars=OPERATOR_CHARS + GLOB_CHARS)
    has_glob_only_word = any(word and all(char in GLOB_CHARS for char in word) for word in tokens)
    if glob_tokens != tokens or has_glob_only_word:
        block("a guarded git command names literal branches, paths or hunks: quote or drop the glob",
              subcommand)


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


def check_chain(segments, operators, cwd):
    if any(operator != "&&" for operator in operators):
        block(f"the only chain allowed is: {COMMIT_CHAIN}")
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
        rule = chain_checks.get_staging_step_rule(staged=staged, is_git_add=step[0] == "git",
                                                  cwd=cwd, chain_dir=chain_dir)
        if rule:
            block(rule)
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


def find_git_adds(segment):
    """Yield (index, global options, add's first word index) for
    each git add in a segment."""
    for index, token in enumerate(segment):
        if not is_git_word(token):
            continue
        options, sub_index = skip_globals(segment, index + 1)
        if sub_index < len(segment) and segment[sub_index] == "add":
            yield index, options, sub_index


def get_dash_c_directory(options):
    """The directories of every -C in git's global options,
    joined in order, or "" when there is none."""
    directories, index = [], 0
    while index < len(options):
        if options[index] == "-C" and index + 1 < len(options):
            directories.append(options[index + 1])
        index += 2 if options[index] in GLOBALS_WITH_VALUE else 1
    return os.path.join("", *directories)


def is_text_command(segment):
    """Whether the segment's command, after NAME=value words and
    a { group opener, only prints or searches its words."""
    command = next((word for word in segment if word != "{" and not ENV_ASSIGNMENT.match(word)), "")
    return Path(command).name in TEXT_COMMANDS


def refuse_runnable_add_text(segment, text_may_run):
    if text_may_run and UNPARSED_ADD.search(dequote(" ".join(segment))):
        block("git add must stage only named paths, and this text may be run by another command", "add")


def check_broad_add(segments, operators, cwd):
    """Blocks a git add, wherever its segment sits, that uses
    one of these forms: a word before git other than
    NAME=value or env, command, time, nice, nohup,
    unless the segment's command only prints or searches text
    and the whole line has no |, |&, <( or >(: any of them
    may carry the text to a command that runs it, through a
    redirect or group the segment's neighbours would hide.
    A redirect to a file that a later command runs
    (echo git add . > f && sh f) is not covered;
    -A or --all, -u or --update with no path, a path
    naming the whole tree or resolving to the cwd or
    above the repo root.
    A path starting with : (a magic pathspec) is refused.
    Every -C is joined in order into the add's directory.

    Also blocked: a path holding a glob character,
    --pathspec-from-file, and a `$(` or backtick substitution.
    A long option is refused under any abbreviation that
    git accepts."""
    text_may_run = any(TEXT_CARRIER.search(operator) for operator in operators)
    for segment in segments:
        if is_text_command(segment):
            refuse_runnable_add_text(segment, text_may_run)
            continue
        for index, options, sub_index in find_git_adds(segment):
            if not all(word in PLAIN_PREFIXES or ENV_ASSIGNMENT.match(word) for word in segment[:index]):
                block("a command before git can feed git add paths the guard cannot see", "add")
            base_dir = os.path.normpath(os.path.join(cwd, get_dash_c_directory(options)))
            reason = get_broad_add_reason(segment[sub_index + 1:], base_dir)
            if reason:
                block(f"git add must stage only named paths: {reason}", "add")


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
    try:
        staged = subprocess.run(["bash", str(LIB_DIR / "check-staged-comment-format.sh"), command],
                                cwd=cwd or ".", stdout=sys.stderr)
    except OSError:
        return
    if staged.returncode == 1:
        block("the staged files break the comment format (report above)")


def load_strip_heredoc_bodies():
    """Return the lib's heredoc stripper, or a no-op when the
    lib cannot load: nothing stripped means nothing hidden."""
    spec = importlib.util.spec_from_file_location("parse_shell_command", LIB_DIR / "parse-shell-command.py")
    if spec is None or spec.loader is None:
        return lambda text: text
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.strip_heredoc_bodies


def same_tokens_with_comments(text):
    """True when text parses, and reads the same whether `#`
    starts a comment or not, so no comment hides a quote."""
    try:
        return tokenize(text) == tokenize(text, "#")
    except ValueError:
        return False


def heredoc_is_inert(command, opener):
    """True only when the `<<` at opener is a real heredoc read
    by cat, tee or git commit -F -, with nothing after its
    delimiter but a redirect to a file."""
    line_start = command.rfind("\n", 0, opener.start()) + 1
    line_end = command.find("\n", opener.end())
    after = command[opener.end():line_end if line_end != -1 else len(command)]
    delimiter = HEREDOC_DELIMITER.match(after)
    if not delimiter or not REDIRECT_TO_FILE.fullmatch(after[delimiter.end():]):
        return False
    prefix = command[:opener.start()]
    if same_tokens_with_comments(prefix):
        reader = re.split(r"(?<!\\)[;&|(\n]", prefix)[-1]

    # Inside an open double quote only a $( substitution runs
    # a command, so the reader is whatever follows it.
    elif same_tokens_with_comments(prefix + '"') and "$(" in command[line_start:opener.start()]:
        reader = prefix.rpartition("$(")[2]
    else:
        return False
    return bool(INERT_READER.fullmatch(" ".join(reader.split())))


def strip_inert_heredocs(command, strip_heredoc_bodies):
    """Return the command with its heredoc bodies dropped, and
    False; or the command whole, and True, when any heredoc
    may not be inert, so a body that runs as code is read."""
    if all(heredoc_is_inert(command, opener) for opener in HEREDOC_START.finditer(command)):
        return strip_heredoc_bodies(command), False
    return command, True


def may_run_git(command):
    """False only when no word can spell git: quotes and
    backslashes removed, no git, no $ or backtick, and no
    glob or brace pattern beside a guarded word."""
    plain = dequote(command)
    if MAY_NAME_GIT.search(plain) or "$" in command or "`" in command:
        return True
    return any(char in command for char in REWRITTEN_CHARS) and bool(GUARDED_WORD.search(plain))


def unparsed_is_risky(text):
    plain = dequote(text)
    is_rewritten = any(char in text for char in REWRITTEN_CHARS) and GUARDED_WORD.search(plain)
    names_alias = MAY_NAME_GIT.search(plain) and CONFIG_ROUTE.search(text)
    return bool(UNPARSED_GUARDED.search(plain) or is_rewritten or names_alias)


def runs_git(tokens):
    return any(is_git_word(token) for token in tokens)


def has_redirect_before_subcommand(tokens, start, sub_index):
    """True when a redirect sits in git's words from start up
    to its subcommand at sub_index, and a word git runs still
    follows it, so the redirect hides that subcommand.

    A number just before a redirect is that redirect's fd, as
    in 2>, so `git 2>/dev/null` alone hides nothing."""
    is_fd = sub_index + 1 < len(tokens) and tokens[sub_index].isdigit() and is_redirect(tokens[sub_index + 1])
    if not is_fd and not any(is_redirect(word) for word in tokens[start:sub_index + 1]):
        return False
    git_words = get_commands_without_redirects(tokens[start:])[0]
    fd_words = 1 if is_fd else 0
    return len(git_words) > fd_words


def check_git_subcommand(tokens, start):
    """Blocks the git just before start when a redirect hides
    its subcommand, the shell rewrites it, or a -c option can
    define an alias that renames it."""
    options, sub_index = skip_globals(tokens, start)
    if has_redirect_before_subcommand(tokens, start, sub_index):
        block("a redirect goes after git's subcommand and its arguments, never between git"
              " and its subcommand", None)
    if any(option == "-c" or option.startswith("--config-env") for option in options):
        block("git -c and --config-env can define an alias; run git without them", None)
    if sub_index < len(tokens) and any(char in tokens[sub_index] for char in REWRITTEN_CHARS):
        block("git's subcommand must be a plain word, never built from $, a backtick,"
              " a glob or braces", None)


def check_git_words(tokens):
    """Blocks a git whose subcommand the shell rewrites or a
    redirect hides, or whose config can define an alias that
    renames one."""
    for index, token in enumerate(tokens):
        if is_git_word(token):
            check_git_subcommand(tokens, index + 1)
    if runs_git(tokens) and any(CONFIG_ROUTE.search(token) for token in tokens):
        block("a git alias or include, or a GIT_CONFIG, HOME or XDG_CONFIG_HOME override, can"
              " rename a guarded subcommand; leave git config alone", None)


def is_redirect(token):
    """True for <, >, >>, &>, >&, <<< and the like; false
    for <( and >(, which start a command, not a file name."""
    return is_operator(token) and bool(set(token) & set("<>")) and not set(token) & set("()")


def check_glued_redirects(tokens):
    """Blocks an operator token that glues a command separator
    to a redirect, as in ;>f: is_redirect reads it as one
    redirect, so the two commands it splits read as one."""
    glued = next((token for token in tokens if is_redirect(token) and token not in REDIRECT_OPERATORS), None)
    if glued:
        block(f"a command separator and a redirect need a space between them, not {glued}", None)


def get_commands_without_redirects(tokens):
    """Return each command's words, with every redirect and
    its target file dropped, so `a > "$f" b` reads as `a b`."""
    commands, current, is_target_next = [], [], False
    for token in tokens:
        if is_redirect(token):
            is_target_next = True
        elif is_operator(token):
            commands.append(current)
            current, is_target_next = [], False
        elif is_target_next:
            is_target_next = False
        else:
            current.append(token)
    return [*commands, current]


def check_command_words(tokens, text):
    """Blocks a guarded word that a literal git may not be
    the one to run: after any other command, or beside a
    command name the shell rewrites. A redirect's target is
    a file name, never a command name.

    A plain search such as grep runs no program, so a guarded
    word in its own command is only the text it looks for;
    every other command of a chain is still judged alone."""
    names_guarded = GUARDED_WORD.search(text)
    for command in get_commands_without_redirects(tokens):
        words = list(dropwhile(ASSIGNMENT.match, command))
        if not words:
            continue
        if names_guarded and any(char in words[0] for char in REWRITTEN_CHARS):
            block("a command name built from $, a backtick, a glob or braces runs beside a"
                  " guarded git word; run git by name", None)
        guarded = next((word for word in words[1:] if word in GUARDED), None)
        if guarded and words[0] not in LITERAL_COMMANDS and not plain_search.is_plain_search(words):
            block(f"{words[0]} comes before the guarded word {guarded}; run git {guarded}"
                  " with nothing before git", guarded)


def check_wrapped_add(text, strip_heredoc_bodies, cwd):
    """Judges a shell command string like a command line.
    A string that does not parse is refused when it names
    a git add."""
    try:
        segments, operators = split_segments(tokenize(text))
    except ValueError:
        if UNPARSED_ADD.search(dequote(text)):
            block("git add must stage only named paths, and this shell string does not parse", "add")
        return
    check_wrappers(segments, strip_heredoc_bodies, cwd)
    check_broad_add(segments, operators, cwd)


def check_wrappers(segments, strip_heredoc_bodies, cwd):
    for segment in segments:
        runner_at = next((i for i, token in enumerate(segment) if Path(token).name in WRAPPERS | STRING_RUNNERS), None)
        if runner_at is None:
            continue
        for arg in segment[runner_at + 1:]:
            if names_guarded_git(arg, strip_heredoc_bodies):
                block("a guarded git command inside sh -c, bash -c, zsh -c, eval, su -c, ssh, watch or parallel;"
                      " run git directly")
            check_wrapped_add(arg, strip_heredoc_bodies, cwd)


def check_shape(command, segments, operators, first_guarded, cwd):
    if "$" in command or "`" in command:
        block("no $ or backtick anywhere in a guarded git command; put such a message in a -F file",
              first_guarded)
    if operators and len(segments) < 3:
        block(f"a guarded git command runs alone, or as: {COMMIT_CHAIN}", first_guarded)
    if operators:
        check_chain(segments, operators, cwd)
    else:
        check_single(segments[0], first_guarded, cwd)


def substitution_bodies(text):
    """Yield the text inside each backtick or $( ) substitution;
    one whose end cannot be found runs to the end of text."""
    for match in re.finditer(r"`([^`]*)`?", text):
        yield match.group(1)
    for match in re.finditer(r"\$\(", text):
        depth, end = 1, match.end()
        while end < len(text) and depth:
            depth += {"(": 1, ")": -1}.get(text[end], 0)
            end += 1
        body = text[match.end():end - 1 if depth == 0 else end]
        yield body if same_tokens_with_comments(body) else text[match.end():]


def check_text(text, kept_heredocs):
    """Blocks a guarded git command hidden from the tokens: in
    a backtick or $( ) substitution, or in a heredoc body
    that may run as code."""
    for body in substitution_bodies(text):
        plain = dequote(body)
        is_rewritten = GUARDED_WORD.search(plain) and any(char in body for char in REWRITTEN_CHARS)
        if UNPARSED_GUARDED.search(plain) or is_rewritten:
            block("a guarded git command inside a backtick or $( ) substitution; run git directly", None)
    if kept_heredocs and UNPARSED_GUARDED.search(dequote(text)):
        block("a guarded git command inside a heredoc that may run as code; run git directly", None)


def check_tokens(tokens, segments, text, strip_heredoc_bodies, cwd):
    if any(token == "aigitcommit" or token.endswith("/aigitcommit") for token in tokens):
        block("aigitcommit is never allowed; run git commit directly")
    check_wrappers(segments, strip_heredoc_bodies, cwd)
    check_glued_redirects(tokens)
    check_command_words(tokens, text)
    check_git_words(tokens)


def check(command, cwd, vendor):
    command = command.replace("\\\n", "")
    if not may_run_git(command):
        return
    strip_heredoc_bodies = load_strip_heredoc_bodies()
    text, kept_heredocs = strip_inert_heredocs(command, strip_heredoc_bodies)
    text = text.strip()
    try:
        tokens = tokenize(text)
    except ValueError:
        if unparsed_is_risky(text):
            block("this command does not parse (an unbalanced quote?); run the git command on its own")
        if UNPARSED_ADD.search(dequote(text)):
            block("git add must stage only named paths, and this command does not parse"
                  " (an unbalanced quote?)", "add")
        return
    check_text(text, kept_heredocs)
    segments, operators = split_segments(tokens)
    base_cwd = os.path.abspath(cwd or ".")
    check_tokens(tokens, segments, text, strip_heredoc_bodies, base_cwd)
    check_broad_add(segments, operators, base_cwd)
    found = guarded_subcommands(tokens)
    if not found:
        return
    check_words_are_literal(tokens, text, found[0])
    check_shape(command, segments, operators, found[0], base_cwd)
    if "commit" in found:
        check_commit_content(command, cwd or "", vendor)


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

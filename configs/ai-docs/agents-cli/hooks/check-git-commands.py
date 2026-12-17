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
from collections.abc import Set as AbstractSet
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
shell = load_lib_module("git_guard_shell")
FOOTER = "See the commit-standards skill."
GLOBALS_WITH_VALUE = {"-C", "-c", "--git-dir", "--work-tree", "--namespace"}
WHOLE_TREE_ADD_PATHS = {".", "./", "*"}
COMMIT_MESSAGE_OPTIONS = {"-m", "--message"}
PROTECTED_BRANCHES = {"main", "master", "head"}
HTTPS_CLONE_URL = re.compile(r"https://[A-Za-z0-9.-]+(?::[0-9]+)?/[A-Za-z0-9_./~%+-]+")
GITHUB_CLONE_URL = re.compile(r"https://github\.com/[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+")
REVIEW_CLONE_OPTIONS = [
    "--no-checkout", "--template=", "--no-recurse-submodules",
    "-c", "core.hooksPath=/dev/null", "-c", "core.fsmonitor=false",
]
GITHUB_CREDENTIAL_OPTIONS = ["-c", "credential.helper=!gh auth git-credential"]
REVIEW_FETCH_REFS = (
    re.compile(r"refs/pull/[1-9][0-9]*/head:refs/pinned/head"),
    re.compile(r"refs/heads/[A-Za-z0-9_./-]+:refs/pinned/base"),
)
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
    if not re.fullmatch(r"[0-9a-fA-F]{40}|[0-9a-fA-F]{64}", source):
        return False
    object_format = subprocess.run(
        ["git", "-C", base_dir, "rev-parse", "--show-object-format"],
        capture_output=True, text=True, check=False,
    )
    full_length = {"sha1": 40, "sha256": 64}.get(object_format.stdout.strip())
    return object_format.returncode == 0 and len(source) == full_length


def is_ref_name(ref, base_dir):
    result = subprocess.run(
        ["git", "-C", base_dir, "check-ref-format", ref],
        capture_output=True, check=False,
    )
    return result.returncode == 0


def check_push(args, base_dir):
    options = args[:-2]
    if len(args) < 2 or args[-2] != "origin" or len(options) > 1:
        return "git push names exactly origin and one explicit branch refspec"
    source, _, destination = args[-1].partition(":")
    if (not destination.startswith("refs/heads/") or destination.removeprefix("refs/heads/").startswith(("-", "+"))
            or is_protected_branch(destination)
            or not is_ref_name(destination, base_dir)):
        return f"git push may not push {args[-1]}"
    same_branch = source == destination
    pinned = source.endswith("^{commit}") and is_full_object_id(source.removesuffix("^{commit}"), base_dir)
    if not (same_branch or pinned):
        return f"git push may not push {args[-1]}"
    if options:
        option = options[0]
        if same_branch and option in {"-u", "--set-upstream"}:
            return None
        if not option.startswith("--force-with-lease=") or not lease_matches(
            option.removeprefix("--force-with-lease="), destination, base_dir
        ):
            return f"option {option} is not allowed for this refspec"
    return None


def lease_matches(lease, destination, base_dir):
    expected_ref, _, expected_id = lease.partition(":")
    return expected_ref == destination and is_full_object_id(expected_id, base_dir)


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


INSPECTION_COMMANDS = {
    "status", "diff", "log", "show", "rev-parse", "rev-list", "ls-files", "cat-file",
    "merge-base", "describe", "ls-tree", "for-each-ref", "show-ref", "ls-remote",
    "check-ref-format", "blame",
}
WRITING_OPTIONS = {
    "--output", "--ext-diff", "--textconv", "--exec", "--exec-path", "--filters",
    "--stdin", "--upload-pack", "--exclude-hidden",
}


def check_switch(args, _base_dir):
    options, positionals, _ = parse_args(args, {"--detach"}, {"-c", "--create"})
    if len(options) > 1 or len(positionals) > 1 or not (positionals or options in (["-c"], ["--create"])):
        return "git switch takes a branch, -c <new-branch> [<start>] or --detach <ref>"
    return None


def check_merge(args, _base_dir):
    if args in (["--continue"], ["--abort"]):
        return None
    options, positionals, _ = parse_args(args, {"--ff-only", "--no-edit"}, {"-m", "--message"})
    if len(positionals) != 1 or len(options) > 2:
        return "git merge takes one ref with --ff-only, --no-edit or -m <message>"
    return None


def check_rebase(args, _base_dir):
    if args in (["--continue"], ["--abort"], ["--skip"]):
        return None
    options, positionals, _ = parse_args(args, {"--update-refs"}, {"--onto"})
    if len(positionals) == 1 or (len(positionals) == 2 and "--onto" in options):
        return None
    return "git rebase takes one upstream, or --onto <new-base> <old-base> [<branch>]"


def check_clone(args, _base_dir):
    _, positionals, _ = parse_args(args, {"--no-checkout", "--no-recurse-submodules"})
    if len(positionals) in (1, 2) and HTTPS_CLONE_URL.fullmatch(positionals[0]):
        return None
    return "git clone takes one HTTPS repository URL and an optional destination directory"


def check_review_clone(args, git_dir):
    remaining = args[len(REVIEW_CLONE_OPTIONS):]
    if remaining[:2] == GITHUB_CREDENTIAL_OPTIONS:
        remaining = remaining[2:]
    has_review_options = args[:len(REVIEW_CLONE_OPTIONS)] == REVIEW_CLONE_OPTIONS
    if git_dir is not None or not has_review_options or len(remaining) != 2:
        block("isolated git clone requires the PR review options and an explicit destination", "clone")
    url, destination = remaining
    if not GITHUB_CLONE_URL.fullmatch(url) or not os.path.isabs(destination):
        block("isolated git clone requires a GitHub HTTPS URL and an absolute destination", "clone")


def has_review_clone_config(git_dir):
    environment = {**os.environ, "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": "/dev/null"}
    try:
        result = subprocess.run(
            ["git", "-C", git_dir, "config", "--local", "--no-includes", "--null", "--list"],
            env=environment, capture_output=True, text=True, timeout=2,
        )
    except (OSError, UnicodeError, subprocess.TimeoutExpired):
        return False
    if result.returncode:
        return False
    entries = [entry.partition("\n") for entry in result.stdout.split("\0") if entry]
    hooks_paths = [value for key, _, value in entries if key == "core.hookspath"]
    fsmonitors = [value for key, _, value in entries if key == "core.fsmonitor"]
    origin_urls = [value for key, _, value in entries if key == "remote.origin.url"]
    has_config_includes = any(key.startswith(("include.", "includeif.")) for key, _, _ in entries)
    has_disabled_hooks = hooks_paths == ["/dev/null"] and fsmonitors == ["false"]
    has_github_origin = len(origin_urls) == 1 and GITHUB_CLONE_URL.fullmatch(origin_urls[0])
    return has_disabled_hooks and bool(has_github_origin) and not has_config_includes


def check_review_fetch(args):
    if args[:2] != ["--no-recurse-submodules", "origin"] or len(args) != 4:
        block("isolated git fetch takes only the two PR review refspecs from origin", None)
    if not all(pattern.fullmatch(ref) for pattern, ref in zip(REVIEW_FETCH_REFS, args[2:])):
        block("isolated git fetch writes only the pinned PR head and base refs", None)


def check_review_git(segment):
    subcommand, args, git_dir = read_git_segment(segment, None)
    if subcommand == "clone":
        return check_review_clone(args, git_dir)
    if not git_dir or not os.path.isabs(git_dir) or not has_review_clone_config(git_dir):
        block("isolated Git commands after clone require an absolute review clone path", None)
    if subcommand == "fetch":
        return check_review_fetch(args)
    if subcommand in INSPECTION_COMMANDS:
        return check_form(subcommand, args, git_dir)
    is_pinned_branch = len(args) == 3 and args[0] == "-c" and args[2] == "refs/pinned/head"
    if subcommand == "switch" and is_pinned_branch and re.fullmatch(r"pr-[1-9][0-9]*", args[1]):
        return None
    block("isolated Git configuration is limited to PR review commands", None)


def check_fetch(args, _base_dir):
    args = [word for arg in args for word in (arg.split("=", 1) if arg.startswith("--depth=") else [arg])]
    depth_options = [index for index, arg in enumerate(args) if arg == "--depth"]
    if depth_options and not valid_fetch_depth(args, depth_options):
        return "git fetch takes one positive decimal --depth"
    _, positionals, _ = parse_args(args, {"--prune", "-p", "--tags", "--no-tags"}, {"--depth"})
    if not positionals or positionals[0] != "origin":
        return "git fetch names origin"
    if any(":" in ref or ref.startswith("+") for ref in positionals[1:]):
        return "git fetch takes only source refs from origin"
    return None


def valid_fetch_depth(args, options):
    return (
        len(options) == 1 and options[0] + 1 < len(args)
        and re.fullmatch(r"0*[1-9][0-9]*", args[options[0] + 1]) is not None
    )


def check_cherry_pick(args, _base_dir):
    if args == ["--abort"]:
        return None
    if len(args) == 2 and args[0] == "-n" and re.fullmatch(r"(?![-^])(?!.*\.\.)(?!.*\^[@!-]).+", args[1]):
        return None
    return "git cherry-pick supports --abort or -n <one ref>"


def check_stash(args, base_dir):
    action, *options = args or [""]
    if action in {"list", "show"}:
        return check_inspection_options(options)
    if action == "pop" and (not options or (len(options) == 1 and re.fullmatch(r"stash@\{\d+\}", options[0]))):
        return None
    if action == "push":
        _, positionals, paths = parse_args(options, {"--"}, {"-m", "--message"})
        if not positionals and (paths is None or (paths and all(pathspec_is_safe(p, base_dir) for p in paths))):
            return None
    return "git stash supports list, show, push [-m <message>] [-- <named paths>] and pop [<stash>]"


def check_remote(args, _base_dir):
    if args in ([], ["-v"], ["--verbose"]) or (
        len(args) == 2 and args[0] == "get-url" and not args[1].startswith("-")
    ):
        return None
    return "git remote supports -v or get-url <remote>"


def check_init(args, _base_dir):
    args = [word for arg in args for word in (arg.split("=", 1) if arg.startswith("--initial-branch=") else [arg])]
    _, positionals, _ = parse_args(args, {"-q", "--quiet"}, {"-b", "--initial-branch"})
    if len(positionals) <= 1 and all(os.path.isabs(directory) for directory in positionals):
        return None
    return "git init takes [-q] [-b <branch>] and at most one absolute directory"


WRITABLE_CONFIG_KEYS = {"user.name", "user.email"}


def is_identity_config_write(args):
    key_and_value = args[1:] if args[:1] == ["--local"] else args
    if len(key_and_value) != 2:
        return False
    key, value = key_and_value
    return key.lower() in WRITABLE_CONFIG_KEYS and not value.startswith("-")


def check_config(args, _base_dir):
    if is_identity_config_write(args):
        return None
    if args[:1] in (["get"], ["list"]):
        options = {"--get-all", "--show-origin", "--show-scope", "--local", "--global", "--system"}
        _, positionals, _ = parse_args(args[1:], options)
        if len(positionals) == int(args[0] == "get"):
            return None
    else:
        reads = {"--get", "--get-all", "--get-regexp", "--list", "-l"}
        options, positionals, _ = parse_args(args, reads | {"--show-origin", "--show-scope", "--local", "--global", "--system"})
        actions = [option for option in options if option in reads]
        if len(actions) == 1 and len(positionals) == int(actions[0] not in {"--list", "-l"}):
            return None
    return "git config supports read-only get and list forms, and writes only user.name or user.email"


def check_symbolic_ref(args, _base_dir):
    options, positionals, _ = parse_args(args, {"-q", "--quiet", "--short"})
    if positionals != ["HEAD"] or len(options) > 2:
        return "git symbolic-ref supports [-q|--quiet] [--short] HEAD"
    return None


def check_inspection_options(args):
    for arg in args:
        if arg == "--":
            break
        option = arg.split("=", 1)[0]
        if option.startswith("--") and any(disallowed.startswith(option) for disallowed in WRITING_OPTIONS):
            return f"option {option} is not allowed"
    return None


def check_add(args, base_dir):
    reason = get_broad_add_reason(args, base_dir)
    if reason:
        return f"git add must stage only named paths: {reason}"
    _, positionals, paths = parse_args(args, {"--", "-u", "--update"})
    if not (positionals or paths):
        return "git add must stage only named paths"
    return None


FORM_CHECKS = {
    "commit": check_commit, "push": check_push, "reset": check_reset, "clean": check_clean,
    "checkout": check_checkout, "restore": check_restore, "branch": check_branch,
    "worktree": check_worktree, "add": check_add, "switch": check_switch, "merge": check_merge,
    "rebase": check_rebase, "fetch": check_fetch, "cherry-pick": check_cherry_pick, "stash": check_stash,
    "remote": check_remote,
    "config": check_config, "symbolic-ref": check_symbolic_ref, "clone": check_clone,
    "init": check_init,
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
        elif subcommand in INSPECTION_COMMANDS:
            rule = check_inspection_options(args)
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
        block("a guarded git command names only literal branches, paths or hunks: quote or drop the glob")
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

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

import ast
import importlib.util
import io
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
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


chain_checks = load_lib_module("commit_chain_checks")

FOOTER = "See the commit-standards skill."
GUARDED = ("commit", "push", "reset", "clean", "checkout", "restore", "branch", "worktree")
MAY_NAME_GIT = re.compile(r"\b(git|aigitcommit)\b")
UNPARSED_GUARDED = re.compile(r"\b(git\b.*?\b(" + "|".join(GUARDED) + r")|aigitcommit)\b", re.S)
GUARDED_WORD = re.compile(r"\b(" + "|".join(GUARDED) + r")\b")

# The only heredoc readers whose body is never run as code;
# any other reader keeps its body in the text the guard reads.
INERT_READER = re.compile(r"cat( >>? ?[\w./~-]+)?|tee( -a)? [\w./~-]+|git commit( [\w-]+)* -F -")

# A python reading its program from stdin runs a quoted
# heredoc body as python, never as shell, so a body that
# cannot start a process holds no shell words to check.
#
# - Only a quoted delimiter qualifies: an unquoted body runs
#   its $( ) substitutions as shell before python reads it.
#
# - Only `python3 [-I|-u|-B|-E|-s]... - [args]` qualifies:
#   with -c, -m or a script, the body is input to unseen code.
#
# - Only a body is_inert_python accepts qualifies: a fail-
#   closed allowlist, since a denylist of spawn APIs misses
#   one sooner or later and lets git run spelled in pieces.
#
# - Shells (bash, sh, zsh) and any unlisted reader keep their
#   body in the words the guard checks, since they may run it.
#
DATA_READER = re.compile(r"python(3(\.\d+)?)?( -[IuBEs]+)* -( \S+)*")

# The modules an inert body may import: none can start a
# process, load other code, or write a file without open().
INERT_MODULES = frozenset((
    "re", "json", "glob", "sys", "pathlib", "collections", "itertools", "functools", "math", "csv",
    "textwrap", "datetime", "string", "fnmatch", "difflib", "pprint"))

# Words that reach a process, other code or the builtins even
# from an inert module, matched anywhere in the body text.
MAY_SPAWN_PROCESS = re.compile(
    r"subprocess|builtins|__\w+__|\b(os|posix\w*|pty|modules|importlib|getattr|globals|vars"
    r"|ctypes|multiprocessing|pickle|runpy|exec|eval)\b")

# Builtins that compile code or start a debugger or pager.
UNSAFE_BUILTINS = frozenset(("compile", "breakpoint", "help"))

# Attributes leading to frames, and so to their builtins.
FRAME_ATTRIBUTE = re.compile(r"_|f_|tb_|gi_|cr_|ag_")

# Path methods that change the filesystem.
FILE_CHANGING_METHODS = frozenset((
    "write_text", "write_bytes", "touch", "mkdir", "rename", "replace", "unlink", "rmdir",
    "symlink_to", "hardlink_to", "chmod", "lchmod"))
OPEN_KEYWORDS = frozenset(("mode", "buffering", "encoding", "errors", "newline"))
READ_MODE = re.compile(r"[rbt]*")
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
GLOBALS_WITH_VALUE = {"-C", "-c", "--git-dir", "--work-tree", "--namespace"}
WHOLE_TREE = {".", "./"}
COMMIT_MESSAGE_OPTIONS = {"-m", "--message"}
PROTECTED_BRANCHES = {"main", "master", "head"}
BRANCH_LISTING = {"-a", "--all", "-r", "--remotes", "-l", "--list", "-v", "-vv", "--verbose",
                  "--show-current", "--merged", "--no-merged", "--contains"}
COMMIT_CHAIN = ("git diff --cached --quiet && <step> [&& <step> ...] && git commit ...,"
                " each <step> one of: git add <paths> | git-hunk stage <ids> | git-hunk stage <id> -l <lines>")

# Deny texts name the trailer through this placeholder, which
# block() swaps for the calling tool's own trailer.
TRAILER_PLACEHOLDER = "<attribution-trailer>"
ATTRIBUTION_RULE = (f"git commit needs {TRAILER_PLACEHOLDER} as its own last -m,"
                    " or as the last paragraph of the -F file")

# Set once per call by check(), from the vendor adapter.
trailer_hint = None

FORMS = {
    "commit": [f'git commit [-q] -m "<subject>" [-m "<body>"] -m "{TRAILER_PLACEHOLDER}"',
               "git commit [-q] -F <file>   (--message/--message=/--file also work; no other option)",
               COMMIT_CHAIN,
               "(git-hunk has no -C and stages in the cwd's repository: a chain with a git-hunk step"
               " runs from the repository it commits)"],
    "push": ["git push [-u|--set-upstream] [--force-with-lease] origin <branch>",
             "(one plain branch name: no ':', '+' or '-' prefix, never main, master or HEAD)"],
    "reset": ["git reset [--soft|--mixed] [-q] [<ref>] [--] [<paths>]"],
    "clean": ["git clean -n|--dry-run [-d] [-x|-X] [-q]   (short clusters like -nd work)"],
    "checkout": ["git checkout <branch>  |  git checkout -b <branch> [<start>]",
                 "git checkout [<ref>] -- <paths>   (never the path .)"],
    "restore": ["git restore [--staged|-S] <paths>   (never the path .)"],
    "branch": ["git branch [-a|-r|-l|-v|-vv|--show-current|--merged|--no-merged|--contains|--sort=|--format=]",
               "git branch <name> [<start>]  |  git branch -d|--delete <names>"],
    "worktree": ["git worktree add [-b <branch>] [--detach] <path> [<commit>]",
                 "git worktree list [--porcelain]  |  remove <path>  |  unlock <path>  |  prune [-n|--dry-run] [-v]"],
}

# Every form above also runs in another directory through -C;
# a cd before git is blocked, so the message must name the way.
OTHER_DIRECTORY_FORM = "git -C <dir> <any form above>   (for another directory; never cd <dir> && git ...)"


def block(rule, subcommand: str | None = "commit"):
    forms = FORMS.get(subcommand, []) if subcommand else []
    allowed = ["Allowed forms:", *(f"  {form}" for form in forms), f"  {OTHER_DIRECTORY_FORM}"] if forms else []
    lines = [f"git guard: {rule}.", *allowed, FOOTER]
    text = "\n".join(lines).replace(TRAILER_PLACEHOLDER, trailer_hint)
    print(text, file=sys.stderr)
    sys.exit(2)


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
        if token == "git" or token.endswith("/git"):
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


def check_push(args, _base_dir):
    _, positionals, _ = parse_args(args, {"-u", "--set-upstream", "--force-with-lease"})
    if len(positionals) != 2 or positionals[0] != "origin":
        return "git push names exactly origin and one branch"
    branch = positionals[1]
    if ":" in branch or branch[0] in "+-" or is_protected_branch(branch):
        return f"git push may not push {branch}"
    return None


def pathspec_is_safe(path, base_dir):
    """True when a path names part of the tree, never the whole
    repository, its parent, or a pathspec pattern."""
    if path.startswith(":") or any(char in path for char in "*?["):
        return False
    target = os.path.normpath(os.path.join(base_dir, path))
    relative = os.path.relpath(target, chain_checks.find_repo_root(base_dir))
    return target != base_dir and relative != "." and not relative.startswith("..")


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
    word starting with ~.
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
    if add_sub != "add" or any(path.startswith("-") or path in WHOLE_TREE for path in staged):
        block("each staging step of the chain must be git add <paths>, git-hunk stage <ids>"
              " or git-hunk stage <id> -l <lines>, never . or another option")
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


def get_heredoc_body(rest, delimiter):
    """Return the lines of rest before the one closing a
    heredoc opened with delimiter, tabs stripped for `<<-`."""
    word = re.search(r"\w+", delimiter).group()
    lines = []
    for line in rest.split("\n"):
        line = line.lstrip("\t") if delimiter.startswith("-") else line
        if line == word:
            break
        lines.append(line)
    return "\n".join(lines)


def opens_read_only(call):
    """False for an open() or Path.open() call whose mode may
    write or cannot be read from the source."""
    if isinstance(call.func, ast.Name) and call.func.id == "open":
        mode_index = 1
    elif isinstance(call.func, ast.Attribute) and call.func.attr == "open":
        mode_index = 0
    else:
        return True
    modes = call.args[mode_index:mode_index + 1] + [k.value for k in call.keywords if k.arg == "mode"]
    return (
        not any(isinstance(arg, ast.Starred) for arg in call.args)
        and all(k.arg in OPEN_KEYWORDS for k in call.keywords)
        and all(isinstance(m, ast.Constant) and READ_MODE.fullmatch(str(m.value)) for m in modes))


def is_inert_node(node):
    """False for a python node that imports a module outside
    INERT_MODULES, names an unsafe builtin, reaches a frame,
    changes a file, or opens one in a mode that may write."""
    if isinstance(node, ast.Import):
        return all(alias.name.split(".")[0] in INERT_MODULES for alias in node.names)
    if isinstance(node, ast.ImportFrom):
        return node.level == 0 and node.module.split(".")[0] in INERT_MODULES
    if isinstance(node, ast.Name):
        return node.id not in UNSAFE_BUILTINS
    if isinstance(node, ast.Attribute):
        return not FRAME_ATTRIBUTE.match(node.attr) and node.attr not in FILE_CHANGING_METHODS
    if isinstance(node, ast.Call):
        return opens_read_only(node)
    return True


def is_inert_python(body):
    """True only for a body that parses as python and passes
    every allowlist check; any doubt reads as not inert."""
    if MAY_SPAWN_PROCESS.search(body):
        return False
    try:
        tree = ast.parse(body)
    except (SyntaxError, ValueError):
        return False
    return all(is_inert_node(node) for node in ast.walk(tree))


def get_heredoc_reader(command, opener):
    """Return the command that reads the `<<` at opener, with
    whether its delimiter is quoted and the body; None when it
    is no real heredoc with nothing after its delimiter but a
    redirect to a file."""
    line_start = command.rfind("\n", 0, opener.start()) + 1
    line_end = command.find("\n", opener.end())
    after = command[opener.end():line_end if line_end != -1 else len(command)]
    delimiter = HEREDOC_DELIMITER.match(after)
    if not delimiter or not REDIRECT_TO_FILE.fullmatch(after[delimiter.end():]):
        return None
    body = get_heredoc_body(command[line_end + 1:] if line_end != -1 else "", delimiter.group())
    prefix = command[:opener.start()]
    if same_tokens_with_comments(prefix):
        reader = re.split(r"(?<!\\)[;&|(\n]", prefix)[-1]

    # Inside an open double quote only a $( substitution runs
    # a command, so the reader is whatever follows it.
    elif same_tokens_with_comments(prefix + '"') and "$(" in command[line_start:opener.start()]:
        reader = prefix.rpartition("$(")[2]
    else:
        return None
    return " ".join(reader.split()), bool(delimiter.group(1)), body


def get_heredoc_kind(command, opener):
    """Return "inert" for a body never run as code, "data" for
    a quoted body python runs that is_inert_python accepts,
    else "code"."""
    found = get_heredoc_reader(command, opener)
    if found is None:
        return "code"
    reader, is_quoted, body = found
    if INERT_READER.fullmatch(reader):
        return "inert"
    is_data = is_quoted and DATA_READER.fullmatch(reader) and is_inert_python(body)
    return "data" if is_data else "code"


def strip_inert_heredocs(command, strip_heredoc_bodies):
    """Return the text to tokenize, and the text to scan for a
    git command hidden in a heredoc body, or None.

    Bodies are dropped from the tokens only when every heredoc
    is inert or data; a data body is still scanned as text."""
    kinds = {get_heredoc_kind(command, opener) for opener in HEREDOC_START.finditer(command)}
    if "code" in kinds:
        return command, command
    return strip_heredoc_bodies(command), command if "data" in kinds else None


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
    return any(token == "git" or token.endswith("/git") for token in tokens)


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
        if token == "git" or token.endswith("/git"):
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
    a file name, never a command name."""
    names_guarded = GUARDED_WORD.search(text)
    for command in get_commands_without_redirects(tokens):
        words = list(dropwhile(ASSIGNMENT.match, command))
        if not words:
            continue
        if names_guarded and any(char in words[0] for char in REWRITTEN_CHARS):
            block("a command name built from $, a backtick, a glob or braces runs beside a"
                  " guarded git word; run git by name", None)
        guarded = next((word for word in words[1:] if word in GUARDED), None)
        if guarded and words[0] not in LITERAL_COMMANDS:
            block(f"{words[0]} comes before the guarded word {guarded}; run git {guarded}"
                  " with nothing before git", guarded)


def check_wrappers(segments, strip_heredoc_bodies):
    for segment in segments:
        wrapper_at = next((i for i, token in enumerate(segment) if Path(token).name in WRAPPERS), None)
        if wrapper_at is not None and any(names_guarded_git(arg, strip_heredoc_bodies)
                                          for arg in segment[wrapper_at + 1:]):
            block("a guarded git command inside sh -c, bash -c, zsh -c or eval; run git directly")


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


def check_text(text, heredoc_text):
    """Blocks a guarded git command hidden from the tokens: in
    a backtick or $( ) substitution, or in a heredoc body
    that may run as code."""
    for body in substitution_bodies(text):
        plain = dequote(body)
        is_rewritten = GUARDED_WORD.search(plain) and any(char in body for char in REWRITTEN_CHARS)
        if UNPARSED_GUARDED.search(plain) or is_rewritten:
            block("a guarded git command inside a backtick or $( ) substitution; run git directly", None)
    if heredoc_text and UNPARSED_GUARDED.search(dequote(heredoc_text)):
        block("a guarded git command inside a heredoc that may run as code; run git directly", None)


def check_tokens(tokens, segments, text, strip_heredoc_bodies):
    if any(token == "aigitcommit" or token.endswith("/aigitcommit") for token in tokens):
        block("aigitcommit is never allowed; run git commit directly")
    check_wrappers(segments, strip_heredoc_bodies)
    check_glued_redirects(tokens)
    check_command_words(tokens, text)
    check_git_words(tokens)


def check(command, cwd, vendor):
    global trailer_hint
    trailer_hint = load_lib_module("hook_vendor_adapter").ATTRIBUTION_TRAILER_HINTS[vendor]
    command = command.replace("\\\n", "")
    if not may_run_git(command):
        return
    strip_heredoc_bodies = load_strip_heredoc_bodies()
    text, heredoc_text = strip_inert_heredocs(command, strip_heredoc_bodies)
    text = text.strip()
    try:
        tokens = tokenize(text)
    except ValueError:
        if unparsed_is_risky(text):
            block("this command does not parse (an unbalanced quote?); run the git command on its own")
        return
    check_text(text, heredoc_text)
    segments, operators = split_segments(tokens)
    check_tokens(tokens, segments, text, strip_heredoc_bodies)
    found = guarded_subcommands(tokens)
    if not found:
        return
    check_words_are_literal(tokens, text, found[0])
    check_shape(command, segments, operators, found[0], os.path.abspath(cwd or "."))
    if "commit" in found:
        check_commit_content(command, cwd or "", vendor)


def main():
    raw = sys.stdin.read()
    try:
        payload = json.loads(raw)
    except ValueError:
        return 0
    adapter = load_lib_module("hook_vendor_adapter")
    vendor = adapter.read_hook_call(io.StringIO(raw)).vendor if isinstance(payload, dict) else adapter.VENDOR_CLAUDE
    tool_input = payload.get("tool_input") if isinstance(payload, dict) else None
    command = tool_input.get("command") if isinstance(tool_input, dict) else None
    if isinstance(command, str) and command:
        check(command, payload.get("cwd"), vendor)
    return 0


if __name__ == "__main__":
    sys.exit(main())

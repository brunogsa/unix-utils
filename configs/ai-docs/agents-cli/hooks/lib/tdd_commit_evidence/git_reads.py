import os
import re
import subprocess
from functools import lru_cache
from pathlib import Path

from .shell_words import DIRECTORY_OPTION, get_chain_segments, get_literal_cd_target, get_shell_words

GIT_TIMEOUT_SECONDS = 3

# git ignores an alias that hides a built-in, except for a
# deprecated one, so none of these built-ins can be made to
# run commit. Any other subcommand or option, an alias
# included, is a possible commit, as is any GIT_* variable.
NO_COMMIT_GIT_SUBCOMMANDS = frozenset({"status", "diff", "log", "show", "restore", "checkout", "worktree"})
GIT_WORD = re.compile(r"(?<![\w.-])git(?![\w./-])", re.IGNORECASE)

# The name must end its shell word: a quote, backslash or $
# after it splices on more, so diff"tool" runs difftool.
NO_COMMIT_GIT_CALL = re.compile(rf"[ \t]+(?:{'|'.join(sorted(NO_COMMIT_GIT_SUBCOMMANDS))})(?=[\s;&|()<>]|$)")

# A read in another repo runs that repo's config, so only a
# plain path - no quote, $ or ~ - is read and screened, and
# its aliases count as programs there.
#
# Its hooksPath is judged like any repo's: only the default
# dir passes, unless the call holds lone reads only (below).
PLAIN_DIRECTORY = r"[\w.+/][\w.+/-]*"
READ_ONLY_DIR_CALL = re.compile(rf"[ \t]+-C[ \t]+({PLAIN_DIRECTORY})[ \t]+(?:status|diff|log|show)(?=[\s;&|()<>]|$)")
DIR_CALL_PROGRAM_KEY = re.compile(r"alias\.(?:status|diff|log|show|worktree)", re.IGNORECASE)

WORKTREE_CALL_WITH_ARGUMENTS = re.compile(rf"[ \t]+(?:-C[ \t]+({PLAIN_DIRECTORY})[ \t]+)?worktree(?=[\s;&|()<>]|$)([^;&|()<>\n]*)")
WORKTREE_UNSCANNABLE_CHARACTERS = "'\"\\$`~#*?[{"
WORKTREE_ADD_SUBCOMMAND = "add"
WORKTREE_ADD_WORDS = ["worktree", WORKTREE_ADD_SUBCOMMAND]
WORKTREE_LIST_SUBCOMMAND = "list"
GIT_PROGRAM = "git"
PARENT_DIRECTORY = ".."

ALLOWED_WORKTREE_ADD_FLAGS = frozenset({"--detach", "--no-checkout", "--quiet", "-q"})
ALLOWED_WORKTREE_ADD_BRANCH_OPTIONS = frozenset({"-b", "-B"})
MAX_WORKTREE_ADD_OPERANDS = 2
DEFAULT_WORKTREE_DIRECTORY = "."
HOOKS_PATH_KEY = "core.hookspath"

# A call made only of git reads plants no hook, so its repo
# needs no default hooks dir: it runs only the hooks a read
# can fire.
#
# git 2.55 showed status and diff refresh a stale index stat,
# writing the index and firing post-index-change; log and
# show fired no hook.
#
# worktree add checks out the new tree, writes its index and
# updates refs, per githooks(5).
LONE_READ_SUBCOMMANDS = frozenset({"status", "diff", "log", "show"})
INDEX_CHANGE_HOOK = "post-index-change"
WORKTREE_SUBCOMMAND = "worktree"
FIRED_HOOKS = {
    "status": frozenset({INDEX_CHANGE_HOOK}),
    "diff": frozenset({INDEX_CHANGE_HOOK}),
    "restore": frozenset({INDEX_CHANGE_HOOK}),
    WORKTREE_SUBCOMMAND: frozenset({"post-checkout", "reference-transaction", INDEX_CHANGE_HOOK}),
}

# --output names a file the read writes; git rejects a
# shortened --outp, so this prefix covers every spelling.
OUTPUT_OPTION_PREFIX = "--output"
LONE_READ_UNREADABLE_CHARACTERS = "#\\\n"

# Each key names a program git runs by itself, even under a
# listed subcommand, so a planted one can run commit.
CONFIG_PROGRAM_KEY = re.compile(
    r"core\.fsmonitor|core\.pager|pager\..+|diff\.external"
    r"|diff\..+\.(?:textconv|command)|filter\..+\.(?:smudge|clean|process)"
    r"|gpg\.(?:.+\.)?program|merge\..+\.driver|interactive\.difffilter"
    r"|include\.path|includeif\..+\.path|trailer\..+\.(?:cmd|command)|hook\..+\.command",
    re.IGNORECASE,
)
SAMPLE_HOOK_SUFFIX = ".sample"


def run_git(cwd: str | None, *arguments: str) -> subprocess.CompletedProcess | None:
    try:
        return subprocess.run(
            ["git", *arguments], cwd=cwd, capture_output=True, text=True, timeout=GIT_TIMEOUT_SECONDS, check=False
        )
    except (OSError, subprocess.TimeoutExpired):
        return None


def sits_in_superproject_git_dir(repo: str | None, common_dir: Path) -> bool:
    # A submodule keeps its git dir at
    # <super>/.git/modules/<name>, so only a git dir under
    # the superproject's own .git passes.
    superproject = run_git(repo, "rev-parse", "--show-superproject-working-tree")
    if superproject is None or superproject.returncode != 0 or superproject.stdout.strip() == "":
        return False
    super_root = superproject.stdout.removesuffix("\n")
    super_common = run_git(super_root, "rev-parse", "--git-common-dir")
    if super_common is None or super_common.returncode != 0:
        return False
    super_git_dir = (Path(super_root) / super_common.stdout.removesuffix("\n")).resolve()
    return super_git_dir.name == ".git" and common_dir.is_relative_to(super_git_dir / "modules")


def has_dot_git_dir(repo: str | None) -> bool:
    # A non-repo or bare dir turns into a repo when a call
    # writes config, HEAD, objects and refs, none named .git.
    common = run_git(repo, "rev-parse", "--git-common-dir")
    if common is None or common.returncode != 0:
        return False
    common_dir = (Path(repo or Path.cwd()) / common.stdout.removesuffix("\n")).resolve()
    return common_dir.name == ".git" or sits_in_superproject_git_dir(repo, common_dir)


def reads_in_safe_repo(text: str, end: int, cwd: str | None) -> bool:
    match = READ_ONLY_DIR_CALL.match(text, end)
    if match is None:
        return False
    repo = str(Path(cwd or Path.cwd()) / match.group(1))
    entries = get_config_entries(repo)
    if entries is None or not has_dot_git_dir(repo):
        return False
    elif runs_configured_program(repo) and not runs_only_hook_free_reads(text, cwd):
        return False
    return not any(DIR_CALL_PROGRAM_KEY.fullmatch(key) for key, _ in entries)


def is_no_commit_call(text: str, end: int, cwd: str | None) -> bool:
    worktree = WORKTREE_CALL_WITH_ARGUMENTS.match(text, end)
    if worktree is None:
        return NO_COMMIT_GIT_CALL.match(text, end) is not None or reads_in_safe_repo(text, end, cwd)
    words = get_scannable_worktree_words(worktree.group(2))
    if words is None:
        return False
    elif words[:1] == [WORKTREE_LIST_SUBCOMMAND]:
        return NO_COMMIT_GIT_CALL.match(text, end) is not None or reads_in_safe_repo(text, end, cwd)
    elif words[:1] != [WORKTREE_ADD_SUBCOMMAND] or not has_no_earlier_step_before_git(text, end):
        return False
    repo = Path(cwd or Path.cwd()) / (worktree.group(1) or DEFAULT_WORKTREE_DIRECTORY)
    return adds_worktree_safely(str(repo), words[1:])


def has_no_earlier_step_before_git(text: str, git_end_offset: int) -> bool:
    return text[:git_end_offset].strip().lower() == GIT_PROGRAM


def get_scannable_worktree_words(arguments: str) -> list[str] | None:
    has_unscannable = any(character in arguments for character in WORKTREE_UNSCANNABLE_CHARACTERS)
    return None if has_unscannable else arguments.split()


def get_allowed_worktree_add_target_or_none(arguments: list[str]) -> str | None:
    operands = []
    words = iter(arguments)
    for word in words:
        if word in ALLOWED_WORKTREE_ADD_BRANCH_OPTIONS:
            branch = next(words, None)
            if branch is None or branch.startswith("-"):
                return None
        elif word in ALLOWED_WORKTREE_ADD_FLAGS:
            continue
        elif word.startswith("-"):
            return None
        else:
            operands.append(word)
    has_operands = 0 < len(operands) <= MAX_WORKTREE_ADD_OPERANDS
    return operands[0] if has_operands and re.fullmatch(PLAIN_DIRECTORY, operands[0]) else None


def has_unreadable_git_answer(*answers: subprocess.CompletedProcess | None) -> bool:
    return any(answer is None or answer.returncode != 0 for answer in answers)


def places_tree_in_git_or_hooks_dir_or_unreadable(repo: str, target: str) -> bool:
    common = run_git(repo, "rev-parse", "--git-common-dir")
    hooks = run_git(repo, "rev-parse", "--git-path", "hooks")
    if common is None or hooks is None or has_unreadable_git_answer(common, hooks):
        return True
    tree = (Path(repo) / target).resolve()
    git_dirs = [(Path(repo) / answer.stdout.removesuffix("\n")).resolve() for answer in (common, hooks)]
    return any(tree.is_relative_to(git_dir) for git_dir in git_dirs)


def passes_through_link(repo: str, target: str) -> bool:
    path = Path(repo).resolve()
    for part in Path(target).parts:
        path = path.parent if part == PARENT_DIRECTORY else path / part
        if path.is_symlink():
            return True
    return False


def adds_worktree_safely(repo: str, arguments: list[str]) -> bool:
    target = get_allowed_worktree_add_target_or_none(arguments)
    if target is None or passes_through_link(repo, target) or fires_program_in_repo(repo, WORKTREE_SUBCOMMAND):
        return False
    return not places_tree_in_git_or_hooks_dir_or_unreadable(repo, target)


def get_active_hook_names(hooks_dir: Path) -> set[str] | None:
    # Lowercased, since macOS finds post-index-change under any
    # case. None when the dir cannot be listed: unknown hooks.
    try:
        entries = list(hooks_dir.iterdir())
    except FileNotFoundError:
        return set()
    except OSError:
        return None
    return {
        entry.name.lower()
        for entry in entries
        if entry.is_file() and not entry.name.endswith(SAMPLE_HOOK_SUFFIX) and os.access(entry, os.X_OK)
    }


def has_active_hook(hooks_dir: Path) -> bool:
    hook_names = get_active_hook_names(hooks_dir)
    return hook_names is None or len(hook_names) > 0


def get_config_entries(cwd: str | None) -> list[tuple[str, str]] | None:
    # -z splits a value from its key by a newline, so a value
    # holding newlines cannot pass for another key.
    listed = run_git(cwd, "config", "-z", "--get-regexp", ".")
    if listed is None or listed.returncode not in (0, 1):
        return None
    entries = []
    for entry in filter(None, listed.stdout.split("\0")):
        key, _, value = entry.partition("\n")
        entries.append((key, value))
    return entries


def runs_hooks_elsewhere(cwd: str | None, hooks_dir: Path) -> bool:
    # A call can plant hooks in a dir outside .git without
    # naming .git, so only the default hooks dir is screened.
    common = run_git(cwd, "rev-parse", "--git-common-dir")
    if common is None or common.returncode != 0:
        return True
    default_dir = Path(cwd or Path.cwd()) / common.stdout.removesuffix("\n") / "hooks"
    return hooks_dir.resolve() != default_dir.resolve()


@lru_cache(maxsize=None)
def runs_configured_program(cwd: str | None) -> bool:
    # git config and rev-parse run no configured program; an
    # unreadable answer counts as one, and a non-repo has no
    # hooks to run.
    entries = get_config_entries(cwd)
    hooks = run_git(cwd, "rev-parse", "--git-path", "hooks")
    if entries is None or hooks is None:
        return True
    elif any(CONFIG_PROGRAM_KEY.fullmatch(key) for key, _ in entries):
        return True
    elif hooks.returncode != 0:
        return False

    # git ends the path with one newline; any other blank is
    # part of the path git runs hooks from.
    hooks_dir = Path(cwd or Path.cwd()) / hooks.stdout.removesuffix("\n")
    return runs_hooks_elsewhere(cwd, hooks_dir) or has_active_hook(hooks_dir)


def names_program_key(entries: list[tuple[str, str]]) -> bool:
    return any(CONFIG_PROGRAM_KEY.fullmatch(key) or DIR_CALL_PROGRAM_KEY.fullmatch(key) for key, _ in entries)


@lru_cache(maxsize=None)
def fires_program_in_repo(repo: str, subcommand: str) -> bool:
    # Only the hooks this subcommand can fire count, so a
    # husky or lefthook dir outside .git passes. A non-repo, an
    # unreadable answer or an unlistable hooks dir fails closed.
    entries = get_config_entries(repo)
    hooks = run_git(repo, "rev-parse", "--git-path", "hooks")
    if entries is None or hooks is None or hooks.returncode != 0:
        return True
    elif names_program_key(entries) or not has_dot_git_dir(repo):
        return True
    hooks_dir = Path(repo) / hooks.stdout.removesuffix("\n")
    if subcommand == WORKTREE_SUBCOMMAND and runs_worktree_hooks_elsewhere(repo, entries, hooks_dir):
        return True

    # A missing dir outside .git may be one git finds by another
    # path than this join, as a padded or ~ value can be.
    if not hooks_dir.is_dir() and runs_hooks_elsewhere(repo, hooks_dir):
        return True
    hook_names = get_active_hook_names(hooks_dir)
    if hook_names is None:
        return True
    return not hook_names.isdisjoint(FIRED_HOOKS.get(subcommand, frozenset()))


def runs_worktree_hooks_elsewhere(repo: str, entries: list[tuple[str, str]], hooks_dir: Path) -> bool:
    # git resolves a relative core.hooksPath in the new
    # worktree, whose checkout may hold hooks this repo's
    # screen never sees, so only the default hooks dir passes.
    has_relative_path = any(
        key.lower() == HOOKS_PATH_KEY and not Path(value).is_absolute() for key, value in entries
    )
    return has_relative_path or runs_hooks_elsewhere(repo, hooks_dir)


def get_git_arguments(words: list[str]) -> list[str]:
    return words[3:] if get_directory_option_value(words) is not None else words[1:]


def get_lone_read_or_worktree_add(words: list[str]) -> tuple[str, str] | None:
    directory = get_directory_option_value(words)
    rest = get_git_arguments(words)
    is_plain_directory = directory is None or re.fullmatch(PLAIN_DIRECTORY, directory) is not None
    if words[:1] != ["git"] or not is_plain_directory:
        return None
    elif rest[:2] == WORKTREE_ADD_WORDS:
        return directory or ".", WORKTREE_SUBCOMMAND
    elif not rest or rest[0] not in LONE_READ_SUBCOMMANDS:
        return None
    writes_output = any(word.startswith(OUTPUT_OPTION_PREFIX) for word in rest[1:])
    return None if writes_output else (directory or ".", rest[0])


def get_lone_reads(text: str, cwd: str | None) -> list[tuple[str, str]] | None:
    # Each step's repo and subcommand, for a call that is only
    # git reads joined by &&, after at most one leading literal
    # cd. None for any other call.
    words = get_shell_words(text)
    segments = get_chain_segments(text)
    has_unreadable_text = any(character in text for character in LONE_READ_UNREADABLE_CHARACTERS)
    if has_unreadable_text or words is None or segments is None or not segments[0]:
        return None
    moved_to = get_literal_cd_target(text, words) if segments[0][0] == "cd" else None
    if segments[0][0] == "cd" and moved_to is None:
        return None
    steps = segments[1:] if moved_to is not None else segments
    reads = [get_lone_read_or_worktree_add(step) for step in steps]
    known_reads = [read for read in reads if read is not None]
    if not reads or len(known_reads) < len(reads):
        return None
    base = Path(moved_to or cwd or Path.cwd())
    return [(str(base / directory), subcommand) for directory, subcommand in known_reads]


def runs_only_hook_free_reads(text: str, cwd: str | None) -> bool:
    reads = get_lone_reads(text, cwd)
    return reads is not None and not any(fires_program_in_repo(repo, subcommand) for repo, subcommand in reads)


def runs_git_in_cwd(text: str) -> bool:
    # A git -C read runs in its own repo, screened above.
    git_ends = (match.end() for match in GIT_WORD.finditer(text))
    return any(READ_ONLY_DIR_CALL.match(text, end) is None for end in git_ends)


def is_committed_unchanged(path: Path) -> bool:
    # rev-parse and hash-object run no fsmonitor or filter
    # command, so a planted git config cannot act through them.
    committed = run_git(str(path.parent), "rev-parse", "--verify", "--quiet", f"HEAD:./{path.name}")
    current = run_git(str(path.parent), "hash-object", "--no-filters", "--", path.name)
    if committed is None or current is None:
        return False
    is_known = committed.returncode == 0 and current.returncode == 0
    return is_known and committed.stdout.strip() == current.stdout.strip()


def get_directory_option_value(segment: list[str]) -> str | None:
    has_directory = segment[1:2] == [DIRECTORY_OPTION] and len(segment) > 2
    return segment[2] if has_directory else None

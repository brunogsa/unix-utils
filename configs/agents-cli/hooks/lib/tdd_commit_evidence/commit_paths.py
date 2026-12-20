from datetime import datetime
from pathlib import Path

from .dependencies import git_guard_shell, staged_file_checks, suppression_patterns
from .evidence_entries import HEADER_CLOCK_SLACK_SECONDS
from .git_reads import (
    LONE_READ_UNREADABLE_CHARACTERS,
    fires_program_in_repo,
    get_directory_option_value,
    has_dot_git_dir,
    runs_configured_program,
)
from .shell_words import END_OF_OPTIONS, UNREADABLE_WORD, get_chain_segments

# A NEVER-RED entry covers only test files, named the way the
# common runners discover them.
TEST_DIRECTORY_NAMES = frozenset({"tests", "test", "__tests__"})
TEST_STEM_PREFIXES = ("test_", "test-")
TEST_STEM_SUFFIXES = ("_test", ".test", ".spec")

# A prose-only call skips the evidence check, so it allows
# only words whose meaning the screen can read off the text,
# in a shape check-git-commands.py also lets run.
PROSE_MESSAGE_OPTIONS = frozenset({"-m", "--message"})
ATTACHED_MESSAGE_PREFIX = "--message="
PROSE_COMMIT_FLAGS = frozenset({"-q"})

# git diff --cached --quiet exits 1 when anything is staged,
# which stops the chain, so its commit holds only the paths
# its git add names.
EMPTY_INDEX_CHECK = ["git", "diff", "--cached", "--quiet"]

# git restore's two spellings of "write only the index".
UNSTAGE_OPTIONS = frozenset({"--staged", "-S"})


def get_chain_without_directory(segments: list[list[str]]) -> tuple[list[list[str]], str | None] | None:
    # The git guard runs every git step of its chain in one
    # -C dir or in none, so the paths resolve against that dir.
    # A chain whose steps disagree shows no single dir: None.
    directories = {get_directory_option_value(segment) for segment in segments}
    if len(directories) != 1:
        return None
    directory = directories.pop()
    if directory is None:
        return segments, None
    return [[segment[0], *segment[3:]] for segment in segments], directory


def get_committed_paths(command: str) -> tuple[str | None, list[str]] | None:
    # The git guard's chain starts on an empty index, so its git
    # add steps name every path the commit holds. Its standalone
    # `git commit -m ... -- <paths>` commits only those paths.
    #
    # Returns the call's -C dir (None when it names none) and
    # those paths, or None for any other shape, whose staged
    # paths the text cannot show.
    chain = get_readable_chain_without_directory(command)
    if chain is not None and len(chain[0]) == 1:
        named_paths = get_named_commit_paths(chain[0][0])
        return (chain[1], named_paths) if named_paths else None
    if chain is None or len(chain[0]) < 3:
        return None
    (check, *steps, commit), directory = chain
    is_guard_chain = check == EMPTY_INDEX_CHECK and commit[:2] == ["git", "commit"]
    if not is_guard_chain or not is_message_only_commit(commit[2:]):
        return None
    if any(step[:2] != ["git", "add"] for step in steps):
        return None
    return directory, [path for step in steps for path in get_add_paths(step[2:])]


def get_readable_chain_without_directory(command: str) -> tuple[list[list[str]], str | None] | None:
    # This hook's other screens split words with shlex, so a
    # backslash outside quotes, where shlex and the shell can
    # disagree, fails closed.
    statements = git_guard_shell.get_statements(command)
    if statements is None or has_unquoted_backslash(statements):
        return None
    segments = git_guard_shell.chain_words(statements, command.encode())
    is_readable = bool(segments) and all(word is not None for segment in segments for word in segment)
    return get_chain_without_directory(segments) if is_readable else None


def has_unquoted_backslash(statements: list[dict]) -> bool:
    return any(
        part.get("Type") == "Lit" and "\\" in part.get("Value", "")
        for call in git_guard_shell.call_nodes(statements)
        for word in call.get("Args") or []
        for part in word.get("Parts") or []
    )


def get_directory_named_by_every_step(command: str) -> str | None:
    chain = get_readable_chain_without_directory(command)
    return chain[1] if chain is not None else None


def get_named_commit_paths(segment: list[str]) -> list[str]:
    if segment[:2] != ["git", "commit"] or END_OF_OPTIONS not in segment:
        return []
    separator = segment.index(END_OF_OPTIONS)
    if not is_message_only_commit(segment[2:separator]):
        return []
    return get_add_paths(segment[separator:])


def is_literal_file_path(path: str, cwd: str) -> bool:
    # A dir pathspec reaches every file under it, and a .. part
    # can step out of the dir the path names.
    is_literal = not path.startswith(("-", ":")) and UNREADABLE_WORD.search(path) is None
    parts = Path(path).parts
    return is_literal and len(parts) > 0 and ".." not in parts and not (Path(cwd) / path).is_dir()


def is_test_path(path: str, cwd: str) -> bool:
    if not is_literal_file_path(path, cwd):
        return False
    stem = Path(path).stem
    is_test_stem = stem.startswith(TEST_STEM_PREFIXES) or stem.endswith(TEST_STEM_SUFFIXES)
    return is_test_stem or any(part in TEST_DIRECTORY_NAMES for part in Path(path).parts[:-1])


def get_unstaged_paths(command: str) -> tuple[str | None, list[str]] | None:
    # One `git [-C <dir>] restore --staged|-S [--] <paths>`:
    # its -C dir (None when it names none) and its paths, or
    # None for any other call.
    has_unreadable_text = any(character in command for character in LONE_READ_UNREADABLE_CHARACTERS)
    segments = None if has_unreadable_text else get_chain_segments(command)
    chain = get_chain_without_directory(segments) if segments is not None and len(segments) == 1 else None
    if chain is None:
        return None
    (step,), directory = chain
    option = step[2] if len(step) > 2 else None
    if step[:2] != ["git", "restore"] or option not in UNSTAGE_OPTIONS:
        return None
    paths = step[3:]
    return directory, paths[1:] if paths[:1] == [END_OF_OPTIONS] else paths


def is_lone_unstage(command: str, cwd: str) -> bool:
    # Unstaging writes only the index, so it commits nothing
    # while the repo fires no hook on that index write.
    unstaged = get_unstaged_paths(command)
    if unstaged is None or not unstaged[1]:
        return False
    directory, paths = unstaged
    repo = str(Path(cwd, directory or "."))
    if not all(is_literal_file_path(path, repo) for path in paths):
        return False
    return not fires_program_in_repo(repo, "restore")


def get_never_red_problem(evidence_path: Path, command: str, cwd: str | None) -> str | None:
    # A NEVER-RED entry proves no failure, so it stands in for
    # RED only where no production behavior changes.
    intro = f"{evidence_path}'s latest attempt holds only NEVER-RED entries, which cover a commit of test files only"
    if cwd is not None and is_lone_unstage(command, cwd):
        return None
    committed = get_committed_paths(command) if cwd is not None else None
    if not committed or not committed[1]:
        return (
            f"{intro}, and this call's staged paths cannot be read off its text; commit them as "
            "`git diff --cached --quiet && git add <test paths> && git commit -m ...`, or unstage "
            "named files with one `git [-C <dir>] restore --staged <files>`"
        )
    directory, paths = committed
    chain_dir = str(Path(str(cwd), directory or "."))
    production_path = next((path for path in paths if not is_test_path(path, chain_dir)), None)
    if production_path is not None:
        return (
            f"{intro}, but this call stages {production_path}, which is no test file; record a RED "
            "entry for the unit that changes it"
        )
    return None


def is_changed_since(path: Path, moment: datetime) -> bool:
    try:
        return path.stat().st_mtime > moment.timestamp() + HEADER_CLOCK_SLACK_SECONDS
    except OSError:
        return True


def get_red_commit_paths_problem(command: str, cwd: str | None, red_finished_at: datetime) -> str | None:
    committed = get_committed_paths(command) if cwd is not None else None
    if not committed or not committed[1]:
        return (
            "and this call's staged paths cannot be read off its text; commit them as "
            "`git diff --cached --quiet && git add <test and stub paths> && git commit -m ...`"
        )
    directory, paths = committed
    chain_dir = Path(str(cwd), directory or ".")

    # git add reads a dir, an option or pathspec magic as more
    # than the one file whose mtime this check reads.
    unprovable = next(
        (
            path
            for path in paths
            if not is_literal_file_path(path, str(chain_dir))
            or not staged_file_checks.is_file_inside(chain_dir / path, chain_dir)
        ),
        None,
    )
    if unprovable is not None:
        return f"but {unprovable} is no literal file inside {chain_dir}, so no mtime check can date what it stages"
    if not any(is_test_path(path, str(chain_dir)) for path in paths):
        return "but this call stages no test file"
    changed = next((path for path in paths if is_changed_since(chain_dir / path, red_finished_at)), None)
    if changed is not None:
        return f"but {changed} changed after its RED run, so that run does not prove the code this commit holds"
    return None


def is_message_only_commit(arguments: list[str]) -> bool:
    # Any pathspec, any other option, or no message at all
    # (git then opens an editor, a program of its own) fails.
    message_count = 0
    index = 0
    while index < len(arguments):
        word = arguments[index]
        if word in PROSE_MESSAGE_OPTIONS and index + 1 < len(arguments):
            message_count += 1
            index += 2
        elif word.startswith(ATTACHED_MESSAGE_PREFIX):
            message_count += 1
            index += 1
        elif word in PROSE_COMMIT_FLAGS:
            index += 1
        else:
            return False
    return message_count > 0


def get_prose_call_paths(segments: list[list[str]]) -> list[str] | None:
    # The paths a lone git add or the guard's commit chain
    # stages, or None for any other call.
    if len(segments) == 1 and segments[0][:2] == ["git", "add"]:
        return get_add_paths(segments[0][2:])
    if len(segments) != 3:
        return None
    check, add, commit = segments
    is_guard_chain = check == EMPTY_INDEX_CHECK and add[:2] == ["git", "add"] and commit[:2] == ["git", "commit"]
    return add[2:] if is_guard_chain and is_message_only_commit(commit[2:]) else None


def get_add_paths(arguments: list[str]) -> list[str]:
    # Any option, a later -- included, fails the path check.
    return arguments[1:] if arguments[:1] == [END_OF_OPTIONS] else arguments


def is_prose_path(path: str, cwd: str) -> bool:
    # A pathspec naming a dir reaches every file under it, and
    # a leading : turns on pathspec magic such as (glob).
    is_literal = not path.startswith(("-", ":")) and UNREADABLE_WORD.search(path) is None
    is_prose = path.lower().endswith(suppression_patterns.PROSE_SUFFIXES)
    return is_literal and is_prose and not (Path(cwd) / path).is_dir()


def is_prose_only_call(command: str, cwd: str | None) -> bool:
    # The raw text is split, not the heredoc-stripped one, so
    # every word the shell reads is checked here.
    #
    # A -C call stages and commits in its own dir, so that
    # repo's paths, .git and config decide, not the cwd's.
    if cwd is None or "#" in command or "\\" in command:
        return False
    segments = get_chain_segments(command)
    chain = get_chain_without_directory(segments) if segments is not None else None
    if chain is None:
        return False
    chain_segments, directory = chain
    chain_dir = str(Path(cwd, directory or "."))
    paths = get_prose_call_paths(chain_segments)
    has_only_prose = bool(paths) and all(is_prose_path(path, chain_dir) for path in paths)
    return has_only_prose and has_dot_git_dir(chain_dir) and not runs_configured_program(chain_dir)

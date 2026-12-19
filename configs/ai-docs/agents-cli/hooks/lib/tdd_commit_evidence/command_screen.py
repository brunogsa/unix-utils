import fnmatch
import itertools
import re
from pathlib import Path

from .dependencies import plain_search
from .git_reads import (
    GIT_WORD,
    has_dot_git_dir,
    is_committed_unchanged,
    is_no_commit_call,
    runs_configured_program,
    runs_git_in_cwd,
    runs_only_hook_free_reads,
)
from .script_operands import (
    NonShellScript,
    SCRIPT_FROM_STDIN,
    UNRESOLVED_PROGRAM,
    get_arguments,
    get_scripts,
    is_unplaceable_replace_string,
    split_xargs_options,
)
from .shell_words import (
    DIRECTORY_CHANGE,
    ENVIRONMENT_EXPORTER,
    EXPANSION,
    EXPORTER_COMMAND_WORD,
    GIT_ENVIRONMENT_NAME,
    GIT_ENVIRONMENT_READ,
    HARMLESS_ASSIGNMENT_TEXT,
    SHELL_PUNCTUATION,
    get_command_words,
    get_literal_cd_target,
    has_prefix_assignment,
    is_command_end,
)

# A path such as check-tdd-green-coder-commit-evidence.test.py
# is not the word, so Verification itself is never screened
# out.
COMMIT_WORD = re.compile(r"(?<![\w./-])commit(?:-tree)?(?![\w./-])", re.IGNORECASE)

# Words a plain grep reads as its pattern, never as a call.
GREP_DATA_WORD = re.compile(rf"{COMMIT_WORD.pattern}|{EXPORTER_COMMAND_WORD}", re.IGNORECASE)

# git-commit and git-commit-tree also run as dashed binaries
# in git's exec path, so any name reaching for them counts.
DASHED_COMMIT_BINARY = re.compile(r"git-commit|git-core|exec[-_]path", re.IGNORECASE)

CD_TARGET_ENDS = {"&&", "|"}

# The program check runs before the call, so a call that
# writes git's config or hooks files plants a program its own
# git call, or a trusted script's, then runs.
GIT_CONFIG_FILE = re.compile(
    r"(?<![\w-])\.git(?![\w-])|gitconfig|gitattributes|/git/(?:config|attributes)", re.IGNORECASE
)

# A glob, a brace list, or an expansion spliced onto literal
# text can still spell one of these path parts when it runs.
GIT_CONFIG_PARTS = (".git", ".gitconfig", ".gitattributes", "gitconfig", "gitattributes")
GIT_CONFIG_PART_PAIRS = (("git", "config"), ("git", "attributes"))

BRACE_LIST = re.compile(r"\{[^}]*\}")

# The shell expands a brace group with a comma into its
# alternatives and one with .. into a sequence, which can run
# from f to h through g, so it reads as a wildcard.
#
# A group with neither stays literal text, as a jq object
# filter {field:.path} does, unless the call fills it in at
# run time.
#
# Past the variant cap every group reads as a wildcard again,
# so a word built to outgrow the expansion fails closed.
INNERMOST_BRACE_GROUP = re.compile(r"(?<!\$)\{([^{}]*)\}")
BRACE_VARIANT_LIMIT = 64
LITERAL_BRACE_GROUP = "\x02{body}\x03"
WILDCARD_BRACE_GROUP = "*"

# These fill a {} or {name} placeholder with a whole input
# line, which can hold a /, so with any of them in the call a
# literal group is a fill that can spell a .git path alone.
#
# xargs joins them only when it sets a replace string, since
# without one it appends each line and leaves {} as written.
#
# zsh's BRACE_CCL option expands {gx} letter by letter, so
# under it a literal group is a wildcard.
PLACEHOLDER_FILL = "\x01"
PLACEHOLDER_PROGRAMS = frozenset({"parallel", "fd", "fdfind"})
PLACEHOLDER_OPTIONS = frozenset({"-exec", "-execdir", "-ok", "-okdir"})
PER_CHARACTER_BRACE_OPTION = "braceccl"

# Globs skip dot names by default, but zsh's *(D) qualifier
# and the globdots or dotglob options let them match .git.
BARE_GLOB_PART_START = ("*", "?")
BARE_GLOB_PART_NOTE = (
    "in this call, a path part starting with a bare * or ? can expand to a .git dir under zsh's "
    "*(D) qualifier or a dot-glob shell option, which the screen counts as a possible commit; "
    "anchor it to the dirs you mean, as in `2*/` or a literal dir name"
)

BINARY_PROBE_BYTES = 8192


def runs_other_git_subcommand(text: str, cwd: str | None) -> bool:
    # A git word followed by anything but blanks and a listed
    # subcommand - an option, a quote, nothing - may commit.
    git_ends = (match.end() for match in GIT_WORD.finditer(text))
    has_other_call = not all(is_no_commit_call(text, end, cwd) for end in git_ends)
    return (has_other_call and not is_plain_search(text)) or sets_git_environment(text)


def is_plain_search(text: str) -> bool:
    # grep, and rg without a program option, runs no program,
    # so a git word in its arguments is data.
    #
    # One simple command only: no separator, redirect,
    # substitution, variable or comment that could start another
    # call.
    #
    # The raw text is read, since the words drop a comment and
    # its newline; a quoted # or ; in a pattern is denied.
    words = get_command_words(text)
    if not plain_search.is_plain_search(words):
        return False
    return not any(character in SHELL_PUNCTUATION + "#$`" for character in text)


def get_environment_screen_word(text: str) -> str | None:
    unread = HARMLESS_ASSIGNMENT_TEXT.sub("", GIT_ENVIRONMENT_READ.sub("", text))
    match = ENVIRONMENT_EXPORTER.search(text.replace("_", "")) or GIT_ENVIRONMENT_NAME.search(unread)
    return match.group() if match is not None else None


def sets_git_environment(text: str) -> bool:
    return get_environment_screen_word(text) is not None


def names_commit(text: str, cwd: str | None) -> bool:
    has_commit_name = COMMIT_WORD.search(text) or DASHED_COMMIT_BINARY.search(text)
    return has_commit_name is not None or runs_other_git_subcommand(text, cwd)


def may_commit(text: str, cwd: str | None, has_moved: bool = False) -> bool:
    if names_commit(text, cwd) or GIT_CONFIG_FILE.search(text):
        return True
    elif GIT_WORD.search(text) is None or is_plain_search(text):
        return False
    elif not has_moved and runs_only_hook_free_reads(text, cwd):
        return False
    has_changed_directory = has_moved or DIRECTORY_CHANGE.search(text) is not None
    runs_in_unsafe_cwd = runs_git_in_cwd(text) and not has_dot_git_dir(cwd)
    return has_changed_directory or runs_in_unsafe_cwd or runs_configured_program(cwd)


def get_glob_form(part: str) -> str:
    # A lone expansion is a value set elsewhere in the text,
    # which the raw screen reads; spliced, it is a wildcard.
    if EXPANSION.fullmatch(part):
        return part
    return EXPANSION.sub("*", part).lower()


def get_brace_choices(body: str, literal_group_form: str) -> list[str]:
    if "," in body:
        return body.split(",")
    elif ".." in body:
        return [WILDCARD_BRACE_GROUP]
    return [literal_group_form.format(body=body)]


def get_brace_variants(word: str, literal_group_form: str) -> list[str]:
    # Expanding the innermost group first leaves each later
    # group with no braces inside, so its commas are its own.
    pending, variants = [word], []
    while pending:
        if len(pending) + len(variants) > BRACE_VARIANT_LIMIT:
            overflow_form = PLACEHOLDER_FILL if literal_group_form == PLACEHOLDER_FILL else WILDCARD_BRACE_GROUP
            return [BRACE_LIST.sub(overflow_form, word)]
        current = pending.pop()
        group = INNERMOST_BRACE_GROUP.search(current)
        if group is None:
            variants.append(current)
            continue
        head, tail = current[: group.start()], current[group.end() :]
        pending += [head + choice + tail for choice in get_brace_choices(group.group(1), literal_group_form)]
    return variants


def get_literal_brace_group_form(words: list[str]) -> str:
    names = {word.rsplit("/", 1)[-1] for word in words}
    has_placeholder_program = not names.isdisjoint(PLACEHOLDER_PROGRAMS | PLACEHOLDER_OPTIONS)
    fills_placeholders = has_placeholder_program or bool(get_xargs_replace_strings(words))
    option_text = EXPANSION.sub("", "".join(words)).lower().replace("_", "")
    is_per_character = PER_CHARACTER_BRACE_OPTION in option_text
    if fills_placeholders:
        return PLACEHOLDER_FILL
    return WILDCARD_BRACE_GROUP if is_per_character else LITERAL_BRACE_GROUP


def matches_config_part(part: str) -> bool:
    return any(fnmatch.fnmatchcase(name, part) for name in GIT_CONFIG_PARTS)


def matches_config_pair(first: str, second: str) -> bool:
    return any(
        fnmatch.fnmatchcase(parent, first) and fnmatch.fnmatchcase(child, second)
        for parent, child in GIT_CONFIG_PART_PAIRS
    )


def names_config_variant(variant: str) -> bool:
    # A fill can hold a whole path such as x/.git/hooks/pre, so
    # the parts around it cannot rule a .git path out.
    if PLACEHOLDER_FILL in variant:
        return True
    parts = list(map(get_glob_form, variant.split("/")))
    pairs = zip(parts, parts[1:])
    return any(map(matches_config_part, parts)) or any(itertools.starmap(matches_config_pair, pairs))


def names_config_word(word: str, literal_group_form: str = LITERAL_BRACE_GROUP) -> bool:
    return any(map(names_config_variant, get_brace_variants(word, literal_group_form)))


def names_config_path(words: list[str]) -> bool:
    # A fill can join the path parts of a word, so the word as
    # written is screened beside its filled form.
    if any(map(is_unplaceable_replace_string, get_xargs_replace_strings(words))):
        return True
    literal_group_form = get_literal_brace_group_form(words)
    screened_words = [*words, *get_replace_string_filled_words(words)]
    return any(names_config_word(word, literal_group_form) for word in screened_words)


def get_xargs_indices(words: list[str]) -> list[int]:
    return [index for index, word in enumerate(words) if word.rsplit("/", 1)[-1] == "xargs"]


def get_xargs_replace_strings(words: list[str]) -> list[str]:
    option_splits = (split_xargs_options(get_arguments(words, index)) for index in get_xargs_indices(words))
    return [replace_string for replace_strings, _ in option_splits for replace_string in replace_strings]


def get_placeholder_filled_word(word: str, replace_strings: list[str]) -> str:
    for replace_string in replace_strings:
        word = word.replace(replace_string, PLACEHOLDER_FILL)
    return word


def get_replace_string_filled_words(words: list[str]) -> list[str]:
    # An xargs replace string reads as a fill only in the
    # command xargs runs, never in its own options or the rest
    # of the call.
    filled_words = list(words)
    for index in get_xargs_indices(words):
        arguments = get_arguments(words, index)
        replace_strings, command_offset = split_xargs_options(arguments)
        start, end = index + 1 + command_offset, index + 1 + len(arguments)
        filled_words[start:end] = [get_placeholder_filled_word(word, replace_strings) for word in filled_words[start:end]]
    return filled_words


def names_bare_glob_part(words: list[str]) -> bool:
    parts = (get_glob_form(part) for word in words for part in word.split("/"))
    return any(part.startswith(BARE_GLOB_PART_START) and matches_config_part(part) for part in parts)


def writes_program_input(words: list[str]) -> bool:
    return names_config_path(words) or has_prefix_assignment(words)


def read_script_text(path: Path) -> str | None:
    # None means unreadable; a binary reads as empty text.
    try:
        content = path.read_bytes()
    except OSError:
        return None
    return "" if b"\0" in content[:BINARY_PROBE_BYTES] else content.decode("utf-8", errors="replace")


def is_unplaced_script(script: object, has_moved: bool, moved_to: str | None) -> bool:
    # Outside the && or | chain of one leading literal cd, a
    # relative script after a directory change resolves
    # somewhere the screen cannot know, and its git calls run
    # where no check looked.
    is_relative = isinstance(script, str) and not Path(script).expanduser().is_absolute()
    return has_moved and moved_to is None and is_relative


def names_commit_in_script(script: object, cwd: str | None, has_moved: bool, moved_to: str | None) -> bool:
    is_unplaced = is_unplaced_script(script, has_moved, moved_to)
    if script is SCRIPT_FROM_STDIN or script is UNRESOLVED_PROGRAM or is_unplaced:
        return True

    # Joining an absolute path keeps it as it is.
    script_path = Path(str(script)).expanduser()
    path = (Path(moved_to or cwd or Path.cwd()) / script_path).resolve()
    text = "" if is_committed_unchanged(path) else read_script_text(path)
    if text is None or may_commit(text, cwd, has_moved):
        return True
    elif isinstance(script, NonShellScript):
        return False

    # Words the scan cannot split are unknown, never empty, so a
    # script whose text does not split is denied.
    words = get_command_words(text)
    return words is None or writes_program_input(words)


def changes_directory(*texts: str) -> bool:
    return any(DIRECTORY_CHANGE.search(text) is not None for text in texts)


def get_script_placements(command: str, words: list[str], has_moved: bool) -> list[tuple[object, str | None]]:
    # Each script paired with the dir it surely runs in, or
    # None when the screen cannot know that dir.
    moved_to = get_literal_cd_target(command, words) if has_moved else None
    chain_end = get_cd_chain_end(words) if moved_to else len(words)
    placements = [(script, moved_to) for script in get_scripts(words[:chain_end])]

    # The first word after the cd chain is not the call's first
    # word, so its script loses the non-shell shortcut.
    after_chain = get_scripts(words[chain_end:])
    placements += [(str(script) if isinstance(script, NonShellScript) else script, None) for script in after_chain]
    return placements


def runs_unplaced_script(command: str) -> bool:
    words = get_command_words(command)
    if words is None:
        return False
    has_moved = changes_directory(command, " ".join(words))
    placements = get_script_placements(command, words, has_moved)
    return any(is_unplaced_script(script, has_moved, place) for script, place in placements)


def get_cd_chain_end(words: list[str]) -> int:
    # After a failed cd, a ;, || or & still runs the rest in
    # the payload cwd, so only the && and | chain right after
    # the cd surely runs in its target.
    later = range(3, len(words))
    ends = (index for index in later if is_command_end(words[index]) and words[index] not in CD_TARGET_ENDS)
    return next(ends, len(words))

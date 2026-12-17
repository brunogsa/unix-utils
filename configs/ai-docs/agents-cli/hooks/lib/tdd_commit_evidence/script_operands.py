import re

from .dependencies import plain_search
from .shell_words import (
    ASSIGNMENT,
    END_OF_OPTIONS,
    EXPANSION,
    GIT_ENVIRONMENT_NAME,
    SHELL_COMMAND_LOOKUP_VARIABLE_NAMES,
    UPPERCASE_PLAIN_ASSIGNMENT_WORD,
    is_command_end,
    is_redirect,
)

# An interpreter runs its first operand as a script; . and
# source only do so where a command starts.
INTERPRETER = re.compile(r"(sh|bash|zsh|dash|ksh|fish|csh|tcsh|mksh|yash|busybox|python|perl|ruby|node)[0-9.]*")
SOURCING_COMMANDS = {".", "source"}
INLINE_CODE_LETTERS = {"python": "cm", "perl": "eE", "ruby": "e", "node": "ep", "busybox": ""}
SHELL_CODE_LETTERS = "c"
INLINE_CODE_OPTIONS = ("--eval", "--print", "--command")

# These never shell-split or glob their own source, so a
# script they run gets only the raw-text screen: its {} dict
# or * product is no wildcard. A path-qualified name may be a
# wrapper that hands the file to sh, so only a bare name counts.
#
# perl is left out: it hands a script whose #! line does not
# name perl to that line's program, sh included
# (https://perldoc.perl.org/perlrun).
#
# ruby stays: on a #! line without "ruby" it searches for a
# later ruby one or fails, and never runs that program
# (load_file_internal in
# https://github.com/ruby/ruby/blob/master/ruby.c).
NON_SHELL_INTERPRETERS = frozenset({"python", "ruby", "node"})


class NonShellScript(str):
    """A script operand a bare non-shell interpreter runs."""

# Reading a value as the script only over-denies, while
# skipping a script as a value lets it pass unread, so each
# interpreter skips only the values it really takes.
OPTIONS_TAKING_A_VALUE = {
    "python": {"-W", "-X"},
    "ruby": {"-I", "-r"},
    "node": {"-r", "--require"},
    "perl": set(),
    "busybox": set(),
}
SHELL_OPTIONS_TAKING_A_VALUE = {"-o", "+o", "-O", "+O"}
HEREDOC = "<<"
SCRIPT_FROM_STDIN = object()

# A lone - is no option: it names stdin as the script, so the
# words after it are that script's arguments.
STDIN_SCRIPT_OPERAND = "-"
NO_SCRIPT = object()

# find runs the word after these actions as a program, xargs
# its first operand, and rg the value of
# plain_search.RG_PROGRAM_OPTION.
#
# The -dir actions run it in each found dir, so a relative
# path there resolves nowhere the screen can read.
FIND_PROGRAM_ACTIONS = frozenset({"-exec", "-ok", "-execdir", "-okdir"})
FIND_DIR_ACTIONS = frozenset({"-execdir", "-okdir"})
UNRESOLVED_PROGRAM = object()

# Skipping a word that is the program lets it pass unread, so
# only options that always take a value skip one: never GNU's
# -e, -i or -l, whose value can only be attached.
XARGS_VALUE_LETTERS = "EIJLnPRSsad"

# xargs fills these replace strings with each input line: -I
# and -J take theirs attached or as the next word, GNU's -i and
# --replace only attached, and with none they mean {}.
XARGS_REPLACE_LETTERS = "IJ"
XARGS_ATTACHED_REPLACE_LETTER = "i"
XARGS_REPLACE_LONG_OPTION = "--replace"
XARGS_DEFAULT_REPLACE_STRING = "{}"
MIN_PLACEABLE_REPLACE_STRING_LENGTH = 2

# An expansion where xargs reads its options can set any
# replace string, so it stands for one too short to place.
XARGS_EXPANDED_REPLACE_STRING = ""

# GNU xargs' longopts table: --eof, --replace and --max-lines
# take a value only after =, like their short -e, -i and -l.
XARGS_LONG_OPTIONS_TAKING_A_VALUE = frozenset(
    {"--arg-file", "--delimiter", "--max-args", "--max-chars", "--max-procs", "--process-slot-var"}
)
XARGS_LONG_OPTIONS_WITHOUT_A_SEPARATE_VALUE = frozenset(
    {
        "--null",
        "--eof",
        "--replace",
        "--max-lines",
        "--open-tty",
        "--interactive",
        "--no-run-if-empty",
        "--verbose",
        "--show-limits",
        "--exit",
        "--version",
        "--help",
    }
)


def is_unplaceable_replace_string(replace_string: str) -> bool:
    # A replace string this short matches inside nearly any
    # word, and one holding a / joins the path parts around it,
    # so the screen cannot tell what its fill spells.
    return len(replace_string) < MIN_PLACEABLE_REPLACE_STRING_LENGTH or "/" in replace_string


def get_command_positions(words: list[str]) -> set[int]:
    positions: set[int] = set()
    is_expecting_command = True
    previous = ""
    for index, word in enumerate(words):
        if is_redirect(previous) or is_redirect(word):
            previous = word
            continue
        if is_command_end(word):
            is_expecting_command = True
        elif is_expecting_command and not ASSIGNMENT.match(word):
            positions.add(index)
            is_expecting_command = False
        previous = word
    return positions


def get_interpreter(word: str, is_command_position: bool) -> str | None:
    name = word.rsplit("/", 1)[-1]
    if name in SOURCING_COMMANDS:
        return name if is_command_position else None
    match = INTERPRETER.fullmatch(name)
    return match.group(1) if match else None


def is_inline_code_option(word: str, interpreter: str) -> bool:
    if word.startswith(INLINE_CODE_OPTIONS):
        return True
    letters = INLINE_CODE_LETTERS.get(interpreter, SHELL_CODE_LETTERS)
    is_short_cluster = word.startswith("-") and not word.startswith("--")
    return is_short_cluster and any(letter in word for letter in letters)


def get_operand(arguments: list[str], interpreter: str) -> object:
    # Returns the script operand, NO_SCRIPT for inline code
    # (the raw screen already read it), or None for stdin.
    value_options = OPTIONS_TAKING_A_VALUE.get(interpreter, SHELL_OPTIONS_TAKING_A_VALUE)
    index = 0
    while index < len(arguments):
        word = arguments[index]
        if is_redirect(word) or word in value_options:
            index += 2
        elif is_inline_code_option(word, interpreter):
            return NO_SCRIPT
        elif word == STDIN_SCRIPT_OPERAND:
            return None
        elif word.startswith(("-", "+")):
            index += 1
        else:
            return word
    return None


def get_redirect_source(arguments: list[str], position: int) -> object:
    target = arguments[position + 1 : position + 2]
    if arguments[position] == "<" and target:
        return target[0]
    return SCRIPT_FROM_STDIN


def is_piped(words: list[str], index: int) -> bool:
    command_start = next((word for word in reversed(words[:index]) if is_command_end(word)), "")
    return command_start.startswith("|")


def get_stdin_script(words: list[str], index: int, arguments: list[str]) -> object:
    # A heredoc body is raw text the screen already read; any
    # other stdin a script reaches here through is unseen.
    redirect = next((position for position, word in enumerate(arguments) if word.startswith("<") and word != HEREDOC), None)
    if redirect is not None:
        return get_redirect_source(arguments, redirect)
    elif is_piped(words, index):
        return SCRIPT_FROM_STDIN
    return None


def get_arguments(words: list[str], index: int) -> list[str]:
    end = next((position for position in range(index + 1, len(words)) if is_command_end(words[position])), len(words))
    return words[index + 1 : end]


def get_interpreter_script(words: list[str], index: int, interpreter: str) -> object:
    # busybox sh script.sh: the sh word is screened on its own.
    arguments = get_arguments(words, index)
    operand = get_operand(arguments, interpreter)
    if operand is NO_SCRIPT:
        return None
    elif operand is None:
        return get_stdin_script(words, index, arguments)

    # get_operand returns only NO_SCRIPT, None or a word.
    assert isinstance(operand, str)
    if get_interpreter(operand, False) is not None:
        return None

    is_bare_non_shell = interpreter in NON_SHELL_INTERPRETERS and "/" not in words[index]
    is_trusted = is_bare_non_shell and runs_only_bare_non_shell_before(words, index)
    return NonShellScript(operand) if is_trusted else operand


def is_bare_non_shell_run(word: str) -> bool:
    return "/" not in word and get_interpreter(word, True) in NON_SHELL_INTERPRETERS


def is_assignment_inert_to_command_resolution(segment: list[str]) -> bool:
    is_lone_uppercase_assignment = len(segment) == 1 and UPPERCASE_PLAIN_ASSIGNMENT_WORD.fullmatch(segment[0])
    if not is_lone_uppercase_assignment:
        return False
    name = segment[0].split("=", 1)[0]
    is_lookup_variable = name in SHELL_COMMAND_LOOKUP_VARIABLE_NAMES
    is_exported_or_git_variable = GIT_ENVIRONMENT_NAME.search(name) is not None
    return not is_lookup_variable and not is_exported_or_git_variable


def get_segments(words: list[str]) -> list[list[str]]:
    segments: list[list[str]] = [[]]
    for word in words:
        if is_command_end(word):
            segments.append([])
        else:
            segments[-1].append(word)
    return [segment for segment in segments if segment]


def runs_only_bare_non_shell_before(words: list[str], index: int) -> bool:
    # Any other earlier command may be an alias, function, hash
    # -p or PATH change that points the bare name at sh.
    #
    # A bare python, ruby or node run is a child process, so it
    # cannot change the shell, but a $ or backtick in its words
    # still can, as zsh's ${functions[python3]::=sh} does.
    earlier = words[:index]
    is_command_start = index == 0 or is_command_end(words[index - 1])
    has_expansion = any("$" in word or "`" in word for word in earlier)
    are_trusted_segments = all(
        is_bare_non_shell_run(segment[0]) or is_assignment_inert_to_command_resolution(segment)
        for segment in get_segments(earlier)
    )
    return is_command_start and not has_expansion and are_trusted_segments


def get_interpreters(words: list[str], positions: set[int]) -> list[tuple[int, str]]:
    found = [(index, get_interpreter(word, index in positions)) for index, word in enumerate(words)]
    return [(index, interpreter) for index, interpreter in found if interpreter is not None]


def get_interpreter_scripts(words: list[str], positions: set[int]) -> list[object]:
    scripts = [get_interpreter_script(words, *found) for found in get_interpreters(words, positions)]
    return [script for script in scripts if script is not None]


def get_redirect_width(words: list[str], index: int) -> int:
    # The shell words split 2>/dev/null into 2, > and
    # /dev/null, so a digits-only word right before a redirect
    # is its fd. 0 marks a word that starts no redirect.
    word = words[index]
    if is_redirect(word):
        return 2
    is_fd = word.isdigit() and index + 1 < len(words) and is_redirect(words[index + 1])
    return 3 if is_fd else 0


def get_word_after_redirects(words: list[str], index: int) -> str | None:
    # The shell drops redirects before the command runs, so the
    # word after them is the one the command reads.
    index += 1
    while index < len(words) and (width := get_redirect_width(words, index)):
        index += width
    return words[index] if index < len(words) else None


def get_find_program(words: list[str], index: int) -> object:
    program = get_word_after_redirects(words, index)
    if program is None or is_command_end(program):
        return UNRESOLVED_PROGRAM
    is_unplaced = words[index] in FIND_DIR_ACTIONS and "/" in program and not program.startswith("/")
    return UNRESOLVED_PROGRAM if is_unplaced else program


def get_rg_program(words: list[str], index: int) -> object:
    word = words[index]
    if "=" in word:
        return word.split("=", 1)[1]
    program = get_word_after_redirects(words, index)
    return program if program is not None and not is_command_end(program) else UNRESOLVED_PROGRAM


def get_xargs_long_option_width(word: str) -> int | None:
    # getopt_long takes any unambiguous prefix of a name as that
    # option. None marks a word it rejects or finds ambiguous,
    # whose program the screen cannot place.
    if word == END_OF_OPTIONS or "=" in word:
        return 1
    known = XARGS_LONG_OPTIONS_TAKING_A_VALUE | XARGS_LONG_OPTIONS_WITHOUT_A_SEPARATE_VALUE
    widths = {2 if option in XARGS_LONG_OPTIONS_TAKING_A_VALUE else 1 for option in known if option.startswith(word)}
    return widths.pop() if len(widths) == 1 else None


def get_xargs_option_width(word: str) -> int | None:
    # A value letter takes the rest of its word, or the next
    # word when it ends the cluster, as in -tn 1.
    if word.startswith("--"):
        return get_xargs_long_option_width(word)
    value_position = next((position for position, letter in enumerate(word[1:], start=1) if letter in XARGS_VALUE_LETTERS), None)
    return 2 if value_position == len(word) - 1 else 1


def get_xargs_program(arguments: list[str]) -> object:
    index = 0
    while index < len(arguments):
        word = arguments[index]
        width = get_xargs_option_width(word) if word.startswith("-") else 0
        redirect_width = get_redirect_width(arguments, index)
        if redirect_width:
            index += redirect_width
        elif width is None:
            return UNRESOLVED_PROGRAM
        elif width:
            index += width
        else:
            return word
    return None


def get_xargs_long_replace_string(word: str) -> str | None:
    # getopt_long takes any unambiguous prefix, as in --rep=x.
    name, has_value, value = word.partition("=")
    is_replace = len(name) > len(END_OF_OPTIONS) and XARGS_REPLACE_LONG_OPTION.startswith(name)
    if not is_replace:
        return None
    return value if has_value else XARGS_DEFAULT_REPLACE_STRING


def get_xargs_short_replace_string(arguments: list[str], index: int) -> str | None:
    # A value letter takes the rest of its cluster, so only the
    # first one can be the replace option.
    word = arguments[index]
    for position, letter in enumerate(word[1:], start=1):
        rest = word[position + 1 :]
        if letter in XARGS_REPLACE_LETTERS:
            next_word = arguments[index + 1] if index + 1 < len(arguments) else None
            return rest or next_word
        elif letter == XARGS_ATTACHED_REPLACE_LETTER:
            return rest or XARGS_DEFAULT_REPLACE_STRING
        elif letter in XARGS_VALUE_LETTERS:
            return None
    return None


def get_known_replace_string(replace_string: str) -> str:
    # A value holding an expansion is unknown at screen time,
    # so it stands for one too short to place, like an
    # expanded option word.
    is_expanded = EXPANSION.search(replace_string) is not None
    return XARGS_EXPANDED_REPLACE_STRING if is_expanded else replace_string


def split_xargs_options(arguments: list[str]) -> tuple[list[str], int]:
    # Returns the replace strings the options set and the offset
    # of the first word of the command xargs runs.
    replace_strings, index = [], 0
    while index < len(arguments):
        word = arguments[index]
        redirect_width = get_redirect_width(arguments, index)
        width = get_xargs_option_width(word) if word.startswith("-") else 0
        if redirect_width:
            index += redirect_width
            continue
        elif EXPANSION.search(word):
            return [*replace_strings, XARGS_EXPANDED_REPLACE_STRING], index
        elif not width:
            break
        is_long = word.startswith("--")
        replace_string = get_xargs_long_replace_string(word) if is_long else get_xargs_short_replace_string(arguments, index)
        replace_strings += [get_known_replace_string(replace_string)] if replace_string is not None else []
        index += width
    return replace_strings, index


def get_option_program(words: list[str], index: int) -> object:
    word = words[index]
    if word in FIND_PROGRAM_ACTIONS:
        return get_find_program(words, index)
    elif plain_search.RG_PROGRAM_OPTION.match(word):
        return get_rg_program(words, index)
    elif word.rsplit("/", 1)[-1] == "xargs":
        return get_xargs_program(get_arguments(words, index))
    return None


def get_option_program_scripts(words: list[str]) -> list[object]:
    # A bare name is looked up on PATH, as in command position.
    programs = [get_option_program(words, index) for index in range(len(words))]
    return [program for program in programs if program is UNRESOLVED_PROGRAM or "/" in str(program or "")]


def get_scripts(words: list[str]) -> list[object]:
    positions = get_command_positions(words)
    path_scripts: list[object] = [words[index] for index in sorted(positions) if "/" in words[index]]
    return path_scripts + get_interpreter_scripts(words, positions) + get_option_program_scripts(words)

import os
import re
import shlex
from pathlib import Path

from .dependencies import parse_shell_command

SHELL_OPERATOR = re.compile(r"^[();<>|&]+$")

# A name already exported hands any new value to every later
# program, as GIT_* names do to git and IFS does to the
# shell's own word splitting.
#
# So any write to one - NAME=, +=, read, unset - is a
# possible commit. Only a $NAME or ${NAME...} read passes.
#
# zsh exports _ too, but the shell rewrites it after every
# command, so a write to it never reaches a later git. Left
# in, it would deny any Python that unpacks into _.
SHELL_REWRITTEN_NAMES = frozenset({"_"})
EXPORTED_NAMES = sorted(
    (
        name
        for name in os.environ
        if re.fullmatch(r"[A-Za-z_]\w*", name) and name not in SHELL_REWRITTEN_NAMES
    ),
    key=len,
    reverse=True,
)
GIT_ENVIRONMENT_NAMES = "|".join([r"GIT_\w*", "IFS", *EXPORTED_NAMES])
GIT_ENVIRONMENT_READ = re.compile(
    rf"\$(?:{GIT_ENVIRONMENT_NAMES})(?!\w)|\$\{{[#!]?(?:{GIT_ENVIRONMENT_NAMES})(?!\w)(?!:{{0,2}}=)"
)

# zsh ties its path array to PATH, so path+=(dir) sets PATH.
GIT_ENVIRONMENT_NAME = re.compile(
    rf"(?<!\w)(?:{GIT_ENVIRONMENT_NAMES})(?!\w)|(?<![\w.$-])path(?:\[[^\]]*\])?\+?="
)

# These export a value to every later program, whatever name
# they write, so a planted LD_PRELOAD or PYTHONPATH reaches a
# trusted script. zsh ignores case and _ in option names.
EXPORTER_COMMAND_WORD = r"(?<![\w./:-])(?:env|export)(?![\w./:-])"
ENVIRONMENT_EXPORTER = re.compile(
    EXPORTER_COMMAND_WORD
    + r"|(?<![\w./-])(?:declare|typeset|local|readonly)[ \t][^;&|\n]*?(?<=[ \t])-\w*x"
    r"|(?<![\w./-])set[ \t]+-\w*a|allexport",
    re.IGNORECASE,
)

# The program check reads the payload's cwd, so a git call
# after a directory change runs where it never looked.
DIRECTORY_CHANGE = re.compile(r"(?<![\w./-])(?:cd|pushd|popd|chdir)(?![\w./-])")

# Only a plain absolute path - no quote, $, ~ or .. part,
# since zsh's cd reads .. by name, not through links - lets a
# relative script after it resolve where it really runs.
LITERAL_CD = re.compile(r"cd[ \t]+(/[\w.+/-]*)[ \t]+&&[ \t]")

EXPANSION = re.compile(r"\$\{[^}]*\}|\$\w+|\$.?|`")

# A newline ends a command just as ; does, so a heredoc's
# closing delimiter line reads as its own command.
SHELL_PUNCTUATION = "();<>|&\n"
ASSIGNMENT = re.compile(r"[A-Za-z_][A-Za-z0-9_]*=")

# These names only pick a locale, time zone or color, and a
# value without quotes, $, ` or globs cannot run code. Any
# other name is a hazard: PERL5OPT=-M<module> runs code in
# shasum, a perl script.
HARMLESS_ASSIGNMENT = r"(?:LC_[A-Z]+|LANG|LANGUAGE|TZ|NO_COLOR|COLUMNS)=[\w.@:+/-]*"
HARMLESS_ASSIGNMENT_WORD = re.compile(HARMLESS_ASSIGNMENT)
HARMLESS_ASSIGNMENT_TEXT = re.compile(rf"(?<![\w$]){HARMLESS_ASSIGNMENT}(?=[ \t\n;&|)]|$)")

UPPERCASE_PLAIN_ASSIGNMENT_WORD = re.compile(r"[A-Z_][A-Z0-9_]*=[\w.@:+/-]*")
SHELL_COMMAND_LOOKUP_VARIABLE_NAMES = {"PATH", "EXECIGNORE", "BASH_ALIASES", "BASH_CMDS", "FPATH"}

# Backslash-escaped forms inside a backtick body run as the
# plain ones once the outer backticks are read.
BACKTICK_ESCAPE = re.compile(r"\\([\\`$])")
COMMAND_SUBSTITUTION_START = "$("
ANSI_C_QUOTE_START = "$'"

# $$ is the shell's process id. bash reads a ' after it as a
# plain single quote, zsh as a $'...' string, so the scan fails
# closed on $$'.
PROCESS_ID_EXPANSION = "$$"
PROCESS_ID_BEFORE_QUOTE = "$$'"

# A # after the ) of $( ) sits mid-word, while one after the )
# of a subshell starts a comment, so the scan fails closed on
# any )#.
PAREN_BEFORE_HASH = ")#"

# A # inside ${ } after a blank starts no comment, but the
# comment check would read one, so the scan fails closed there.
PARAMETER_EXPANSION_START = "${"

# A ) inside ${...}, a here-document or a case pattern does not
# close $( ), but the paren count reads it as the close, so a
# body holding one is never screened as split.
UNCOUNTED_PAREN_CONSTRUCT = re.compile(r"\$\{|<<|(?<![\w-])case(?![\w-])")
WORD_START_PRECEDERS = " \t" + "();<>|&\n"
PARENTHESIS_DEPTH_CHANGE = {"(": 1, ")": -1}

END_OF_OPTIONS = "--"
CHAIN_TEXT = " && "

DIRECTORY_OPTION = "-C"

# A glob, brace list, tilde or expansion can turn into other
# paths when the shell runs it, and a # can hide the rest of
# a line from the word split but not from the shell.
UNREADABLE_WORD = re.compile(r"[*?\[\]{}~$`\\]")


def remove_comments(text: str) -> str | None:
    # shlex reads a # inside a word, as in a#b or ${#x}, as a
    # comment and drops the words after it, so only the comments
    # the shell scan finds are cut.
    comments: list[int] = []
    if scan_shell_text(text, 0, [], closes_paren=False, comments=comments) is None:
        return None
    pieces, start = [], 0
    for comment in comments:
        pieces.append(text[start:comment])
        newline = text.find("\n", comment)
        start = len(text) if newline == -1 else newline
    return "".join(pieces) + text[start:]


def get_shell_words(text: str) -> list[str] | None:
    uncommented = remove_comments(text)
    if uncommented is None:
        return None
    lexer = shlex.shlex(uncommented, posix=True, punctuation_chars=SHELL_PUNCTUATION)
    lexer.commenters = ""
    lexer.whitespace = " \t\r"
    lexer.whitespace_split = True
    try:
        return list(lexer)
    except ValueError:
        return None


def has_prefix_assignment(words: list[str]) -> bool:
    # NAME=value before a command exports it to that command.
    is_command_start = True
    has_assignment = False
    for word in words:
        if is_command_end(word):
            is_command_start, has_assignment = True, False
        elif is_command_start and HARMLESS_ASSIGNMENT_WORD.fullmatch(word):
            continue
        elif is_command_start and ASSIGNMENT.match(word):
            has_assignment = True
        elif is_command_start:
            if has_assignment:
                return True
            is_command_start = False
    return False


def is_separator(word: str) -> bool:
    return word != "" and set(word) <= set(SHELL_PUNCTUATION)


def is_redirect(word: str) -> bool:
    return is_separator(word) and word.startswith(("<", ">"))


def is_command_end(word: str) -> bool:
    return is_separator(word) and not is_redirect(word)


def skip_single_quoted(text: str, index: int, is_ansi_c: bool) -> int | None:
    # Only a $'...' string lets a backslash escape its quote.
    while index < len(text):
        if is_ansi_c and text[index] == "\\":
            index += 2
        elif text[index] == "'":
            return index + 1
        else:
            index += 1
    return None


def read_backtick_body(text: str, index: int, bodies: list[str]) -> int | None:
    end = index
    while end < len(text) and text[end] != "`":
        end += 2 if text[end] == "\\" else 1
    if end >= len(text):
        return None
    body = BACKTICK_ESCAPE.sub(r"\1", text[index:end])
    if has_comment_or_cannot_scan(body):
        return None
    bodies.append(body)
    return end + 1


def has_comment_or_cannot_scan(body: str) -> bool:
    # A comment inside a substitution body is cut only at the
    # top level, so a quote inside it would reach the word split
    # and could pair with a quote in another body, hiding the
    # words between them.
    #
    # Such a comment has no use in a commit
    # call, so the scan fails closed on it instead.
    comments: list[int] = []
    end = scan_shell_text(body, 0, [], closes_paren=False, comments=comments)
    return end is None or bool(comments)


def read_command_substitution_body(text: str, index: int, bodies: list[str]) -> int | None:
    # The body's own substitutions are found when it is split
    # in turn, so this scan keeps none of them. A comment in it
    # fails the scan, as has_comment_or_cannot_scan explains.
    comments: list[int] = []
    end = scan_shell_text(text, index, [], closes_paren=True, comments=comments)
    if end is None or comments or UNCOUNTED_PAREN_CONSTRUCT.search(text, index, end):
        return None
    bodies.append(text[index:end])
    return end + 1


def read_double_quoted(text: str, index: int | None, bodies: list[str]) -> int | None:
    while index is not None and index < len(text) and text[index] != '"':
        index = read_substitution_or_escape(text, index, bodies)
    return None if index is None or index >= len(text) else index + 1


def read_substitution_or_escape(text: str, index: int, bodies: list[str]) -> int | None:
    # A # right after an escaped char sits mid-word, where it
    # starts no comment, so the scan fails closed there.
    is_escaped_hash = text[index] == "\\" and text.startswith("#", index + 2)
    if is_escaped_hash or text.startswith(PROCESS_ID_BEFORE_QUOTE, index):
        return None
    elif text[index] == "\\" or text.startswith(PROCESS_ID_EXPANSION, index):
        return index + 2
    elif text.startswith(COMMAND_SUBSTITUTION_START, index):
        return read_command_substitution_body(text, index + 2, bodies)
    elif text[index] == "`":
        return read_backtick_body(text, index + 1, bodies)
    return index + 1


def is_comment_start(text: str, index: int) -> bool:
    return text[index] == "#" and (index == 0 or text[index - 1] in WORD_START_PRECEDERS)


def read_shell_construct(text: str, index: int, bodies: list[str], comments: list[int]) -> int | None:
    # Returns the index just past the quote, escape,
    # substitution or comment at index; None when it never
    # closes. A comment's start is appended to comments.
    if text[index] == "'":
        return skip_single_quoted(text, index + 1, is_ansi_c=False)
    elif text.startswith(ANSI_C_QUOTE_START, index):
        return skip_single_quoted(text, index + 2, is_ansi_c=True)
    elif text[index] == '"':
        return read_double_quoted(text, index + 1, bodies)
    elif index > 0 and text.startswith(PAREN_BEFORE_HASH, index - 1):
        return None
    elif is_comment_start(text, index):
        comments.append(index)
        newline = text.find("\n", index)
        return len(text) if newline == -1 else newline
    return read_substitution_or_escape(text, index, bodies)


def get_parameter_expansion_depth(text: str, index: int, depth: int) -> int:
    # The } of a { } group outside any ${ closes nothing here.
    # Inside a ${, zsh nests a bare { and bash does not, so
    # counting it as zsh does keeps the expansion open longer,
    # which fails closed when the two shells disagree.
    is_nested_brace = depth > 0 and text[index] == "{"
    if text.startswith(PARAMETER_EXPANSION_START, index) or is_nested_brace:
        return depth + 1
    return depth - 1 if text[index] == "}" and depth > 0 else depth


def scan_shell_text(
    text: str, index: int, bodies: list[str], closes_paren: bool, comments: list[int] | None = None
) -> int | None:
    # With closes_paren, returns the index of the ) that closes
    # the scan's opening $(; otherwise the text's length.
    comments = [] if comments is None else comments
    depth = 0
    expansion_depth = 0
    while index < len(text):
        expansion_depth = get_parameter_expansion_depth(text, index, expansion_depth)
        if expansion_depth > 0 and is_comment_start(text, index):
            return None
        character = text[index]
        if closes_paren and character == ")" and depth == 0:
            return index
        if closes_paren:
            depth += PARENTHESIS_DEPTH_CHANGE.get(character, 0)
        next_index = read_shell_construct(text, index, bodies, comments)
        if next_index is None:
            return None
        index = next_index
    return None if closes_paren else len(text)


def get_substitution_bodies(text: str) -> list[str] | None:
    # The shell runs a $(...) or backtick body as a command
    # unless single quotes hold it, which a scan of the shell
    # words cannot tell, since quote removal drops them.
    bodies: list[str] = []
    return bodies if scan_shell_text(text, 0, bodies, closes_paren=False) is not None else None


def get_command_words(command: str) -> list[str] | None:
    # A quoted $(...) stays one shell word, so its commands are
    # split back out and appended as commands of their own.
    text = parse_shell_command.strip_heredoc_bodies(command)
    words = get_shell_words(text)
    bodies = get_substitution_bodies(text)
    if words is None or bodies is None:
        return None
    for body in bodies:
        inner = get_command_words(body)
        if inner is None:
            return None
        words += ["\n", *inner]
    return words


def get_literal_cd_target(command: str, words: list[str]) -> str | None:
    match = LITERAL_CD.match(command)
    moves = DIRECTORY_CHANGE.findall(command) + DIRECTORY_CHANGE.findall(" ".join(words))
    if match is None or len(moves) != 2 or ".." in Path(match.group(1)).parts:
        return None
    target = match.group(1)
    return target if words[:3] == ["cd", target, "&&"] else None


def get_chain_segments(command: str) -> list[list[str]] | None:
    # The raw text is split, since the word split reads a quoted
    # or escaped && as the same word as the operator. Such an &&
    # stays inside its piece, where it fails as a separator.
    segments = []
    for piece in command.split(CHAIN_TEXT):
        words = get_shell_words(piece)
        if words is None or any(is_separator(word) or UNREADABLE_WORD.search(word) for word in words):
            return None
        segments.append(words)
    return segments

#!/usr/bin/env python3
# Scratch writes under /tmp are safe only because
# check-subagent-scratchpad-writes.py denies writes to the main
# session's notes.md.
#
# Why `verdict_` and not `report_`/`findings_`: the Claude Code
# harness itself intercepts a subagent Write whose basename
# matches a reserved stem, before this hook ever runs, and
# silently returns the findings as text instead. The full
# trigger is documented once, in agent-standards' "Subagent
# dispatch" section.
import json
import os
import re
import subprocess
import sys

from lib.hook_vendor_adapter import BLOCKING_EXIT_CODE, read_hook_call

WRITE_TARGET_DENIAL = (
    "Blocked: this reviewer may write only verdict_*.md or verdict_*.html at the top level of a git worktree "
    "of this repo, verdict_*.md, verdict_*.html or layers_inferred_*.yaml in the working directory, or scratch "
    "under /tmp (attempted: {})"
)
BASH_TARGET_DENIAL = "Blocked: this reviewer's Bash may write only to /dev/null or scratch under /tmp (attempted: {})"
UNREADABLE_QUOTING_DENIAL = (
    "Blocked: this reviewer's Bash command writes and holds quoting the hook cannot read safely (an ANSI-C quote, "
    "a substitution inside double quotes, a quote left open at a line break or the end, a heredoc, or a blank "
    "other than space, tab or newline); write with a plain one-line command instead"
)
ESCAPED_TEE_DENIAL = "Blocked: this reviewer's Bash names tee with a backslash inside the name; spell tee plainly"
SED_IN_PLACE_DENIAL = "Blocked: this reviewer may not edit files in place with sed -i"
SED_SCRIPT_DENIAL = (
    "Blocked: this reviewer's sed call may write a file or run a command (a w, W or e command or flag, a script "
    "file, or a script or option the hook does not read); print with a plain sed such as sed -n 1,5p file, or "
    "spell a search for the word sed as [s]ed"
)

VERDICT_FILE_NAME = re.compile(r"verdict_.*\.(md|html)", re.DOTALL)
LAYER_MAP_FILE_NAME = re.compile(r"layers_inferred_.*\.yaml", re.DOTALL)
SCRATCH_ROOTS = ("/tmp/", "/private/tmp/")
WORKTREE_LINE_PREFIX = "worktree "
PARENT_STEP = ".."

PREPARE_REVIEW_CONTEXT_AND_REFACTOR_CHECK_SCRATCH_VARIABLE = "work_dir"
QUALITY_GATE_SCRATCH_VARIABLE = "RUN_DIR"
SCRATCH_DIRECTORY_VARIABLE_NAMES = (PREPARE_REVIEW_CONTEXT_AND_REFACTOR_CHECK_SCRATCH_VARIABLE,
                                    QUALITY_GATE_SCRATCH_VARIABLE)
SCRATCH_VARIABLE_NAME = "|".join(SCRATCH_DIRECTORY_VARIABLE_NAMES)
SCRATCH_VARIABLE_TARGET = re.compile(rf"\$(\{{({SCRATCH_VARIABLE_NAME})\}}|({SCRATCH_VARIABLE_NAME}))/[^$`]*")

SHELL_EXPANSION_CHARACTERS = frozenset("$`*?[{~(")
QUOTED_SPACE_STAND_IN = "\x01"
INERT_CHARACTER_STAND_IN = "\x02"
QUOTE_PAIRING_UNCERTAIN_MARKER = "\x03"

QUOTED_BLANKS = frozenset(" \t\n")
QUOTED_OPERATORS = frozenset("<>|;&()")
COMMENT_OPENERS = frozenset(" \t\n;&|()<>`")
QUOTES = frozenset("'\"")
VARIABLE_NAME_AT_END = re.compile(r"\$\{?[A-Za-z0-9_]*\Z")
VARIABLE_NAME_CHARACTER = re.compile(r"[A-Za-z0-9_{]")

# `>&word` duplicates a descriptor only when the word is digits
# or `-` ending at a blank, the line end or a shell operator;
# any other word, as in `>&2src`, is a file the shell writes.
DESCRIPTOR_DUPLICATION = re.compile(r"[0-9]*>&([0-9]+-?|-)([ \t;|&()<>]|$)", re.MULTILINE)
WRITE_FORM = re.compile(r">|(^|[^A-Za-z0-9_-])(tee|g?sed)(\s|$)", re.MULTILINE)
SHELL_BLANKS = frozenset(" \t\n")
ODD_ASCII_BLANKS = frozenset("\r\v\f")
ESCAPED_NAME = re.compile(r"[A-Za-z0-9_\\-]*[A-Za-z0-9_-]\\[A-Za-z0-9_\\-]*")
REDIRECT_TARGET = re.compile(r"(?:&>>?|>>?\|?)[ \t\r\f\v]*([^ \t\n\r\f\v<>|;&)]*)")
TEE_ARGUMENTS = re.compile(r"(?:^|[^A-Za-z0-9_-])tee[ \t\r\f\v]+([^|;&\n]*)", re.MULTILINE)

# GNU sed takes any unambiguous prefix of a long option, and
# --in-place is its only long option starting with --i, so
# `--i` needs no right edge:
# https://www.gnu.org/software/sed/manual/sed.html#Command_002dLine-Options
SED_IN_PLACE = re.compile(
    r"(^|[^A-Za-z0-9_-])g?sed[ \t\r\f\v]([^|;&\n]*[ \t\r\f\v])?(-[A-Za-z]*i|--i)", re.MULTILINE
)

# GNU sed writes a file through its w and W commands and the s
# command's w flag, and runs a shell command through its e
# command and flag, with no -i at all:
# https://www.gnu.org/software/sed/manual/sed.html#Extended-Commands
SED_BLANK = f"[ \t{QUOTED_SPACE_STAND_IN}{INERT_CHARACTER_STAND_IN}]"
SED_BODY = r"[^/\\$`]*"
SED_ADDRESS = rf"([0-9]+|{INERT_CHARACTER_STAND_IN}|/{SED_BODY}/)"
SED_COMMAND = rf"([pPdDqQnNgGhHxlz=]|s/{SED_BODY}/{SED_BODY}/[gpiImM0-9]*)"
SED_STEP = rf"({SED_ADDRESS}(,{SED_ADDRESS})?!?)?{SED_COMMAND}"
SED_READ_ONLY_SCRIPT = re.compile(rf"{SED_BLANK}*({SED_STEP}({SED_BLANK}+{SED_STEP})*)?{SED_BLANK}*")
SED_SCRIPT_OPTION = re.compile(r"-[nEsruzb]*e")
SED_FLAG = re.compile(r"-[nEsruzb]+|--(posix|silent|quiet|debug|regexp-extended|sandbox)")
SED_NAMES = frozenset({"sed", "gsed"})
SED_REDIRECT_OPERATOR = re.compile(r"[0-9]*&?[<>]+[|&]?")
SED_COMMAND_SEPARATORS = str.maketrans("|;&()", "\n\n\n\n\n")
REDIRECT_WORD = ">"


def print_help():
    print("""check-reviewer-writes.py - Keep a reviewer agent's writes to its verdict, layer map and /tmp scratch

Usage (Claude Code PreToolUse hook, Write|Edit|Bash matcher, in a reviewer's frontmatter):
  python3 check-reviewer-writes.py < payload.json

Auto-approved: a Write/Edit of verdict_*.md or verdict_*.html in the working directory or at the top
  level of a git worktree of its repo, of layers_inferred_*.yaml in the working directory, or under /tmp
Blocked: every other Write/Edit, and a Bash redirect, tee or sed that can write outside /dev/null and
  /tmp scratch
Left to the normal permission flow: a Bash command with no such write

Not parsed, so best-effort and not a sandbox: a write inside bash -c, a script, an interpreter or
  cp/mv, and a $work_dir or $RUN_DIR the command reassigns before writing through it

stdin: the PreToolUse JSON payload; stdin that is no JSON object blocks
stdout: the allow decision, when auto-approving
stderr: the denial message, when blocking
exit: 0 to allow, 2 to block""")


def get_field_text(value):
    if value is None or value is False:
        return ""
    if isinstance(value, str):
        return value.rstrip("\n")
    if isinstance(value, (dict, list)):
        return json.dumps(value, indent=2, ensure_ascii=False)
    return json.dumps(value)


def get_tool_input_text(payload, field):
    tool_input = payload.get("tool_input")
    return get_field_text(tool_input.get(field)) if isinstance(tool_input, dict) else ""


def get_shell_working_directory():
    pwd = os.environ.get("PWD", "")
    try:
        if pwd.startswith("/") and os.path.samefile(pwd, "."):
            return pwd
    except OSError:
        pass
    return os.getcwd()


def get_git_output(cwd, *args):
    try:
        result = subprocess.run(["git", "-C", cwd, *args], capture_output=True, text=True)
    except OSError:
        return None
    return result.stdout if result.returncode == 0 else None


def get_physical_directory(path):
    if not (os.path.isdir(path) and os.access(path, os.X_OK)):
        return None
    return os.path.realpath(path)


def has_parent_step(path):
    return PARENT_STEP in path


def is_directly_in_working_directory(path, cwd):
    return not has_parent_step(path) and ("/" not in path or path.rsplit("/", 1)[0] == cwd)


def is_at_a_worktree_top_level(path, cwd):
    if not path.startswith("/") or has_parent_step(path):
        return False
    if get_git_output(cwd, "rev-parse", "--show-toplevel") is None:
        return False
    # Compared by physical path, since git may print a worktree
    # with symlinks resolved (macOS /tmp, /var).
    directory = get_physical_directory(path.rsplit("/", 1)[0] or "/")
    listing = get_git_output(cwd, "worktree", "list", "--porcelain") or ""
    worktree_paths = [line[len(WORKTREE_LINE_PREFIX):] for line in listing.split("\n")
                      if line.startswith(WORKTREE_LINE_PREFIX)]
    return directory is not None and directory in map(get_physical_directory, worktree_paths)


def get_allowed_write_reason(path, cwd):
    base = path.rsplit("/", 1)[-1]
    is_verdict_spot = is_directly_in_working_directory(path, cwd) or is_at_a_worktree_top_level(path, cwd)
    if VERDICT_FILE_NAME.fullmatch(base) and is_verdict_spot:
        return f"this reviewer may persist its verdict to its verdict file ({base})"
    if LAYER_MAP_FILE_NAME.fullmatch(base) and is_directly_in_working_directory(path, cwd):
        return f"this reviewer may persist its inferred layer map ({base})"
    if not has_parent_step(path) and path.startswith(SCRATCH_ROOTS):
        return f"this reviewer may write scratch under /tmp ({path})"
    return None


def get_quoted_stand_in(char, *, is_single_quoted):
    if char in QUOTED_BLANKS:
        return QUOTED_SPACE_STAND_IN
    if char in QUOTED_OPERATORS:
        return INERT_CHARACTER_STAND_IN
    if is_single_quoted and char in "$`":
        return INERT_CHARACTER_STAND_IN
    return char


class QuoteRemover:
    """- A backslash-newline is dropped, since bash joins the
      lines before it splits words, so `te\\<newline>e` runs tee.
    - A comment stays raw text up to its line break, since bash
      reads no quote or backslash inside, so `#x\\<newline>tee f`
      runs tee.
    """

    def __init__(self, text):
        self.text = text
        self.out = ""
        self.quote = ""
        self.is_comment = False

    def get_unquoted_text(self):
        index = 0
        while index < len(self.text):
            index = self.read_character(index)
        if self.quote:
            self.out += QUOTE_PAIRING_UNCERTAIN_MARKER
        return self.out

    def get_next_character(self, index):
        return self.text[index + 1:index + 2]

    def read_character(self, index):
        char = self.text[index]
        if self.is_comment:
            self.read_comment_character(index, char)
            return index + 1
        self.mark_unreadable_spot(index, char)
        if self.quote == "'":
            self.read_single_quoted_character(index, char)
        elif char == "\\" and index + 1 < len(self.text):
            return self.read_escape(index)
        elif self.quote == '"':
            self.read_double_quoted_character(index, char)
        elif char in QUOTES:
            self.open_quote(index, char)
        else:
            self.read_unquoted_character(char)
        return index + 1

    def read_comment_character(self, index, char):
        if char == "\n":
            self.is_comment = False
        elif char in QUOTES or (char == "\\" and self.get_next_character(index) == "\n"):
            self.out += QUOTE_PAIRING_UNCERTAIN_MARKER
        self.out += char

    def mark_unreadable_spot(self, index, char):
        if self.quote and char == "\n":
            self.out += QUOTE_PAIRING_UNCERTAIN_MARKER
        is_substitution = char == "`" or (char == "$" and self.get_next_character(index) == "(")
        if self.quote == '"' and is_substitution:
            self.out += QUOTE_PAIRING_UNCERTAIN_MARKER

    def read_single_quoted_character(self, index, char):
        if char == "'":
            self.close_quote(index)
        else:
            self.out += get_quoted_stand_in(char, is_single_quoted=True)

    def read_escape(self, index):
        escaped = self.text[index + 1]
        if escaped != "\n":
            self.out += "\\" + get_quoted_stand_in(escaped, is_single_quoted=False)
        return index + 2

    def read_double_quoted_character(self, index, char):
        if char == '"':
            self.close_quote(index)
        else:
            self.out += get_quoted_stand_in(char, is_single_quoted=False)

    def open_quote(self, index, char):
        self.quote = char
        self.out = self.out.removesuffix("$")
        self.out += self.get_name_break(index)

    def close_quote(self, index):
        self.quote = ""
        self.out += self.get_name_break(index)

    def get_name_break(self, index):
        """A quote inside a variable name ends that name for the
        shell, so `"$"work_dir` and `$work_"dir"` must not fuse
        into the `$work_dir` the scratch dir check trusts."""
        is_name_open = VARIABLE_NAME_AT_END.search(self.out) is not None
        is_name_continued = VARIABLE_NAME_CHARACTER.match(self.get_next_character(index)) is not None
        return INERT_CHARACTER_STAND_IN if is_name_open and is_name_continued else ""

    def read_unquoted_character(self, char):
        if char == "#" and (not self.out or self.out[-1] in COMMENT_OPENERS):
            self.is_comment = True
        self.out += char


def drop_descriptor_duplications(text):
    return DESCRIPTOR_DUPLICATION.sub(r"\2", text)


def get_unquoted_command(command):
    unquoted = QuoteRemover(command).get_unquoted_text()
    return drop_descriptor_duplications(unquoted).rstrip("\n")


def has_odd_blank(command):
    """A blank other than space, tab or newline, such as a
    carriage return, may end a word for the target split while
    bash keeps it inside the word."""
    return any(char in ODD_ASCII_BLANKS or (char not in SHELL_BLANKS and ord(char) > 127 and char.isspace())
               for char in command)


def is_unreadable_write(command, unquoted):
    if WRITE_FORM.search(drop_descriptor_duplications(command)) is None:
        return False
    return ("$'" in command or QUOTE_PAIRING_UNCERTAIN_MARKER in unquoted or "<<" in unquoted
            or has_odd_blank(command))


def has_escaped_tee(unquoted):
    """Bash drops a backslash inside an unquoted word, so `t\\ee`
    runs tee."""
    return any(match.group(0).replace("\\", "") == "tee" for match in ESCAPED_NAME.finditer(unquoted))


def get_tee_arguments(unquoted):
    arguments = []
    for match in TEE_ARGUMENTS.finditer(unquoted):
        words = re.split(r"[ \t]", match.group(1))
        arguments += [word for word in words if word and not word.startswith("-")]
    return arguments


def get_scratch_relative_path(target):
    if SCRATCH_VARIABLE_TARGET.fullmatch(target):
        return target.split("/", 1)[1]
    if target.startswith(SCRATCH_ROOTS):
        return target[target.index("tmp/", 1) + len("tmp/"):]
    return None


def is_allowed_bash_target(target):
    if target == "/dev/null":
        return True
    if "\\" in target:
        return False
    relative_path = get_scratch_relative_path(target)
    if relative_path is None or SHELL_EXPANSION_CHARACTERS.intersection(relative_path):
        return False
    return f"/{PARENT_STEP}/" not in f"/{relative_path}/"


def get_disallowed_target_denial(unquoted):
    for match in REDIRECT_TARGET.finditer(unquoted):
        target = match.group(1).replace(QUOTED_SPACE_STAND_IN, " ")
        if not is_allowed_bash_target(target):
            return BASH_TARGET_DENIAL.format(target or "<empty target>")
    for argument in get_tee_arguments(unquoted):
        target = argument.replace(QUOTED_SPACE_STAND_IN, " ")
        if not is_allowed_bash_target(target):
            return BASH_TARGET_DENIAL.format(target)
    return None


def get_sed_scripts_or_none_for_unread_option(args):
    scripts, operands = [], []
    remaining = list(args)
    while remaining:
        word = remaining.pop(0)
        if word == REDIRECT_WORD or SED_SCRIPT_OPTION.fullmatch(word):
            value = remaining.pop(0) if remaining else ""
            scripts += [value] if word != REDIRECT_WORD else []
        elif SED_FLAG.fullmatch(word):
            continue
        elif word.startswith("-"):
            return None
        else:
            operands.append(word)
    return scripts or operands[:1]


def is_sed_call_read_only(args):
    if args[:1] == ["--sandbox"]:
        return True
    scripts = get_sed_scripts_or_none_for_unread_option(args)
    return scripts is not None and all(SED_READ_ONLY_SCRIPT.fullmatch(script) for script in scripts)


def split_into_simple_commands(unquoted):
    with_redirect_words = SED_REDIRECT_OPERATOR.sub(f" {REDIRECT_WORD} ", unquoted)
    return with_redirect_words.translate(SED_COMMAND_SEPARATORS).split("\n")


def is_every_sed_call_read_only(unquoted):
    for simple_command in split_into_simple_commands(unquoted):
        words = [word for word in re.split(r"[ \t]+", simple_command) if word]
        for index, word in enumerate(words):
            name = word.replace("\\", "").rsplit("/", 1)[-1]
            if name in SED_NAMES and not is_sed_call_read_only(words[index + 1:]):
                return False
    return True


def get_bash_write_denial_or_none(command):
    unquoted = get_unquoted_command(command)
    if is_unreadable_write(command, unquoted):
        return UNREADABLE_QUOTING_DENIAL
    if has_escaped_tee(unquoted):
        return ESCAPED_TEE_DENIAL
    target_denial = get_disallowed_target_denial(unquoted)
    if target_denial:
        return target_denial
    if SED_IN_PLACE.search(unquoted.replace("\\", "")):
        return SED_IN_PLACE_DENIAL
    if not is_every_sed_call_read_only(unquoted):
        return SED_SCRIPT_DENIAL
    return None


def main(args):
    if args == ["--help"]:
        print_help()
        return 0
    call = read_hook_call(sys.stdin)
    command = get_tool_input_text(call.payload, "command")
    if command:
        denial = get_bash_write_denial_or_none(command)
        if denial:
            print(denial, file=sys.stderr)
            return BLOCKING_EXIT_CODE
        return 0

    cwd = (get_field_text(call.payload.get("cwd")) or get_shell_working_directory()).removesuffix("/")
    path = get_tool_input_text(call.payload, "file_path")
    reason = get_allowed_write_reason(path, cwd)
    if reason:
        print(json.dumps(call.answer("allow", reason), separators=(",", ":"), ensure_ascii=False))
        return 0
    print(WRITE_TARGET_DENIAL.format(path or "<no path>"), file=sys.stderr)
    return BLOCKING_EXIT_CODE


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

import os
import re
from collections.abc import Set as AbstractSet
from pathlib import Path
from runpy import run_path


_shell = run_path(str(Path(__file__).with_name("shell_commands.py")))
get_statements = _shell["get_statements"]
raw_word = _shell["raw_word"]
literal = _shell["literal"]
call_nodes = _shell["call_nodes"]
has_command_substitution = _shell["has_command_substitution"]

GLOB_WORD_RULE = "a guarded git command names only literal branches, paths or hunks: quote or drop the glob"
SUBSTITUTION_WORD_RULE = (
    "a guarded git command word holds a $( ) or backtick command substitution, which the shell runs"
    " before git starts: single-quote the value so the shell passes it literally"
)


EXECUTABLES = {"git", "git-hunk"}
ISOLATED_GIT_ENV = ("GIT_CONFIG_NOSYSTEM=1", "GIT_CONFIG_GLOBAL=/dev/null")
LEADING_GIT = re.compile(
    r"\A\s*(?:" + r"\s+".join(map(re.escape, ISOLATED_GIT_ENV)) + r"\s+)?"
    r"""(?:[^\s'"|;&<>()]+/)?(?:git|git-hunk)(?![ \t]*\()(?=$|[\s|;&<>])"""
)
WRAPPERS = {"command", "env", "exec", "nice", "nohup", "sudo", "time", "xargs"}
WRAPPERS_WITH_TERMINATOR = {"command", "env", "exec"}


def wrapper_operand(wrapper, remaining):
    operand = next(remaining, None)
    if operand == "--" and wrapper in WRAPPERS_WITH_TERMINATOR:
        operand = next(remaining, None)
    if wrapper == "env":
        while operand and re.match(r"^[A-Za-z_]\w*=", operand):
            operand = next(remaining, None)
    return operand


def executable(words, source):
    remaining = (literal(word, source) for word in words)
    name = next(remaining, None)
    while name and not name.startswith("-"):
        basename = os.path.basename(name)
        if basename in EXECUTABLES:
            return basename
        if basename not in WRAPPERS or os.path.dirname(name) not in ("", "/bin", "/usr/bin"):
            return None
        name = wrapper_operand(basename, remaining)
    return None


def find_invocation(tree, source):
    for node in call_nodes(tree):
        found = executable(node.get("Args") or [], source)
        if found:
            return found
    return None


def literal_git_call(command, source):
    if command.get("Type") != "CallExpr":
        return None
    words = command.get("Args") or []
    if not words or raw_word(words[0], source) not in EXECUTABLES:
        return None
    assignments = [raw_word(assignment, source) for assignment in command.get("Assigns") or []]
    if assignments and tuple(assignments) != ISOLATED_GIT_ENV:
        return None
    return assignments + [literal(word, source, strict=True) for word in words]


def chain_words(statements, source):
    if len(statements) != 1:
        return None
    pending = list(statements)
    calls = []
    while pending:
        statement = pending.pop()
        if any(statement.get(flag) for flag in ("Redirs", "Background", "Negated", "Coprocess", "Semicolon")):
            return None
        command = statement.get("Cmd") or {}
        if command.get("Type") == "BinaryCmd" and command.get("Op") == "&&":
            pending.extend((command["Y"], command["X"]))
            continue
        call = literal_git_call(command, source)
        if call is None:
            return None
        calls.append(call)
    return calls


def get_non_literal_word_rule(statements):
    return SUBSTITUTION_WORD_RULE if has_command_substitution(statements) else GLOB_WORD_RULE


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

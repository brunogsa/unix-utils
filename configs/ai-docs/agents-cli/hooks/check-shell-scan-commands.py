#!/usr/bin/env python3
import importlib.util
import json
import os
import re
import shlex
import sys
from enum import Enum
from pathlib import Path

from lib.hook_vendor_adapter import BLOCKING_EXIT_CODE

LIB_DIR = Path(__file__).resolve().parent / "lib"

UNBOUNDED_PRODUCERS = frozenset({"strings"})
FILTER_STAGES = frozenset({"grep", "egrep", "fgrep", "rg", "ugrep", "sed", "awk"})
REGEX_FILTERS = frozenset({"grep", "egrep", "rg", "ugrep"})
FIXED_STRING_FLAGS = frozenset({"-F", "--fixed-strings"})
MULTIPLYING_QUANTIFIER_THRESHOLD = 2
COMMAND_WRAPPERS = frozenset({"sudo", "command", "env", "nice", "nohup", "time", "xargs"})
BOUNDED_REPETITION_BODY = re.compile(r"^\d+(,\d*)?$")
ENV_ASSIGNMENT = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=")
POSIX_BRACKET_MARKERS = (":", ".", "=")
PRODUCER_ADVICE = """`| head -N` bounds output, never work: a filter that never matches leaves head
short of its N lines, so head never exits, no SIGPIPE ever reaches the producer,
and it blocks forever writing into a pipe nobody drains. Two commands of this
shape stranded two shells for ~35 minutes each.
Instead redirect to a file first, then filter the file - the "Slow commands"
rule in CLAUDE.md:
  strings -a <binary> > /tmp/dump.txt 2>&1; echo "exit: $?\""""
PATTERN_ADVICE = """Bounded repetitions over `.` or a bracket class multiply against each other, so
on a minified line megabytes long the match never terminates in useful time.
One such construct is ordinary; two or more is the multiplying shape.
Instead scan the saved file with Python, whose re.finditer returned instantly on
this very input:
  python3 -c "import re; print([m.group(0) for m in re.finditer(r'<pattern>', open('/tmp/dump.txt').read())][:2])\""""


class Atom(Enum):
    DOT = "dot"
    CLASS = "class"
    LITERAL = "literal"


class Quantifier(Enum):
    BOUNDED = "bounded"
    STAR = "star"
    NONE = "none"


def print_help():
    print("""check-shell-scan-commands.py - Block text scans that hang instead of finishing

Usage (Claude Code PreToolUse hook, Bash matcher):
  python3 check-shell-scan-commands.py < payload.json

Blocked:
  strings piped straight into grep, egrep, fgrep, rg, ugrep, sed or awk
  a grep, egrep, rg or ugrep pattern with two or more bounded repetitions
    over `.` or a bracket class, or `*`/`+` over a bracket class
Allowed: anything it cannot parse, since a hang is recoverable by a kill

stdin: the PreToolUse JSON payload; tool_input.command holds the shell command
stderr: the denial message, when blocking
exit: 0 to allow, 2 to block""")


def load_lib_module(name):
    spec = importlib.util.spec_from_file_location(name.replace("-", "_"), LIB_DIR / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def get_command(stdin_text):
    try:
        payload = json.loads(stdin_text)
    except json.JSONDecodeError:
        return None
    tool_input = payload.get("tool_input") if isinstance(payload, dict) else None
    command = tool_input.get("command") if isinstance(tool_input, dict) else None
    return command if isinstance(command, str) and command.strip() else None


def get_executable_and_args(stage):
    try:
        tokens = shlex.split(stage.strip(), comments=True)
    except ValueError:
        return None, []
    index = 0
    while index < len(tokens) and ENV_ASSIGNMENT.match(tokens[index]):
        index += 1
    while index < len(tokens) and tokens[index] in COMMAND_WRAPPERS:
        index += 1
    if index >= len(tokens):
        return None, []
    return os.path.basename(tokens[index]), tokens[index + 1:]


def get_bracket_class_end(pattern, start):
    index = start + 1
    if pattern[index:index + 1] == "^":
        index += 1
    if pattern[index:index + 1] == "]":
        index += 1
    while index < len(pattern):
        is_posix_class = pattern[index] == "[" and pattern[index + 1:index + 2] in POSIX_BRACKET_MARKERS
        if is_posix_class:
            close = pattern.find(pattern[index + 1] + "]", index + 2)
            if close == -1:
                return None
            index = close + 2
        elif pattern[index] == "]":
            return index
        else:
            index += 1
    return None


def get_atom(pattern, index):
    char = pattern[index]
    if char == "\\":
        return Atom.LITERAL, index + 2
    if char == ".":
        return Atom.DOT, index + 1
    if char == "[":
        end = get_bracket_class_end(pattern, index)
        return (Atom.LITERAL, index + 1) if end is None else (Atom.CLASS, end + 1)
    return Atom.LITERAL, index + 1


def get_bounded_repetition_end(pattern, index):
    opener, closer = ("\\{", "\\}") if pattern.startswith("\\{", index) else ("{", "}")
    if not pattern.startswith(opener, index):
        return None
    close = pattern.find(closer, index + len(opener))
    if close == -1 or not BOUNDED_REPETITION_BODY.match(pattern[index + len(opener):close]):
        return None
    return close + len(closer)


def get_optional_marker_end(pattern, index):
    for marker in ("\\?", "?"):
        if pattern.startswith(marker, index):
            return index + len(marker)
    return index


def get_quantifier(pattern, index):
    bounded_end = get_bounded_repetition_end(pattern, index)
    if bounded_end is not None:
        return Quantifier.BOUNDED, bounded_end
    if pattern[index:index + 1] in ("*", "+"):
        return Quantifier.STAR, index + 1
    return Quantifier.NONE, get_optional_marker_end(pattern, index)


def is_multiplying(atom, quantifier):
    is_bounded_wildcard = quantifier is Quantifier.BOUNDED and atom in (Atom.DOT, Atom.CLASS)
    is_starred_class = quantifier is Quantifier.STAR and atom is Atom.CLASS
    return is_bounded_wildcard or is_starred_class


def count_multiplying_quantifiers(pattern):
    count = 0
    index = 0
    while index < len(pattern):
        atom, index = get_atom(pattern, index)
        quantifier, index = get_quantifier(pattern, index)
        count += is_multiplying(atom, quantifier)
    return count


def get_piped_producers(stages):
    pairs = zip(stages, stages[1:])
    return [f"{producer} -> {consumer}" for (producer, _), (consumer, _) in pairs
            if producer in UNBOUNDED_PRODUCERS and consumer in FILTER_STAGES]


def get_multiplying_patterns(stages):
    found = []
    for executable, args in stages:
        is_regex_search = executable in REGEX_FILTERS and not FIXED_STRING_FLAGS.intersection(args)
        if is_regex_search:
            counted = [(count_multiplying_quantifiers(arg), arg) for arg in args]
            found += [(count, arg) for count, arg in counted if count >= MULTIPLYING_QUANTIFIER_THRESHOLD]
    return found


def get_block_message(piped_producers, multiplying_patterns):
    lines = ["scan-hang guard blocked this command."]
    if piped_producers:
        lines += ["", "Unbounded producer piped straight into a filter:"]
        lines += [f"  - {pair}" for pair in piped_producers]
        lines.append(PRODUCER_ADVICE)
    if multiplying_patterns:
        lines += ["", "Pattern multiplies backtracking quantifiers:"]
        lines += [f"  - {count} constructs in: {pattern}" for count, pattern in multiplying_patterns]
        lines.append(PATTERN_ADVICE)
    return "\n".join(lines)


def get_findings(command, shell_parser):
    pipelines = shell_parser.split_into_pipelines(shell_parser.strip_heredoc_bodies(command))
    piped_producers, multiplying_patterns = [], []
    for pipeline in pipelines:
        stages = [get_executable_and_args(stage) for stage in pipeline]
        piped_producers += get_piped_producers(stages)
        multiplying_patterns += get_multiplying_patterns(stages)
    return piped_producers, multiplying_patterns


def main(args):
    if args == ["--help"]:
        print_help()
        return 0
    command = get_command(sys.stdin.read())
    if command is None:
        return 0
    piped_producers, multiplying_patterns = get_findings(command, load_lib_module("parse-shell-command"))
    if not piped_producers and not multiplying_patterns:
        return 0
    print(get_block_message(piped_producers, multiplying_patterns), file=sys.stderr)
    return BLOCKING_EXIT_CODE


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

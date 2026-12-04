#!/usr/bin/env python3
import collections
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from lib.file_copy_operands import atomic_write, copy_arguments, landed_path
from lib.hook_vendor_adapter import BLOCKING_EXIT_CODE, read_hook_call
from lib.in_place_edit_scripts import is_plain_replace_all
from lib.inline_program_writes import interpreter_write_targets
from lib.shell_write_tokens import (
    arguments_after,
    has_in_place_flag,
    parse_segment,
    positional_arguments,
    redirect_targets,
    tokens_after_executable,
    without_redirects,
)

HOOKS_DIR = Path(__file__).resolve().parent
LIB_DIR = HOOKS_DIR / "lib"
EXTENSION_LIST_PATH = LIB_DIR / "prose-format-extensions.sh"
CHECK_PROSE = os.path.join(str(HOOKS_DIR), "..", "scripts", "check-prose-file.py")

SCRATCH_PREFIXES = ("/tmp/", "/private/tmp/")

TRUSTED_PROGRAM_DIRECTORY_PREFIXES = ("", "/bin/", "/usr/bin/")

FILE_COPY_COMMANDS = ("cp", "mv", "install")
ATOMIC_WRITER = "write-atomically.py"
IN_PLACE_EDITORS = ("sed", "gsed", "perl")
TEE = "tee"
CAT = "cat"
CHANGE_DIRECTORY = "cd"
MOVE = "mv"
MARKDOWN_COPIER = "cp"

UNEXPANDED_TARGET = re.compile(r"[$`*?\[]")
UNEXPANDED_SOURCE = re.compile(r"[$`*?\[(]")
UNREADABLE_DIRECTORY_REASON = "{} (relative to a directory the guard cannot resolve)"
UNEXPANDED_PATH_REASON = "{} (a shell expansion the guard cannot read)"
PLAIN_FILE_NAME = re.compile(r"^[A-Za-z0-9_.-]+$")

Segment = collections.namedtuple("Segment", "exe tokens cwd is_piped_into upstream_cat_sources")
CopyWrite = collections.namedtuple("CopyWrite", "destination source_path is_directory")


def load_lib_module(name):
    spec = importlib.util.spec_from_file_location(name.replace("-", "_"), LIB_DIR / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


parse_shell_command = load_lib_module("parse-shell-command")


def read_extension_list(variable):
    try:
        text = EXTENSION_LIST_PATH.read_text(encoding="utf-8")
    except (OSError, ValueError):
        return set()
    match = re.search(rf"^{variable}='([^']*)'", text, re.MULTILINE)
    return set(match.group(1).split()) if match else set()


MARKDOWN_EXTENSIONS = read_extension_list("PROSE_FORMAT_MARKDOWN_EXTENSIONS")
GUARDED_EXTENSIONS = MARKDOWN_EXTENSIONS | read_extension_list("SOURCE_WRITE_GUARD_EXTENSIONS")


def print_help():
    print("""check-shell-file-writes.py - Route Bash writes of guarded repo files through Edit/Write

Usage (Claude Code PreToolUse hook, Bash matcher):
  python3 check-shell-file-writes.py < payload.json

Blocked: a redirect, tee, in-place sed/perl, write-atomically.py, cp/mv/install or inline python/node
  program writing a file with a guarded extension inside a git work tree, outside /tmp scratch and not
  git-ignored, unless the copied source passes its format check
Blocked: an in-place sed/perl edit whose script is not one `s/<literal>/<literal>/g`, and an inline
  program write whose path or mode the guard cannot read
Allowed: everything else

Guarded extensions: lib/prose-format-extensions.sh; every extension when it cannot be read

stdin: the PreToolUse JSON payload; stdin that is no JSON object blocks
stderr: the block message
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


def get_heredoc_body(lines, index, dash, delimiter):
    body = []
    while index < len(lines):
        line = lines[index]
        index += 1
        if (line.lstrip("\t") if dash else line) == delimiter:
            break
        body.append(line)
    return "\n".join(body), index


def get_heredoc_bodies(text):
    lines = text.split("\n")
    bodies = []
    index = 0
    while index < len(lines):
        opener = parse_shell_command.HEREDOC_OPENER.search(lines[index])
        index += 1
        if opener:
            dash, _quote, delimiter = opener.groups()
            body, index = get_heredoc_body(lines, index, dash, delimiter)
            bodies.append(body)
    return bodies


def count_heredoc_openers(segment):
    return len(parse_shell_command.HEREDOC_OPENER.findall(segment))


def split_segments(text):
    return [
        (stage, position > 0)
        for stages in parse_shell_command.split_into_pipelines(text)
        for position, stage in enumerate(stages)
    ]


def file_extension(path):
    name = os.path.basename(path)
    return name.rsplit(".", 1)[-1].lower() if "." in name else None


def guarded_extension(path):
    extension = file_extension(path)
    if extension is None:
        return False
    return not GUARDED_EXTENSIONS or extension in GUARDED_EXTENSIONS


def nearest_existing_ancestor(path):
    probe = os.path.dirname(path) or "/"
    while not os.path.isdir(probe):
        parent = os.path.dirname(probe)
        if parent == probe:
            return None
        probe = parent
    return probe


def is_under_scratch(path):
    return any(candidate.startswith(SCRATCH_PREFIXES) for candidate in (path, os.path.realpath(path)))


def git_succeeds(args, cwd):
    return subprocess.run(["git", *args], cwd=cwd, stdout=subprocess.DEVNULL,
                          stderr=subprocess.DEVNULL).returncode == 0


def absolute_path(cwd, target):
    # Bash expands an unquoted leading `~` before the command runs,
    # and the parsed text cannot tell it from a quoted one.
    if target == "~" or target.startswith("~/"):
        target = os.path.expanduser("~") + target[1:]
    if os.path.isabs(target):
        return target
    return os.path.normpath(os.path.join(cwd, target))


def guarded_tree_path(cwd, target):
    if UNEXPANDED_TARGET.search(target):
        return None
    path = absolute_path(cwd, target)
    if is_under_scratch(path):
        return None
    ancestor = nearest_existing_ancestor(path)
    if ancestor is None or not git_succeeds(["rev-parse", "--is-inside-work-tree"], ancestor):
        return None
    if is_under_scratch(ancestor) or git_succeeds(["check-ignore", "-q", "--", path], ancestor):
        return None
    return path


def block_reason(cwd, target):
    return guarded_tree_path(cwd, target) if guarded_extension(target) else None


def script_shape_block_reason(cwd, target):
    path = absolute_path(cwd, target)
    directory = os.path.dirname(path)
    if is_under_scratch(path) or is_under_scratch(directory):
        return None
    return path if git_succeeds(["rev-parse", "--is-inside-work-tree"], directory) else None


def is_trusted_program_spelling(token, name):
    return token in [directory + name for directory in TRUSTED_PROGRAM_DIRECTORY_PREFIXES]


def literal_existing_file(cwd, source):
    if UNEXPANDED_SOURCE.search(source):
        return None
    path = absolute_path(cwd, source)
    return path if os.path.isfile(path) else None


def in_place_edit_targets(exe, arguments, cwd):
    if exe not in IN_PLACE_EDITORS or not has_in_place_flag(arguments):
        return []
    return [argument for argument in positional_arguments(arguments)
            if os.path.isfile(absolute_path(cwd, argument))]


def write_targets(exe, tokens, cwd):
    targets = redirect_targets(tokens)
    if exe is None:
        return targets
    arguments = arguments_after(exe, tokens)
    if exe == TEE:
        return targets + positional_arguments(arguments)
    return targets + in_place_edit_targets(exe, arguments, cwd)


def copied_source_paths(segment):
    tokens = segment.tokens
    if not tokens or not is_trusted_program_spelling(tokens[0], CAT) or segment.is_piped_into:
        return None
    arguments = arguments_after(segment.exe, tokens)
    if any(token.startswith(("-", "<")) for token in arguments):
        return None
    sources = positional_arguments(arguments)
    paths = [literal_existing_file(segment.cwd, source) for source in sources]
    return None if not paths or None in paths else paths


def atomic_stdin_sources(write, cwd, upstream_cat_sources):
    if write.has_typed_stdin:
        return None
    if write.stdin_files:
        paths = [literal_existing_file(cwd, source) for source in write.stdin_files]
        return None if None in paths else paths
    return upstream_cat_sources


def is_directory_source(cwd, source, is_recursive):
    if is_recursive:
        return True
    return not UNEXPANDED_SOURCE.search(source) and os.path.isdir(absolute_path(cwd, source))


def destination_readings(cwd, destination, source_count):
    if destination.endswith("/") or os.path.isdir(absolute_path(cwd, destination)):
        return (True,)
    return (False,) if source_count < 2 else (True, False)


def get_copy_plan(cwd, parsed):
    flag_files = [argument for argument in parsed.flag_arguments if literal_existing_file(cwd, argument)]
    operands = list(parsed.operands)
    if parsed.target_directory is not None:
        return parsed.target_directory, operands + flag_files, (True,)
    if not operands:
        return None, [], ()
    destination = operands.pop()
    sources = operands + flag_files
    return destination, sources, destination_readings(cwd, destination, len(sources))


def copy_destinations(exe, tokens, cwd):
    if exe not in FILE_COPY_COMMANDS:
        return []
    parsed = copy_arguments(exe, without_redirects(tokens_after_executable(exe, tokens)))
    destination, sources, readings = get_copy_plan(cwd, parsed)
    is_trusted_copier = is_trusted_program_spelling(tokens[0], exe)
    writes = []
    for source in sources:
        if is_directory_source(cwd, source, parsed.is_recursive):
            writes.append(CopyWrite(destination, None, True))
            continue
        source_path = literal_existing_file(cwd, source) if is_trusted_copier else None
        writes.extend(CopyWrite(landed_path(destination, source, lands_inside), source_path, False)
                      for lands_inside in readings)
    return writes


def is_markdown_copy(tokens, destination):
    return is_trusted_program_spelling(tokens[0], MARKDOWN_COPIER) and file_extension(destination) in MARKDOWN_EXTENSIONS


def run_prose_check(source, copy):
    try:
        result = subprocess.run([CHECK_PROSE, "--candidate", copy], capture_output=True, text=True)
    except OSError as error:
        return "could not check {}: {}\n".format(source, error)
    return "{}:\n{}".format(source, result.stderr) if result.returncode == 2 else ""


def format_report(source, destination):
    if not GUARDED_EXTENSIONS:
        return "could not check {}: no shared extension list\n".format(source)
    with tempfile.TemporaryDirectory() as directory:
        copy = os.path.join(directory, os.path.basename(destination))
        try:
            shutil.copyfile(source, copy)
        except OSError as error:
            return "could not read {} to check it: {}\n".format(source, error)
        if file_extension(destination) not in MARKDOWN_EXTENSIONS:
            return ""
        return run_prose_check(source, copy)


def interpreter_write_reason(cwd, target):
    last_expansion = max(target.rfind("$"), target.rfind("`"))
    if last_expansion >= 0:
        name = target[target.rfind("/") + 1:]
        is_name_literal = target.rfind("/") > last_expansion and PLAIN_FILE_NAME.match(name)
        if is_name_literal and "." in name and not guarded_extension(name):
            return None
        return UNEXPANDED_PATH_REASON.format(target)
    is_cwd_independent = os.path.isabs(target) or target == "~" or target.startswith("~/")
    if cwd is not None or is_cwd_independent:
        return block_reason(cwd or "/", target)
    return UNREADABLE_DIRECTORY_REASON.format(target) if guarded_extension(target) else None


class CommandWrites:
    def __init__(self):
        self.blocked = []
        self.directory_copies = []
        self.script_shape_blocked = []
        self.unreadable_interpreter_writes = []
        self.format_reports = []
        self.has_repo_move_block = False

    def add_blocked(self, reason):
        if reason and reason not in self.blocked:
            self.blocked.append(reason)

    def record_write(self, reason, sources):
        if not reason:
            return
        if sources is not None:
            reports = [format_report(source, reason) for source in sources]
            failing_reports = [report for report in reports if report]
            if not failing_reports:
                return
            self.format_reports.extend(failing_reports)
        self.add_blocked(reason)

    def record_directory_copy(self, path):
        if path:
            self.directory_copies.append(path)
            self.add_blocked(path)

    def record_script_shape(self, reason):
        if reason and reason not in self.script_shape_blocked:
            self.script_shape_blocked.append(reason)

    def has_block(self):
        return bool(self.blocked or self.script_shape_blocked or self.unreadable_interpreter_writes)


def record_interpreter_writes(writes, exe, tokens, stdin_bodies, cwd):
    script_arguments = without_redirects(arguments_after(exe, tokens))
    literal_paths, has_unreadable_write, changes_directory = interpreter_write_targets(exe, script_arguments,
                                                                                      stdin_bodies)
    if has_unreadable_write:
        writes.unreadable_interpreter_writes.append(exe)
    program_cwd = None if changes_directory else cwd
    for target in literal_paths:
        writes.add_blocked(interpreter_write_reason(program_cwd, target))


def record_atomic_write(writes, segment):
    if segment.exe != ATOMIC_WRITER:
        return
    write = atomic_write(without_redirects(tokens_after_executable(segment.exe, segment.tokens)))
    if write.target:
        writes.record_write(block_reason(segment.cwd, write.target),
                            atomic_stdin_sources(write, segment.cwd, segment.upstream_cat_sources))


def record_copy_writes(writes, segment):
    exe, tokens, cwd = segment.exe, segment.tokens, segment.cwd
    for target, source, is_directory in copy_destinations(exe, tokens, cwd):
        if is_directory:
            writes.record_directory_copy(guarded_tree_path(cwd, target))
            continue
        if is_markdown_copy(tokens, target):
            continue
        report_count = len(writes.format_reports)
        writes.record_write(block_reason(cwd, target), None if source is None else [source])
        is_failed_repo_move = (exe == MOVE and source is not None
                               and len(writes.format_reports) > report_count
                               and block_reason(cwd, source))
        if is_failed_repo_move:
            writes.has_repo_move_block = True


def record_script_shape_writes(writes, segment):
    arguments = arguments_after(segment.exe, segment.tokens) if segment.exe else []
    edited_files = in_place_edit_targets(segment.exe, arguments, segment.cwd)
    if edited_files and not is_plain_replace_all(segment.exe, without_redirects(arguments)):
        for target in edited_files:
            writes.record_script_shape(script_shape_block_reason(segment.cwd, target))


def record_segment_writes(writes, segment):
    sources = copied_source_paths(segment)
    for target in write_targets(segment.exe, segment.tokens, segment.cwd):
        writes.record_write(block_reason(segment.cwd, target), sources)
    record_atomic_write(writes, segment)
    record_copy_writes(writes, segment)
    record_script_shape_writes(writes, segment)
    return sources


def get_directory_after_cd(cwd, tokens):
    arguments = positional_arguments(arguments_after(CHANGE_DIRECTORY, tokens))
    destination = absolute_path(cwd, arguments[0]) if arguments else os.path.expanduser("~")
    return destination if os.path.isdir(destination) else None


def get_segments_with_stdin_bodies(command):
    heredoc_queue = get_heredoc_bodies(command)
    segments = split_segments(parse_shell_command.strip_heredoc_bodies(command))
    opener_counts = [count_heredoc_openers(segment) for segment, _is_piped_into in segments]
    is_every_opener_paired_with_a_body = sum(opener_counts) == len(heredoc_queue)
    if not is_every_opener_paired_with_a_body:
        heredoc_queue = [""] * sum(opener_counts)
    with_bodies = []
    for (segment, is_piped_into), opener_count in zip(segments, opener_counts):
        stdin_bodies = [body for body in heredoc_queue[:opener_count] if body]
        heredoc_queue = heredoc_queue[opener_count:]
        with_bodies.append((segment, is_piped_into, stdin_bodies))
    return with_bodies


def collect_writes(command):
    writes = CommandWrites()
    cwd = os.getcwd()
    previous_cat_sources = None
    for segment_text, is_piped_into, stdin_bodies in get_segments_with_stdin_bodies(command):
        upstream_cat_sources = previous_cat_sources if is_piped_into else None
        previous_cat_sources = None
        exe, tokens = parse_segment(segment_text)
        record_interpreter_writes(writes, exe, tokens, stdin_bodies, cwd)
        is_directory_unknown = cwd is None
        if is_directory_unknown:
            continue
        if exe == CHANGE_DIRECTORY:
            cwd = get_directory_after_cd(cwd, tokens)
            continue
        segment = Segment(exe, tokens, cwd, is_piped_into, upstream_cat_sources)
        previous_cat_sources = record_segment_writes(writes, segment)
    return writes


def get_guarded_path_lines(writes):
    lines = ["bash write guard blocked this command - these paths must be written through the Edit or Write tool:"]
    lines += ["  - " + path for path in writes.blocked]
    lines.append("Scratch under /tmp, git-ignored paths, and anything outside a git work tree are allowed.")
    if not GUARDED_EXTENSIONS:
        lines.append("Every extension is guarded because the shared extension list could not be read: "
                     + str(EXTENSION_LIST_PATH))
    if writes.format_reports:
        lines.append("File copies require readable sources and may require Markdown format checks:")
        lines += writes.format_reports
    if writes.has_repo_move_block:
        lines.append("To rename a tracked file, use `git mv` instead: it is always allowed and rewrites no text.")
    if writes.directory_copies:
        lines.append("A directory copy (a directory source, or cp -r, -R or -a) into a git work tree always "
                     "blocks, since its files cannot be checked one by one - copy each file by name instead.")
    return lines


def get_script_shape_lines(writes):
    return [
        "bash write guard blocked this in-place sed/perl edit - its script is not one literal text replaced "
        "across the whole file:",
        *["  - " + path for path in writes.script_shape_blocked],
        "Line ranges, conditions, several statements, regex patterns and eval can silently change the wrong "
        "lines, with no diff or mismatch error.",
        "Use the Edit tool instead: replace_all for one text replaced everywhere, or an old_string extended "
        "with surrounding lines until it is unique.",
        "Only a single `s/<literal>/<literal>/g` passes; scratch under /tmp and files outside a git work tree "
        "are allowed.",
    ]


def get_block_message(writes):
    lines = []
    if writes.unreadable_interpreter_writes:
        lines.append("bash write guard blocked this inline {} program - it writes a file whose path or mode the "
                     "guard cannot read off the program, so it may be a guarded file.".format(
                         " / ".join(sorted(set(writes.unreadable_interpreter_writes)))))
        lines.append("Use the Edit or Write tool for repo files. For scratch, name the path as a string literal "
                     "under /tmp, or assign that literal to a variable exactly once.")
    if writes.blocked:
        lines += get_guarded_path_lines(writes)
    if writes.script_shape_blocked:
        lines += get_script_shape_lines(writes)
    return "\n".join(lines) + "\n"


def main(args):
    if args == ["--help"]:
        print_help()
        return 0
    call = read_hook_call(sys.stdin)
    command = get_tool_input_text(call.payload, "command")
    if not command.strip():
        return 0
    writes = collect_writes(command)
    if not writes.has_block():
        return 0
    sys.stderr.write(get_block_message(writes))
    return BLOCKING_EXIT_CODE


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

#!/bin/bash
# claude-bash-write-guard - Block a Bash command that
# hand-authors a source or prose file inside a git work tree.
#
# Usage (Claude Code PreToolUse hook, matcher: Bash):
#   Reads the tool JSON from stdin, exits 2 to block, 0 to
#   allow.
#
# stdin: the PreToolUse JSON payload
# stderr: the denial message, when blocking
# exit: 0 to allow, 2 to block.
#
# The PostToolUse prose-format checker only ever sees a write
# that went through the Edit or Write tool.
#
# A file authored through a heredoc, a `>` redirect, `tee` or
# `sed -i` reaches disk with nothing checking its comment and
# prose format, and the violation surfaces later as a red test
# suite instead of at write time.
#
# This guard closes that route by denying the write and naming
# the tool that keeps the checker in the loop.
#
# It fails OPEN on everything it cannot resolve, the same way
# claude-scan-hang-guard.sh does and the opposite of
# claude-rm-guard.sh.
#
# A false block costs every later session a legitimate command
# and gets the guard switched off, while a false allow costs
# only a format violation that the test suite surfaces later.
#
# This guard is the before-check: it reads the command text and
# the disk as they are before the command runs.
#
# claude-bash-prose-aftercheck.sh, a PostToolUse Bash hook, is
# the after-check on the work-tree files the command changed.
# It catches what this guard cannot see from the text, such as
# an earlier segment of the same command changing the disk.
#
# Allowed by design: any path under /tmp or /private/tmp, any
# path outside a git work tree, any git-ignored path, any
# extension the prose checkers do not handle, and any target
# the guard cannot resolve to a literal path.
#
# An in-place sed/gsed/perl edit is also blocked on any
# extension inside a git work tree, git-ignored files included,
# unless its script is one `s/<literal>/<literal>/g` over the
# whole file.
#
# A line range, condition, multi-statement or eval script can
# rewrite the wrong lines with no diff or mismatch error, while
# Edit's replace_all or a widened old_string makes the same
# edit.
#
# The one closed failure: when lib/prose-format-extensions.sh
# cannot be read, every extension is guarded, since that is a
# broken install rather than a command the guard cannot parse.
#
# Also allowed: a bare system `cat` copying only literal,
# existing files into a guarded path, such as
# `cat /tmp/batch.md >> notes.md`, once every source passes the
# destination's format checker, run here before the write.
#
# The source cannot be trusted as already checked: a /tmp
# scratch file is written by Bash unguarded, and the PostToolUse
# checker skips temp files even when Write authors them.
#
# A heredoc, a pipe, `-` stdin or a `cat` flag still blocks.
#
# Such a `cat` piped into `write-atomically.py <path>`, or a
# `< file` redirect into it, is the same copy onto <path>, so it
# gets the same source check.
#
# quality-gate assembles its verdict that way from /tmp files
# no checker saw.
#
# Any other stdin of write-atomically.py onto a guarded path
# blocks: typed text (echo, a heredoc, a here-string), a
# filtered pipe, a missing redirect source, or no visible stdin
# at all cannot be checked.
#
# A bare system `cp`, `mv` or `install` into a guarded path
# gets the same check: each literal source must pass the
# checker of the file it lands as. A directory destination or
# `-t DIR` lands it as DIR/<source basename>.
#
# The one exception: a bare system `cp` landing a file on a
# markdown path is allowed unchecked, since a Write of it would
# only be reported; the after-check hook reports what lands.
#
# With 2 or more sources, the last word is the destination
# directory, which an earlier `mkdir` in the same command may
# create.
#
# macOS `cp -S` takes no argument, so the word after it is read
# as a source; GNU `-S <suffix>` makes that word a suffix.
#
# A directory source, or `cp -r`, `-R` or `-a`, blocks whenever
# it lands in a git work tree: its files cannot be checked one
# by one.
#
# An inline python or node program (`python3 -c`, a
# `python3 -` heredoc, `node -e`) writing a guarded path is
# also blocked.
#
# Python writes through `open(<path>, 'w'|'a'|...)` or
# `Path(<path>).write_text` / `write_bytes`, node through
# `fs.writeFileSync` / `fs.appendFileSync`.
#
# It is the same skipped checker behind an interpreter call, so
# the same allow-list applies.
#
# A write whose path or mode the guard cannot read off the
# program, a `chdir` inside it, or a relative guarded path
# after a `cd` the guard cannot follow all fail closed: an
# agent can always rewrite the program with a literal path.
#
# A script file fails open, since its program is not on the
# command line.
#
# Examples (pipe JSON, check exit code):
#   echo '{"tool_input":{"command":"echo hi > notes.md"}}' \
#     | bash claude-bash-write-guard.sh   # blocks.
#
#   echo '{"tool_input":{"command":"echo hi > /tmp/n.md"}}' \
#     | bash claude-bash-write-guard.sh   # allowed.

CMD=$(jq -r '.tool_input.command // empty' 2>/dev/null)
[ -z "$CMD" ] && exit 0

# Cheap short-circuit: a command carrying no redirect arrow
# and naming none of the in-place writers or file copiers can
# reach no write form this guard knows, so it skips the Python
# parse.
printf '%s' "$CMD" \
  | grep -qE '>|(^|[^A-Za-z0-9_-])(tee|sed|gsed|perl|python[0-9.]*|node|cp|mv|install|write-atomically)([^A-Za-z0-9_-]|$)' \
  || exit 0

# Resolved via BASH_SOURCE (never `$0`, which breaks under
# `source`) so this still finds lib/ when invoked through the
# `~/.claude/hooks` symlink into this repo.
CLAUDE_HOOKS_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
export CLAUDE_HOOKS_DIR
export CLAUDE_BASH_WRITE_CMD="$CMD"

# why: the prose-format hook routes these same extensions to its
# checkers, so one list keeps the two hooks from drifting.
# shellcheck source=lib/prose-format-extensions.sh
. "$CLAUDE_HOOKS_DIR/lib/prose-format-extensions.sh" 2>/dev/null
export CLAUDE_GUARDED_EXTENSIONS="${PROSE_FORMAT_MARKDOWN_EXTENSIONS:-} ${PROSE_FORMAT_COMMENT_EXTENSIONS:-}"
export CLAUDE_MARKDOWN_EXTENSIONS="${PROSE_FORMAT_MARKDOWN_EXTENSIONS:-}"
python3 - <<'PYEOF'
import ast
import collections
import importlib.util
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile

# strip_heredoc_bodies() and the quote-aware pipeline splitter
# live in lib/parse-shell-command.py, shared with other guards -
# see that module's header for why guards import it via
# spec_from_file_location.
_lib_path = os.path.join(os.environ['CLAUDE_HOOKS_DIR'], 'lib', 'parse-shell-command.py')
_spec = importlib.util.spec_from_file_location('parse_shell_command', _lib_path)
_parse_shell_command = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_parse_shell_command)
strip_heredoc_bodies = _parse_shell_command.strip_heredoc_bodies
split_into_pipelines = _parse_shell_command.split_into_pipelines

# The extensions the PostToolUse prose-format hook routes to a
# checker. Any other extension has no checker to bypass, so a
# Bash write to it costs nothing.
#
# An empty set means the shared list could not be read; the
# guard then treats every extension as guarded, since the
# list's absence is a broken install, not a command it cannot
# resolve.
EXTENSION_LIST_PATH = os.path.join(os.environ['CLAUDE_HOOKS_DIR'], 'lib', 'prose-format-extensions.sh')
GUARDED_EXTENSIONS = set(os.environ.get('CLAUDE_GUARDED_EXTENSIONS', '').split())

# The extensions the prose-format hook checks as markdown. A
# Write of a markdown file that breaks the format rules is only
# reported, never blocked, so a `cp` onto one is not checked
# here either; empty when the shared list could not be read.
MARKDOWN_EXTENSIONS = set(os.environ.get('CLAUDE_MARKDOWN_EXTENSIONS', '').split())

# Scratch homes the environment tells every session to write
# into. A session scratchpad lives under one of these.
SCRATCH_PREFIXES = ('/tmp/', '/private/tmp/')

# A redirect token, whether the target is attached (`>f`,
# `2>>f`, `&>f`) or the separate token that follows (`> f`).
REDIRECT_TOKEN = re.compile(r'^(?:[0-9]*|&)(>>?)(.*)$')

WRAPPERS = ('sudo', 'command', 'env', 'nice', 'nohup', 'time', 'xargs')

# The only spellings a trusted file copy may start with. A
# `./cat`, a `PATH=` prefix or a wrapper can run any program
# by that name, which can write any text it likes.
SYSTEM_BINARY_DIRECTORIES = ('', '/bin/', '/usr/bin/')

FILE_COPY_COMMANDS = ('cp', 'mv', 'install')

# Writes its stdin to the path given as its first argument.
ATOMIC_WRITER = 'write-atomically.py'

# The flags that take the next token as their argument, on
# both BSD and GNU.
COPY_OPTION_ARGUMENT_FLAGS = {
    'cp': ('-S',),
    'mv': ('-S',),
    'install': ('-m', '-o', '-g'),
}

PROSE_FORMAT_HOOK = os.path.join(os.environ['CLAUDE_HOOKS_DIR'], 'claude-prose-format-posttool-hook.sh')

IN_PLACE_EDITORS = ('sed', 'gsed', 'perl')

cmd = os.environ.get('CLAUDE_BASH_WRITE_CMD', '')
if not cmd.strip():
    sys.exit(0)

HEREDOC_OPENER = _parse_shell_command.HEREDOC_OPENER

PYTHON_EXECUTABLE = re.compile(r'^python(?:[0-9]+(?:\.[0-9]+)?)?$')

# The flags that hand each interpreter its program inline.
INLINE_PROGRAM_FLAGS = {'python': ('-c',), 'node': ('-e', '--eval')}

# Any of these in an `open()` mode makes it write, append,
# create or update the file.
WRITE_MODE_CHARACTERS = set('wax+')

PATHLIB_CONSTRUCTORS = ('Path', 'PurePath', 'PosixPath')
PATHLIB_WRITERS = ('write_text', 'write_bytes')

# why: literal paths only - a template literal or a variable
# could name any file, so those fail open.
NODE_FS_WRITE = re.compile(
    r'''(?:\bfs|require\(\s*['"](?:node:)?fs['"]\s*\))\s*\.\s*(?:writeFileSync|appendFileSync)'''
    r'''\s*\(\s*(['"])([^'"\\$`]+)\1''')

# Every node fs write call, literal path or not, so a call the
# literal pattern above misses still counts as a write.
NODE_FS_WRITE_CALL = re.compile(
    r'''(?:\bfs|require\(\s*['"](?:node:)?fs['"]\s*\))\s*\.\s*(?:writeFileSync|appendFileSync)\s*\(''')

UNREADABLE_DIRECTORY_REASON = '{} (relative to a directory the guard cannot resolve)'
UNEXPANDED_PATH_REASON = '{} (a shell expansion the guard cannot read)'
PLAIN_FILE_NAME = re.compile(r'^[A-Za-z0-9_.-]+$')


def heredoc_bodies(text):
    """The body of each line's first heredoc, in command order - the bodies strip_heredoc_bodies drops."""
    lines = text.split('\n')
    bodies = []
    index = 0
    while index < len(lines):
        opener = HEREDOC_OPENER.search(lines[index])
        index += 1
        if not opener:
            continue
        dash, _quote, delimiter = opener.groups()
        body = []
        while index < len(lines):
            line = lines[index]
            index += 1
            if (line.lstrip('\t') if dash else line) == delimiter:
                break
            body.append(line)
        bodies.append('\n'.join(body))
    return bodies


heredoc_body_queue = heredoc_bodies(cmd)
cmd = strip_heredoc_bodies(cmd)


def split_segments(text):
    """Flatten the shared splitter's statements into (segment, is_piped_into) pairs, in command order."""
    return [
        (stage, position > 0)
        for stages in split_into_pipelines(text)
        for position, stage in enumerate(stages)
    ]


def parse_segment(segment):
    """Return (exe_basename_or_None, token_list) for one segment, or (None, []) when it cannot be parsed."""
    segment = segment.strip()
    if not segment:
        return (None, [])
    try:
        tokens = shlex.split(segment, comments=True)
    except ValueError:
        return (None, [])
    if not tokens:
        return (None, [])
    index = 0
    while index < len(tokens) and re.match(r'^[A-Za-z_][A-Za-z0-9_]*=', tokens[index]):
        index += 1
    while index < len(tokens) and tokens[index] in WRAPPERS:
        index += 1
    if index >= len(tokens):
        return (None, tokens)
    return (os.path.basename(tokens[index]), tokens)


def redirect_targets(tokens):
    """Every literal path this segment redirects stdout or stderr into."""
    targets = []
    index = 0
    while index < len(tokens):
        token = tokens[index]
        match = REDIRECT_TOKEN.match(token)
        if not match:
            index += 1
            continue
        attached = match.group(2)
        if attached.startswith('&'):
            # `2>&1` / `>&2` duplicate a file descriptor, they
            # open no file at all.
            index += 1
            continue
        if attached:
            targets.append(attached)
            index += 1
            continue
        if index + 1 < len(tokens):
            following = tokens[index + 1]
            if not following.startswith('&'):
                targets.append(following)
        index += 2
    return targets


def positional_arguments(tokens):
    """The non-flag, non-redirect tokens of an argument list."""
    positionals = []
    index = 0
    while index < len(tokens):
        token = tokens[index]
        match = REDIRECT_TOKEN.match(token)
        if match:
            index += 1 if match.group(2) else 2
            continue
        if token.startswith('-') and token != '-':
            index += 1
            continue
        positionals.append(token)
        index += 1
    return positionals


def has_in_place_flag(tokens):
    for token in tokens:
        if token.startswith('--in-place'):
            return True
        # why: digits belong in the cluster, since perl's slurp
        # switch spells `-0pi` / `-0777pi`.
        if re.match(r'^-[A-Za-z0-9]*i', token):
            return True
    return False


def file_extension(path):
    """The lowercased extension of `path`'s file name, or None when it has none."""
    name = os.path.basename(path)
    if '.' not in name:
        return None
    return name.rsplit('.', 1)[-1].lower()


def guarded_extension(path):
    extension = file_extension(path)
    if extension is None:
        return False
    if not GUARDED_EXTENSIONS:
        return True
    return extension in GUARDED_EXTENSIONS


def nearest_existing_ancestor(path):
    """The closest existing directory at or above `path`, so a not-yet-created file still resolves to a repo."""
    probe = os.path.dirname(path) or '/'
    while not os.path.isdir(probe):
        parent = os.path.dirname(probe)
        if parent == probe:
            return None
        probe = parent
    return probe


def is_under_scratch(path):
    for candidate in (path, os.path.realpath(path)):
        if candidate.startswith(SCRATCH_PREFIXES):
            return True
    return False


def git_succeeds(args, cwd):
    return subprocess.run(['git'] + args, cwd=cwd,
                          stdout=subprocess.DEVNULL,
                          stderr=subprocess.DEVNULL).returncode == 0


def absolute_path(cwd, target):
    """The absolute path a write target names, with a leading `~` or `~/` expanded against $HOME."""
    # why: bash expands an unquoted leading `~` before the
    # command runs, but this guard parses the text before that
    # expansion.
    #
    # A quoted "~/x" is NOT expanded by bash and means a
    # relative path named `~`; the parser cannot tell the two
    # apart.
    #
    # Expanding both is right because a repo file literally
    # named `~` is vanishingly rare while the false block is
    # common.
    # `~user/...` is left alone: bash reads it from the password
    # database, so guessing wrong would be a false allow, and
    # leaving it cwd-relative keeps it on the conservative side.
    if target == '~' or target.startswith('~/'):
        target = os.path.expanduser('~') + target[1:]
    if os.path.isabs(target):
        return target
    return os.path.normpath(os.path.join(cwd, target))


def block_reason(cwd, target):
    """Why this write target must go through Edit/Write, or None when it is allowed."""
    if not guarded_extension(target):
        return None
    return guarded_tree_path(cwd, target)


def guarded_tree_path(cwd, target):
    """The absolute path of `target` when it sits in a git work tree, outside scratch and not git-ignored, else None."""
    if re.search(r'[$`*?\[]', target):
        return None
    path = absolute_path(cwd, target)
    if is_under_scratch(path):
        return None
    ancestor = nearest_existing_ancestor(path)
    if ancestor is None:
        return None
    if not git_succeeds(['rev-parse', '--is-inside-work-tree'], ancestor):
        return None
    if is_under_scratch(ancestor):
        return None
    if git_succeeds(['check-ignore', '-q', '--', path], ancestor):
        return None
    return path


def arguments_after(exe, tokens):
    """The tokens following the executable, or the whole list when it was named by an absolute path."""
    if exe in tokens:
        return tokens[tokens.index(exe) + 1:]
    return tokens


def in_place_edit_targets(exe, arguments, cwd):
    """The existing files an in-place sed/perl segment rewrites, or [] when the segment is no in-place edit."""
    if exe not in IN_PLACE_EDITORS or not has_in_place_flag(arguments):
        return []
    # A sed/perl argument list mixes the edit script in with its
    # files, and only the files exist on disk.
    return [argument for argument in positional_arguments(arguments)
            if os.path.isfile(absolute_path(cwd, argument))]


def write_targets(exe, tokens, cwd):
    """Every path one parsed segment writes by a form this guard recognizes."""
    targets = list(redirect_targets(tokens))
    if exe is None:
        return targets
    arguments = arguments_after(exe, tokens)
    if exe == 'tee':
        targets.extend(positional_arguments(arguments))
    else:
        targets.extend(in_place_edit_targets(exe, arguments, cwd))
    return targets


# Regex syntax that makes a pattern match more than its own
# text; any of it unescaped means the edit is no literal
# replace-all. `@` is here for perl, which interpolates arrays.
PATTERN_METACHARACTERS = set('^$.*+?()[]{}|@')

# The escapes every sed dialect and perl read as the literal
# character. Others, such as `\(` in a basic sed regex or `\d`,
# mean regex syntax in at least one of them.
LITERAL_PATTERN_ESCAPES = set('.*[]^$\\/@')

# Replacement syntax that inserts matched or computed text
# instead of the typed text: sed's `&` and perl's `$1` / `@x`.
SED_REPLACEMENT_SPECIALS = set('&')
PERL_REPLACEMENT_SPECIALS = set('$@')

# A cluster ending in a bare `i` (`-i`, `-Ei`) names its backup
# suffix in the next token on BSD sed (`sed -i '' ...`,
# `sed -Ei .bak ...`), and that token is not the edit script.
BACKUP_SUFFIX_TOKEN = re.compile(r'^(?:|[.~][^/]*)$')

# perl switches that take the rest of their cluster as an
# argument, so no later letter in it is a switch.
PERL_SWITCHES_TAKING_REST = set('MmIFCdDxV')


def without_redirects(tokens):
    """The tokens of an argument list with every redirect and its target removed."""
    kept = []
    index = 0
    while index < len(tokens):
        match = REDIRECT_TOKEN.match(tokens[index])
        if match:
            index += 1 if match.group(2) else 2
            continue
        kept.append(tokens[index])
        index += 1
    return kept


def sed_scripts(arguments):
    """The scripts an in-place sed runs, or None when they cannot be read off the command or `-n` drops lines."""
    scripts = []
    positionals = []
    index = 0
    while index < len(arguments):
        token = arguments[index]
        index += 1
        if token in ('-e', '--expression'):
            if index >= len(arguments):
                return None
            scripts.append(arguments[index])
            index += 1
            continue
        if token.startswith('--expression='):
            scripts.append(token.split('=', 1)[1])
            continue
        if token.startswith('--'):
            if token in ('--file', '--quiet', '--silent') or token.startswith('--file='):
                return None
            continue
        if token.startswith('-') and token != '-':
            # why: `-n` makes the rewrite keep only printed
            # lines, and `-e`/`-f` fused into a cluster hide the
            # script.
            switches_before_suffix = token[1:].split('i', 1)[0]
            if set(switches_before_suffix) & set('nef'):
                return None
            ends_with_bare_in_place = token.endswith('i')
            if ends_with_bare_in_place and index < len(arguments) and BACKUP_SUFFIX_TOKEN.match(arguments[index]):
                index += 1
            continue
        positionals.append(token)
    if not scripts and positionals:
        scripts.append(positionals[0])
    return scripts or None


def perl_scripts(arguments):
    """The `-e` scripts an in-place perl runs, or None when it reads a program file or lacks `-p` to print each line."""
    scripts = []
    prints_each_line = False
    index = 0
    while index < len(arguments):
        token = arguments[index]
        index += 1
        if token == '--' or not token.startswith('-') or token == '-':
            break
        switches = token[1:]
        position = 0
        while position < len(switches):
            switch = switches[position]
            position += 1
            if switch in 'eE':
                code = switches[position:]
                if not code:
                    if index >= len(arguments):
                        return None
                    code = arguments[index]
                    index += 1
                scripts.append(code)
                break
            if switch == 'i' or switch in PERL_SWITCHES_TAKING_REST:
                break
            if switch in '0l':
                while position < len(switches) and switches[position].isdigit():
                    position += 1
            elif switch == 'p':
                prints_each_line = True
    if not scripts or not prints_each_line:
        return None
    return scripts


def split_substitution(script):
    """(delimiter, pattern, replacement, flags) for a one-command `s` script, or None for any other script."""
    if len(script) < 2 or script[0] != 's':
        return None
    delimiter = script[1]
    if delimiter.isalnum() or delimiter in '\\\n ':
        return None
    parts = []
    current = ''
    index = 2
    while index < len(script) and len(parts) < 2:
        character = script[index]
        if character == '\\' and index + 1 < len(script):
            current += script[index:index + 2]
            index += 2
            continue
        if character == delimiter:
            parts.append(current)
            current = ''
        else:
            current += character
        index += 1
    if len(parts) < 2:
        return None
    return (delimiter, parts[0], parts[1], script[index:])


def is_literal_text(text, delimiter, specials, literal_escapes):
    """True when `text` holds no unescaped special and every escape stands for its own character."""
    index = 0
    while index < len(text):
        character = text[index]
        if character == '\\':
            escaped = text[index + 1:index + 2]
            if escaped != delimiter and escaped not in literal_escapes:
                return False
            index += 2
            continue
        if character in specials:
            return False
        index += 1
    return True


def is_plain_replace_all(exe, arguments):
    """True when an in-place sed/perl runs exactly one `s/<literal>/<literal>/g` over the whole file."""
    arguments = without_redirects(arguments)
    scripts = perl_scripts(arguments) if exe == 'perl' else sed_scripts(arguments)
    if not scripts or len(scripts) != 1:
        return False
    script = scripts[0].strip()
    if exe == 'perl' and script.endswith(';'):
        script = script[:-1].rstrip()
    substitution = split_substitution(script)
    if substitution is None:
        return False
    delimiter, pattern, replacement, flags = substitution
    if flags != 'g' or not pattern:
        return False
    replacement_specials = PERL_REPLACEMENT_SPECIALS if exe == 'perl' else SED_REPLACEMENT_SPECIALS
    return (is_literal_text(pattern, delimiter, PATTERN_METACHARACTERS, LITERAL_PATTERN_ESCAPES)
            and is_literal_text(replacement, delimiter, replacement_specials,
                                replacement_specials | {'\\'}))


def script_shape_block_reason(cwd, target):
    """The path when an in-place edit of `target` must go through Edit for its script shape, else None."""
    # why: unlike block_reason, every extension and git-ignored
    # files count, since the risk is a script rewriting the
    # wrong lines, not a skipped format checker.
    path = absolute_path(cwd, target)
    if is_under_scratch(path):
        return None
    directory = os.path.dirname(path)
    if is_under_scratch(directory):
        return None
    if not git_succeeds(['rev-parse', '--is-inside-work-tree'], directory):
        return None
    return path


def copied_source_paths(exe, tokens, cwd, is_piped_into):
    """The absolute source paths when the segment is a bare system `cat` of literal, existing files, else None."""
    # why: such a copy carries no text typed into the command,
    # so checking its sources is enough to check what it writes.
    #
    # A pipe, a heredoc or here-string (`<<`), stdin (`-`), a
    # flag that rewrites the text (`-n`) or a source the guard
    # cannot see on disk all let typed or generated text in.
    if not tokens or not is_system_executable(tokens[0], 'cat'):
        return None
    if is_piped_into:
        return None
    arguments = arguments_after(exe, tokens)
    if any(token.startswith(('-', '<')) for token in arguments):
        return None
    sources = positional_arguments(arguments)
    if not sources:
        return None
    paths = [literal_existing_file(cwd, source) for source in sources]
    if None in paths:
        return None
    return paths


STDIN_REDIRECT = re.compile(r'^0?<(<{0,2})(.*)$')

AtomicWrite = collections.namedtuple('AtomicWrite', 'target stdin_files has_typed_stdin')


def atomic_write(exe, tokens):
    """The AtomicWrite of a write-atomically.py segment: its target, its `<file` stdin sources and whether a heredoc or here-string types its stdin; None for any other segment."""
    if exe != ATOMIC_WRITER:
        return None
    executable_indexes = [index for index, token in enumerate(tokens) if os.path.basename(token) == exe]
    arguments = without_redirects(tokens[executable_indexes[0] + 1:])
    operands = []
    stdin_files = []
    has_typed_stdin = False
    index = 0
    while index < len(arguments):
        token = arguments[index]
        index += 1
        match = STDIN_REDIRECT.match(token)
        if not match:
            if not token.startswith('-') or token == '-':
                operands.append(token)
            continue
        # why: a bare `<` or `<<<` takes its operand from the next
        # token; an attached one carries it.
        operand = match.group(2)
        if not operand and index < len(arguments):
            operand = arguments[index]
            index += 1
        if match.group(1):
            has_typed_stdin = True
        else:
            stdin_files.append(operand)
    return AtomicWrite(operands[0] if operands else None, stdin_files, has_typed_stdin)


def atomic_stdin_sources(write, cwd, upstream_cat_sources):
    """The absolute source paths whose text write-atomically.py reads, or None when its stdin holds text no checker can read."""
    # why: unlike a bare `cat` copy, the writer's stdin may be
    # typed (echo, a heredoc, a here-string), generated, filtered,
    # or absent; only a literal existing `<file`, or a bare `cat`
    # of such files piped in, has a source the guard can check.
    if write.has_typed_stdin:
        return None
    if write.stdin_files:
        paths = [literal_existing_file(cwd, source) for source in write.stdin_files]
        return None if None in paths else paths
    return upstream_cat_sources


def is_system_executable(token, name):
    return token in [directory + name for directory in SYSTEM_BINARY_DIRECTORIES]


def literal_existing_file(cwd, source):
    """The absolute path of `source` when it names one existing file literally, else None."""
    if re.search(r'[$`*?\[(]', source):
        return None
    path = absolute_path(cwd, source)
    if not os.path.isfile(path):
        return None
    return path


def is_recursive_copy_flag(exe, token):
    if exe != 'cp':
        return False
    if token in ('--recursive', '--archive'):
        return True
    return re.fullmatch(r'-[A-Za-z]*[rRa][A-Za-z]*', token) is not None


CopyArguments = collections.namedtuple(
    'CopyArguments',
    'operands flag_argument_files target_directory is_recursive')


def copy_arguments(exe, arguments, cwd):
    """The CopyArguments of a cp, mv or install argument list."""
    # why: flags are skipped, not rejected - unlike `cat -n`, no
    # flag of these copiers rewrites the copied text. The
    # argument of a flag missing from COPY_OPTION_ARGUMENT_FLAGS
    # reads as a source that is no file, which blocks.
    operands = []
    flag_argument_files = []
    target_directory = None
    is_recursive = False
    index = 0
    is_past_options = False
    while index < len(arguments):
        token = arguments[index]
        index += 1
        if is_past_options or token == '-' or not token.startswith('-'):
            operands.append(token)
        elif token == '--':
            is_past_options = True
        elif token in ('-t', '--target-directory'):
            target_directory = arguments[index] if index < len(arguments) else None
            index += 1
        elif token.startswith('--target-directory='):
            target_directory = token.split('=', 1)[1]
        elif token.startswith('-t'):
            target_directory = token[2:]
        elif token in COPY_OPTION_ARGUMENT_FLAGS[exe]:
            # why: macOS cp takes -S with no argument, so a file
            # named here is a source there.
            if index < len(arguments) and literal_existing_file(cwd, arguments[index]):
                flag_argument_files.append(arguments[index])
            index += 1
        elif is_recursive_copy_flag(exe, token):
            is_recursive = True
    return CopyArguments(operands, flag_argument_files, target_directory, is_recursive)


def is_directory_source(cwd, source, is_recursive):
    """Whether `source` may be a directory, whose copied files no check can list."""
    # why: a recursive copy may name a directory an earlier
    # mkdir in the same command creates, which the guard,
    # running first, sees as missing.
    if is_recursive:
        return True
    if re.search(r'[$`*?\[(]', source):
        return False
    return os.path.isdir(absolute_path(cwd, source))


def destination_readings(cwd, destination, source_count):
    """Whether the copy lands inside `destination`, once per reading the guard cannot rule out."""
    if destination.endswith('/') or os.path.isdir(absolute_path(cwd, destination)):
        return (True,)
    if source_count < 2:
        return (False,)
    # why: 2+ sources need a directory, which an earlier mkdir
    # in the same command can create. A misread flag argument
    # could be the extra source, so the file reading is checked
    # too.
    return (True, False)


def landed_path(destination, source, is_into_directory):
    if is_into_directory:
        return os.path.join(destination, os.path.basename(source.rstrip('/')))
    return destination


def copy_destinations(exe, tokens, cwd):
    """(destination, source path or None, is directory) per path a cp, mv or install segment writes; None marks a source no check can vouch for."""
    if exe not in FILE_COPY_COMMANDS:
        return []
    executable_index = next(index for index, token in enumerate(tokens)
                            if os.path.basename(token) == exe)
    arguments = without_redirects(tokens[executable_index + 1:])
    parsed = copy_arguments(exe, arguments, cwd)
    operands = list(parsed.operands)
    if parsed.target_directory is None:
        if not operands:
            return []
        destination = operands.pop()
        sources = operands + parsed.flag_argument_files
        readings = destination_readings(cwd, destination, len(sources))
    else:
        destination = parsed.target_directory
        sources = operands + parsed.flag_argument_files
        readings = (True,)
    is_trusted_copier = is_system_executable(tokens[0], exe)
    writes = []
    for source in sources:
        if is_directory_source(cwd, source, parsed.is_recursive):
            # why: the destination itself, since a source named
            # by a variable leaves DIR/<source basename>
            # unreadable.
            writes.append((destination, None, True))
            continue
        source_path = literal_existing_file(cwd, source) if is_trusted_copier else None
        writes.extend((landed_path(destination, source, is_into_directory), source_path, False)
                      for is_into_directory in readings)
    return writes


def is_markdown_copy(tokens, destination):
    """Whether a bare system `cp` lands a file on `destination`, a markdown path no source check holds back."""
    # why: a cp stricter than the Write it is redirected to
    # pushed agents to re-type whole files through Write. The
    # after-check hook still reports what lands.
    return (is_system_executable(tokens[0], 'cp')
            and file_extension(destination) in MARKDOWN_EXTENSIONS)


def format_report(source, destination):
    """The prose-format hook's report on `source` checked as if written to `destination`, or '' when it passes."""
    # why: the copy lands the source's text in the destination
    # unchanged, so the destination's checker must pass on it.
    #
    # The temp copy carries the destination's basename, since
    # the hook picks its checkers by extension and exempts some
    # files by basename (tasklist.md), and the scratch flag
    # stops the hook skipping a file under temp.
    if not GUARDED_EXTENSIONS:
        # why: the hook reads the same missing list, so it would
        # check nothing and pass every source.
        return 'could not check {}: no shared extension list\n'.format(source)
    payload_env = dict(os.environ, CLAUDE_PROSE_FORMAT_CHECK_SCRATCH='1')
    with tempfile.TemporaryDirectory() as directory:
        copy = os.path.join(directory, os.path.basename(destination))
        try:
            shutil.copyfile(source, copy)
        except OSError as error:
            return 'could not read {} to check it: {}\n'.format(source, error)
        payload = json.dumps({'tool_name': 'Write', 'tool_input': {'file_path': copy}})
        result = subprocess.run(['bash', PROSE_FORMAT_HOOK], input=payload,
                                capture_output=True, text=True, env=payload_env)
    if result.returncode != 2:
        return ''
    return '{}:\n{}'.format(source, result.stderr)


def interpreter_program(exe, arguments, stdin_bodies):
    """(language, program text) an inline python/node segment runs, or None for a script file or text off the command line."""
    language = 'python' if PYTHON_EXECUTABLE.match(exe) else exe
    if language not in INLINE_PROGRAM_FLAGS:
        return None
    script_arguments = [token for token in without_redirects(arguments) if not token.startswith('<')]
    for index, token in enumerate(script_arguments):
        if token in INLINE_PROGRAM_FLAGS[language]:
            if index + 1 >= len(script_arguments):
                return None
            return (language, script_arguments[index + 1])
        if token == '-':
            break
        if not token.startswith('-'):
            # A script file, or a flag's argument such as
            # `-m <module>`: the program is not on the
            # command line.
            return None
    if len(stdin_bodies) != 1:
        return None
    return (language, stdin_bodies[0])


def is_pathlib_constructor(function):
    if isinstance(function, ast.Name):
        return function.id in PATHLIB_CONSTRUCTORS
    return (isinstance(function, ast.Attribute)
            and function.attr in PATHLIB_CONSTRUCTORS
            and isinstance(function.value, ast.Name)
            and function.value.id == 'pathlib')


def literal_python_path(node, bindings):
    """The path a python expression names when it is built only from string literals, else None."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.Name):
        return bindings.get(node.id)
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Div):
        parts = [literal_python_path(node.left, bindings), literal_python_path(node.right, bindings)]
    elif isinstance(node, ast.Call) and is_pathlib_constructor(node.func) and node.args and not node.keywords:
        parts = [literal_python_path(argument, bindings) for argument in node.args]
    else:
        return None
    if None in parts:
        return None
    return os.path.join(*parts)


def python_literal_bindings(tree):
    """The names a python program assigns exactly once, each to a path built only from string literals."""
    # why: a name stored twice, or by a loop or `with`, could
    # hold any path at the write, so only one plain assignment
    # resolves.
    store_counts = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store):
            store_counts[node.id] = store_counts.get(node.id, 0) + 1
    bindings = {}
    for node in ast.walk(tree):
        if not isinstance(node, ast.Assign) or len(node.targets) != 1:
            continue
        target = node.targets[0]
        if not isinstance(target, ast.Name) or store_counts[target.id] != 1:
            continue
        path = literal_python_path(node.value, {})
        if path is not None:
            bindings[target.id] = path
    return bindings


def python_written_path_expression(call):
    """The path expression a python call writes through, or None when the call cannot write."""
    function = call.func
    if isinstance(function, ast.Attribute) and function.attr in PATHLIB_WRITERS:
        return function.value
    if not (isinstance(function, ast.Name) and function.id == 'open'):
        return None
    keywords = {keyword.arg: keyword.value for keyword in call.keywords}
    path = call.args[0] if call.args else keywords.get('file')
    mode = call.args[1] if len(call.args) > 1 else keywords.get('mode')
    if path is None or mode is None:
        return None
    is_literal_mode = isinstance(mode, ast.Constant) and isinstance(mode.value, str)
    if is_literal_mode and not set(mode.value) & WRITE_MODE_CHARACTERS:
        return None
    # why: a mode the guard cannot read may be a write mode.
    return path


def python_write_targets(code):
    """(literal paths, has unreadable write) for a python program, as interpreter_write_targets returns."""
    try:
        tree = ast.parse(code)
    except (SyntaxError, ValueError):
        return [], False
    bindings = python_literal_bindings(tree)
    path_expressions = [python_written_path_expression(node)
                        for node in ast.walk(tree) if isinstance(node, ast.Call)]
    written_paths = [literal_python_path(expression, bindings)
                     for expression in path_expressions if expression is not None]
    literal_paths = [path for path in written_paths if path]
    return literal_paths, len(literal_paths) < len(written_paths)


def interpreter_write_targets(exe, tokens, stdin_bodies):
    """(literal paths, has unreadable write, changes directory) for an inline python or node program; ([], False, False) when no program is on the command line.

    An unreadable write is one whose path or mode the guard cannot read off the program.
    """
    if exe is None:
        return [], False, False
    program = interpreter_program(exe, arguments_after(exe, tokens), stdin_bodies)
    if program is None:
        return [], False, False
    language, code = program
    if language == 'node':
        literal_paths = [match.group(2) for match in NODE_FS_WRITE.finditer(code)]
        has_unreadable_write = len(literal_paths) < len(NODE_FS_WRITE_CALL.findall(code))
    else:
        literal_paths, has_unreadable_write = python_write_targets(code)
    return literal_paths, has_unreadable_write, 'chdir' in code


def interpreter_write_reason(cwd, target):
    """block_reason for a literal interpreter write target, where cwd None means a directory the guard could not follow."""
    last_expansion = max(target.rfind('$'), target.rfind('`'))
    if last_expansion >= 0:
        # why: the shell may expand it into any path before the
        # program runs, and guarded_tree_path allows such a path.
        # Only a plain name typed after the last expansion keeps
        # its extension once expanded.
        name = target[target.rfind('/') + 1:]
        is_name_literal = target.rfind('/') > last_expansion and PLAIN_FILE_NAME.match(name)
        if is_name_literal and '.' in name and not guarded_extension(name):
            return None
        return UNEXPANDED_PATH_REASON.format(target)
    is_cwd_independent = os.path.isabs(target) or target == '~' or target.startswith('~/')
    if cwd is not None or is_cwd_independent:
        return block_reason(cwd or '/', target)
    if not guarded_extension(target):
        return None
    return UNREADABLE_DIRECTORY_REASON.format(target)


def record_write(reason, sources):
    """Block the guarded path `reason` unless every one of `sources`, the files copied into it, passes its format check."""
    if not reason:
        return
    if sources is not None:
        reports = [format_report(source, reason) for source in sources]
        failing_reports = [report for report in reports if report]
        if not failing_reports:
            return
        format_reports.extend(failing_reports)
    if reason not in blocked:
        blocked.append(reason)


def record_directory_copy(path):
    """Block `path`, a directory copied into the repo, since no check can list the files it writes."""
    if not path:
        return
    directory_copies.append(path)
    if path not in blocked:
        blocked.append(path)


blocked = []
directory_copies = []
script_shape_blocked = []
unreadable_interpreter_writes = []
format_reports = []
has_repo_move_block = False
cwd = os.getcwd()
segments = split_segments(cmd)

# why: a body is matched to its segment by opener order, so
# any count mismatch, such as two heredocs on one line, could
# hand a script another command's body; the heredocs are then
# not read at all.
opener_count = sum(len(HEREDOC_OPENER.findall(segment)) for segment, _piped in segments)
if opener_count != len(heredoc_body_queue):
    heredoc_body_queue = [''] * opener_count

previous_cat_sources = None
for segment, is_piped_into in segments:
    upstream_cat_sources = previous_cat_sources if is_piped_into else None
    previous_cat_sources = None
    exe, tokens = parse_segment(segment)
    segment_opener_count = len(HEREDOC_OPENER.findall(segment))
    stdin_bodies = [body for body in heredoc_body_queue[:segment_opener_count] if body]
    heredoc_body_queue = heredoc_body_queue[segment_opener_count:]
    literal_paths, has_unreadable_write, changes_directory = interpreter_write_targets(exe, tokens, stdin_bodies)
    if has_unreadable_write:
        unreadable_interpreter_writes.append(exe)
    # why: after a chdir inside the program, only an absolute
    # path still resolves.
    program_cwd = None if changes_directory else cwd
    for target in literal_paths:
        reason = interpreter_write_reason(program_cwd, target)
        if reason and reason not in blocked:
            blocked.append(reason)
    if cwd is None:
        # why: only an interpreter write fails closed under an
        # unknown cwd; resolving any other relative path against
        # the old cwd invents a repo path the command never
        # writes, the false block that gets a guard switched off.
        continue
    if exe == 'cd':
        arguments = positional_arguments(arguments_after(exe, tokens))
        if not arguments:
            destination = os.path.expanduser('~')
        else:
            destination = absolute_path(cwd, arguments[0])
        cwd = destination if os.path.isdir(destination) else None
        continue
    sources = copied_source_paths(exe, tokens, cwd, is_piped_into)
    previous_cat_sources = sources
    for target in write_targets(exe, tokens, cwd):
        record_write(block_reason(cwd, target), sources)
    write = atomic_write(exe, tokens)
    if write and write.target:
        record_write(block_reason(cwd, write.target),
                     atomic_stdin_sources(write, cwd, upstream_cat_sources))
    for target, source, is_directory in copy_destinations(exe, tokens, cwd):
        if is_directory:
            record_directory_copy(guarded_tree_path(cwd, target))
            continue
        if is_markdown_copy(tokens, target):
            continue
        report_count = len(format_reports)
        record_write(block_reason(cwd, target), None if source is None else [source])
        is_failed_repo_move = (exe == 'mv' and source is not None
                               and len(format_reports) > report_count
                               and block_reason(cwd, source))
        if is_failed_repo_move:
            has_repo_move_block = True
    arguments = arguments_after(exe, tokens) if exe else []
    edited_files = in_place_edit_targets(exe, arguments, cwd)
    if edited_files and not is_plain_replace_all(exe, arguments):
        for target in edited_files:
            reason = script_shape_block_reason(cwd, target)
            if reason and reason not in script_shape_blocked:
                script_shape_blocked.append(reason)

if not blocked and not script_shape_blocked and not unreadable_interpreter_writes:
    sys.exit(0)

message = []
if unreadable_interpreter_writes:
    message.append('bash write guard blocked this inline {} program - it writes a file whose path or mode the guard cannot read off the program, so it may be a guarded file.'.format(
        ' / '.join(sorted(set(unreadable_interpreter_writes)))))
    message.append('Use the Edit or Write tool for repo files. For scratch, name the path as a string literal under /tmp, or assign that literal to a variable exactly once.')
if blocked:
    message.append('bash write guard blocked this command - these paths must be written through the Edit or Write tool:')
    for path in blocked:
        message.append('  - ' + path)
    message.append('A Bash write skips the PostToolUse prose-format checker, so its violations surface later as a red suite.')
    message.append('Scratch under /tmp, git-ignored paths, and anything outside a git work tree are allowed.')
    if not GUARDED_EXTENSIONS:
        message.append('Every extension is guarded because the shared extension list could not be read: ' + EXTENSION_LIST_PATH)
    if format_reports:
        message.append('A `cat`, `mv` or `install` copy of existing files, a `cp` onto a code file, or a `cat` of them piped into `write-atomically.py`, passes only when every source passes the destination format checker; these did not:')
        message.extend(format_reports)
    if has_repo_move_block:
        message.append('To rename a tracked file, use `git mv` instead: it is always allowed and rewrites no text.')
    if directory_copies:
        message.append('A directory copy (a directory source, or cp -r, -R or -a) into a git work tree always blocks, since its files cannot be checked one by one - copy each file by name instead.')
if script_shape_blocked:
    message.append('bash write guard blocked this in-place sed/perl edit - its script is not one literal text replaced across the whole file:')
    for path in script_shape_blocked:
        message.append('  - ' + path)
    message.append('Line ranges, conditions, several statements, regex patterns and eval can silently change the wrong lines, with no diff or mismatch error.')
    message.append('Use the Edit tool instead: replace_all for one text replaced everywhere, or an old_string extended with surrounding lines until it is unique.')
    message.append('Only a single `s/<literal>/<literal>/g` passes; scratch under /tmp and files outside a git work tree are allowed.')
sys.stderr.write('\n'.join(message) + '\n')
sys.exit(2)
PYEOF

#!/usr/bin/env python3
"""Flag markdown lines that exceed the density caps.

AI-consumed output (compact, parseable):
  <line>:<chars>:<words>  one per violation
  == <filename>           header, for each file that has hits

Two caps, chosen by line shape (override with flags):
- prose line (no bullet marker): 512 chars / 64 words
  (--max-chars/--max-words).
- bullet line: 256 chars / 32 words
  (--bullet-chars/--bullet-words).

A bullet line matches ^\\s*([-*+]|\\d+\\.)\\s, the shape
check-hard-wrap.py uses, so an indented sub-bullet or an
ordered "1." line takes the bullet cap.

Skipped lines: leading YAML frontmatter, fenced code blocks,
blank lines, table rows, HTML-tag-only lines, link-only lines,
code-span-only lines and record-key lines.

A record-key line is "**Record**: " followed only by
comma-separated code spans. check-metrics-judge-coverage.py
reads it with a single-line regex, so splitting it loses keys.

Counts are measured after stripping "(https://...)" and
"(data:...)" portions and the remaining brackets, so
"[label](url)" measures as "label".

--changed-only scopes violations to the lines
get-changed-lines.py reports as changed against git HEAD.

Exit codes:
  0  clean (no in-scope violations)
  1  in-scope violations found
  2  failure: a usage error, a file that is missing,
     unreadable or not valid UTF-8, --changed-only failing to
     scope a file, or iconv being unavailable
"""

import re
import shutil
import subprocess
import sys
from collections import namedtuple
from pathlib import Path

PROGRAM = Path(sys.argv[0]).name
SCRIPT_DIR = Path(__file__).resolve().parent
CHANGED_LINES_SCRIPT = SCRIPT_DIR / "get-changed-lines.py"

EXIT_CLEAN = 0
EXIT_HITS = 1
EXIT_FAILURE = 2

DEFAULT_PROSE_CHARS = 512
DEFAULT_PROSE_WORDS = 64
DEFAULT_BULLET_CHARS = 256
DEFAULT_BULLET_WORDS = 32

DEFAULT_LIMITS = {
    "--max-chars": DEFAULT_PROSE_CHARS,
    "--max-words": DEFAULT_PROSE_WORDS,
    "--bullet-chars": DEFAULT_BULLET_CHARS,
    "--bullet-words": DEFAULT_BULLET_WORDS,
}

USAGE = (
    f"usage: {PROGRAM} [--max-chars N] [--max-words N] "
    "[--bullet-chars N] [--bullet-words N] [--changed-only] <file>..."
)

Caps = namedtuple("Caps", "prose_chars prose_words bullet_chars bullet_words")
Options = namedtuple("Options", "caps changed_only files")

# The shell tool's POSIX [[:space:]] class; Python's \s also
# matches Unicode spaces the original never counted.
BLANK = r"[ \t\n\v\f\r]"

FRONTMATTER_DELIMITER = re.compile(rf"---{BLANK}*$")
CODE_FENCE = re.compile(rf"{BLANK}*(```|~~~)")
BULLET = re.compile(rf"{BLANK}*([-*+]|[0-9]+\.){BLANK}")
SKIPPED_SHAPES = [
    re.compile(rf"{BLANK}*$"),
    re.compile(rf"{BLANK}*\|"),
    re.compile(rf"{BLANK}*</?[a-zA-Z][^>]*>{BLANK}*$"),
    re.compile(
        rf"{BLANK}*([>*+-]|[0-9]+\.)?{BLANK}*\[[^\]]+\]\([^)]+\){BLANK}*\.?{BLANK}*$"
    ),
    re.compile(rf"{BLANK}*(([-*+]|[0-9]+\.){BLANK}+)?`[^`]+`{BLANK}*$"),
    re.compile(
        rf"{BLANK}*\*\*Record\*\*:{BLANK}+`[^`]+`({BLANK}*,{BLANK}*`[^`]+`)*{BLANK}*$"
    ),
]

URL_PORTION = re.compile(r"\(https?://[^)]*\)")
DATA_URI_PORTION = re.compile(r"[(<]data:[^)>]*[)>]")
BRACKET = re.compile(r"[\[\]]")
WORD = re.compile(r"[^ \t\n]+")


class ExitWith(Exception):
    """A failure that ends the run with one stderr line
    and exit 2."""


def print_help():
    print(f"""{PROGRAM} - flag markdown lines exceeding density caps

Usage:
  {PROGRAM} [--max-chars N] [--max-words N]
    [--bullet-chars N] [--bullet-words N]
    [--changed-only] <file> [<file>...]

stdout: "== <file>" then one <line>:<chars>:<words> per violation
stderr: the reason, on exit 2
exit: 0 clean, 1 in-scope violations found, 2 failure""")


def parse_count(flag, value):
    if value is None or not value.isdigit():
        raise ExitWith(f"{PROGRAM}: {flag} needs a non-negative integer, got {value!r}")
    return int(value)


def parse_args(argv):
    """The Options for argv; raises ExitWith for a usage
    error."""
    limits = dict(DEFAULT_LIMITS)
    changed_only = False
    files = []
    index = 0
    while index < len(argv):
        arg = argv[index]
        index += 1
        if arg == "--":
            files.extend(argv[index:])
            break
        if arg == "--changed-only":
            changed_only = True
        elif arg in limits:
            limits[arg] = parse_count(arg, argv[index] if index < len(argv) else None)
            index += 1
        elif arg.startswith("-"):
            raise ExitWith(f"{PROGRAM}: unknown opt: {arg}")
        else:
            files.append(arg)
    if not files:
        raise ExitWith(USAGE)
    caps = Caps(
        limits["--max-chars"],
        limits["--max-words"],
        limits["--bullet-chars"],
        limits["--bullet-words"],
    )
    return Options(caps, changed_only, files)


def measurable_lines(lines):
    """(line number, text) for every line the caps apply to."""
    in_fence = False
    in_frontmatter = False
    for number, line in enumerate(lines, 1):
        if number == 1 and FRONTMATTER_DELIMITER.match(line):
            in_frontmatter = True
        elif in_frontmatter:
            in_frontmatter = not FRONTMATTER_DELIMITER.match(line)
        elif CODE_FENCE.match(line):
            in_fence = not in_fence
        elif not in_fence and not any(shape.match(line) for shape in SKIPPED_SHAPES):
            yield number, line


def rendered_text(line):
    """The line as a reader sees it: URL and data-URI portions
    and link brackets removed."""
    line = URL_PORTION.sub("", line)
    line = DATA_URI_PORTION.sub("", line)
    return BRACKET.sub("", line)


def governing_caps(line, caps):
    """(max chars, max words) for the line's shape."""
    if BULLET.match(line):
        return caps.bullet_chars, caps.bullet_words
    return caps.prose_chars, caps.prose_words


def density_rows(lines, caps, changed_lines):
    """One "<line>:<chars>:<words>" row per in-scope violation;
    changed_lines is None for a whole-file check."""
    rows = []
    for number, line in measurable_lines(lines):
        max_chars, max_words = governing_caps(line, caps)
        text = rendered_text(line)
        chars = len(text)
        words = len(WORD.findall(text))
        in_scope = changed_lines is None or str(number) in changed_lines
        if (chars > max_chars or words > max_words) and in_scope:
            rows.append(f"{number}:{chars}:{words}")
    return rows


def require_iconv():
    if shutil.which("iconv") is None:
        raise ExitWith(f"{PROGRAM}: iconv is required to check that input is UTF-8")


def read_utf8_lines(path):
    """The file's lines, split on "\\n" only; raises ExitWith
    for an unreadable file or invalid UTF-8."""
    unreadable = ExitWith(f"{PROGRAM}: cannot read {path}: not a readable file")
    if not Path(path).is_file():
        raise unreadable
    try:
        data = Path(path).read_bytes()
    except OSError:
        raise unreadable from None

    # iconv decides validity so every locale gets one verdict.
    check =subprocess.run(
        ["iconv", "-f", "UTF-8", "-t", "UTF-8"],
        input=data,
        capture_output=True,
        check=False,
    )
    if check.returncode != 0:
        raise ExitWith(f"{PROGRAM}: cannot read {path}: not valid UTF-8")
    lines = data.decode("utf-8", errors="surrogateescape").split("\n")
    return lines[:-1] if lines[-1] == "" else lines


def changed_line_numbers(path):
    """The set of changed line numbers (as strings) for path;
    raises ExitWith when get-changed-lines.py fails."""
    try:
        result = subprocess.run(
            [sys.executable, str(CHANGED_LINES_SCRIPT), path],
            capture_output=True,
            text=True,
            check=False,
        )
    except OSError as error:
        raise ExitWith(f"{PROGRAM}: cannot scope {path}: {error}") from None
    if result.returncode != 0:
        reason = result.stderr.rstrip("\n")
        raise ExitWith(f"{PROGRAM}: cannot scope {path}: {reason}")
    return set(result.stdout.split())


def load_inputs(options):
    """(path, lines, changed lines) per file, all read and
    scoped before any is checked, so a bad later file fails
    before any stdout."""
    require_iconv()
    inputs = []
    for path in options.files:
        lines = read_utf8_lines(path)
        changed = changed_line_numbers(path) if options.changed_only else None
        inputs.append((path, lines, changed))
    return inputs


def print_hits(hit_files):
    for position, (path, rows) in enumerate(hit_files):
        if position:
            print()
        print(f"== {path}")
        print("\n".join(rows))


def main(argv):
    if argv == ["--help"]:
        print_help()
        return EXIT_CLEAN
    try:
        options = parse_args(argv)
        inputs = load_inputs(options)
    except ExitWith as failure:
        print(failure, file=sys.stderr)
        return EXIT_FAILURE
    hit_files = []
    for path, lines, changed in inputs:
        rows = density_rows(lines, options.caps, changed)
        if rows:
            hit_files.append((path, rows))
    print_hits(hit_files)
    return EXIT_HITS if hit_files else EXIT_CLEAN


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

#!/usr/bin/env python3
"""fix-density.py - deterministically repair the
mechanically-fixable subset of doc-standards density
violations: gap-missing bullets and over-cap lines with a
safe sentence-boundary split.

Two caps, chosen by line shape, mirroring
check-density.py's own two tiers:
  prose line (no bullet marker):
    512 chars / 64 words (--max-chars/--max-words)
  bullet/sub-bullet/ordered line:
    256 chars / 32 words (--bullet-chars/--bullet-words)
Both halves of a split are emitted as their own rendered
element: a bullet's second half becomes an indented
sub-bullet, a paragraph's becomes a second paragraph
separated by a blank line. Neither may be a bare
continuation line - a continuation joins the first half's
rendered element, so it would shorten the physical line
and turn the check green while leaving the reader exactly
as much to read.

That asymmetry narrows where a paragraph may split. A
bullet splits at any recognized boundary because the
sub-bullet's indent expresses subordination, so a clause
boundary reads correctly under it. A paragraph break
asserts a new thought instead, which only a sentence
boundary ". " delivers - split a paragraph at "; " or
" - " and the second half opens mid-sentence, severing one
sentence into two paragraphs rather than separating two.
So a paragraph whose only boundary is a clause boundary is
left alone and reported.

Three shapes are refused BY DESIGN rather than split, and
reported as residue for a human to resolve - they are NOT
gaps in this script to close:

  - A bullet carrying a counting marker
    ([Instruction]/[Why]/[Example]).
    Every list-bullet in CLAUDE.md and the *-standards
    skills carries one, so the sub-bullet needs a marker
    of its own, and only the author knows whether the
    second half is a second constraint (a sibling
    [Instruction]) or an elaboration (which has no marker
    at all). Guessing is not merely inelegant:
    harness-perf-check/scripts/check.py counts marker totals and
    ratios, so a fabricated marker inflates the counts and
    shifts the CRITICAL ratio the convention exists to
    make measurable.

  - A blockquote line. Its second half would need its own
    "> ", and the blank line a paragraph split relies on
    ends the quote rather than extending it.

  - An ATX heading line. Its second half can be neither a
    heading of its own - that invents a section
    check-sections.py would then assert on - nor a
    paragraph, which severs the heading's own text into
    body prose below it, silently renaming the section.
    Only the author can decide how a heading shortens, so
    the whole line is left for them.

Splitting is conservative: a line is split only at a
recognized boundary (". ", " - ", " -- ", "; ") whose
remainder doesn't already start with a markdown structural
token (a bullet/heading/table/blockquote/ordered-list
marker) - re-marking an already-marked remainder would
double its marker or nest it under the wrong parent - and
whose first half doesn't strand an unclosed "(", "[", or
an odd number of "`" code-span delimiters, which would
break a bracket pair or a code span across the two
resulting lines. When no such boundary exists on a line,
the line is left fully untouched and reported as residue -
never deleted, truncated, or reworded.

Runs check-bullet-gap.py --fix and one split pass to
convergence (a pass that changes nothing), capped at
MAX_ITERATIONS passes per file, so a split that leaves one
half still over cap gets a further pass at splitting that
half again on the next iteration.

Usage:
  fix-density.py [--max-chars N] [--max-words N]
    [--bullet-chars N] [--bullet-words N]
    [--changed-only] <file> [<file>...]

--changed-only relays straight through to both inner
scripts' own --changed-only flag (check-density.py and
check-bullet-gap.py) - it never re-derives changed-vs-HEAD
scoping itself. Each inner call's returncode IS inspected:
0 (clean) and 1 (violations found/handled) are both normal
outcomes, but anything else - e.g. 2, which each inner
script uses for a usage or scoping error, such as a file
outside any git work tree - is a hard failure surfaced as
a RuntimeError naming the file and the inner script, never
silently read back as zero hits.

Exit codes:
  0  fully clean (or fully resolved by fixing)
  1  residue remains - printed as <line>:<chars>:<words>,
     one per line
  2  usage error, an input file is unreadable or not valid
     UTF-8, or an inner script (check-density.py or
     check-bullet-gap.py) itself failed - message names
     the file
"""

import importlib.util
import os
import re
import runpy
import subprocess
import sys
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
from typing import NamedTuple

SCRIPT_DIR = Path(__file__).resolve().parent

# Loaded by path, not imported: python3 -I keeps this
# directory off sys.path. A missing loader exits 2: the hook
# reads exit 1 as findings.
try:
    loader_spec = importlib.util.spec_from_file_location(
        "sibling_module_loader", SCRIPT_DIR / "sibling_module_loader.py"
    )
    if loader_spec is None or loader_spec.loader is None:
        raise ImportError("no loader for sibling_module_loader.py")
    sibling_loader = importlib.util.module_from_spec(loader_spec)
    loader_spec.loader.exec_module(sibling_loader)
    load_sibling_module = sibling_loader.load_sibling_module
except Exception as error:
    print(
        f"fix-density.py: cannot load sibling_module_loader.py "
        f"from {SCRIPT_DIR}: {error}",
        file=sys.stderr,
    )
    sys.exit(2)
BULLET_GAP_SCRIPT = SCRIPT_DIR / "check-bullet-gap.py"
DENSITY_SCRIPT = SCRIPT_DIR / "check-density.py"

# A load failure exits 2: the hook reads exit 1 as findings.
input_readability = load_sibling_module(__file__, "input_readability.py")

PROSE_MAX_CHARS = 512
PROSE_MAX_WORDS = 64
BULLET_MAX_CHARS = 256
BULLET_MAX_WORDS = 32
MAX_ITERATIONS = 10

BOUNDARY = re.compile(r"\. | - | -- |; ")
STRUCTURAL_TOKEN = re.compile(r"^(?:[-*+#|>]|\d+\.)")

# Trailing "[ \t]" mirrors check-density.py's bullet test
# ("^[[:space:]]*([-*+]|[0-9]+\.)[[:space:]]"), which treats a
# tab after the marker as a bullet too, so the fixer and
# checker agree on which lines take the bullet cap.
BULLET_MARKER = re.compile(r"^([ \t]*)([-*+][ \t]|\d+\.[ \t])")
BLOCKQUOTE = re.compile(r"^[ \t]*>")
HEADING = re.compile(r"^[ \t]*#{1,6} ")

# Matched against a bullet's text, past its own marker.
# The leading class absorbs the bold/backtick wrapping
# CLAUDE.md's own counting-conventions section uses, e.g.
# "- **`[Instruction]`** - one directive, ...".
COUNTING_MARKER = re.compile(r"^[*_`]*\[(?:Instruction|Why|Example)\]")
URL = re.compile(r"\(https?://[^)]*\)")
DATA_URI = re.compile(r"[(<]data:[^)>]*[)>]")

DENSITY_HIT = re.compile(r"^(\d+):(\d+):(\d+)$")


def measure(text):
    """Chars and words as check-density.py counts them, after
    the same strips."""
    s = URL.sub("", text)
    s = DATA_URI.sub("", s)
    s = s.replace("[", "").replace("]", "")
    return len(s), len(s.split())


class DensityCaps(NamedTuple):
    prose: tuple[int, int]
    bullet: tuple[int, int]


def is_first_half_balanced(first_half):
    """False when `first_half` would strand an unclosed "(",
    "[", or an odd number of "`" code-span delimiters on this
    line of the split - splitting there would break a bracket
    pair or a code span across the two resulting lines. Checked
    on the raw first half, before measure()'s strips - those
    strips are about display length, not split safety."""
    if first_half.count("(") > first_half.count(")"):
        return False
    if first_half.count("[") > first_half.count("]"):
        return False
    return first_half.count("`") % 2 == 0


def second_half_prefix(line):
    """The prefix `line`'s second half carries so it renders as
    its own element rather than joining the first half's, or
    None when no prefix can make it one without a choice only
    the author can make - see the module docstring for why a
    marker-carrying bullet, a blockquote and a heading are all
    refused rather than guessed at.

    A bullet's second half nests one level under it, aligned
    past the parent's own marker; any other line carries the
    parent's indent alone and relies on split_line's blank line
    to become its own paragraph."""
    if BLOCKQUOTE.match(line) or HEADING.match(line):
        return None
    marker = BULLET_MARKER.match(line)
    if marker:
        if COUNTING_MARKER.match(line[marker.end() :]):
            return None
        return marker.group(1) + " " * len(marker.group(2)) + "- "
    return line[: len(line) - len(line.lstrip(" \t"))]


def safe_splits(line):
    prefix = second_half_prefix(line)
    if prefix is None:
        return
    marker = BULLET_MARKER.match(line)
    marker_end = marker.end() if marker else 0

    for m in BOUNDARY.finditer(line):
        # A paragraph's halves become two paragraphs, and only a
        # sentence boundary yields two well-formed ones - see
        # the module docstring.
        if marker is None and m.group() != ". ":
            continue

        # An ordered-list marker ends in ".
        # ", which is also a boundary - splitting there would
        # strand "1." as a bullet with no content.
        if m.end() <= marker_end:
            continue
        first = line[: m.end()].rstrip()
        remainder = line[m.end() :].lstrip()
        if not remainder or STRUCTURAL_TOKEN.match(remainder):
            continue
        if not is_first_half_balanced(first):
            continue

        yield first, prefix + remainder


def split_score(split, max_chars, max_words):
    first, second = split
    first_chars, first_words = measure(first)
    second_chars, second_words = measure(second)
    exceeds_cap = (
        max(first_chars, second_chars) > max_chars
        or max(first_words, second_words) > max_words
    )
    return exceeds_cap, abs(first_chars - second_chars)


def split_line(line, max_chars, max_words):
    """The lines that replace `line` at its single best safe
    split, or None when no split is safe. A bullet yields two
    lines - the parent and its sub-bullet - while a paragraph
    yields three, the blank line between the halves being what
    makes the second one a paragraph of its own instead of a
    hard wrap of the first."""
    best = min(
        safe_splits(line),
        key=lambda split: split_score(split, max_chars, max_words),
        default=None,
    )
    if best is None:
        return None
    first, second = best
    if BULLET_MARKER.match(line):
        return [first, second]
    return [first, "", second]


def checker_exit_status(script):
    try:
        runpy.run_path(str(script), run_name="__main__")
    except SystemExit as error:
        if error.code is None:
            return 0
        if isinstance(error.code, int):
            return error.code
        print(error.code, file=sys.stderr)
        return 1
    return 0


def run_checker(command, *, script_index):
    script = Path(command[script_index])
    is_shipped_checker = (
        script.parent == SCRIPT_DIR
        and script.name in {"check-density.py", "check-bullet-gap.py"}
        and not script.is_symlink()
    )
    if not is_shipped_checker:
        return subprocess.run(command, capture_output=True, text=True)

    try:
        with script.open("rb") as source:
            python_script = source.readline() == b"#!/usr/bin/env python3\n"
    except OSError:
        python_script = False
    if not python_script or not os.access(script, os.X_OK):
        return subprocess.run(command, capture_output=True, text=True)

    original_argv = sys.argv
    try:
        sys.argv = command[script_index:]
        with redirect_stdout(StringIO()) as stdout, redirect_stderr(StringIO()) as stderr:
            status = checker_exit_status(script)
        return subprocess.CompletedProcess(
            command, status, stdout.getvalue(), stderr.getvalue()
        )
    finally:
        sys.argv = original_argv


def get_density_hits(path, caps, changed_only):
    """Parse check-density.py's <line>:<chars>:<words> rows
    for one file.

    Raises RuntimeError, naming `path`, when check-density.py
    itself exits outside {0, 1} - e.g. 2, a usage or
    --changed-only scoping error (a file outside any git work
    tree) - rather than reading that failure back as zero hits,
    a false "fully clean" result."""
    args = [
        str(DENSITY_SCRIPT),
        "--max-chars",
        str(caps.prose[0]),
        "--max-words",
        str(caps.prose[1]),
        "--bullet-chars",
        str(caps.bullet[0]),
        "--bullet-words",
        str(caps.bullet[1]),
    ]
    if changed_only:
        args.append("--changed-only")
    args.append(str(path))
    result = run_checker(args, script_index=0)
    if result.returncode not in (0, 1):
        raise RuntimeError(
            f"fix-density.py: check-density.py failed for {path}: "
            f"{result.stderr.strip()}"
        )
    hits = []
    for row in result.stdout.splitlines():
        m = DENSITY_HIT.match(row)
        if m:
            hits.append((int(m.group(1)), int(m.group(2)), int(m.group(3))))
    return hits


def split_pass(path, caps, changed_only):
    """One bottom-to-top split pass over the file's current
    density hits.

    Bottom-to-top means an earlier (higher-line-number)
    insertion never shifts the still-queued line numbers of
    hits below it - the same guarantee check-bullet-gap.py's
    fix() relies on - so a single pass over one
    density-check's hit list is always enough per pass.
    """
    hits = get_density_hits(path, caps, changed_only)
    if not hits:
        return []

    with open(path, encoding="utf-8") as fh:
        raw = fh.read()
    trailing_newline = raw.endswith("\n")
    lines = raw.splitlines()

    changed = False
    residue = []
    for line_no, chars, words in sorted(hits, reverse=True):
        line = lines[line_no - 1]
        max_chars, max_words = caps.bullet if BULLET_MARKER.match(line) else caps.prose
        replacement = split_line(line, max_chars, max_words)
        if replacement is None:
            residue.append((line_no, chars, words))
            continue
        lines[line_no - 1 : line_no] = replacement
        changed = True

    if changed:
        with open(path, "w", encoding="utf-8") as fh:
            fh.write("\n".join(lines) + ("\n" if trailing_newline else ""))

    return residue


def converge(path, caps, changed_only):
    """Alternate bullet-gap --fix and a split pass until a pass
    changes nothing, capped at MAX_ITERATIONS - see the module
    docstring for why a single split pass isn't always enough
    (a freshly split half can still be over cap and need its
    own further split on the next pass).

    check-bullet-gap.py has no bullet/prose distinction of its
    own - it only ever measures bullets - so it gets the bullet
    cap pair as its own --max-chars/--max-words, never the prose
    pair.

    changed_only is re-relayed to both inner scripts on every
    iteration, not just the first - get-changed-lines.py
    recomputes its changed-vs-HEAD scope fresh per invocation
    (see check-density.py's own docs), so a freshly split half
    only enters scope once this pass re-asks it."""
    with open(path, encoding="utf-8") as fh:
        previous_content = fh.read()

    bullet_gap_args = [
        sys.executable,
        str(BULLET_GAP_SCRIPT),
        "--fix",
        "--max-chars",
        str(caps.bullet[0]),
        "--max-words",
        str(caps.bullet[1]),
    ]
    if changed_only:
        bullet_gap_args.append("--changed-only")
    bullet_gap_args.append(str(path))

    residue = []
    for _ in range(MAX_ITERATIONS):
        bullet_gap_result = run_checker(bullet_gap_args, script_index=1)
        if bullet_gap_result.returncode not in (0, 1):
            raise RuntimeError(
                f"fix-density.py: check-bullet-gap.py --fix failed for "
                f"{path}: {bullet_gap_result.stderr.strip()}"
            )
        residue = split_pass(path, caps, changed_only)

        with open(path, encoding="utf-8") as fh:
            current_content = fh.read()
        if current_content == previous_content:
            return residue
        previous_content = current_content

    print(
        f"fix-density.py: did not converge on {path} after {MAX_ITERATIONS} iterations",
        file=sys.stderr,
    )
    return residue


class OptionError(Exception):
    pass


def parse_options(argv):
    values = {
        "--max-chars": PROSE_MAX_CHARS,
        "--max-words": PROSE_MAX_WORDS,
        "--bullet-chars": BULLET_MAX_CHARS,
        "--bullet-words": BULLET_MAX_WORDS,
    }
    changed_only = False
    files = []

    i = 0
    while i < len(argv):
        arg = argv[i]
        if arg in values:
            values[arg] = int(argv[i + 1])
            i += 2
        elif arg == "--changed-only":
            changed_only = True
            i += 1
        elif arg == "--":
            files.extend(argv[i + 1 :])
            break
        elif arg.startswith("-"):
            raise OptionError(f"fix-density.py: unknown opt: {arg}")
        else:
            files.append(arg)
            i += 1

    if not files:
        raise OptionError(
            "usage: fix-density.py [--max-chars N] [--max-words N] "
            "[--bullet-chars N] [--bullet-words N] [--changed-only] <file>..."
        )
    caps = DensityCaps(
        (values["--max-chars"], values["--max-words"]),
        (values["--bullet-chars"], values["--bullet-words"]),
    )
    return caps, changed_only, files


def main(argv):
    try:
        caps, changed_only, files = parse_options(argv)
    except OptionError as err:
        print(err, file=sys.stderr)
        return 2

    unreadable = input_readability.first_unreadable_input("fix-density.py", files)
    if unreadable:
        print(unreadable, file=sys.stderr)
        return 2

    # Every scope is resolved before any file is rewritten, so
    # a later file with no scope leaves earlier ones unchanged.
    if changed_only:
        try:
            for path in files:
                get_density_hits(path, caps, changed_only)
        except RuntimeError as err:
            print(str(err), file=sys.stderr)
            return 2

    return fix_files(files, caps, changed_only)


def fix_files(files, caps, changed_only):
    total_residue = 0
    for path in files:
        try:
            residue = converge(path, caps, changed_only)
        except (OSError, UnicodeDecodeError) as err:
            message = input_readability.cannot_read_message(
                "fix-density.py", path, err
            )
            print(message, file=sys.stderr)
            return 2
        except RuntimeError as err:
            print(str(err), file=sys.stderr)
            return 2

        if residue:
            print(f"== {path}")
            for line_no, chars, words in sorted(residue):
                print(f"{line_no}:{chars}:{words}")
        total_residue += len(residue)

    return 1 if total_residue else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

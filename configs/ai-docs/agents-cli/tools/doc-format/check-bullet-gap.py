#!/usr/bin/env python3
"""check-bullet-gap.py - flag bullets missing the doc-standards
blank-line gap.

Rule: "Separate any bullet that has a sub-bullet
or exceeds 80% of the density cap from the next bullet with a
blank line."

Both triggers reduce to one shape - a bullet that ends a GROUP
sits flush against the bullet starting the next group:

  sub-bullet   the line is a bullet DEEPER than the bullet on
               the next line, i.e. a nested block ending flush
               against its parent's sibling.
  over-80pct   the line is a bullet over 80% of the bullet
               density cap (205 chars / 26 words) and the next
               line is a bullet at the SAME or a SHALLOWER
               indent.

A bullet followed by its own DEEPER child never fires: the [Why]
behind the rule asks for a stopping point "between groups", and
a parent plus its sub-bullets is one group. The literal reading
would flag every [Instruction]/[Why] pair, which is the house
style, not a defect.

Two consecutive task-list items (`- [ ]`, `- [x]`, `- [X]`, any
nesting) never fire either: team PR templates ship flush
checklists that every PR body copies verbatim. A task item next
to a plain bullet keeps the rule.

Density is measured exactly as check-density.py measures it -
URLs, data URIs, and [] brackets stripped first - so the two
scripts never disagree about how long a line is.

AI-consumed output (compact, parseable - mirrors
check-density.py):
  == <filename>                 header, per file with hits
  <line>:sub-bullet             one per violation
  <line>:over-80pct:<N>c/<N>w

The fix is the same for every hit: insert a blank line AFTER the
reported line. --fix applies it directly, bottom-to-top (highest
line number first) so one pass repairs every hit without a hit's
own insertion shifting the line numbers of hits still queued
above it.

--changed-only scopes both modes to the lines
get-changed-lines.py reports as changed vs HEAD for that file. A
hit whose reported line isn't in that set is entirely invisible
- not printed, not counted toward the exit code, and not
inserted-into by --fix - so a caller looping "until exit 0"
never spins on a pre-existing violation outside its own edits.
Scope is recomputed fresh on every call (no caching), and an
untracked file's whole content already counts as changed, so
--changed-only there matches a full scan.

Usage:
  check-bullet-gap.py [--fix] [--changed-only] [--max-chars N]
      [--max-words N] <file> [<file>...]

Exit codes:
  0  clean
  1  violations found (or, with --fix, violations remained after
     fixing)
  2  usage error, get-changed-lines.py itself failed (not a git
     work tree, missing file), or an input file is unreadable or
     not valid UTF-8
"""

import importlib.util
import re
import sys
from pathlib import Path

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
        f"check-bullet-gap.py: cannot load sibling_module_loader.py "
        f"from {SCRIPT_DIR}: {error}",
        file=sys.stderr,
    )
    sys.exit(2)

# A load failure exits 2: the hook reads exit 1 as findings.
input_readability = load_sibling_module(__file__, "input_readability.py")
get_changed_lines = load_sibling_module(__file__, "get-changed-lines.py")

# Defaults mirror check-density.py's bullet cap only (not the
# prose cap);
# this script gates at 80% of it since it only ever measures
# bullets.
MAX_CHARS = 256
MAX_WORDS = 32
GAP_RATIO = 0.8

BULLET = re.compile(r"^(\s*)([-*+]|\d+\.)\s")
TASK_ITEM = re.compile(r"^\s*([-*+]|\d+\.)\s+\[[ xX]\]\s")
FENCE = re.compile(r"^\s*(```|~~~)")
FRONTMATTER = re.compile(r"^---\s*$")
URL = re.compile(r"\(https?://[^)]*\)")
DATA_URI = re.compile(r"[(<]data:[^)>]*[)>]")


def indent_of(line):
    """Indent width of a bullet line, or None when the line is
    not a bullet."""
    m = BULLET.match(line)
    return len(m.group(1)) if m else None


def measure(line):
    """Chars and words as check-density.py counts them, after
    the same strips."""
    s = URL.sub("", line)
    s = DATA_URI.sub("", s)
    s = s.replace("[", "").replace("]", "")
    return len(s), len(s.split())


def classify_lines(lines):
    """One kind per line: "frontmatter", "fence" (a ``` or ~~~
    delimiter), "code" (inside a fence) or "text" - the only
    kind a list rule may read.

    Shared with check-bullet-structure.py, so both checkers
    agree on which lines are markdown and which are code or
    metadata."""
    kinds = []
    in_fence = False
    in_frontmatter = bool(lines) and bool(FRONTMATTER.match(lines[0]))

    for i, line in enumerate(lines):
        if in_frontmatter:
            # The opening --- is line 0, so only a LATER ---
            # closes the block.
            if i > 0 and FRONTMATTER.match(line):
                in_frontmatter = False
            kinds.append("frontmatter")
        elif FENCE.match(line):
            in_fence = not in_fence
            kinds.append("fence")
        else:
            kinds.append("code" if in_fence else "text")

    return kinds


def gap_reason(current, following, gap_chars, gap_words):
    current_indent = indent_of(current)
    following_indent = indent_of(following)
    if current_indent is None or following_indent is None:
        return None

    # Why: team PR templates ship flush checklists that
    # PR bodies must copy verbatim.
    if TASK_ITEM.match(current) and TASK_ITEM.match(following):
        return None

    if current_indent > following_indent:
        return "sub-bullet"

    # A DEEPER next bullet is this bullet's own child - same
    # group, no gap.
    if current_indent < following_indent:
        return None

    chars, words = measure(current)
    if chars > gap_chars or words > gap_words:
        return f"over-80pct:{chars}c/{words}w"
    return None


def find_hits(lines, max_chars, max_words):
    """Bullet-gap hits in an already-split line list - the
    shared scan both check() and fix() run, so fixing can never
    drift from checking."""
    gap_chars = max_chars * GAP_RATIO
    gap_words = max_words * GAP_RATIO
    hits = []
    kinds = classify_lines(lines)
    for i in range(len(lines) - 1):
        if kinds[i] != "text":
            continue
        reason = gap_reason(lines[i], lines[i + 1], gap_chars, gap_words)
        if reason is not None:
            hits.append((i + 1, reason))
    return hits


def get_changed_line_set(path, scope=None):
    """Line numbers `path` changed vs HEAD, per
    get-changed-lines.py's own contract: every line for an
    untracked file, only `git diff -U0 HEAD`'s added lines for a
    tracked and modified one, empty for a tracked and unmodified
    one.

    Called fresh on every invocation - no caching - so a caller
    re-running --fix in a convergence loop always scopes against
    the file's current diff, not a stale one from an earlier
    pass.

    Raises RuntimeError, naming `path`, when
    get-changed-lines.py cannot scope the file (not a git work
    tree, missing file) - the caller must treat that as a hard
    failure, never as "clean" or "whole file in scope"."""
    try:
        return get_changed_lines.read_only_changed_lines(str(path), scope)
    except get_changed_lines.ChangedLinesError as error:
        raise RuntimeError(f"get-changed-lines.py failed for {path}: {error}") from error


def in_scope_hits(hits, path, changed_only, scope=None):
    """`hits` filtered to get-changed-lines.py's changed-line
    set for `path`, or `hits` unchanged when --changed-only
    wasn't requested."""
    if not changed_only:
        return hits
    changed = get_changed_line_set(path, scope)
    return [hit for hit in hits if hit[0] in changed]


def check(path, max_chars, max_words, changed_only):
    with open(path, encoding="utf-8") as fh:
        lines = fh.read().splitlines()

    hits = in_scope_hits(find_hits(lines, max_chars, max_words), path, changed_only, globals().get("changed_line_scope"))

    if hits:
        print(f"== {path}")
        for line_no, detail in hits:
            print(f"{line_no}:{detail}")

    return len(hits)


def fix(path, max_chars, max_words, changed_only):
    """Insert a blank line after every in-scope hit,
    bottom-to-top in one pass.

    Bottom-to-top means an earlier (higher-line-number)
    insertion never shifts the still-queued line numbers of
    hits below it, so a single pass over the original hit list
    is always enough - no re-scan loop needed between
    insertions. An out-of-scope hit is never inserted-into at
    all, so it survives untouched for a later, in-scope pass.
    """
    with open(path, encoding="utf-8") as fh:
        raw = fh.read()
    trailing_newline = raw.endswith("\n")
    lines = raw.splitlines()

    hits = in_scope_hits(find_hits(lines, max_chars, max_words), path, changed_only)
    if not hits:
        return 0

    for line_no, _ in sorted(hits, reverse=True):
        lines.insert(line_no, "")

    with open(path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + ("\n" if trailing_newline else ""))

    # Defensive re-check: the insertion above is designed to
    # always resolve every in-scope hit in one pass (see the
    # docstring), so this should stay 0.
    #
    # A real remainder here is a correctness bug worth
    # surfacing loudly rather than reporting a false "clean".
    #
    # Scope is recomputed against the file just written, per
    # get_changed_line_set's own fresh-per-call contract.
    remaining = find_hits(lines, max_chars, max_words)
    return len(in_scope_hits(remaining, path, changed_only))


class OptionError(Exception):
    pass


def parse_options(argv):
    max_chars, max_words = MAX_CHARS, MAX_WORDS
    fix_mode = False
    changed_only = False
    files = []

    i = 0
    while i < len(argv):
        arg = argv[i]
        if arg == "--max-chars":
            max_chars = int(argv[i + 1])
            i += 2
        elif arg == "--max-words":
            max_words = int(argv[i + 1])
            i += 2
        elif arg == "--fix":
            fix_mode = True
            i += 1
        elif arg == "--changed-only":
            changed_only = True
            i += 1
        elif arg == "--":
            files.extend(argv[i + 1:])
            break
        elif arg.startswith("-"):
            raise OptionError(f"check-bullet-gap.py: unknown opt: {arg}")
        else:
            files.append(arg)
            i += 1

    if not files:
        raise OptionError(
            "usage: check-bullet-gap.py [--fix] [--changed-only] "
            "[--max-chars N] [--max-words N] <file>..."
        )
    return max_chars, max_words, fix_mode, changed_only, files


def main(argv):
    try:
        max_chars, max_words, fix_mode, changed_only, files = parse_options(argv)
    except OptionError as err:
        print(err, file=sys.stderr)
        return 2

    unreadable = input_readability.first_unreadable_input("check-bullet-gap.py", files)
    if unreadable:
        print(unreadable, file=sys.stderr)
        return 2

    # Every input's scope is resolved before any is reported or
    # fixed, so a later file with no scope exits 2 first.
    if changed_only and len(files) > 1:
        try:
            for path in files:
                get_changed_line_set(path)
        except RuntimeError as err:
            print(f"check-bullet-gap.py: {err}", file=sys.stderr)
            return 2

    operation = fix if fix_mode else check
    return run_on_files(operation, files, max_chars, max_words, changed_only)


def run_on_files(operation, files, max_chars, max_words, changed_only):
    total = 0
    for path in files:
        try:
            total += operation(path, max_chars, max_words, changed_only)
        except (OSError, UnicodeDecodeError) as err:
            message = input_readability.cannot_read_message(
                "check-bullet-gap.py", path, err
            )
            print(message, file=sys.stderr)
            return 2
        except RuntimeError as err:
            print(f"check-bullet-gap.py: {err}", file=sys.stderr)
            return 2

    return 1 if total else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

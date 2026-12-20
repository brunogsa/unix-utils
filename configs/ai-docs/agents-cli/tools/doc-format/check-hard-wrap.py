#!/usr/bin/env python3
"""check-hard-wrap.py - flag prose paragraphs hard-wrapped
across physical lines.

Rule (doc-standards, "Density"): "In standalone markdown docs,
keep each prose paragraph on a single physical line - never
hard-wrap mid-paragraph; rely on the editor's soft-wrap."

Nothing else enforced this. check-density.py only flags lines
OVER the cap, so hard-wrapping is not merely unchecked - it
actively DEFEATS that check: a 60-word paragraph broken into
three 20-word lines passes every line while costing the reader
the same 60 words.

DETECTION ONLY - do not add a --fix pass.

check-bullet-gap.py has one, so the absence here reads like an
omission. It is not. The mechanical fix for a hard wrap is
joining the lines, and a naive join can produce a line over
check-density.py's cap: several short wrapped lines concatenate
into one long paragraph line with no regard for where the cap
falls.

A --fix whose output fails a sibling checker is a broken tool.
The rule's own remedy is "over the cap, split on a sentence
boundary - never drop info to fit", and choosing that boundary
is an authorial decision, not a transform. So unwrapping is
join-THEN-split, and it has to satisfy both checkers at once.

AI-consumed output (compact, parseable - mirrors
check-density.py):
  == <filename>          header, printed once per file that has
                         hits
  <line>:continues-prose    the line continues a prose line
                            above it
  <line>:continues-bullet   the line continues a bullet above
                            it

Both reasons are violations. They are counted separately so the
unwrap diff stays auditable, not because one is tolerated.

Usage:
  check-hard-wrap.py [--changed-only] <file> [<file>...]
  check-hard-wrap.py --against <original> <revised>

--against checks new continuations compared with an explicit
original, such as a PR description fetched from GitHub.

--changed-only scopes every reported hit to the lines
get-changed-lines.py reports as changed vs HEAD for that same
file, so a fixer's convergence loop never re-reports a
violation that predates the session's own edits. The scope
check is the CONTINUATION line's own number (the line already
printed), never the line it continues - see find_hits()'s
docstring.

Exit codes:
  0  clean
  1  violations found
  2  usage error, (with --changed-only) get-changed-lines.py
     failed, or an input file is unreadable or not valid UTF-8
"""

import importlib.util
from difflib import SequenceMatcher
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
        f"check-hard-wrap.py: cannot load sibling_module_loader.py "
        f"from {SCRIPT_DIR}: {error}",
        file=sys.stderr,
    )
    sys.exit(2)

# A load failure exits 2: the hook reads exit 1 as findings.
input_readability = load_sibling_module(__file__, "input_readability.py")
get_changed_lines = load_sibling_module(__file__, "get-changed-lines.py")
toggle_fence = load_sibling_module(
    __file__, "../../scripts/parse-fences.py"
).toggle_fence

BULLET = re.compile(r"^(\s*)([-*+]|\d+\.)\s")
FENCE = re.compile(r"^\s*(```|~~~)")
FRONTMATTER = re.compile(r"^---\s*$")
TABLE_ROW = re.compile(r"^\s*\|")
BLOCKQUOTE = re.compile(r"^\s*>")
SETEXT_UNDERLINE = re.compile(r"^\s*(=+|-+)\s*$")
ATX_HEADING = re.compile(r"^\s*#")
HORIZONTAL_RULE = re.compile(r"^\s*(\*{3,}|-{3,}|_{3,})\s*$")
LINK_REF_DEF = re.compile(r"^\s*\[[^\]]+\]:\s")
HTML_TAG_ONLY = re.compile(r"^\s*</?[a-zA-Z][^>]*>\s*$")
LINK_ONLY = re.compile(r"^\s*([>*+-]|\d+\.)?\s*\[[^\]]+\]\([^)]+\)\s*\.?\s*$")

# Markdown's second code form: four columns of indent past
# wherever a paragraph could otherwise start.
# A tab counts as one such indent, so every indent here is
# measured in tab-expanded columns.
INDENTED_CODE_INDENT = 4
TAB_WIDTH = 4


def indent_columns(line):
    """The line's leading indent, in columns, with tabs
    expanded."""
    expanded = line.expandtabs(TAB_WIDTH)
    return len(expanded) - len(expanded.lstrip())


def bullet_content_column(line):
    """The column a bullet's own text starts at, or None for a
    non-bullet.

    Content indented past that column belongs to the item,
    which is why it is also where a code block nested inside
    the item has to start.
    """
    match = BULLET.match(line.expandtabs(TAB_WIDTH))
    return len(match.group(0)) if match else None


def is_setext_underline(line, previous):
    """True when `line` underlines `previous` into a setext
    heading.

    Context-dependent, so it cannot join the classifier above:
    the very same `-----` is a heading underline after a title
    and a horizontal rule after a blank line. Getting this
    wrong is destructive rather than merely noisy - the report
    says "joinable", and joining an underline into its title
    silently deletes the heading.
    """
    return bool(SETEXT_UNDERLINE.match(line)) and bool(previous.strip())


def is_continuable_prose(line):
    """True when this line is body prose a paragraph could be
    wrapped across.

    Judges a line on its own markers alone. For those it is the
    inverse of check-density.py's skip-set: a line that script
    declines to MEASURE is a line this script must decline to
    JOIN.

    Block context is find_hits()'s job, and there the two
    checkers diverge deliberately. check-density.py skips only
    frontmatter and fenced code, so an INDENTED code block is
    prose to it and unjoinable here.

    That divergence is safe because density only flags prose
    lines OVER a 512-char cap, which indented code lines do not
    reach - the blind spot is inert on density's side, while
    joining an indented block here destroys the code.
    """
    if not line.strip():
        return False
    if FENCE.match(line):
        return False

    # Each of these carries its own per-line marker, so
    # consecutive ones are structure the author wrote
    # deliberately, not an unmarked wrap.
    if TABLE_ROW.match(line):
        return False
    if BLOCKQUOTE.match(line):
        return False
    if ATX_HEADING.match(line):
        return False
    if HORIZONTAL_RULE.match(line):
        return False
    if LINK_REF_DEF.match(line):
        return False
    if HTML_TAG_ONLY.match(line):
        return False
    if LINK_ONLY.match(line):
        return False
    return True


def lines_outside_frontmatter_and_fences(lines):
    fence = (False, "", 0)

    # Frontmatter only exists as a leading block, so the opening
    # --- must be line 0; a bare --- anywhere else is a
    # horizontal rule, not a delimiter.
    in_frontmatter = bool(lines) and bool(FRONTMATTER.match(lines[0]))

    for i, line in enumerate(lines):
        if in_frontmatter:
            if i > 0 and FRONTMATTER.match(line):
                in_frontmatter = False
            continue

        if FENCE.match(line):
            fence = toggle_fence(line.lstrip(), *fence)
            continue
        if not fence[0]:
            yield i, line


def inside_indented_code(line, previous, indent, code_column, was_in_code):
    # Only a non-blank line can dedent out of an indented code
    # block.
    if not line.strip():
        return was_in_code
    if indent < code_column:
        return False

    # An indent directly under prose is a lazy continuation.
    return was_in_code or not previous.strip()


def update_list_column(line, indent, list_content_column):
    if not line.strip():
        return list_content_column
    bullet_column = bullet_content_column(line)
    if bullet_column is not None:
        return bullet_column
    return min(list_content_column, indent)


def continuation_reason(line, previous):
    if BULLET.match(line) or not is_continuable_prose(line):
        return None
    if is_setext_underline(line, previous):
        return None

    # Explicit Markdown hard breaks are visible in the render.
    if previous.endswith(("  ", "\\")):
        return None
    if BULLET.match(previous):
        return "continues-bullet"
    if is_continuable_prose(previous):
        return "continues-prose"
    return None


def find_hits(lines):
    """(line_number, reason) for every line continuing the line
    above it."""
    hits = []
    in_indented_code = False
    list_content_column = 0
    previous_index = -1

    for i, line in lines_outside_frontmatter_and_fences(lines):
        follows_previous_line = i == previous_index + 1
        previous = lines[previous_index] if follows_previous_line and i else ""
        previous_index = i
        indent = indent_columns(line)
        was_in_code = follows_previous_line and in_indented_code
        in_indented_code = inside_indented_code(
            line, previous, indent, list_content_column + INDENTED_CODE_INDENT, was_in_code
        )
        if in_indented_code:
            continue

        list_content_column = update_list_column(line, indent, list_content_column)

        # Dedenting from a code block opens a new block.
        if not i or was_in_code:
            continue
        reason = continuation_reason(line, previous)
        if reason is not None:
            hits.append((i + 1, reason))

    return hits


class ChangedLinesError(Exception):
    """get-changed-lines.py failed to determine scope for one
    file."""


def get_changed_line_numbers(path):
    """The set of line numbers get-changed-lines.py reports as
    changed for `path` vs HEAD. Never reimplements its git
    logic - calls the one shared helper every doc-standards
    checker's --changed-only scopes itself against, so they can
    never disagree on what "changed" means. Raises
    ChangedLinesError on a failure rather than treating it as
    clean or as whole-file-in-scope."""
    try:
        return get_changed_lines.read_only_changed_lines(str(path), globals().get("changed_line_scope"))
    except get_changed_lines.ChangedLinesError as error:
        raise ChangedLinesError(path) from error


def find_new_hits(original, revised):
    original_hits = dict(find_hits(original))
    inherited = set()
    matcher = SequenceMatcher(None, original, revised, autojunk=False)
    for before, after, length in matcher.get_matching_blocks():
        inherited.update(
            (after + offset + 1, original_hits[before + offset + 1])
            for offset in range(1, length)
            if before + offset + 1 in original_hits
        )
    return [hit for hit in find_hits(revised) if hit not in inherited]


def check(path, changed_only=False, original=None):
    with open(path, encoding="utf-8") as fh:
        lines = fh.read().splitlines()

    hits = find_hits(lines) if original is None else find_new_hits(original, lines)

    if changed_only:
        changed = get_changed_line_numbers(path)
        hits = [(line_no, reason) for line_no, reason in hits if line_no in changed]

    if hits:
        print(f"== {path}")
        for line_no, reason in hits:
            print(f"{line_no}:{reason}")

    return len(hits)


def main(argv):
    if argv[:1] == ["--against"]:
        return check_against(argv[1:])

    files = []
    changed_only = False

    i = 0
    while i < len(argv):
        arg = argv[i]
        if arg == "--":
            files.extend(argv[i + 1:])
            break
        if arg == "--changed-only":
            changed_only = True
            i += 1
            continue
        if arg.startswith("-"):
            print(f"check-hard-wrap.py: unknown opt: {arg}", file=sys.stderr)
            return 2
        files.append(arg)
        i += 1

    if not files:
        print(
            "usage: check-hard-wrap.py [--changed-only] <file> [<file>...]",
            file=sys.stderr,
        )
        return 2

    unreadable = input_readability.first_unreadable_input("check-hard-wrap.py", files)
    if unreadable:
        print(unreadable, file=sys.stderr)
        return 2

    return check_files(files, changed_only)


def check_files(files, changed_only):
    # Every input's scope is resolved before any is reported, so
    # a later file with no scope exits 2 first.
    if changed_only and len(files) > 1:
        try:
            for path in files:
                get_changed_line_numbers(path)
        except ChangedLinesError as err:
            print(f"check-hard-wrap.py: get-changed-lines.py failed for {err}", file=sys.stderr)
            return 2

    total = 0
    for path in files:
        try:
            total += check(path, changed_only)
        except (OSError, UnicodeDecodeError) as err:
            message = input_readability.cannot_read_message(
                "check-hard-wrap.py", path, err
            )
            print(message, file=sys.stderr)
            return 2
        except ChangedLinesError as err:
            print(f"check-hard-wrap.py: get-changed-lines.py failed for {err}", file=sys.stderr)
            return 2

    return 1 if total else 0


def check_against(files):
    if len(files) != 2:
        print("usage: check-hard-wrap.py --against <original> <revised>", file=sys.stderr)
        return 2
    unreadable = input_readability.first_unreadable_input("check-hard-wrap.py", files)
    if unreadable:
        print(unreadable, file=sys.stderr)
        return 2
    original, revised = files
    try:
        original_lines = Path(original).read_text(encoding="utf-8").splitlines()
        return 1 if check(revised, original=original_lines) else 0
    except (OSError, UnicodeDecodeError) as err:
        print(f"check-hard-wrap.py: {err}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

#!/usr/bin/env python3
"""check-rule-citations.py - flag cross-file rule citations
that don't resolve.

These docs deliberately don't restate rules; each one points
at whichever file authors the rule ("the rule is canonical;
do not restate it here"). That only holds if the pointer
resolves. When it names the wrong file the reader follows
it, finds nothing, and re-derives the rule locally -
recreating exactly the duplication the pointer exists to
prevent. A wrong pointer is worse than none, because it
looks satisfied.

Four citation forms are recognised, three of them quoting
the rule by name:

  A  the "Context section" rule in writing-style.md
  B  writing-style.md's "Bullets"
  D  SKILL.md "JSON snippets" rule
  C  pr-page-budget.md's altitude rule
     <- descriptive slug, not a name

A/B/D are checked STRICTLY: every significant word of the
quoted name must appear in one bold span
(`- **Bullets** -- ...`) or heading (`## the one-page
goal`) of the cited file - the two forms a rule is authored
in. Word-set containment rather than substring, because a
correct citation may compress the authored name: "Section
names in the PR's primary language" is authored as
**Section names AND body prose in the PR's primary
language**.

C is checked WEAKLY - its words need only appear somewhere
in the cited file. The slug is a paraphrase, so there is no
name to match; absent words still prove the citation wrong,
present ones prove nothing. This one-sided check is
deliberate: restricting C to bold spans would flag correct
citations of CLAUDE.md, whose rules are often not bolded,
and a check that cries wolf gets ignored.

C gets one extra hop. When the cited file does mention the
slug, but every line mentioning it also names ANOTHER .md,
that file is a signpost rather than the author and the
citation should have named whatever it points at. A slug
the cited file authors as a bold span or heading is its own,
however many example files those lines link out to.

A cited filename that doesn't resolve is SKIPPED, not
reported - example content legitimately names files from
other projects, and there is nothing to verify.

AI-consumed output (compact, parseable - mirrors
check-density.py):
  == <filename>
     header, per file with hits
  <line>:unresolved-rule:<file>:"<name>"
     quoted name is authored nowhere in <file>
  <line>:unknown-topic:<file>:<slug>
     slug's words appear nowhere in <file>
  <line>:forwarded:<file>:<other>
     <file> only forwards the slug to <other>

The fix is the same for every hit: retarget the citation at
the file that really authors the rule, or - if the rule is
stated in more than one place - delete the extra homes so
there is one owner to cite.

--changed-only scopes every reported row to lines the
current git session changed vs HEAD, via the shared
get-changed-lines.py helper (never reimplemented here).
Every row is single-line-anchored to the line carrying the
citation pointer, so a row is in scope iff that line number
is in the get-changed-lines set; an out-of-scope hit is
entirely invisible, not merely deprioritized.
Scope is recomputed fresh per file, per invocation - never
cached.

Usage:
  check-rule-citations.py [--changed-only] <file> [<file>...]
  find ~/.claude/skills \\( -name '*.md' -o -name '*.sh' \\
    -o -name '*.py' \\) \\
    -print0 | xargs -0 check-rule-citations.py

Exit codes:
  0  clean
  1  citations found that don't resolve
  2  usage error, get-changed-lines.py could not determine
     changed lines, or an input file is unreadable or not
     valid UTF-8
"""

import importlib.util
import re
import sys
from functools import lru_cache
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
        f"check-rule-citations.py: cannot load sibling_module_loader.py "
        f"from {SCRIPT_DIR}: {error}",
        file=sys.stderr,
    )
    sys.exit(2)

# A load failure exits 2: the hook reads exit 1 as findings.
input_readability = load_sibling_module(__file__, "input_readability.py")
get_changed_lines = load_sibling_module(__file__, "get-changed-lines.py")

FENCE = re.compile(r"^\s*(```|~~~)")
FRONTMATTER = re.compile(r"^---\s*$")

MD_FILE = r"[A-Za-z0-9_./-]+\.md"
QUOTED = r'"([^"]{3,80})"'
APOS = r"['’]s"
RULE_NOUN = r"(?:rule|section|invariant|convention|goal|order|budget)"

# A: the "X" rule in Y.md  ->  (name, file)
FORM_QUOTED_IN_FILE = re.compile(rf"{QUOTED}\s+{RULE_NOUN}s?\s+in\s+({MD_FILE})")

# B: Y.md's "X"  ->  (file, name)
FORM_FILE_OWNS_QUOTED = re.compile(rf"({MD_FILE}){APOS}\s+{QUOTED}")

# D: Y.md "X"  ->  (file, name)
FORM_FILE_THEN_QUOTED = re.compile(rf"({MD_FILE})\s+{QUOTED}")

# C: Y.md's altitude rule -> (file, slug).
# The noun rides along in the slug: "one-page goal" identifies a
# topic where the bare adjective "one-page" doesn't.
FORM_FILE_OWNS_SLUG = re.compile(
    rf"({MD_FILE}){APOS}\s+([a-z][a-z' ’-]{{2,40}}?\s+{RULE_NOUN})\b"
)

BOLD_SPAN = re.compile(r"\*\*(.+?)\*\*")
HEADING = re.compile(r"^#+\s+(.*)$")

# Words carrying no identifying signal; dropped before comparing
# a cited name to an authored one, so a citation may compress or
# expand the connective tissue.
#
# "rule" is here because it names the act of citing, not the
# thing cited - unlike "goal", "invariant", or "budget", which
# do narrow which rule is meant.
STOPWORDS = {
    "the", "and", "for", "its", "it", "in", "on", "of", "to", "or", "is", "as",
    "at", "by", "with", "from", "that", "this", "not", "never", "only", "per",
    "a", "an", "be", "are", "but", "into", "over", "own", "all", "any", "one",
    "rule", "rules",
}


def significant_words(phrase):
    """Identifying words of a rule name - lowercased, stripped
    of punctuation.
    """
    raw = re.split(r"[^A-Za-z0-9]+", phrase.lower())
    return {word for word in raw if len(word) >= 3 and word not in STOPWORDS}


def iter_prose_lines(path):
    """Yield (line_no, text) for lines outside code fences and
    frontmatter.
    """
    with open(path, encoding="utf-8") as fh:
        lines = fh.read().splitlines()

    in_fence = False
    in_frontmatter = bool(lines) and bool(FRONTMATTER.match(lines[0]))

    for index, line in enumerate(lines):
        if in_frontmatter:
            # The opening --- is line 0, so only a LATER ---
            # closes the block.
            if index > 0 and FRONTMATTER.match(line):
                in_frontmatter = False
            continue

        if FENCE.match(line):
            in_fence = not in_fence
            continue
        if in_fence:
            continue

        yield index + 1, line


class ChangedLinesError(Exception):
    """get-changed-lines.py could not determine a file's
    changed lines (not a git work tree, missing file, etc).
    Never caught into a clean result or a whole-file-in-scope
    fallback - the caller propagates it as exit 2."""


def changed_line_numbers(path):
    """Line numbers `path` has changed vs git HEAD, via
    get-changed-lines.py - the one shared helper every
    --changed-only checker calls, rather than reimplementing
    its git logic locally. The helper resolves the file's own
    git repo, whatever directory this script was invoked from.
    """
    try:
        return set(get_changed_lines.changed_lines(str(path)))
    except get_changed_lines.ChangedLinesError as error:
        raise ChangedLinesError(str(error) or "get-changed-lines.py failed") from error


def find_skill_root(path):
    """Nearest ancestor directory holding a SKILL.md, or None
    outside a skill.
    """
    for parent in Path(path).resolve().parents:
        if (parent / "SKILL.md").is_file():
            return parent
    return None


def resolve_target(cited, citing_path, skill_root):
    """Filesystem path a cited filename names, or None when it
    names nothing here.

    SKILL.md means the citing file's own skill; CLAUDE.md
    means the config root two levels above a skill
    (~/.claude/CLAUDE.md). Anything else is searched in the
    citing file's directory, then the skill's usual
    subdirectories.
    """
    citing_dir = Path(citing_path).resolve().parent

    if cited == "SKILL.md":
        return skill_root / "SKILL.md" if skill_root else None

    if cited == "CLAUDE.md" and skill_root:
        candidate = skill_root.parent.parent / "CLAUDE.md"
        return candidate if candidate.is_file() else None

    search_dirs = [citing_dir]
    if skill_root:
        search_dirs += [skill_root, skill_root / "references", skill_root / "assets"]

    for directory in search_dirs:
        candidate = directory / cited
        if candidate.is_file():
            return candidate
    return None


@lru_cache(maxsize=None)
def authored_names(path):
    """Every bold span and heading in a file - the two forms a
    rule is authored in.
    """
    spans = []
    for _, line in iter_prose_lines(path):
        heading = HEADING.match(line)
        if heading:
            spans.append(heading.group(1))
        spans.extend(BOLD_SPAN.findall(line))
    return tuple(spans)


@lru_cache(maxsize=None)
def file_words(path):
    """Every significant word anywhere in a file, for the weak
    slug check.
    """
    with open(path, encoding="utf-8") as fh:
        return frozenset(significant_words(fh.read()))


def is_authored_in(name, target):
    """True when one bold span or heading of target carries
    every word of name.
    """
    wanted = significant_words(name)
    if not wanted:
        return True
    return any(wanted <= significant_words(span) for span in authored_names(target))


def is_mentioned_in(slug, target):
    """True when every word of a descriptive slug appears
    somewhere in target.
    """
    wanted = significant_words(slug)
    return not wanted or wanted <= file_words(target)


def forwarded_to(topic, target):
    """The file target hands `topic` off to, or None when
    target keeps it.

    Catches the one-hop-stale citation: target does mention
    the topic, but only on lines that name another file - so
    target is a signpost, not the author, and the citation
    should have named whatever it points at. A single mention
    that names nobody else means target really does carry the
    rule.
    """
    wanted = significant_words(topic)
    if not wanted:
        return None

    forwards = set()
    for _, line in iter_prose_lines(target):
        if not wanted <= significant_words(line):
            continue
        others = {name for name in re.findall(MD_FILE, line)
                  if Path(name).name != Path(target).name}
        if not others:
            return None
        forwards |= others

    return sorted(forwards)[0] if forwards else None


def cited_names(line):
    """Yield (cited_file, name, is_quoted) for every citation
    on one line.
    """
    for name, cited in FORM_QUOTED_IN_FILE.findall(line):
        yield cited, name, True
    for cited, name in FORM_FILE_OWNS_QUOTED.findall(line):
        yield cited, name, True
    for cited, name in FORM_FILE_THEN_QUOTED.findall(line):
        yield cited, name, True
    for cited, slug in FORM_FILE_OWNS_SLUG.findall(line):
        yield cited, slug.strip(), False


class CannotReadError(Exception):
    """A file the run needed could not be read; str() is the
    stderr line.
    """


def judge_citation(cited, name, is_quoted, target):
    """The violation detail for one citation of `target`, or
    None.
    """
    if is_quoted:
        return None if is_authored_in(name, target) else f'unresolved-rule:{cited}:"{name}"'

    if not is_mentioned_in(name, target):
        return f"unknown-topic:{cited}:{name}"

    # A rule authored in the target is the target's,
    # however many example files its own line links out
    # to - only an unauthored topic forwards.
    if is_authored_in(name, target):
        return None

    signpost = forwarded_to(name, target)
    return f"forwarded:{cited}:{signpost}" if signpost else None


def unique_citations(line):
    seen = set()
    for cited, name, is_quoted in cited_names(line):
        if (cited, name) in seen:
            continue
        seen.add((cited, name))
        yield cited, name, is_quoted


def citation_violation(path, skill_root, cited, name, is_quoted):
    target = resolve_target(cited, path, skill_root)
    if target is None or target.samefile(path):
        return None

    try:
        return judge_citation(cited, name, is_quoted, target)
    except (OSError, UnicodeDecodeError) as err:
        message = input_readability.cannot_read_message(
            "check-rule-citations.py", target, err
        )
        raise CannotReadError(message) from err


def check(path, changed_only=False):
    """Unresolved citations in one file, as sorted
    (line_no, detail) rows.

    changed_only restricts every row to a line
    changed_line_numbers reports as changed vs HEAD - an
    out-of-scope hit is skipped before it can ever reach
    `hits`, so it is never printed and never counted toward
    the exit code.

    Raises CannotReadError naming the cited file when one
    cannot be read, so the message blames the file that
    failed, not the one citing it.
    """
    skill_root = find_skill_root(path)
    hits = []
    changed_lines = changed_line_numbers(path) if changed_only else None

    for line_no, line in iter_prose_lines(path):
        if changed_lines is not None and line_no not in changed_lines:
            continue
        for cited, name, is_quoted in unique_citations(line):
            detail = citation_violation(path, skill_root, cited, name, is_quoted)
            if detail:
                hits.append((line_no, detail))

    return sorted(hits)


def main(argv):
    changed_only = False
    files = []

    for arg in argv:
        if arg == "--changed-only":
            changed_only = True
        elif arg.startswith("-"):
            print(f"check-rule-citations.py: unknown opt: {arg}", file=sys.stderr)
            return 2
        else:
            files.append(arg)

    if not files:
        print(
            "usage: check-rule-citations.py [--changed-only] <file> [<file>...]",
            file=sys.stderr,
        )
        return 2

    unreadable = input_readability.first_unreadable_input("check-rule-citations.py", files)
    if unreadable:
        print(unreadable, file=sys.stderr)
        return 2

    return check_files(files, changed_only)


def check_files(files, changed_only):
    # Every input's scope is resolved before any is reported, so
    # a later file with no scope exits 2 first.
    if changed_only:
        for path in files:
            try:
                changed_line_numbers(path)
            except ChangedLinesError as err:
                print(
                    f"check-rule-citations.py: cannot determine changed lines for {path}: {err}",
                    file=sys.stderr,
                )
                return 2

    # Rows are held until every file is checked: a cited file
    # is only read mid-check, so it can fail after an earlier
    # file's rows exist.
    reports = []
    for path in files:
        try:
            reports.append((path, check(path, changed_only=changed_only)))
        except CannotReadError as err:
            print(err, file=sys.stderr)
            return 2
        except (OSError, UnicodeDecodeError) as err:
            message = input_readability.cannot_read_message(
                "check-rule-citations.py", path, err
            )
            print(message, file=sys.stderr)
            return 2
        except ChangedLinesError as err:
            print(
                f"check-rule-citations.py: cannot determine changed lines for {path}: {err}",
                file=sys.stderr,
            )
            return 2

    return print_reports(reports)


def print_reports(reports):
    for path, hits in reports:
        if hits:
            print(f"== {path}")
            for line_no, detail in hits:
                print(f"{line_no}:{detail}")

    return 1 if any(hits for _, hits in reports) else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

#!/usr/bin/env python3
import os
import re
import runpy
import sys
from pathlib import Path


USAGE = """check-refs.py - Verify cross-references in one or more files
resolve (the scripted, BLOCKING half of heuristic 6a in
the harness-consistency-check SKILL.md).

Scans each given file for markdown links `[text](path#anchor)`
only. A bare backtick path is prose, not a reference.

Dropped on purpose: over the 51 live SKILL.md files the
backtick source gave 34 findings and 0 defects. Every real
pointer is written as a link, per skill-standards.

Accepted recall cost: a broken ref written as a bare backtick
path is no longer caught. Do not re-add that source as an
oversight.

Resolves each target relative to the referencing file's own
directory. Confirms the target exists (file or directory).
When the ref carries `#anchor`, checks for a GitHub-style
heading slug or an explicit HTML anchor in the target.

Usage:
  check-refs.py <file> [file...]

Examples:
  check-refs.py SKILL.md
  check-refs.py skills/*/SKILL.md skills/*/references/*.md

Output format (stdout, only for broken refs):
  <file>:<line> -> <target>

Exit codes:
  0 - every ref resolves (or no refs found)

  1 - one or more refs broken, or a usage error:
      no files given, or a given file does not exist -
      every broken ref gets listed, never just the first"""

MARKDOWN_SUFFIXES = (".md", ".markdown")
FENCES = runpy.run_path(str(Path(__file__).resolve().parents[3] / "scripts" / "parse-fences.py"))
EXPLICIT_ANCHOR = re.compile(r"""<a\s+id=(["'])([^"']+)\1\s*></a>""")
HEADING = re.compile(r"#{1,6}\s", re.ASCII)
HEADING_MARKER = re.compile(r"#{1,6}\s+", re.ASCII)
NON_SLUG_CHARACTERS = re.compile(r"[^a-z0-9 _-]")
PATH_ALPHABET = re.compile(r"[A-Za-z0-9_./~-]+")
LINK_TARGET = re.compile(r"\]\(([^)]+)\)")
ESCAPED_BACKSLASH_OR_BACKTICK = re.compile(r"\\[\\`]")
DOUBLE_BACKTICK_SPAN = re.compile(r"``(?:[^`]|`[^`])*``")
SINGLE_BACKTICK_SPAN = re.compile(r"`[^`]*`")
ESCAPED_BACKTICK = "\\`"

# One space stands in for a masked span: it sits outside the
# path alphabet and is neither `]` nor `(`, so the tokens on
# either side of a span stay apart instead of joining into a
# link.
SPAN_PLACEHOLDER = " "
ASCII_LOWERCASE = str.maketrans(
    "ABCDEFGHIJKLMNOPQRSTUVWXYZ", "abcdefghijklmnopqrstuvwxyz")


def read_lines(path):
    with open(path, "rb") as source:
        text = source.read().decode("utf-8", "surrogateescape")
    lines = text.split("\n")
    if lines[-1] == "":
        lines.pop()
    return lines


def get_unfenced_lines(lines):
    events, _ = FENCES["scan_fence_events"](lines, indent=True)
    for line_number, event in enumerate(events, start=1):
        if not event.in_fence and not event.event:
            yield line_number, lines[line_number - 1]


# GitHub replaces spaces one at a time, not as a collapsed run:
# a stripped em-dash between two spaces leaves them adjacent,
# and each becomes its own hyphen.
def get_heading_slug(heading):
    text = HEADING_MARKER.sub("", heading, count=1)
    lowered = text.translate(ASCII_LOWERCASE)
    return NON_SLUG_CHARACTERS.sub("", lowered).replace(" ", "-")


# GitHub suffixes the second and later identical slugs with -1,
# -2, ..., so a raw slug match alone would miss those anchors.
def has_heading_anchor(*, target_path, anchor):
    try:
        lines = read_lines(target_path)
    except OSError:
        return False
    seen_counts = {}
    for _, line in get_unfenced_lines(lines):
        explicit = EXPLICIT_ANCHOR.fullmatch(line.strip())
        if explicit and explicit.group(2) == anchor:
            return True
        if not HEADING.match(line):
            continue
        slug = get_heading_slug(line)
        repeat_count = seen_counts.get(slug, 0)
        seen_counts[slug] = repeat_count + 1
        candidate = f"{slug}-{repeat_count}" if repeat_count else slug
        if candidate == anchor:
            return True
    return False


# A slash-command mention like `/implement` also starts with
# `/`, but its first segment names no real top-level directory.
def is_real_absolute_path(path):
    first_segment = path[1:].split("/", 1)[0]
    return os.path.isdir("/" + first_segment)


def get_resolved_path(*, referencing_file, path):
    if path.startswith("/"):
        return path
    if path.startswith("~/"):
        return os.environ.get("HOME", "") + "/" + path[2:]
    directory = os.path.dirname(referencing_file) or "."
    return directory + "/" + path


# In-page anchors, URL schemes, trailing-slash directory
# mentions and prose caught by the link match are no file refs
# at all.
def is_file_ref_shape(path):
    is_in_alphabet = PATH_ALPHABET.fullmatch(path) is not None
    if not is_in_alphabet or path.endswith("/"):
        return False
    return not path.startswith("/") or is_real_absolute_path(path)


def is_broken_ref(*, referencing_file, raw_target):
    path, _, anchor = raw_target.partition("#")
    if not is_file_ref_shape(path):
        return False
    resolved = get_resolved_path(referencing_file=referencing_file, path=path)
    if not os.path.exists(resolved):
        return True
    return bool(anchor) and not has_heading_anchor(
        target_path=resolved, anchor=anchor)


def mask_escaped_backtick(match):
    escaped = match.group()
    return "\\" + SPAN_PLACEHOLDER if escaped == ESCAPED_BACKTICK else escaped


# A span is markup being displayed, not used: `[text](url)`
# inside one is an example. Spans are masked rather than
# deleted, because deleting `[a]`x`(b.md)` would join it into a
# link that is not there.
def get_line_without_code_spans(line):
    unescaped = ESCAPED_BACKSLASH_OR_BACKTICK.sub(mask_escaped_backtick, line)
    without_double = DOUBLE_BACKTICK_SPAN.sub(SPAN_PLACEHOLDER, unescaped)
    return SINGLE_BACKTICK_SPAN.sub(SPAN_PLACEHOLDER, without_double)


def get_broken_ref_reports(path):
    reports = []
    for line_number, line in get_unfenced_lines(read_lines(path)):
        scanned_line = get_line_without_code_spans(line)
        for raw_target in LINK_TARGET.findall(scanned_line):
            if is_broken_ref(referencing_file=path, raw_target=raw_target):
                reports.append(f"{path}:{line_number} -> {raw_target}\n")
    return reports


def write_stdout(text):
    sys.stdout.buffer.write(text.encode("utf-8", "surrogateescape"))


def main(args):
    if args[:1] in (["--help"], ["-h"]):
        print(USAGE)
        return 0
    if not args:
        print("ERROR: no files given", file=sys.stderr)
        print(USAGE, file=sys.stderr)
        return 1
    for path in args:
        if not os.path.isfile(path):
            print(f"ERROR: file not found: {path}", file=sys.stderr)
            return 1

    markdown_paths = [path for path in args if path.endswith(MARKDOWN_SUFFIXES)]
    is_any_broken = False
    for path in markdown_paths:
        reports = get_broken_ref_reports(path)
        write_stdout("".join(reports))
        is_any_broken = is_any_broken or bool(reports)
    return 1 if is_any_broken else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

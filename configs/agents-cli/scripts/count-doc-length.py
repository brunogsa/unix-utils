#!/usr/bin/env python3
import importlib.util
import re
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent

# The fence rule is shared repo-wide. Loaded by path
# because the hyphenated name blocks a plain import.
PARSE_FENCES = SCRIPT_DIR / "parse-fences.py"
_spec = importlib.util.spec_from_file_location("parse_fences", PARSE_FENCES)
try:
    if _spec is None or _spec.loader is None:
        raise ImportError("no import spec")
    parse_fences = importlib.util.module_from_spec(_spec)
    _spec.loader.exec_module(parse_fences)
except Exception as error:
    print(f"error: cannot load {PARSE_FENCES}: {error}", file=sys.stderr)
    sys.exit(1)

WORDS_PER_PAGE = 500
CORE_PAGE_LIMIT = 6
TOTAL_PAGE_LIMIT = 16
WORDS_PER_MINUTE = 238
SECONDS_PER_MINUTE = 60
EXIT_OK = 0
EXIT_USAGE = 1
EXIT_FLAGGED = 2

FLAG_NO_SUMMARY = "collapsed block has no summary"
FLAG_UNCLOSED = "details block is never closed"

# Sections a reader must see in full, even when a collapsed
# block sits under them.
VISIBLE_SECTIONS = ("Open Questions",)

MERMAID_OPENER = re.compile(r"^(```|~~~)\s*mermaid\s*$")
FENCE_ONLY = re.compile(r"^(`{3,}|~{3,})\s*$")
FLOWCHART_HEADER = re.compile(r"^\s*(flowchart|graph)\b")
LABEL = re.compile(r"[\[({]+([^\])}]*)[\])}]+|\|([^|]*)\|")
ARROW = re.compile(r"<?(?:-\.+-|[-=]{2,})>?")

DETAILS_OPEN = re.compile(r"^\s*<details\b([^>]*)>")
DETAILS_CLOSE = re.compile(r"^\s*</details>")
OPEN_ATTRIBUTE = re.compile(r"\sopen(?=\s|=|$)")
SECTION_HEADING = re.compile(r"^##\s+(.+?)\s*$")
SUMMARY = re.compile(r"<summary>(.*?)</summary>")
SOURCE_TAG = re.compile(
    r"<details(?P<attributes>(?:\s[^>]*)?)>|(?P<close></details\s*>)|<summary>(?P<summary>.*?)</summary>",
    re.IGNORECASE,
)

IMAGE = re.compile(r"!\[([^\]]*)\]\([^)]*\)")

# Markup a reader never sees: a one-line comment and an empty
# anchor. A comment spanning lines is not stripped.
HIDDEN_MARKUP = re.compile(r"<!--.*?-->|<a\s[^>]*></a>")
APPENDIX_HEADING = re.compile(r"^# Appendix\s*$")


class DetailsWalker:
    """Tracks the outermost details block, which decides
    for every block nested in it."""

    def __init__(self):
        self.depth = 0
        self.is_open_block = False
        self.summary = ""
        self.opened_at = 0
        self.section = ""
        self.hidden = []
        self.flags = []

    def shown_lines(self, line, number):
        """The lines this input line shows a reader. `number`
        is the 1-based line of `line` in the doc."""
        opening = DETAILS_OPEN.match(line)
        if opening:
            self._enter(opening.group(1), number)
            rest = line[opening.end():]
            return self._inside(rest) if rest.strip() else []
        if self.depth == 0:
            heading = SECTION_HEADING.match(line)
            if heading:
                self.section = heading.group(1)
            return [line]
        if DETAILS_CLOSE.match(line):
            return self._leave()
        return self._inside(line)

    def read_source_markup(self, line, number):
        markup = HIDDEN_MARKUP.sub("", parse_fences.mask_inline_code(line))
        heading = SECTION_HEADING.match(markup)
        if self.depth == 0 and heading:
            self.section = heading.group(1)
        for tag in SOURCE_TAG.finditer(markup):
            if tag.lastgroup == "attributes":
                self._enter(tag["attributes"], number)
            elif tag.lastgroup == "close" and self.depth:
                self._leave()
            elif tag.lastgroup == "summary" and self.depth == 1:
                self.summary = tag["summary"]

    def finish(self):
        """The lines a block still open at the end of the doc
        shows: all of it, as if the block were open."""
        if self.depth == 0:
            return []
        self.flags.append((self.opened_at, FLAG_UNCLOSED))
        return [] if self.is_open_block else self.hidden

    def _enter(self, attributes, number):
        if self.depth == 0:
            has_open_attribute = bool(OPEN_ATTRIBUTE.search(attributes))
            is_in_visible_section = self.section in VISIBLE_SECTIONS
            self.is_open_block = has_open_attribute or is_in_visible_section
            if is_in_visible_section and not has_open_attribute:
                self.flags.append(
                    (number, f"collapsed block under {self.section}")
                )
            self.summary = ""
            self.hidden = []
            self.opened_at = number
        self.depth += 1

    def _leave(self):
        self.depth -= 1
        is_collapsed_end = self.depth == 0 and not self.is_open_block
        if is_collapsed_end and not self.summary:
            self.flags.append((self.opened_at, FLAG_NO_SUMMARY))
        return [self.summary] if is_collapsed_end else []

    def _inside(self, line):
        found = SUMMARY.search(line)
        shown = found.group(1) if found else line
        if self.is_open_block:
            return [shown]
        if found and self.depth == 1:
            self.summary = found.group(1)
        self.hidden.append(shown)
        return []


def group_fences(lines):
    """Each fenced block (opener through closer) as one list
    of lines; every other line stays a plain string."""
    items = []
    block = None
    state = (False, "", 0)
    for line in lines:
        was_in_fence = state[0]
        state = parse_fences.toggle_fence(line, *state)
        if block is None and state[0] and not was_in_fence:
            block = [line]
        elif block is not None:
            block.append(line)
            if not state[0]:
                items.append(block)
                block = None
        else:
            items.append(line)
    if block is not None:
        items.append(block)
    return items


def fence_content(block):
    """The lines a fenced block shows: its body, without the
    opening and closing delimiter lines, which a reader never
    sees."""
    body = block[1:]
    if body and FENCE_ONLY.match(body[-1]):
        body = body[:-1]
    return body


def diagram_words(block):
    """Word-equivalent of reading a flowchart: its label
    words, plus one second per node and per edge.

    An edge is an arrow (`-->`, `---`, `-.->`, `==>`); a
    node is each distinct id between arrows. Other mermaid
    diagram kinds are read as if they were flowcharts."""
    body = fence_content(block)
    label_words = 0
    node_ids = set()
    edges = 0
    for line in body:
        if FLOWCHART_HEADER.match(line):
            continue
        for bracketed, edge_label in LABEL.findall(line):
            label_words += len((bracketed or edge_label).split())
        pieces = ARROW.split(LABEL.sub("", line))
        edges += len(pieces) - 1
        node_ids.update(piece.strip() for piece in pieces if piece.strip())
    seconds = len(node_ids) + edges
    return label_words + round(seconds * WORDS_PER_MINUTE / SECONDS_PER_MINUTE)


def fence_words(block):
    """Words per line a reader sees for a fenced block: a
    diagram reads as one line, any other fence as prose."""
    if MERMAID_OPENER.match(block[0]):
        return [diagram_words(block)]
    return [len(line.split()) for line in fence_content(block) if line.strip()]


def item_words(walker, item, number):
    """Words per shown line of `item`, which starts at the
    1-based doc line `number`."""
    if isinstance(item, str):
        lines = walker.shown_lines(item, number)
    elif walker.depth == 0 or walker.is_open_block:
        return fence_words(item)
    else:
        # A collapsed block hides its fence, and GitHub never
        # reads fence text as markup, so the walker skips it.
        walker.hidden.extend(fence_content(item))
        return []
    return shown_line_words(lines)


def shown_line_words(lines):
    """Words of each line a reader still sees once its hidden
    markup is gone: a line left blank is no line."""
    visible = [HIDDEN_MARKUP.sub("", line) for line in lines]
    return [line_words(line) for line in visible if line.strip()]


def line_words(line):
    """Words a reader takes from one line: an image counts as
    its alt text plus one minute of reading."""
    images = IMAGE.findall(line)
    text = IMAGE.sub(lambda image: image.group(1), line)
    return len(text.split()) + len(images) * WORDS_PER_MINUTE


def is_appendix_heading(item, walker):
    return (
        isinstance(item, str)
        and walker.depth == 0
        and bool(APPENDIX_HEADING.match(item))
    )


def rendered_line_words(text):
    walker = DetailsWalker()
    counts = []
    number = 1
    for item in group_fences(text.splitlines()):
        if is_appendix_heading(item, walker):
            break
        counts.extend(item_words(walker, item, number))
        number += 1 if isinstance(item, str) else len(item)
    counts.extend(shown_line_words(walker.finish()))
    return counts, walker.flags


def source_core(lines):
    walker = DetailsWalker()
    events, _ = parse_fences.scan_fence_events(lines, indent=True)
    for index, event in enumerate(events):
        if event.in_fence or event.event:
            continue
        line = lines[index]
        if is_appendix_heading(line, walker):
            return index, walker.flags
        walker.read_source_markup(line, index + 1)
    walker.finish()
    return len(lines), walker.flags


def source_report(*, scope, lines, page_limit):
    words = sum(len(line.split()) for line in lines)
    word_limit = page_limit * WORDS_PER_PAGE
    report = [
        f"{scope} words: {words}",
        f"{scope} lines: {len(lines)}",
        f"{scope} pages: {words / WORDS_PER_PAGE}",
    ]
    is_over = words > word_limit
    if is_over:
        report.append(f"OVER {scope}: {words} words exceed the {page_limit}-page limit of {word_limit} words")
    return report, is_over


def print_help():
    print(f"""Usage: count-doc-length.py <doc.md>

Count Markdown source lines, whitespace-separated words and pages.
The core ends before # Appendix. The total includes the entire file.
Limits at {WORDS_PER_PAGE} words per page are {CORE_PAGE_LIMIT} core pages and {TOTAL_PAGE_LIMIT} total pages.
Exit 0 within limits, 1 for bad input, 2 for excess length or flagged details blocks.""")


def main(argv):
    if argv[1:] in (["--help"], ["-h"]):
        print_help()
        return EXIT_OK
    if len(argv) != 2:
        print("usage: count-doc-length.py <doc.md>", file=sys.stderr)
        return EXIT_USAGE
    doc_path = Path(argv[1])
    if not doc_path.is_file():
        print(f"error: file not found: {doc_path}", file=sys.stderr)
        return EXIT_USAGE
    with doc_path.open(encoding="utf-8") as source:
        lines = [line.removesuffix("\n") for line in source]
    core_end, flags = source_core(lines)
    core, is_core_over = source_report(scope="core", lines=lines[:core_end], page_limit=CORE_PAGE_LIMIT)
    total, is_total_over = source_report(scope="total", lines=lines, page_limit=TOTAL_PAGE_LIMIT)
    print(*core, *total, sep="\n")
    for number, reason in flags:
        print(f"FLAG line {number}: {reason}")
    has_findings = flags or is_core_over or is_total_over
    return EXIT_FLAGGED if has_findings else EXIT_OK


if __name__ == "__main__":
    sys.exit(main(sys.argv))

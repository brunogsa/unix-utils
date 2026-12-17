#!/usr/bin/env python3
import importlib.util
import re
import sys
from pathlib import Path

SHARED_SCRIPTS = Path(__file__).resolve().parents[3] / "scripts"
DOC_LENGTH_COUNTER = SHARED_SCRIPTS / "count-doc-length.py"

USAGE = "usage: check-section-limits.py <doc>"

EXECUTIVE_SUMMARY = "Executive Summary"
BACKGROUND = "Background and Context"
BULLET_SECTIONS = (
    "Goals and Success Metrics / KPIs",
    "Glossary",
    "User Stories",
    "Non-Functional and Technical Requirements",
)

SECTION_HEADING = re.compile(r"^## (?P<name>.*?)[ \t]*$")
ANY_TOP_HEADING = re.compile(r"^#{1,2} ")
FENCE = re.compile(r"^(```|~~~)")
HTML_COMMENT_LINE = re.compile(r"^[ \t]*<!--.*-->[ \t]*$")
SEPARATOR_LINE = re.compile(r"^---[ \t]*$")
TOP_LEVEL_BULLET = re.compile(r"^- ")
CODE_SPAN = re.compile(r"`[^`]*`")
SENTENCE_END = re.compile(r"[.?!][)\"'*_`]*(?=\s|$)")


def load_doc_length_counter():
    spec = importlib.util.spec_from_file_location("count_doc_length", DOC_LENGTH_COUNTER)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def print_help():
    print("""check-section-limits.py - print the measured size of each limited section of a spec

Usage:
  check-section-limits.py <doc>

stdout: one line per section the document has, with its measured count
exit: 0 on success""")


def main(args):
    if args == ["--help"]:
        print_help()
        return 0
    if len(args) != 1:
        print(USAGE, file=sys.stderr)
        return 2
    text = Path(args[0]).read_text(encoding="utf-8")
    sections = read_sections(text)
    for line in measure_sections(sections):
        print(line)
    return 0


def read_sections(text):
    """Return each `## ` section's lines by heading name, ending a
    section at the next `# ` or `## ` heading outside a fence."""
    sections = {}
    current = None
    is_in_fence = False
    for line in text.splitlines():
        if FENCE.match(line):
            is_in_fence = not is_in_fence
        heading = None if is_in_fence else SECTION_HEADING.match(line)
        if heading:
            current = sections.setdefault(heading.group("name"), [])
        elif not is_in_fence and ANY_TOP_HEADING.match(line):
            current = None
        elif current is not None:
            current.append(line)
    return sections


def measure_sections(sections):
    measured = []
    if EXECUTIVE_SUMMARY in sections:
        measured.append(describe_paragraphs(sections[EXECUTIVE_SUMMARY]))
    if BACKGROUND in sections:
        measured.append(f"{BACKGROUND}: {count_words(sections[BACKGROUND])} words")
    for name in BULLET_SECTIONS:
        if name in sections:
            measured.append(f"{name}: {len(list_bullets(sections[name]))} bullets")
    return measured


def describe_paragraphs(lines):
    paragraphs = list_paragraphs(lines)
    sentence_counts = ", ".join(str(count_sentences(paragraph)) for paragraph in paragraphs)
    return f"{EXECUTIVE_SUMMARY}: {len(paragraphs)} paragraphs, sentences per paragraph {sentence_counts}"


def list_shown_lines(lines):
    """Drop the separator and HTML comment lines a reader does not count."""
    return [line for line in lines if not SEPARATOR_LINE.match(line) and not HTML_COMMENT_LINE.match(line)]


def list_unfenced_lines(lines):
    unfenced = []
    is_in_fence = False
    for line in list_shown_lines(lines):
        if FENCE.match(line):
            is_in_fence = not is_in_fence
        elif not is_in_fence:
            unfenced.append(line)
    return unfenced


def list_paragraphs(lines):
    paragraphs = []
    current = []
    for line in list_unfenced_lines(lines):
        if line.strip():
            current.append(line.strip())
        elif current:
            paragraphs.append(" ".join(current))
            current = []
    if current:
        paragraphs.append(" ".join(current))
    return paragraphs


def list_bullets(lines):
    return [line for line in list_unfenced_lines(lines) if TOP_LEVEL_BULLET.match(line)]


def count_sentences(text):
    """A sentence ends at `.`, `?` or `!` plus any closers, before a
    space or the end; an unended tail counts as one more."""
    prose = CODE_SPAN.sub("x", text)
    ends = list(SENTENCE_END.finditer(prose))
    tail = prose[ends[-1].end():] if ends else prose
    return len(ends) + (1 if tail.strip() else 0)


def count_words(lines):
    counter = load_doc_length_counter()
    word_counts, _flags = counter.rendered_line_words("\n".join(list_shown_lines(lines)))
    return sum(word_counts)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

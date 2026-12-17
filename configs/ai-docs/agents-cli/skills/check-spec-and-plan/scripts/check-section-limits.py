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
GOALS = "Goals and Success Metrics / KPIs"
GLOSSARY = "Glossary"
USER_STORIES = "User Stories"
REQUIREMENTS = "Non-Functional and Technical Requirements"

PARAGRAPH_COUNT = 4
SENTENCE_LIMIT = 4
BACKGROUND_WORD_LIMIT = 512
BULLET_LIMITS = {GOALS: 4, GLOSSARY: 8, USER_STORIES: 8, REQUIREMENTS: 8}
SENTENCE_LIMITED_BULLET_SECTIONS = (GOALS, GLOSSARY)

SECTION_HEADING = re.compile(r"^## (?P<name>.*?)[ \t]*$")
ANY_TOP_HEADING = re.compile(r"^#{1,2} ")
FENCE = re.compile(r"^(```|~~~)")
HTML_COMMENT_LINE = re.compile(r"^[ \t]*<!--.*-->[ \t]*$")
SEPARATOR_LINE = re.compile(r"^---[ \t]*$")
TOP_LEVEL_BULLET = re.compile(r"^- ")
CODE_SPAN = re.compile(r"`[^`]*`")
ABBREVIATION = re.compile(r"\b(?:e\.g|i\.e)\.")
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
    path = args[0]
    text = Path(path).read_text(encoding="utf-8")
    measured, problems = measure_sections(read_sections(text))
    for line in measured:
        print(line)
    for problem in problems:
        print(f"{path}: {problem}")
    return 1 if problems else 0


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
    """Return (measured lines, problems) over the limited sections the
    document has; a missing section is left to the sections gate."""
    checks = [(EXECUTIVE_SUMMARY, check_executive_summary), (BACKGROUND, check_background)]
    checks += [(name, check_bullets) for name in BULLET_LIMITS]
    measured = []
    problems = []
    for name, check in checks:
        if name in sections:
            section_measured, section_problems = check(name, sections[name])
            measured.append(section_measured)
            problems += section_problems
    return measured, problems


def check_executive_summary(name, lines):
    paragraphs = list_paragraphs(lines)
    sentence_counts = [count_sentences(paragraph) for paragraph in paragraphs]
    measured = f"{name}: {len(paragraphs)} paragraphs, sentences per paragraph {', '.join(map(str, sentence_counts))}"
    problems = []
    if len(paragraphs) != PARAGRAPH_COUNT:
        problems.append(f"{name}: {len(paragraphs)} paragraphs, must be exactly {PARAGRAPH_COUNT}")
    problems += list_long_entry_problems(name, sentence_counts)
    return measured, problems


def check_background(name, lines):
    words = count_words(lines)
    problems = []
    if words > BACKGROUND_WORD_LIMIT:
        problems.append(f"{name}: {words} words, at most {BACKGROUND_WORD_LIMIT} allowed")
    return f"{name}: {words} words", problems


def check_bullets(name, lines):
    entries = list_bullet_entries(lines)
    limit = BULLET_LIMITS[name]
    problems = []
    if len(entries) > limit:
        problems.append(f"{name}: {len(entries)} bullets, at most {limit} allowed")
    if name in SENTENCE_LIMITED_BULLET_SECTIONS:
        problems += list_long_entry_problems(name, [count_sentences(entry) for entry in entries])
    return f"{name}: {len(entries)} bullets", problems


def list_long_entry_problems(name, sentence_counts):
    return [
        f"{name}: {count} sentences in one entry, at most {SENTENCE_LIMIT} allowed"
        for count in sentence_counts
        if count > SENTENCE_LIMIT
    ]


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


def list_bullet_entries(lines):
    """Return each top-level bullet's text with its continuation and
    sub-bullet lines joined on."""
    entries = []
    for line in list_unfenced_lines(lines):
        if TOP_LEVEL_BULLET.match(line):
            entries.append(line[2:].strip())
        elif line.strip() and entries:
            entries[-1] += " " + line.strip()
    return entries


def count_sentences(text):
    """A sentence ends at `.`, `?` or `!` plus any closers, before a
    space or the end; an unended tail counts as one more."""
    prose = ABBREVIATION.sub("x", CODE_SPAN.sub("x", text))
    ends = list(SENTENCE_END.finditer(prose))
    tail = prose[ends[-1].end():] if ends else prose
    return len(ends) + (1 if tail.strip() else 0)


def count_words(lines):
    counter = load_doc_length_counter()
    word_counts, _flags = counter.rendered_line_words("\n".join(list_shown_lines(lines)))
    return sum(word_counts)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

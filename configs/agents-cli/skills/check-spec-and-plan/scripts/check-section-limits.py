#!/usr/bin/env python3
import importlib.util
import re
import runpy
import sys
from functools import partial
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from document_checks import run_document_check

SHARED_SCRIPTS = Path(__file__).resolve().parents[3] / "scripts"
DOC_LENGTH_COUNTER = SHARED_SCRIPTS / "count-doc-length.py"
FENCES = runpy.run_path(str(SHARED_SCRIPTS / "parse-fences.py"))

USAGE = "usage: check-section-limits.py <doc>"

EXECUTIVE_SUMMARY = "Executive Summary"
BACKGROUND = "Background and Context"
CONTEXT_DIAGRAM = "Context Diagram"
GOALS = "Goals and Success Metrics / KPIs"
GLOSSARY = "Glossary"
EXTENDED_GLOSSARY = "Extended Glossary"
EXTENDED_GLOSSARY_LINK = re.compile(r"\[Extended Glossary\]\(#extended-glossary\)")
EXTENDED_GLOSSARY_REFERENCE = re.compile(r"\[Extended Glossary\]\([^)]+\)")
USER_STORIES = "User Stories"
REQUIREMENTS = "Non-Functional and Technical Requirements"
TECHNICAL_FACTS = "Technical Facts"
AS_IS = "AS-IS"
TO_BE = "TO-BE"
TO_BE_DESIGN_SECTIONS = ("Architecture", "Interfaces & Boundaries", "General Flow")
TO_BE_PROSE_SECTIONS = (*TO_BE_DESIGN_SECTIONS, "Architecture & Interfaces")
TECHNICAL_DECISIONS = "Technical Decisions"

PARAGRAPH_COUNT = 4
SENTENCE_LIMIT = 4
PARAGRAPH_WORD_LIMIT = 64
WORD_LIMITS = {BACKGROUND: 512, AS_IS: 256, TECHNICAL_FACTS: 256,
               **dict.fromkeys(TO_BE_DESIGN_SECTIONS, 256), TECHNICAL_DECISIONS: 256}
BULLET_LIMITS = {GOALS: 4, GLOSSARY: 8, USER_STORIES: 8, REQUIREMENTS: 8}
SENTENCE_LIMITED_BULLET_SECTIONS = (GOALS, GLOSSARY)
NO_SUB_BULLET_SECTIONS = (GLOSSARY, REQUIREMENTS)
BULLETS_ONLY_SECTIONS = (USER_STORIES, REQUIREMENTS)

SECTION_HEADING = re.compile(r"^## (?P<name>.*?)[ \t]*$")
ANY_TOP_HEADING = re.compile(r"^#{1,2} ")
SUBSECTION_HEADING = re.compile(r"^### (?P<name>.*?)[ \t]*$")
ANY_SUBSECTION_HEADING = re.compile(r"^#{1,3} ")
NON_PROSE_BLOCK = re.compile(r"^\s*(?:#{1,6} |[-*+] |\d+[.)] |\||\[[^\]]+\]:|<!--)")
HTML_COMMENT_LINE = re.compile(r"^[ \t]*<!--.*-->[ \t]*$")
SEPARATOR_LINE = re.compile(r"^---[ \t]*$")
TOP_LEVEL_BULLET = re.compile(r"^[-*+] ")
SUB_BULLET = re.compile(r"^[ \t]+[-*+] ")
CODE_SPAN = re.compile(r"`[^`]*`")
ABBREVIATION = re.compile(r"\b(?:e\.g|i\.e)\.")
SENTENCE_END = re.compile(r"[.?!][)\"'*_`]*(?=\s|$)")


def load_doc_length_counter():
    spec = importlib.util.spec_from_file_location("count_doc_length", DOC_LENGTH_COUNTER)
    if spec is None or spec.loader is None:
        raise ImportError(f"cannot load {DOC_LENGTH_COUNTER}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def print_help():
    print("""check-section-limits.py - check the section limits of a spec or plan

Usage:
  check-section-limits.py <doc>

Both plans and specs keep Executive Summary at most 4 prose paragraphs of
at most 4 sentences and 64 words each. A spec
also applies that prose limit to Background and Context and Context Diagram.
Background and Context keeps at most 512 words; Goals at most 4
bullets, Glossary at most 8, User Stories at most 8 and Non-Functional
and Technical Requirements at most 8; every Goals and Glossary bullet at
most 4 sentences; no sub-bullets under Glossary or requirements bullets;
User Stories and requirements written as bullets only. A plan keeps
AS-IS (or legacy Technical Facts) at most 256 words, and Architecture,
Interfaces & Boundaries and General Flow each at most 256 words excluding
Mermaid diagrams. Each design section keeps at most 4 prose paragraphs of
at most 4 sentences and 64 words each. Each expanded Technical Decisions record keeps at
most 256 words including its summary. Both plans and specs allow at most 8 main
Glossary entries and an optional nonempty Extended Glossary in the
Appendix, linked on its own line at the end of the main Glossary.
A section the document lacks is skipped.

stdout: one line per measured section with its count, then one
        `<doc>: <section>: <problem>` per limit broken
stderr: a diagnostic on a usage error or an unreadable document
exit: 0 within every limit; 1 at least one limit broken; 2 usage error,
      or the document is missing, unreadable or neither a plan nor a spec""")


def check_document_sections(path, text, kind):
    sections = read_sections(text)
    measured, problems = measure_sections(sections, kind)
    problems += check_extended_glossary(text=text, glossary_lines=sections.get(GLOSSARY, []),
                                       extension=sections.get(EXTENDED_GLOSSARY, []))
    for line in measured:
        print(line)
    for problem in problems:
        print(f"{path}: {problem}")
    return 1 if problems else 0


def check_extended_glossary(*, text, glossary_lines, extension):
    lines = list_unfenced_lines(text.splitlines())
    appendix_positions = [i for i, line in enumerate(lines) if line.rstrip() == "# Appendix"]
    extension_positions = [i for i, line in enumerate(lines) if line.rstrip() == f"## {EXTENDED_GLOSSARY}"]
    main_lines = [line for line in list_unfenced_lines(glossary_lines) if line.strip()]
    links = EXTENDED_GLOSSARY_REFERENCE.findall("\n".join(CODE_SPAN.sub("", line) for line in main_lines))
    if not extension_positions:
        return ["Glossary: link requires an Extended Glossary in the Appendix"] if links else []
    if len(extension_positions) != 1 or not appendix_positions or extension_positions[0] < appendix_positions[0]:
        return ["Extended Glossary: must occur once after # Appendix"]
    if not list_bullet_entries(extension):
        return ["Extended Glossary: must contain definitions"]
    if len(links) != 1 or not is_extension_link_line(main_lines[-1]):
        return ["Glossary: end with one standalone link to #extended-glossary"]
    return []


def is_extension_link_line(line):
    return (
        bool(EXTENDED_GLOSSARY_LINK.search(CODE_SPAN.sub("", line)))
        and not NON_PROSE_BLOCK.match(line)
        and not line[0].isspace()
    )


def read_sections(text, heading_pattern=SECTION_HEADING, boundary_pattern=ANY_TOP_HEADING):
    sections = {}
    current = None
    for line, is_in_fence in scan_lines(text.splitlines()):
        heading = None if is_in_fence else heading_pattern.match(line)
        if heading:
            current = sections.setdefault(heading.group("name"), [])
        elif not is_in_fence and boundary_pattern.match(line):
            current = None
        elif current is not None:
            current.append(line)
    return sections


def measure_sections(sections, doc_kind):
    """Return (measured lines, problems) over the limited
    sections the document has; a missing section is left to
    the sections gate."""
    if doc_kind == "Plan":
        subsections = read_sections("\n".join(sections.get(TO_BE, [])), SUBSECTION_HEADING, ANY_SUBSECTION_HEADING)
        sections = {**sections, **{name: subsections[name] for name in TO_BE_PROSE_SECTIONS if name in subsections}}
        checks = [(AS_IS, check_word_limit), (TECHNICAL_FACTS, check_word_limit)]
        checks += [(name, check_design_word_limit) for name in TO_BE_DESIGN_SECTIONS]
        checks.append((TECHNICAL_DECISIONS, check_decision_limits))
        checks.append((GLOSSARY, check_bullets))
        prose_sections = (AS_IS, *TO_BE_PROSE_SECTIONS)
    else:
        checks = [(BACKGROUND, check_word_limit)]
        checks += [(name, check_bullets) for name in BULLET_LIMITS]
        prose_sections = (BACKGROUND, CONTEXT_DIAGRAM)
    checks += [(name, check_prose) for name in (EXECUTIVE_SUMMARY, *prose_sections)]
    measured = []
    problems = []
    for name, check in checks:
        if name in sections:
            section_measured, section_problems = check(name, sections[name])
            measured.append(section_measured)
            problems += section_problems
    return measured, problems


def check_word_limit(name, lines):
    words = count_words(lines)
    return word_limit_result(name, words)


def word_limit_result(name, words):
    problems = []
    if words > WORD_LIMITS[name]:
        problems.append(f"{name}: {words} words, at most {WORD_LIMITS[name]} allowed")
    return f"{name}: {words} words", problems


def check_design_word_limit(name, lines):
    counter = load_doc_length_counter()
    content = []
    for item in counter.group_fences(lines):
        if isinstance(item, str):
            content.append(item)
        elif not counter.MERMAID_OPENER.match(item[0]):
            content.extend(item)
    return check_word_limit(name, content)


def decision_records(lines, counter):
    depth = 0
    record = []
    for item in counter.group_fences(lines):
        if isinstance(item, str) and counter.DETAILS_OPEN.match(item):
            depth += 1
            record.append(counter.DETAILS_OPEN.sub("<details open>", item, count=1))
        elif isinstance(item, str) and counter.DETAILS_CLOSE.match(item) and depth:
            record.append(item)
            depth -= 1
            if depth == 0:
                yield record
                record = []
        elif depth:
            record.extend([item] if isinstance(item, str) else item)


def check_decision_limits(name, lines):
    counter = load_doc_length_counter()
    counts = [count_words(record) for record in decision_records(lines, counter)]
    problems = [problem for words in counts for problem in word_limit_result(name, words)[1]]
    return f"{name}: words per decision {', '.join(map(str, counts))}", problems


def check_prose(name, lines):
    paragraphs = [" ".join(block) for block in list_blocks(lines) if not NON_PROSE_BLOCK.match(block[0])]
    sentence_counts = [count_sentences(paragraph) for paragraph in paragraphs]
    measured = f"{name}: {len(paragraphs)} paragraphs, sentences per paragraph {', '.join(map(str, sentence_counts))}"
    return measured, check_small_paragraphs(name, paragraphs)


def check_small_paragraphs(name, paragraphs, *, max_paragraphs=PARAGRAPH_COUNT):
    problems = list_long_entry_problems(name, map(count_sentences, paragraphs))
    if len(paragraphs) > max_paragraphs:
        problems.append(f"{name}: {len(paragraphs)} paragraphs, at most {max_paragraphs} allowed")
    for paragraph in paragraphs:
        words = len(paragraph.split())
        if words > PARAGRAPH_WORD_LIMIT:
            problems.append(f"{name}: {words} words in one paragraph, at most {PARAGRAPH_WORD_LIMIT} allowed")
    return problems


def check_bullets(name, lines):
    if name == GLOSSARY:
        lines = [line for line in lines if not is_extension_link_line(line)]
    entries = list_bullet_entries(lines)
    limit = BULLET_LIMITS[name]
    problems = []
    if len(entries) > limit:
        problems.append(f"{name}: {len(entries)} bullets, at most {limit} allowed")
    if name in SENTENCE_LIMITED_BULLET_SECTIONS:
        problems += list_long_entry_problems(name, [count_sentences(entry) for entry in entries])
    sub_bullets = sum(1 for line in list_unfenced_lines(lines) if SUB_BULLET.match(line))
    if name in NO_SUB_BULLET_SECTIONS and sub_bullets:
        problems.append(f"{name}: sub-bullets are not allowed, found {sub_bullets}")
    prose_blocks = count_prose_blocks(lines)
    if name in BULLETS_ONLY_SECTIONS and prose_blocks:
        problems.append(f"{name}: {prose_blocks} prose paragraphs, must be bullets")
    return f"{name}: {len(entries)} bullets", problems


def list_long_entry_problems(name, sentence_counts):
    return [
        f"{name}: {count} sentences in one entry, at most {SENTENCE_LIMIT} allowed"
        for count in sentence_counts
        if count > SENTENCE_LIMIT
    ]


def list_shown_lines(lines):
    """Drop the separator and HTML comment lines a reader
    does not count."""
    return [line for line in lines if not SEPARATOR_LINE.match(line) and not HTML_COMMENT_LINE.match(line)]


def scan_lines(lines):
    events, _ = FENCES["scan_fence_events"](lines, indent=True)
    for line, event in zip(lines, events):
        yield line, event.in_fence or bool(event.event)


def list_unfenced_lines(lines):
    return list_shown_lines(line for line, fenced in scan_lines(lines) if not fenced)


def list_blocks(lines):
    """Return the runs of nonblank lines, each a list of its
    raw lines."""
    blocks = []
    current = []
    for line in list_unfenced_lines(lines):
        if line.strip():
            current.append(line)
        elif current:
            blocks.append(current)
            current = []
    if current:
        blocks.append(current)
    return blocks


def count_prose_blocks(lines):
    """Count the blocks that open with neither a bullet nor
    an indented line."""
    return sum(1 for block in list_blocks(lines) if not TOP_LEVEL_BULLET.match(block[0]) and not block[0][0].isspace())


def list_bullet_entries(lines):
    """Return each top-level bullet's text with its
    continuation and sub-bullet lines joined on."""
    entries = []
    for line in list_unfenced_lines(lines):
        if TOP_LEVEL_BULLET.match(line):
            entries.append(line[2:].strip())
        elif line.strip() and entries:
            entries[-1] += " " + line.strip()
    return entries


def count_sentences(text):
    """A sentence ends at `.`, `?` or `!` plus any closers,
    before a space or the end; an unended tail counts as one
    more."""
    prose = ABBREVIATION.sub("x", CODE_SPAN.sub("x", text))
    ends = list(SENTENCE_END.finditer(prose))
    tail = prose[ends[-1].end():] if ends else prose
    return len(ends) + (1 if tail.strip() else 0)


def count_words(lines):
    counter = load_doc_length_counter()
    word_counts, _flags = counter.rendered_line_words("\n".join(list_shown_lines(lines)))
    return sum(word_counts)


main = partial(run_document_check, usage=USAGE, print_help=print_help, check=check_document_sections)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

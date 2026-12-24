#!/usr/bin/env -S PYTHONCOERCECLOCALE=0 python3
import os
import re
import runpy
import sys
from pathlib import Path

AGENTS_CLI = Path(__file__).resolve().parents[3]
FENCES = runpy.run_path(str(AGENTS_CLI / "scripts" / "parse-fences.py"))

USAGE = "usage: check-sections.py <doc-path> <template-path>"
SECTION_PREFIX = "## "
APPENDIX_LINE = re.compile(r"# Appendix[ \t]*")
PLAN_DIAGRAM_SECTIONS = {"## Technical Approach & High Level Architecture", "## General Flow"}
AS_IS, TO_BE = "## AS-IS", "## TO-BE"
ARCHITECTURE, INTERFACES, GENERAL_FLOW = "### Architecture", "### Interfaces & Boundaries", "### General Flow"
PLAN_SHAPE_HEADINGS = (AS_IS, TO_BE, ARCHITECTURE, INTERFACES, GENERAL_FLOW)
LEGACY_PLAN_SHAPE_HEADINGS = (AS_IS, TO_BE, "### Architecture & Interfaces", GENERAL_FLOW)
EXECUTIVE_SUMMARY, GLOSSARY = "## Executive Summary", "## Glossary"
CONTEXT_DIAGRAM = "## Context Diagram"
DOCUMENT_TITLE = re.compile(r"^# (?:Spec|Plan)\b")
PROD_CHECK = "Prod check after deploy:"


class CheckError(Exception):
    def __init__(self, status, lines):
        super().__init__(lines)
        self.status = status
        self.lines = lines


def main(args):
    if args in (["-h"], ["--help"]):
        print_help()
        return 0
    if len(args) != 2:
        print(USAGE, file=sys.stderr)
        return 2

    doc, template = args
    try:
        count = check_sections(doc=doc, template=template)
    except CheckError as error:
        write_stderr_lines(error.lines)
        return error.status
    print(f"OK: all {count} template sections present in {os.path.basename(doc)}.")
    return 0


def check_sections(*, doc, template):
    """Return how many distinct sections the template defines,
    once the doc holds each of them on the template's side of
    its '# Appendix' line."""
    for path in (doc, template):
        if not os.path.isfile(path):
            raise CheckError(2, [f"error: file not found: {path}"])
    doc_scanned = read_scanned_lines(doc)
    doc_lines = prose_lines(doc_scanned)
    template_lines = prose_lines(read_scanned_lines(template))

    template_sections = {line for line in template_lines if line.startswith(SECTION_PREFIX)}
    if not template_sections:
        raise CheckError(2, [f"error: template defines no '## ' sections: {template}"])
    doc_sections = {line for line in doc_lines if line.startswith(SECTION_PREFIX)}

    doc_name, template_name = os.path.basename(doc), os.path.basename(template)
    missing = sorted(template_sections - doc_sections)
    if missing:
        raise CheckError(
            1,
            [
                f"FAIL: sections defined by {template_name} but missing from {doc_name}:",
                *(f"  - {heading}" for heading in missing),
                "Write the heading with an 'N/A - <reason>' body rather than dropping it.",
            ],
        )
    if has_appendix_line(template_lines):
        check_appendix_sides(doc_lines=doc_lines, template_lines=template_lines, names=(doc_name, template_name))
    if {EXECUTIVE_SUMMARY, GLOSSARY}.issubset(template_sections):
        check_glossary_order(doc_lines)
    if EXECUTIVE_SUMMARY in template_sections and any(DOCUMENT_TITLE.match(line) for line in template_lines):
        check_production_metadata(doc_lines)
    if any(line == "# Plan" or line.startswith("# Plan:") for line in template_lines):
        check_plan(doc_lines, doc_scanned, template_lines)
    if CONTEXT_DIAGRAM in template_sections:
        check_leading_diagrams(scanned_lines=doc_scanned, required={CONTEXT_DIAGRAM})
    return len(template_sections)


def check_production_metadata(lines):
    title = next((index for index, line in enumerate(lines) if DOCUMENT_TITLE.match(line)), len(lines))
    first_section = next(index for index, line in enumerate(lines) if line.startswith(SECTION_PREFIX))
    choices = [index for index, line in enumerate(lines) if line.strip().startswith(PROD_CHECK)]
    if len(choices) == 1 and title < choices[0] < first_section:
        if lines[choices[0]].rstrip() in (f"{PROD_CHECK} yes", f"{PROD_CHECK} no"):
            return
    raise CheckError(1, [f"FAIL: put '{PROD_CHECK} yes' or '{PROD_CHECK} no' exactly once between the title and first section."])


def check_glossary_order(doc_lines):
    headings = [line for line in doc_lines if line.startswith(SECTION_PREFIX)]
    after_summary = headings.index(EXECUTIVE_SUMMARY) + 1
    if headings[after_summary:after_summary + 1] != [GLOSSARY]:
        raise CheckError(1, ["FAIL: ## Glossary must immediately follow ## Executive Summary."])


def check_plan(doc_lines, doc_scanned, template_lines):
    if set(PLAN_SHAPE_HEADINGS).issubset(template_lines):
        check_plan_shape(doc_lines, PLAN_SHAPE_HEADINGS)
        if LEGACY_PLAN_SHAPE_HEADINGS[2] in doc_lines:
            raise CheckError(1, [f"FAIL: replace {LEGACY_PLAN_SHAPE_HEADINGS[2]} with {ARCHITECTURE} and {INTERFACES}."])
        check_design_diagrams(doc_scanned)
    elif set(LEGACY_PLAN_SHAPE_HEADINGS).issubset(template_lines):
        check_plan_shape(doc_lines, LEGACY_PLAN_SHAPE_HEADINGS)
        check_leading_diagrams(scanned_lines=doc_scanned, required={AS_IS})
        check_leading_diagrams(scanned_lines=doc_scanned, required=set(LEGACY_PLAN_SHAPE_HEADINGS[2:]), depth=3)
    else:
        check_leading_diagrams(scanned_lines=doc_scanned, required=PLAN_DIAGRAM_SECTIONS.intersection(template_lines))


def check_plan_shape(doc_lines, headings):
    for heading in headings:
        if doc_lines.count(heading) != 1:
            raise CheckError(1, [f"FAIL: {heading} must occur exactly once."])
    check_heading_order(doc_lines, AS_IS, TO_BE)
    for first, second in zip(headings[2:], headings[3:]):
        check_heading_order(doc_lines, first, second)
    parent = None
    for line in doc_lines:
        if line.startswith(("# ", SECTION_PREFIX)):
            parent = line
        if line in headings[2:] and parent != TO_BE:
            raise CheckError(1, [f"FAIL: {line} must be under {TO_BE}."])


def check_design_diagrams(scanned_lines):
    bodies = dict(section_bodies(scanned_lines, 2))
    bodies.update(section_bodies(bodies[TO_BE], 3))
    for heading in (AS_IS, ARCHITECTURE, INTERFACES, GENERAL_FLOW):
        if not valid_design_diagram(bodies[heading]):
            raise CheckError(1, [f"FAIL: {heading} must open with one nonempty Mermaid diagram or use a standalone 'N/A - <reason>' body."])


def valid_design_diagram(body):
    if standalone_na(body):
        return True
    diagram_count = sum(event.event == "open" and event.tail.strip() == "mermaid" for _, event in body)
    return diagram_count == 1 and leading_mermaid(body)


def check_heading_order(lines, first, second):
    if lines.index(first) > lines.index(second):
        raise CheckError(1, [f"FAIL: {first} must precede {second}."])


def check_appendix_sides(*, doc_lines, template_lines, names):
    doc_name, template_name = names
    if not has_appendix_line(doc_lines):
        raise CheckError(
            1,
            [
                f"FAIL: {template_name} requires a '# Appendix' boundary line, but {doc_name} has none.",
                f"Write a literal '# Appendix' H1 line before {doc_name}'s AI-only sections.",
            ],
        )
    template_sides = heading_sides(template_lines)
    doc_sides = heading_sides(doc_lines)
    wrong_side = sorted(
        heading
        for heading, side in template_sides.items()
        if heading in doc_sides and doc_sides[heading] != side
    )
    if wrong_side:
        raise CheckError(
            1,
            [
                f"FAIL: sections on the wrong side of '# Appendix' in {doc_name}:",
                *(
                    f"  - {heading} is in the {doc_sides[heading]} but the template places it in the"
                    f" {template_sides[heading]}"
                    for heading in wrong_side
                ),
            ],
        )


def read_scanned_lines(path):
    with open(path, "rb") as document:
        text = document.read().decode("latin-1")
    lines = text.split("\n")
    if text.endswith("\n"):
        lines.pop()
    events, opener_line = FENCES["scan_fence_events"](lines, indent=True)
    if opener_line is not None:
        raise CheckError(2, [f"error: unclosed code fence opened at line {opener_line} in {path}"])
    return list(zip(lines, events))


def prose_lines(scanned_lines):
    return [line for line, event in scanned_lines if not event.in_fence and event.event != "close"]


def section_bodies(scanned_lines, depth):
    heading_prefixes = tuple("#" * level + " " for level in range(1, depth + 1))
    heading = None
    body = []
    for line, event in scanned_lines:
        if not event.in_fence and not event.event and line.startswith(heading_prefixes):
            if heading is not None:
                yield heading, body
            heading, body = line, []
        else:
            body.append((line, event))
    if heading is not None:
        yield heading, body


def standalone_na(body):
    lines = [line for line, _ in body if line.strip()]
    if lines and re.fullmatch(r" {0,3}---[ \t]*", lines[-1]):
        lines.pop()
    return len(lines) == 1 and re.fullmatch(r" {0,3}N/A -\s*\S.*", lines[0].rstrip()) is not None


def leading_mermaid(body):
    for index, (line, event) in enumerate(body):
        if not line.strip() or re.match(r" {0,3}#{3,6} ", line):
            continue
        if event.event != "open" or event.tail.strip() != "mermaid":
            return False
        first_content = next((event for content, event in body[index + 1:] if content.strip()), None)
        return first_content is not None and first_content.event != "close"
    return False


def check_leading_diagrams(*, scanned_lines, required, depth=2):
    invalid = {
        heading for heading, body in section_bodies(scanned_lines, depth)
        if heading in required and not standalone_na(body) and not leading_mermaid(body)
    }
    if invalid:
        raise CheckError(1, [
            "FAIL: sections must open with a nonempty Mermaid diagram:",
            *(f"  - {heading}" for heading in sorted(invalid)),
            "Place a Mermaid code block before the prose, or use a standalone 'N/A - <reason>' body.",
        ])


def has_appendix_line(lines):
    return any(APPENDIX_LINE.fullmatch(line) for line in lines)


def heading_sides(lines):
    """Map each '## ' heading to "body" or "appendix", by
    whether it follows the last '# Appendix' line seen."""
    sides, side = {}, "body"
    for line in lines:
        if APPENDIX_LINE.fullmatch(line):
            side = "appendix"
        elif line.startswith(SECTION_PREFIX):
            sides[line] = side
    return sides


def write_stderr_lines(lines):
    sys.stderr.buffer.write("".join(line + "\n" for line in lines).encode("latin-1"))


def print_help():
    print("""Usage: check-sections.py <doc-path> <template-path>

Checks that a doc keeps every '## ' section its template defines. When
the template has a '# Appendix' line, the doc must have one too, and
each shared section must sit on the same side of it as in the template.
Headings inside code fences are ignored. Specs and plans with Executive
Summary require a single 'Prod check after deploy: yes' or 'no' choice
between the document title and first section.
Templates with Executive Summary and Glossary require Glossary as the next
H2 after Executive Summary. A declared Context Diagram must open with a
nonempty Mermaid diagram or a standalone N/A reason.
Plan templates declaring AS-IS and TO-BE require them in that order, with
Architecture, Interfaces & Boundaries and General Flow under TO-BE, in that
order. Each opens with one nonempty Mermaid diagram or a standalone N/A
reason. Legacy plans keep their declared architecture and flow checks.

stdin: unused
stdout: an OK line naming the template section count
stderr: each missing, misplaced or invalid section
exit: 0 when every section is valid, 1 for a missing, misplaced or
      invalid section, 2 for bad usage, a missing file, a template
      with no sections or an unclosed code fence""")


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

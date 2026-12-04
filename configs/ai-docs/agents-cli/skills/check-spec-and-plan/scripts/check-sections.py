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
    doc_lines = read_prose_lines(doc)
    template_lines = read_prose_lines(template)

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
    return len(template_sections)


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


def read_prose_lines(path):
    """Return the file's lines outside every column-zero code
    fence, failing on a fence left open."""
    with open(path, "rb") as document:
        text = document.read().decode("latin-1")
    lines = text.split("\n")
    if text.endswith("\n"):
        lines.pop()
    events, opener_line = FENCES["scan_fence_events"](lines)
    if opener_line is not None:
        raise CheckError(2, [f"error: unclosed code fence opened at line {opener_line} in {path}"])
    return [line for line, event in zip(lines, events) if not event.in_fence and event.event != "close"]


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
Headings inside code fences are ignored.

stdin: unused
stdout: an OK line naming the template section count
stderr: each missing or misplaced section
exit: 0 when every section is present and placed, 1 for a missing or
      misplaced section, 2 for bad usage, a missing file, a template
      with no sections or an unclosed code fence""")


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

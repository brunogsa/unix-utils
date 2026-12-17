#!/usr/bin/env python3
"""check-ac-item-coverage.py - check that a spec's edge and
failure item lists and its corner and failure acceptance
criteria cite each other.

Reads the spec template's shape under `## Testable Acceptance
Criteria`:
  - `- **E<n>:** <item>` edge items, under `#### Corner cases`
  - `- **F<n>:** <item>` failure items, under
    `#### Failure modes`
  - `**Covers:** E1, F2` under each `### UTAC-<n>:` title; a
    legacy acceptance-criterion heading fails, naming the
    rename-criterion-ids.py command

Fails when:
  - the section is missing, or lists no E item or no F item
  - an item is cited by no Covers line and its text is not
    `N/A - <reason>`
  - a corner or failure AC has no Covers line, or cites no item
    of its own list (E for corner, F for failure)
  - a Covers line cites an item no list defines

Usage:
  check-ac-item-coverage.py <spec>

stdout: one `<file>[:<line>]: <finding>` per finding
stderr: a diagnostic on a usage error or an unreadable file
exit: 0 no finding; 1 at least one finding; 2 usage error, or
      the file missing, unreadable or not valid UTF-8
"""

import importlib
import importlib.util
import re
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
USAGE = "usage: check-ac-item-coverage.py <spec>"

TAC_HEADING = re.compile(r"^## Testable Acceptance Criteria[ \t]*$")
SECTION_END = re.compile(r"^#{1,2} ")
CATEGORY_HEADING = re.compile(r"^#### (.+?)[ \t]*$")
ITEM = re.compile(r"^[ \t]*- \*\*([EF]\d+):\*\*[ \t]*(.*)$")
COVERS = re.compile(r"^\*\*Covers:\*\*(.*)$")
ITEM_TOKEN = re.compile(r"\b[EF]\d+\b")
NOT_APPLICABLE = re.compile(r"^N/A - \S")

# Each category names the item list its criteria must cite.
CATEGORY_PREFIXES = {"corner cases": "E", "failure modes": "F"}
CATEGORY_NAMES = {"E": "corner case", "F": "failure mode"}
LIST_NAMES = {"E": "edge item under Corner cases", "F": "failure item under Failure modes"}

PARSE_FENCES = SCRIPT_DIR.parents[2] / "scripts" / "parse-fences.py"
_spec = importlib.util.spec_from_file_location("parse_fences", PARSE_FENCES)

try:
    if _spec is None or _spec.loader is None:
        raise ImportError("no import spec")
    parse_fences = importlib.util.module_from_spec(_spec)
    _spec.loader.exec_module(parse_fences)
except Exception as error:
    print(f"check-ac-item-coverage.py: cannot load {PARSE_FENCES}: {error}", file=sys.stderr)
    sys.exit(2)

sys.path.insert(0, str(SCRIPT_DIR.parents[2] / "scripts" / "plan_tasks"))
criterion_grammar = importlib.import_module("criterion_grammar")


class Criterion:
    def __init__(self, *, name, line, prefix):
        self.name = name
        self.line = line
        self.prefix = prefix
        self.covers = None


class Section:
    def __init__(self):
        self.items = {}
        self.criteria = []
        self.legacy_lines = []


def read_section_lines(lines):
    """(line number, text) pairs of the unfenced lines inside
    the Testable Acceptance Criteria section, or None when the
    spec has no such section."""
    in_fence, fence_char, fence_len = False, "", 0
    in_section = False
    found = False
    section_lines = []
    for number, text in enumerate(lines, start=1):
        was_fenced = in_fence
        in_fence, fence_char, fence_len = parse_fences.toggle_fence(text, in_fence, fence_char, fence_len)
        if was_fenced or in_fence:
            continue
        if SECTION_END.match(text):
            in_section = bool(TAC_HEADING.match(text))
            found = found or in_section
            continue
        if in_section:
            section_lines.append((number, text))
    return section_lines if found else None


def parse_section(section_lines):
    section = Section()
    prefix = None
    for number, text in section_lines:
        category = CATEGORY_HEADING.match(text)
        if category:
            prefix = CATEGORY_PREFIXES.get(category.group(1).lower())
            continue
        heading = criterion_grammar.CRITERION_HEADING.match(text)
        if heading and criterion_grammar.KIND_BY_PREFIX[heading.group("prefix")] == "legacy":
            section.legacy_lines.append(number)
            continue
        if heading:
            section.criteria.append(Criterion(name=heading.group("id"), line=number, prefix=prefix))
            continue
        item = ITEM.match(text)
        if item:
            section.items[item.group(1)] = (number, item.group(2).strip())
            continue
        covers = COVERS.match(text)
        if covers and section.criteria:
            section.criteria[-1].covers = ITEM_TOKEN.findall(covers.group(1))
    return section


def find_list_gaps(section):
    present = {token[0] for token in section.items}
    return [
        f"lists no **{prefix}<n>:** {LIST_NAMES[prefix]}; list one, or one marked N/A - <reason>"
        for prefix in ("E", "F")
        if prefix not in present
    ]


def find_uncited_items(section):
    cited = {token for criterion in section.criteria for token in criterion.covers or []}
    return [
        (line, f"{token} is cited by no AC's **Covers:** line and not marked N/A - <reason>")
        for token, (line, text) in section.items.items()
        if token not in cited and not NOT_APPLICABLE.match(text)
    ]


def find_criterion_findings(section):
    findings = []
    for criterion in section.criteria:
        covers = criterion.covers or []
        findings.extend(
            (criterion.line, f"{criterion.name} cites {token}, which no item list defines")
            for token in covers
            if token not in section.items
        )
        if criterion.prefix is None:
            continue
        kind = f"{criterion.name} ({CATEGORY_NAMES[criterion.prefix]})"
        cites_own_list = any(token.startswith(criterion.prefix) and token in section.items for token in covers)
        if criterion.covers is None:
            findings.append((criterion.line, f"{kind} has no **Covers:** line under its title"))
        elif not cites_own_list:
            findings.append((criterion.line, f"{kind} cites no **{criterion.prefix}<n>:** item of its own list"))
    return findings


def find_findings(path, lines):
    section_lines = read_section_lines(lines)
    if section_lines is None:
        return [f"{path}: has no ## Testable Acceptance Criteria section"]
    section = parse_section(section_lines)
    located = sorted(find_uncited_items(section) + find_criterion_findings(section))
    legacy = [criterion_grammar.legacy_failure(path, line, "heading") for line in section.legacy_lines]
    return (
        legacy
        + [f"{path}: {gap}" for gap in find_list_gaps(section)]
        + [f"{path}:{line}: {message}" for line, message in located]
    )


def read_lines(path):
    try:
        return Path(path).read_text(encoding="utf-8").splitlines()
    except FileNotFoundError:
        print(f"error: file not found: {path}", file=sys.stderr)
    except (OSError, UnicodeDecodeError) as error:
        print(f"error: cannot read {path}: {error}", file=sys.stderr)
    sys.exit(2)


def main(args):
    if args in (["-h"], ["--help"]):
        print(USAGE)
        return 0
    if len(args) != 1 or args[0].startswith("-"):
        print(USAGE, file=sys.stderr)
        return 2
    findings = find_findings(args[0], read_lines(args[0]))
    for finding in findings:
        print(finding)
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

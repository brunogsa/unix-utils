#!/usr/bin/env python3

import re
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPT_DIR))
import criterion_grammar
from document_checks import DOC_KIND, read_first_heading_line

USAGE = """usage: check-ac-item-coverage.py <spec-or-plan>
Validate the Happy Path, Failure Scenarios and Corner Cases groups under
Testable Acceptance Criteria. Plans group ##### criteria by kind, with the
copied user groups in one closed details block and the delivery groups visible.
Specs use #### titles. Empty groups contain only None.
Failure and corner criteria cite their own inventory items
on a Covers line immediately below the criterion heading.
exit: 0 valid, 1 findings, 2 usage or read error"""

TAC_HEADING = re.compile(r"^## Testable Acceptance Criteria[ \t]*$")
SECTION_END = re.compile(r"^#{1,2} ")
DETAILS_TAG = re.compile(r"</?details\b[^>]*>", re.IGNORECASE)
ITEM = re.compile(r"^[ \t]*- \*\*([EF]\d+):\*\*[ \t]*(.*)$")
COVERS = re.compile(r"^\*\*Covers:\*\*(.*)$")
ITEM_TOKEN = re.compile(r"\b[EF]\d+\b")
NOT_APPLICABLE = re.compile(r"^N/A - \S")

CATEGORY_PREFIXES = {"Happy Path": None, "Failure Scenarios": "F", "Corner Cases": "E"}
CATEGORY_NAMES = {"E": "corner case", "F": "failure mode"}

USER = criterion_grammar.USER_SECTION
DELIVERY = criterion_grammar.DELIVERY_SECTION
PLAN_PREFIXES = {USER: "UTAC", DELIVERY: "DTAC"}


class Criterion:
    def __init__(self, *, name, line, prefix):
        self.name = name
        self.line = line
        self.prefix = prefix
        self.covers = None


class Section:
    def __init__(self, plan_prefix=None):
        self.plan_prefix = plan_prefix
        self.group_marker = "#### " if plan_prefix else "### "
        self.title_marker = "#" + self.group_marker
        self.items = {}
        self.criteria = []
        self.legacy_lines = []
        self.findings = []


def read_section_lines(lines):
    in_section = False
    found = False
    section_lines = []
    for number, text in lines:
        if SECTION_END.match(text):
            in_section = bool(TAC_HEADING.match(text))
            found = found or in_section
            continue
        if in_section:
            section_lines.append((number, text))
    return section_lines if found else None


def plan_sections(lines, *, plan_only):
    expected = [DELIVERY] if plan_only else [USER, DELIVERY]
    headings = [(index, text.rstrip()) for index, (_, text) in enumerate(lines) if text.startswith("### ")]
    if [title for _, title in headings] != expected:
        number = lines[headings[0][0]][0] if headings else 1
        section = Section()
        section.findings.append((number, "expected these plan headings in order: " + ", ".join(expected)))
        return [section]
    sections = []
    for index, (start, title) in enumerate(headings):
        end = headings[index + 1][0] if index + 1 < len(headings) else len(lines)
        section = Section(PLAN_PREFIXES[title])
        contents = lines[start + 1:end]
        if title == USER:
            contents = user_groups(heading=lines[start], lines=contents, section=section)
        check_plan_details(contents, section=section)
        parse_groups(contents, section=section, require_criterion=title == USER or plan_only)
        sections.append(section)
    check_preamble(lines[:headings[0][0]], section=sections[0])
    return sections


def details_tags(text):
    return DETAILS_TAG.findall(criterion_grammar.mask_inline_code(text))


def check_preamble(lines, *, section):
    tags = []
    for number, text in lines:
        tags.extend(details_tags(text))
        if text.startswith("#") or ITEM.match(text) or COVERS.match(text):
            section.findings.append((number, "place groups and inventory under the plan's criterion kind"))
    if tags and tags != ["<details>", "</details>"]:
        section.findings.append((lines[0][0], "close the scoring legend details before the plan groups"))


def user_groups(*, heading, lines, section):
    contents = [(number, text) for number, text in lines if text.strip()]
    is_wrapped = (
        len(contents) >= 3
        and contents[0][1].strip() == "<details>"
        and re.fullmatch(r"<summary>\s*\S.*</summary>", contents[1][1].strip())
        and criterion_grammar.user_section_close([heading, *contents]) == contents[-1][0]
    )
    if not is_wrapped:
        section.findings.append((heading[0], "wrap all user groups in one closed <details> block with a summary"))
        return lines
    return contents[2:-1]


def check_plan_details(lines, *, section):
    depth = 0
    in_criterion = False
    for number, text in lines:
        if criterion_grammar.ANY_HEADING.match(text):
            if depth:
                section.findings.append((number, "keep group and criterion headings outside additional details blocks"))
            in_criterion = bool(criterion_grammar.CRITERION_HEADING.match(text))
        for tag in details_tags(text):
            if not in_criterion:
                section.findings.append((number, "place details blocks only inside individual entries under each group"))
                return
            depth += -1 if tag.startswith("</") else 1
            if depth < 0:
                section.findings.append((number, "unexpected closing details tag"))
                return
    if depth:
        section.findings.append((lines[-1][0], "close all criterion details blocks"))


def split_groups(section_lines, section):
    groups = []
    for number, text in section_lines:
        heading = criterion_grammar.CRITERION_HEADING.match(text)
        if text.startswith(section.group_marker) and not heading:
            groups.append((number, text.removeprefix(section.group_marker).rstrip(), []))
        elif section.plan_prefix and not heading and criterion_grammar.ANY_HEADING.match(text):
            section.findings.append((number, f"expected a {section.title_marker}{section.plan_prefix}-n: title or a group like #### Happy Path"))
        elif groups:
            groups[-1][2].append((number, text))
        elif heading or ITEM.match(text) or COVERS.match(text):
            section.findings.append((number, "place criteria and inventory inside the Happy Path, Failure Scenarios or Corner Cases groups"))
            if heading and criterion_grammar.KIND_BY_PREFIX[heading.group("prefix")] == "legacy":
                section.legacy_lines.append(number)
    return groups


def check_group_order(groups, section):
    expected = list(CATEGORY_PREFIXES)
    actual = [name for _, name, _ in groups]
    if actual == expected:
        return
    line = groups[0][0] if groups else 1
    headings = ", ".join(section.group_marker + name for name in expected)
    section.findings.append((line, f"expected exactly {headings} in that order"))


def record_item(section, number, item, prefix, has_criterion):
    token, description = item.groups()
    if token[0] != prefix or has_criterion or not description.strip():
        section.findings.append((number, f"{token}: put a nonempty inventory item before criteria in its own group"))
        return
    if token in section.items:
        section.findings.append((number, f"{token}: define each inventory item once"))
        return
    section.items[token] = (number, description.strip())


def record_criterion(section, number, text, heading, prefix):
    if criterion_grammar.KIND_BY_PREFIX[heading.group("prefix")] == "legacy":
        section.legacy_lines.append(number)
    if not text.startswith(section.title_marker):
        section.findings.append((number, f"use a {section.title_marker}criterion heading within its group"))
    if section.plan_prefix and heading.group("prefix") != section.plan_prefix:
        section.findings.append((number, f"{heading.group('id')}: this subsection requires {section.plan_prefix} criteria"))
    criterion = Criterion(name=heading.group("id"), line=number, prefix=prefix)
    section.criteria.append(criterion)
    return criterion


def record_covers(section, number, covers, criterion):
    if criterion is None or number != criterion.line + 1:
        section.findings.append((number, "place **Covers:** directly under its criterion heading"))
        return
    tokens = ITEM_TOKEN.findall(covers.group(1))
    if not tokens or not re.fullmatch(r"\s*[EF]\d+(?:\s*,\s*[EF]\d+)*\s*", covers.group(1)):
        section.findings.append((number, "**Covers:** must contain a comma-separated list of inventory IDs"))
    criterion.covers = tokens


def read_group_entries(lines, section, prefix):
    criterion = None
    for number, text in lines:
        heading = criterion_grammar.CRITERION_HEADING.match(text)
        item = ITEM.match(text)
        covers = COVERS.match(text)
        if heading:
            criterion = record_criterion(section, number, text, heading, prefix)
        elif item:
            record_item(section, number, item, prefix, criterion is not None)
        elif covers:
            record_covers(section, number, covers, criterion)
    return criterion is not None


def check_group(group, section):
    number, name, lines = group
    if name not in CATEGORY_PREFIXES:
        return
    contents = [(line, text.strip()) for line, text in lines if text.strip()]
    if contents and contents[-1][1] == "---":
        contents.pop()
    if [text for _, text in contents] == ["None"]:
        return
    if any(text in ("None", "None.") for _, text in contents):
        section.findings.append((number, f"{name}: use literal None alone for an empty group"))
    prefix = CATEGORY_PREFIXES[name]
    if prefix and (not contents or not ITEM.match(contents[0][1])):
        section.findings.append((number, f"{name}: start with a **{prefix}<n>:** inventory item before criteria"))
    item_count = len(section.items)
    has_criterion = read_group_entries(lines, section, prefix)
    if not has_criterion:
        section.findings.append((number, f"{name}: add a {section.title_marker}criterion or literal None"))
    if prefix and len(section.items) == item_count:
        section.findings.append((number, f"{name}: list a **{prefix}<n>:** item before criteria, or use literal None"))


def parse_groups(section_lines, *, section, require_criterion):
    groups = split_groups(section_lines, section)
    check_group_order(groups, section)
    for group in groups:
        check_group(group, section)
    if require_criterion and not section.criteria:
        line = groups[0][0] if groups else 1
        section.findings.append((line, "at least one acceptance criterion is required; all groups cannot be None"))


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
        findings.extend(
            (criterion.line, f"{criterion.name} cites {token}; **Covers:** must cite its own group")
            for token in covers
            if not criterion.prefix or not token.startswith(criterion.prefix)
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


def find_findings(path, text):
    lines = list(criterion_grammar.unfenced_lines(text))
    section_lines = read_section_lines(lines)
    if section_lines is None:
        return [f"{path}: has no ## Testable Acceptance Criteria section"]
    kind = DOC_KIND.match(read_first_heading_line(text))
    if kind and kind.group(1) == "Plan":
        sections = plan_sections(section_lines, plan_only=criterion_grammar.is_plan_only(lines))
    else:
        sections = [Section()]
        parse_groups(section_lines, section=sections[0], require_criterion=True)
    findings = []
    for section in sections:
        located = sorted(section.findings + find_uncited_items(section) + find_criterion_findings(section))
        findings.extend(criterion_grammar.legacy_failure(path, line, "heading") for line in section.legacy_lines)
        findings.extend(f"{path}:{line}: {message}" for line, message in located)
    return findings


def read_document(path):
    try:
        return Path(path).read_text(encoding="utf-8")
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
    findings = find_findings(args[0], read_document(args[0]))
    for finding in findings:
        print(finding)
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

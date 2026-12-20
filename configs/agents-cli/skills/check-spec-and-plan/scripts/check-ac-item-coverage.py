#!/usr/bin/env python3

import importlib
import importlib.util
import re
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
USAGE = """usage: check-ac-item-coverage.py <spec-or-plan>
Validate the Happy Path, Failure Scenarios and Corner Cases groups under
Testable Acceptance Criteria. Each group contains #### criterion headings
or literal None. Failure and corner criteria cite their own inventory items
on a Covers line immediately below the criterion heading.
exit: 0 valid, 1 findings, 2 usage or read error"""

TAC_HEADING = re.compile(r"^## Testable Acceptance Criteria[ \t]*$")
SECTION_END = re.compile(r"^#{1,2} ")
CATEGORY_HEADING = re.compile(r"^### (.+?)[ \t]*$")
ITEM = re.compile(r"^[ \t]*- \*\*([EF]\d+):\*\*[ \t]*(.*)$")
COVERS = re.compile(r"^\*\*Covers:\*\*(.*)$")
ITEM_TOKEN = re.compile(r"\b[EF]\d+\b")
NOT_APPLICABLE = re.compile(r"^N/A - \S")

# Each category names the item list its criteria must cite.
CATEGORY_PREFIXES = {"Happy Path": None, "Failure Scenarios": "F", "Corner Cases": "E"}
CATEGORY_NAMES = {"E": "corner case", "F": "failure mode"}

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
        self.findings = []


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


def split_groups(section_lines, section):
    groups = []
    for number, text in section_lines:
        heading = criterion_grammar.CRITERION_HEADING.match(text)
        category = CATEGORY_HEADING.match(text)
        if category and not heading:
            groups.append((number, category.group(1), []))
        elif groups:
            groups[-1][2].append((number, text))
        elif heading or ITEM.match(text) or COVERS.match(text):
            section.findings.append((number, "place criteria and inventory inside the ### Happy Path, Failure Scenarios or Corner Cases groups"))
            if heading and criterion_grammar.KIND_BY_PREFIX[heading.group("prefix")] == "legacy":
                section.legacy_lines.append(number)
    return groups


def check_group_order(groups, section):
    expected = list(CATEGORY_PREFIXES)
    actual = [name for _, name, _ in groups]
    if actual == expected:
        return
    line = groups[0][0] if groups else 1
    section.findings.append((line, "expected exactly ### Happy Path, ### Failure Scenarios, ### Corner Cases in that order"))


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
    if not text.startswith("#### "):
        section.findings.append((number, "use a #### criterion heading within its group"))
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
        section.findings.append((number, f"{name}: add a #### criterion or literal None"))
    if prefix and len(section.items) == item_count:
        section.findings.append((number, f"{name}: list a **{prefix}<n>:** item before criteria, or use literal None"))


def parse_section(section_lines):
    section = Section()
    groups = split_groups(section_lines, section)
    check_group_order(groups, section)
    for group in groups:
        check_group(group, section)
    if not section.criteria:
        line = groups[0][0] if groups else 1
        section.findings.append((line, "at least one acceptance criterion is required; all groups cannot be None"))
    return section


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


def find_findings(path, lines):
    section_lines = read_section_lines(lines)
    if section_lines is None:
        return [f"{path}: has no ## Testable Acceptance Criteria section"]
    section = parse_section(section_lines)
    located = sorted(section.findings + find_uncited_items(section) + find_criterion_findings(section))
    legacy = [criterion_grammar.legacy_failure(path, line, "heading") for line in section.legacy_lines]
    return (
        legacy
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

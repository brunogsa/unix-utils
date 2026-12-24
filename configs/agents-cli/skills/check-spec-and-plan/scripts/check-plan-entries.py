#!/usr/bin/env python3

import re
import runpy
import sys
from collections import Counter
from pathlib import Path
from typing import NamedTuple

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import criterion_grammar
from document_checks import run_document_check, section_reader

USAGE = "usage: check-plan-entries.py <plan>"
PR_FIELDS = ("Deliverable", "Tasks", "Dependencies", "Acceptance criteria", "Tests", "Proofs", "Launch strategy", "Rollback")
TASK_FIELDS = ("Dependencies", "Brief Description", "Verification")
ANCHOR = re.compile(r'<a id="([\w-]+)"></a>')
STATUS = section_reader()["STATUS"]
NON_CODE = re.compile(r"^### (\d+)\. " + STATUS + r"\[(Gate|Clarify|Direct)\]", re.M)
TASK_MARKERS = re.compile(STATUS + r"(?:\[(?:Feature|Refactor|Task)\][ \t]*)?")
SPLIT_TITLE = section_reader()["SPLIT_TITLE"]
entry_anchor = section_reader()["entry_anchor"]
ENTRY = re.compile(r"### (PR-)?(\d+)\. (.+)")
FIELD = section_reader()["FIELD"]
linked_bullet = section_reader()["linked_bullet"]
unescape = section_reader()["ESCAPED_PUNCTUATION"]
check_small_paragraphs = runpy.run_path(str(HERE / "check-section-limits.py"))["check_small_paragraphs"]


def print_help():
    print(USAGE)
    print("Verify collapsed task and PR entries, descriptions, verification lists, local links and milestone entry requirements.")
    print("Exit 0 on success, 1 for violations and 2 for usage or input errors.")


def section(text, *, name):
    match = re.search(rf"^## {name}[ \t]*\n(.*?)(?=^#{{1,2}} |\Z)", text, re.M | re.S)
    return match[1] if match else ""


def heading_slug(title):
    return "#" + re.sub(r"[^\w -]", "", title.lower()).replace(" ", "-")


def evidence_owner(anchor, *, tac, lines):
    if not tac:
        return False
    prefix, number = tac.split(":", 1)[0].split("-")
    owner = "user-" if prefix == "UTAC" else ""
    expected = {
        f"{owner}tests-{number}": criterion_grammar.TESTS_MARKER,
        f"{owner}proofs-{number}": criterion_grammar.PROOFS_MARKER,
    }
    return anchor in expected and lines == ["<details>", expected[anchor]]


class Targets(NamedTuple):
    entries: dict
    task_labels: dict
    criteria: dict
    evidence: dict
    outside_pr: dict


def evidence_links(text):
    links = {}
    tac = ""
    lines = [line for line in text.splitlines() if line.strip()]
    for i, line in enumerate(lines):
        if criterion_grammar.ANY_HEADING.match(line):
            criterion = criterion_grammar.CRITERION_HEADING.match(line)
            tac = unescape.sub(r"\1", f"{criterion['id']}: {criterion['title']}") if criterion else ""
        anchor = ANCHOR.fullmatch(line)
        if not anchor or not tac:
            continue
        adjacent = [lines[i + 1:i + 3], lines[max(0, i - 2):i]]
        if any(evidence_owner(anchor[1], tac=tac, lines=pair) for pair in adjacent):
            links["#" + anchor[1]] = tac
    return links


def heading_links(text, *, pattern):
    links = {}
    previous = ""
    for line in text.splitlines():
        if not line.strip():
            continue
        heading = pattern.match(line)
        if heading:
            title = line.lstrip("# ")
            if pattern is ENTRY:
                target = (heading[1] or "Task ") + heading[2]
            else:
                target = unescape.sub(r"\1", f"{heading['id']}: {heading['title']}")
                links[heading_slug(title)] = target
            anchor = ANCHOR.fullmatch(previous)
            if anchor:
                links["#" + anchor[1]] = target
        previous = line
    return links


def collect_targets(text, *, tasks, prs):
    criteria = section(text, name="Testable Acceptance Criteria")
    evidence = evidence_links(criteria)
    if re.search(r'^(?:<a id="task-review"></a>|#{1,6} Task review)$', text, re.M | re.I):
        evidence["#task-review"] = "review"
    return Targets(
        entries=heading_links(tasks, pattern=ENTRY) | heading_links(prs, pattern=ENTRY),
        task_labels={
            f"Task {number}": f"Task {number}. " + unescape.sub(r"\1", TASK_MARKERS.sub("", title, count=1))
            for number, title in re.findall(r"^### (\d+)\. (.+)", tasks, re.M)
        },
        criteria=heading_links(criteria, pattern=criterion_grammar.CRITERION_HEADING),
        evidence=evidence,
        outside_pr={"Task " + number: tag for number, tag in NON_CODE.findall(tasks)},
    )


def read_fields(body, *, names, problems):
    lines = [line for line in body.splitlines() if not ANCHOR.fullmatch(line)]
    content = "\n".join(lines).strip().removesuffix("\n---").rstrip()
    wrapper = re.fullmatch(r"<details>\n<summary>([^\n]+)</summary>\n\n(.+)\n</details>", content, re.S)
    if not wrapper or re.search(r"</?(details|summary)\b", criterion_grammar.mask_inline_code(wrapper[2]), re.I):
        problems.append("wrap the body in one closed details block with a summary")
        return {}
    fields = {}
    current = None
    lines = wrapper[2].splitlines()
    for i, line in enumerate(lines):
        marker = FIELD.fullmatch(line)
        if marker:
            current = marker[1]
            invalid_label = current in fields or marker[2] or i + 1 >= len(lines) or lines[i + 1].strip()
            if current in names and invalid_label:
                problems.append(f"give {current} its own label once, then a blank line")
            fields[current] = []
        elif current:
            fields[current].append(line)
    for name in names:
        if not any(line.strip() for line in fields.get(name, [])):
            problems.append(f"missing {name}")
    return fields


def check_task(fields, *, problems):
    prose = "\n".join(fields.get("Brief Description", [])).strip()
    if re.search(r"^[ \t]*(?:(?:[-+*#>]|\d+[.)])(?:[ \t]|$)|<)", prose, re.M):
        problems.append("Brief Description must be prose")
    paragraphs = [" ".join(part.split()) for part in re.split(r"\n\s*\n", prose) if part]
    problems.extend(check_small_paragraphs("Brief Description", paragraphs, max_paragraphs=2))
    bullets = [line for line in fields.get("Verification", []) if line.strip()]
    valid_list = all(re.fullmatch(r"(?:  )*- \S.*", line) for line in bullets)
    if bullets and (not bullets[0].startswith("- ") or not valid_list):
        problems.append("use bullets and optional sub-bullets for Verification")


def local_entry(link, *, targets):
    if not link:
        return None
    label, anchor = link
    match = section_reader()["ENTRY_LINK"].fullmatch(label)
    dest = targets.entries.get(anchor)
    return dest if match and match[1] + match[2] == dest else None


def entry_requirements(text, *, targets):
    metadata = re.split(r"^## ", text, maxsplit=1, flags=re.M)[0]
    milestone = re.search(r"^Milestone:[ \t]*(.*)$", metadata, re.M)
    if not milestone:
        return []
    if len(re.findall(r"^## Entry requirements[ \t]*$", text, re.M)) != 1:
        return ["expected exactly one Entry requirements section"]
    block = section(text, name="Entry requirements")
    bullets = [line.strip() for line in block.splitlines() if re.match(r"^\s*[-*+] ", line)]
    if bullets == ["- none"]:
        return []
    if not bullets:
        return ["Entry requirements needs linked prerequisites or '- none'"]
    problems = []
    for line in bullets:
        parts = re.fullmatch(r"(- \[.+\]\(#[^\s()]+\)) (.+)", line)
        if not parts or not local_entry(linked_bullet(parts[1]), targets=targets):
            problems.append(f"Entry requirements needs a local task or PR link: {line}")
            continue
        outside = parts[2].removeprefix("requires ")
        ids = re.findall(r"\b([\w-]+) (?:T|Task |PR-)\d+\b", outside)
        if not ids or milestone[1].strip() in ids:
            problems.append(f"Entry requirements needs an outside milestone and task or PR ID: {line}")
    return problems


class EntryLinks(NamedTuple):
    targets: Targets
    pr: bool
    split: bool
    shipped: set
    covered: set

    def evidence_matches(self, name, anchor):
        task = self.targets.entries.get(anchor, "")
        if task.startswith("Task "):
            return self.split or task in self.shipped
        owner = self.targets.evidence.get(anchor)
        if owner == "review":
            return name == "Proofs"
        prefixes = ("#" + name.lower() + "-", "#user-" + name.lower() + "-")
        return owner in self.covered and anchor.startswith(prefixes)

    def entry_matches(self, name, link):
        dest = local_entry(link, targets=self.targets)
        if not dest:
            return False
        if name == "Tasks":
            return link[0] == self.targets.task_labels.get(dest) and dest not in self.targets.outside_pr
        if self.pr:
            return dest.startswith("PR-") or self.targets.outside_pr.get(dest) == "Gate"
        return dest.startswith("Task ")

    def matches(self, name, link):
        if not link:
            return False
        label, anchor = link
        if name == "Acceptance criteria":
            return label == self.targets.criteria.get(anchor)
        if name in ("Tests", "Proofs"):
            return self.evidence_matches(name, anchor)
        return self.entry_matches(name, link)


def check_links(fields, *, links, problems):
    names = ("Tasks", "Dependencies", "Acceptance criteria", "Tests", "Proofs") if links.pr else ("Dependencies",)
    for name in names:
        lines = [line for line in fields.get(name, []) if line.strip()]
        allow_none = name == "Dependencies" or (name == "Tasks" and links.split)
        if allow_none and lines == ["- none"]:
            continue
        for line in lines:
            link = linked_bullet(line)
            if not links.matches(name, link):
                problems.append(f"{name} needs one matching local link per bullet: {line}")
            elif name == "Tasks":
                links.shipped.add(links.targets.entries[link[1]])
            elif name == "Acceptance criteria":
                links.covered.add(link[0])


def entry_problems(entry, *, name, targets):
    title, _, body = entry.partition("\n")
    match = ENTRY.fullmatch("### " + title)
    pr = name == "PR"
    if not match or bool(match[1]) != pr:
        return [f"unexpected {name} heading: {title}"]
    problems = []
    expected_id = entry_anchor(name, number=match[2])
    if targets.entries.get(expected_id) != (match[1] or "Task ") + match[2]:
        problems.append(f"put the {expected_id} anchor before the heading")
    fields = read_fields(body, names=PR_FIELDS if pr else TASK_FIELDS, problems=problems)
    if not pr:
        check_task(fields, problems=problems)
    split = bool(SPLIT_TITLE.fullmatch(match[3]))
    links = EntryLinks(targets=targets, pr=pr, split=split, shipped=set(), covered=set())
    check_links(fields, links=links, problems=problems)
    return [f"{title}: {problem}" for problem in problems]


def check_entries(path, text, kind):
    text = "\n".join(line for _, line in criterion_grammar.unfenced_lines(text))
    tasks = section(text, name="Task Breakdown")
    prs = section(text, name="PR Breakdown")
    targets = collect_targets(text, tasks=tasks, prs=prs)
    anchors = Counter(match[1] for line in text.splitlines() if (match := ANCHOR.fullmatch(line)))
    findings = [f"duplicate anchor #{anchor}" for anchor, count in anchors.items() if count > 1]
    findings.extend(entry_requirements(text, targets=targets))
    for name, block in (("Task", tasks), ("PR", prs)):
        preamble, *entries = re.split(r"(?m)^### ", block)
        if not entries or re.search(r"</?details\b", preamble, re.I):
            findings.append(f"{name} Breakdown needs visible headings outside details")
        for entry in entries:
            findings.extend(entry_problems(entry, name=name, targets=targets))
    for finding in findings:
        print(f"{path}: {finding}")
    return int(bool(findings))


def main(args):
    return run_document_check(args, usage=USAGE, print_help=print_help, check=check_entries)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

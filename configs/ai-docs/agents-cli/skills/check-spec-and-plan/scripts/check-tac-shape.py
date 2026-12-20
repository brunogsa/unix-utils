#!/usr/bin/env python3
import re
import sys
from functools import partial
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import criterion_grammar
from document_checks import run_document_check

USAGE = "usage: check-tac-shape.py <doc>"

FIRST_STEP, LAST_STEP = 1, 7
AFTER_DEPLOY_STEP = 7
PLAN_ONLY_HEADER = re.compile(r"^Spec:[ \t]*N/A\b", re.MULTILINE)
CRITERION_CAP = 64
SCENARIO_WORDS = ("given", "when", "then")
EARS_KEYWORD = re.compile(r"\bshall\b")
EARS_RULE = "skills/spec-standards/SKILL.md 'EARS titles'"
SCENARIO_MARKER = "<summary>Scenario in Gherkin</summary>"
DETAILS_SECTION = re.compile(r"<details>\n(?P<summary><summary>[^\n]+</summary>)\n(?P<body>.+?)\n</details>(?:\n|$)", re.DOTALL)
SECTION_TAG = re.compile(r"</?(?:details|summary)\b", re.IGNORECASE)


def print_help():
    print("""check-tac-shape.py - check the shape of every criterion entry in a spec or plan

Usage:
  check-tac-shape.py <doc>

Each UTAC or DTAC entry needs an EARS title holding the word "shall",
and separate closed details blocks in this order: Scenario in Gherkin,
Automated tests (plans only), and Proofs. Each block must be nonempty.
The scenario holds Given, When and Then, and every Proofs leaf names
a step from 1 to 7 and a why. Review-only plans may explain N/A in Automated tests.
An after-deploy leaf sits at step 7 and names who checks and when.
A spec declares no DTAC, and no criterion number is declared twice.
A document holds at most 64 criteria: a spec counts its UTACs, a plan
whose Spec line reads N/A counts UTACs and DTACs together, and any other
plan counts its DTACs only, since it copies its spec's UTACs.

stdout: one `<doc>:<line>: <criterion id>: <problem>` per problem
stderr: a diagnostic on a usage error or an unreadable document
exit: 0 every entry well formed; 1 at least one problem; 2 usage error,
      or the document is missing, unreadable or neither a plan nor a spec""")


def check_document_criteria(path, text, kind):
    problems = list_problems(path, text, kind.lower())
    for problem in problems:
        print(problem)
    return 1 if problems else 0


def list_problems(path, text, doc_kind):
    lines = list(criterion_grammar._unfenced_lines(text, None))
    entries = [entry for entry in criterion_grammar.read_entries(text) if entry.kind != "legacy"]
    problems = []
    declared_ids = set()
    for entry in entries:
        found = list_entry_problems(entry, entry_block(lines, entry), doc_kind)
        if entry.id in declared_ids:
            found.append("declared twice")
        declared_ids.add(entry.id)
        problems += [f"{path}:{entry.line}: {entry.id}: {problem}" for problem in found]
    counted = count_toward_cap(entries, doc_kind, is_plan_only=bool(PLAN_ONLY_HEADER.search(text)))
    if counted > CRITERION_CAP:
        problems.append(f"{path}: {counted} criteria, cap is {CRITERION_CAP}")
    return problems


def count_toward_cap(entries, doc_kind, *, is_plan_only):
    if doc_kind == "plan" and not is_plan_only:
        counted_kinds = {"delivery"}
    elif doc_kind == "plan":
        counted_kinds = {"user", "delivery"}
    else:
        counted_kinds = {"user"}
    return sum(1 for entry in entries if entry.kind in counted_kinds)


def entry_block(lines, entry):
    """Return the entry's own lines, up to the next heading."""
    block = []
    for line_number, line in lines:
        if line_number <= entry.line:
            continue
        if criterion_grammar.ANY_HEADING.match(line):
            break
        block.append(line)
    return block


def list_entry_problems(entry, block, doc_kind):
    problems = []
    if doc_kind == "spec" and entry.kind == "delivery":
        problems.append("a spec declares no delivery criterion")
    if not entry.title:
        problems.append("lacks its title")
    elif not EARS_KEYWORD.search(entry.title):
        problems.append(f'title is not an EARS sentence (no "shall"); see {EARS_RULE}')
    problems += list_section_problems(block, doc_kind)
    problems += [f"lacks its {word.capitalize()}" for word in SCENARIO_WORDS if not getattr(entry.scenario, word)]
    if not entry.proofs:
        problems.append("lacks its Proofs tree")
    for leaf in entry.proofs:
        problems += list_leaf_problems(leaf)
    return problems


def list_section_problems(block, doc_kind):
    expected = [SCENARIO_MARKER]
    if doc_kind == "plan":
        expected.append(criterion_grammar.TESTS_MARKER)
    expected.append(criterion_grammar.PROOFS_MARKER)
    lines = [line.strip() for line in block if line.strip()]
    if lines and lines[0].startswith("**Covers:**"):
        lines.pop(0)
    remaining = "\n".join(lines).removesuffix("\n---")
    for marker in expected:
        section = DETAILS_SECTION.match(remaining)
        if not section or section.group("summary") != marker:
            return [section_order_problem(marker, section)]
        if SECTION_TAG.search(section.group("body")):
            return [f"nested or malformed details block under {marker}"]
        remaining = remaining[section.end():]
    if remaining:
        return ["unexpected content outside required details blocks; Automated tests is allowed only in plans"]
    return []


def section_order_problem(marker, section):
    if marker == SCENARIO_MARKER:
        return "scenario is not collapsed in its own Scenario in Gherkin details block"
    label = marker.removeprefix("<summary>").removesuffix("</summary>")
    found = section.group("summary") if section else "no closed block"
    return f"expected one closed {label} details block in section order; found {found}"


def list_leaf_problems(leaf):
    problems = []
    if leaf.step is None:
        problems.append(f"Proofs leaf names no step on the {FIRST_STEP} to {LAST_STEP} proof scale: {leaf.text}")
    elif not FIRST_STEP <= leaf.step <= LAST_STEP:
        problems.append(f"Proofs leaf step {leaf.step} is outside {FIRST_STEP} to {LAST_STEP}: {leaf.text}")
    if leaf.after_deploy:
        problems += list_after_deploy_problems(leaf)
    elif not leaf.why:
        problems.append(f"Proofs leaf gives no why: {leaf.text}")
    return problems


def list_after_deploy_problems(leaf):
    problems = []
    if leaf.step != AFTER_DEPLOY_STEP:
        problems.append(f"after-deploy leaf sits at step {AFTER_DEPLOY_STEP}, not step {leaf.step}: {leaf.text}")
    if not leaf.why:
        problems.append(f"after-deploy leaf names no who and when: {leaf.text}")
    return problems


main = partial(run_document_check, usage=USAGE, print_help=print_help, check=check_document_criteria)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

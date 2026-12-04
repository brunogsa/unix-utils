#!/usr/bin/env python3
import json
import re
import runpy
import sys
from dataclasses import dataclass
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
SKILLS_DIR = SCRIPT_DIR.parents[1]
SPEC_PLAN_SCRIPTS = SKILLS_DIR / "check-spec-and-plan" / "scripts"
PLAN_TASKS_SCRIPTS = SKILLS_DIR.parent / "scripts" / "plan_tasks"

# Loaded by path because the hyphenated names block an import.
PR_BREAKDOWN = runpy.run_path(str(PLAN_TASKS_SCRIPTS / "parse-pr-breakdown.py"))
TASK_DETAILS = runpy.run_path(str(SPEC_PLAN_SCRIPTS / "check-ac-task-consistency.py"))
SPEC_CRITERIA = runpy.run_path(str(SPEC_PLAN_SCRIPTS / "check-tac-verification.py"))

USAGE = """usage: check-pr-criteria.py list <spec> <plan> <PR-N>
       check-pr-criteria.py validate <spec> <plan>
       check-pr-criteria.py check-body <pr-body.md> <spec> <plan> <PR-N>"""
ARITY = {"list": 3, "validate": 2, "check-body": 4}

SINGLE_PR_LABEL = "PR-1"
TASK_NUMBER = re.compile(r"\d+")
EVIDENCE_HEADING = re.compile(r"^## (?:Evidências|Evidences)[ \t]*$", re.MULTILINE)
OUT_OF_SCOPE_HEADING = re.compile(r"^#{2,6} (?:Fora de escopo|Out of scope)\b.*$", re.MULTILINE | re.IGNORECASE)
NEXT_SECTION = re.compile(r"^## ", re.MULTILINE)
NEXT_HEADING = re.compile(r"^#{1,6} ", re.MULTILINE)


class CheckFailure(Exception):
    pass


@dataclass(frozen=True)
class PrSlice:
    label: str
    criteria: frozenset


def print_help():
    print(f"""check-pr-criteria.py - tie a stacked PR to the acceptance criteria it proves

A spec criterion is a `### AC-<n>: <title>` heading. The plan assigns
it to a PR through the tasks a `## PR Breakdown` entry lists under
**Tasks**: and the `**Testable Acceptance criteria**` field of each
task's Task Details entry. A `Single PR.` plan is one PR, {SINGLE_PR_LABEL}.

{USAGE}

list        prints the PR's criteria as JSON:
            {{"pr": "PR-2", "criteria": [{{"id": "AC-3", "title": "..."}}]}}
validate    every spec criterion sits in exactly one PR, and the plan
            declares no criterion the spec lacks
check-body  the body's `## Evidências` section quotes the title of
            every criterion of this PR, in "..." or “...”, and names no
            criterion of another PR; a multi-PR body states
            'PR <i> of <n>, base: <branch>' ('de' also reads); a body
            with later PRs has a `Fora de escopo` / `Out of scope`
            heading quoting every criterion those PRs own

Run check-body on the final body before pushing it.

stdout: the JSON (list), one `OK: ...` line, or one `FAIL: ...` line
        per miss
stderr: the usage text on a usage error
exit: 0 pass; 1 at least one FAIL, including a missing file or PR;
      2 usage error""")


def main(args):
    if args in (["-h"], ["--help"]):
        print_help()
        return 0
    if not args or ARITY.get(args[0]) != len(args) - 1:
        print(USAGE, file=sys.stderr)
        return 2

    command, operands = args[0], args[1:]
    try:
        failures = COMMANDS[command](*operands)
    except CheckFailure as failure:
        failures = [str(failure)]
    for failure in failures:
        print(f"FAIL: {failure}")
    return 1 if failures else 0


def list_criteria(spec, plan, pr_label):
    titles = read_spec_titles(spec)
    pr = find_pr(read_stack(plan), pr_label)
    criteria = [{"id": c, "title": titles.get(c)} for c in sorted_criteria(pr.criteria)]
    print(json.dumps({"pr": pr.label, "criteria": criteria}, ensure_ascii=False))
    return []


def validate_assignment(spec, plan):
    titles = read_spec_titles(spec)
    stack = read_stack(plan)
    owners = {}
    for pr in stack:
        for criterion in pr.criteria:
            owners.setdefault(criterion, []).append(pr.label)

    failures = []
    for criterion in sorted_criteria(titles):
        labels = owners.get(criterion, [])
        if not labels:
            failures.append(f"{criterion} is assigned to no PR")
        elif len(labels) > 1:
            failures.append(f"{criterion} is assigned to more than one PR: {', '.join(labels)}")
    for criterion in sorted_criteria(set(owners) - set(titles)):
        failures.append(f"{criterion} is not defined in the spec")
    if not failures:
        print(f"OK: {len(titles)} criteria, each assigned to exactly one of {len(stack)} PRs")
    return failures


def check_body(body_path, spec, plan, pr_label):
    body = read_text(body_path)
    titles = read_spec_titles(spec)
    stack = read_stack(plan)
    position = stack.index(find_pr(stack, pr_label))

    failures = find_evidence_misses(body, titles=titles, stack=stack, position=position)
    failures += find_stack_position_misses(body, stack=stack, position=position)
    failures += find_out_of_scope_misses(body, titles=titles, later=stack[position + 1 :])
    if not failures:
        print(f"OK: {pr_label} body lists its {len(stack[position].criteria)} criteria and its stack place")
    return failures


COMMANDS = {"list": list_criteria, "validate": validate_assignment, "check-body": check_body}


def find_evidence_misses(body, *, titles, stack, position):
    evidence = read_evidence_outside_out_of_scope(body)
    if evidence is None:
        return ["no Evidências section"]

    this_pr = stack[position]
    failures = [
        f"Evidências does not quote {criterion}"
        for criterion in sorted_criteria(this_pr.criteria)
        if not quotes_title(evidence, titles.get(criterion))
    ]
    for other in stack:
        foreign = other.criteria - this_pr.criteria
        for criterion in sorted_criteria(foreign):
            if names_criterion(evidence, criterion=criterion, title=titles.get(criterion)):
                failures.append(f"Evidências lists {criterion}, which belongs to {other.label}")
    return failures


def read_evidence_outside_out_of_scope(body):
    """The Evidências section minus an out-of-scope subsection
    inside it, or None when the body has no Evidências
    section."""
    evidence = read_section(body, heading=EVIDENCE_HEADING, end=NEXT_SECTION)
    out_of_scope = evidence and read_section(evidence, heading=OUT_OF_SCOPE_HEADING, end=NEXT_HEADING)
    return evidence.replace(out_of_scope, "") if out_of_scope else evidence


def find_stack_position_misses(body, *, stack, position):
    if len(stack) == 1:
        return []
    place, total = position + 1, len(stack)
    block = re.compile(rf"\bPR {place} (?:of|de) {total}\b[^\n]*\bbase:[ \t]*\S")
    if block.search(body):
        return []
    return [f"no stack-position block (expected 'PR {place} of {total}, base: <branch>')"]


def find_out_of_scope_misses(body, *, titles, later):
    out_of_scope = read_section(body, heading=OUT_OF_SCOPE_HEADING, end=NEXT_HEADING) or ""
    return [
        f"out-of-scope list does not quote {criterion} ({pr.label})"
        for pr in later
        for criterion in sorted_criteria(pr.criteria)
        if not quotes_title(out_of_scope, titles.get(criterion))
    ]


def read_section(text, *, heading, end):
    """The text under the first matching heading, up to the next
    `end` match, or None when no heading matches."""
    start = heading.search(text)
    if start is None:
        return None
    rest = text[start.end() :]
    stop = end.search(rest)
    return rest[: stop.start()] if stop else rest


def quotes_title(text, title):
    return bool(title) and (f'"{title}"' in text or f"“{title}”" in text)


def names_criterion(text, *, criterion, title):
    return quotes_title(text, title) or re.search(rf"\b{criterion}\b", text) is not None


def sorted_criteria(criteria):
    return sorted(criteria, key=lambda criterion: int(criterion.split("-")[1]))


def find_pr(stack, pr_label):
    for pr in stack:
        if pr.label == pr_label:
            return pr
    raise CheckFailure(f"{pr_label} is not in the plan's PR Breakdown")


def read_text(path):
    try:
        return Path(path).read_text(encoding="utf-8")
    except FileNotFoundError:
        raise CheckFailure(f"file not found: {path}") from None
    except (OSError, UnicodeDecodeError) as error:
        raise CheckFailure(f"cannot read {path}: {error}") from None


def read_spec_titles(spec):
    """{criterion id: title} for every `### AC-<n>: <title>`
    heading outside a fence."""
    lines = read_text(spec).splitlines()
    titles = {}
    for _, text in SPEC_CRITERIA["read_unfenced_lines"](lines):
        heading = SPEC_CRITERIA["SPEC_CRITERION"].match(text)
        if heading:
            titles.setdefault(heading.group(1), text[heading.end() :].strip())
    return titles


def read_stack(plan):
    """The plan's PRs in stack order, each with the criteria its
    tasks declare."""
    lines = read_text(plan).splitlines()
    _, declared = TASK_DETAILS["read_task_details"](lines)
    try:
        breakdown = PR_BREAKDOWN["read_pr_breakdown"](plan)
    except PR_BREAKDOWN["PlanSectionError"] as error:
        raise CheckFailure(f"cannot read the PR Breakdown of {plan}: {error.message}") from None

    if breakdown.is_trivial:
        every_criterion = frozenset().union(*declared.values())
        return [PrSlice(label=SINGLE_PR_LABEL, criteria=every_criterion)]
    if not breakdown.entries:
        raise CheckFailure(f"the PR Breakdown of {plan} has no PR-N entry")
    return [
        PrSlice(label=entry.label, criteria=criteria_of_tasks(entry.tasks, declared=declared))
        for entry in breakdown.entries
    ]


def criteria_of_tasks(tasks, *, declared):
    task_numbers = [int(number) for number in TASK_NUMBER.findall(tasks)]
    return frozenset().union(*(declared.get(task, set()) for task in task_numbers))


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

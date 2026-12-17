#!/usr/bin/env python3
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import criterion_grammar

USAGE = "usage: check-tac-shape.py <doc>"

FIRST_STEP, LAST_STEP = 1, 7
AFTER_DEPLOY_STEP = 7
ANY_HEADING = re.compile(r"^#{1,3} ")
DOC_KIND = re.compile(r"^# (Plan|Spec)\b")
PLAN_ONLY_HEADER = re.compile(r"^Spec:[ \t]*N/A\b", re.MULTILINE)
CRITERION_CAP = 64
SCENARIO_WORDS = ("given", "when", "then")
EARS_KEYWORD = re.compile(r"\bshall\b")
EARS_RULE = "skills/spec-authoring-standards/references/spec-acceptance-criteria.md 'EARS titles'"


def print_help():
    print("""check-tac-shape.py - check the shape of every criterion entry in a spec or plan

Usage:
  check-tac-shape.py <doc>

Each UTAC or DTAC entry needs an EARS title holding the word "shall",
a collapsed Given, When and Then,
and a Proofs tree whose every leaf names a step from 1 to 7 and a why.
An after-deploy leaf sits at step 7 and names who checks and when.
A spec declares no DTAC, and no criterion number is declared twice.
A document holds at most 64 criteria: a spec counts its UTACs, a plan
whose Spec line reads N/A counts UTACs and DTACs together, and any other
plan counts its DTACs only, since it copies its spec's UTACs.

stdout: one `<doc>:<line>: <criterion id>: <problem>` per problem
stderr: a diagnostic on a usage error or an unreadable document
exit: 0 every entry well formed; 1 at least one problem; 2 usage error,
      or the document is missing, unreadable or neither a plan nor a spec""")


def main(args):
    if args == ["--help"]:
        print_help()
        return 0
    if len(args) != 1:
        print(USAGE, file=sys.stderr)
        return 2
    path = args[0]
    try:
        text = Path(path).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as error:
        print(f"error: cannot read {path}: {error}", file=sys.stderr)
        return 2
    kind = read_doc_kind(text)
    if kind is None:
        print(f"error: {path} opens with neither '# Plan' nor '# Spec'", file=sys.stderr)
        return 2
    problems = list_problems(path, text, kind)
    for problem in problems:
        print(problem)
    return 1 if problems else 0


def read_first_heading_line(text):
    """Return the first nonblank line after a leading `---`
    frontmatter block, when the document opens with one."""
    lines = text.lstrip().split("\n")
    if lines[0].strip() == "---" and any(line.strip() == "---" for line in lines[1:]):
        closing = next(index for index, line in enumerate(lines[1:], start=1) if line.strip() == "---")
        lines = lines[closing + 1:]
    return next((line for line in lines if line.strip()), "")


def read_doc_kind(text):
    match = DOC_KIND.match(read_first_heading_line(text))
    return match.group(1).lower() if match else None


def list_problems(path, text, doc_kind):
    lines = text.split("\n")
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
    for index in range(entry.line, len(lines)):
        line = lines[index]
        if ANY_HEADING.match(line):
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
    if not any(line.strip() == "<details>" for line in block):
        problems.append("scenario is not collapsed in a details block")
    problems += [f"lacks its {word.capitalize()}" for word in SCENARIO_WORDS if not getattr(entry.scenario, word)]
    if not entry.proofs:
        problems.append("lacks its Proofs tree")
    for leaf in entry.proofs:
        problems += list_leaf_problems(leaf)
    return problems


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


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

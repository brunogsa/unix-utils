#!/usr/bin/env python3
"""check-ac-task-consistency.py - assert every test leaf's
criterion is declared by the task its `// T<n>` tag names.

Every section scan is fence-aware: a `### <n>.` heading shown as
sample markup inside a ``` or ~~~ fenced block is never
mistaken for a real one.

Usage:
  check-ac-task-consistency.py <plan-path>

stdout: one `OK: ...` line on a consistent plan, naming what
        was checked
stderr: one `line <n>: T<k> lacks UTAC-<m>` (or DTAC-<m>) per
        citation mismatch, where <n> is the criterion entry's
        heading line, or a diagnostic; one `line <n>: PR-<k>
        **Covers** lists ... / omits ...` per PR whose coverage
        list differs from the criteria its tasks' test leaves
        and review checks cover, where <n> is that list's line;
        one `line <n>: PR-<k> **Tests** lists ... / omits ...`
        per PR whose tags differ from its listed tasks' test
        tags;
        one `line <n>: T<k> declares <id> that none of its tests
        cover` per criterion a non-`[Gate]` task's criteria
        field lists that none of its test leaves or review
        checks cover, where <n> is the task's heading line;
        one `line <n>: T<k> is on a criterion tree that no PR
        **Tests** line lists`, where <n> is that tree's heading
        line
exit: 0 consistent; 1 at least one mismatch; 2 usage error, or
      a section that is absent or holds no criterion entry
"""

import importlib
import re
import runpy
import sys
from pathlib import Path
from typing import NoReturn

SCRIPT_DIR = Path(__file__).resolve().parent
PLAN_TASKS_SCRIPTS = SCRIPT_DIR.parents[2] / "scripts" / "plan_tasks"

CRITERIA_SECTION = "Testable Acceptance Criteria"
CRITERIA_HEADING = re.compile(rf"^## {CRITERIA_SECTION}[ \t]*$")
TASKS_HEADING = re.compile(r"^## Task Breakdown[ \t]*$")
PR_COVERS_LINE = re.compile(r"^\*\*(?:Covers|Acceptance criteria)\*\*:(.*)$")
PR_TESTS_LINE = re.compile(r"^\*\*Tests\*\*:(.*)$")
PR_PROOFS_LINE = re.compile(r"^\*\*Proofs\*\*:(.*)$")
TASK_TAG = re.compile(r"T\d+")
GATE_TASK_TAG = re.compile(r"^### \d+\.\s*\[Gate\]")
REVIEW_CHECK_TAG = re.compile(r"\((T\d+)\)")

# A load failure exits 2, the same as any other diagnostic here.
# The extractor is loaded by path because its hyphenated name
# blocks an import.
try:
    sys.path.insert(0, str(PLAN_TASKS_SCRIPTS))
    criterion_grammar = importlib.import_module("criterion_grammar")
    plan_criteria = importlib.import_module("plan_criteria")
    pr_criteria = importlib.import_module("pr_criteria")
    DESIGN_TESTS = runpy.run_path(str(PLAN_TASKS_SCRIPTS / "extract-design-tests.py"))
except Exception as error:
    print(
        f"check-ac-task-consistency.py: cannot load a plan reader: {error}",
        file=sys.stderr,
    )
    sys.exit(2)


def exit_with_usage_error(message) -> NoReturn:
    print(f"error: {message}", file=sys.stderr)
    sys.exit(2)


def read_annotation_rows(plan):
    """The plan's test leaves with their criterion's heading
    line, read by the one shared extractor so both agree on
    which line is a leaf."""
    try:
        return DESIGN_TESTS["read_design_rows"](str(plan))
    except DESIGN_TESTS["PlanSectionError"] as error:
        exit_with_usage_error(f"cannot read the test leaves of {plan}: {error.message}")


def find_citation_mismatches(rows, headings, declared):
    """Every cited (task, criterion) pair the task's Task
    Breakdown entry does not declare, plus the count of pairs
    actually checked."""
    mismatches = []
    checked = 0

    for row in rows:
        for task_token in row.task_tokens:
            token_mismatches, token_checked = find_token_mismatches(
                row, task_token=task_token, headings=headings, declared=declared
            )
            mismatches += token_mismatches
            checked += token_checked

    return mismatches, checked


def find_token_mismatches(row, *, task_token, headings, declared):
    """One cited task's mismatches on a leaf, and how many of
    the leaf's criteria were checked against its declared
    set."""
    line = row.line_number
    task = int(task_token[1:])
    if task not in headings:
        return [f"line {line}: {task_token} has no task heading"], 0
    if task not in declared:
        return [
            f"line {line}: {task_token} has no "
            f"**Testable Acceptance criteria** field"
        ], 0
    missing = [ac for ac in row.acs if ac not in declared[task]]
    return [f"line {line}: {task_token} lacks {ac}" for ac in missing], len(row.acs)


def read_task_coverage(rows, entries):
    """{task number: criterion ids its test leaves and review
    checks cover}, read from the criterion trees."""
    coverage = {}
    for row in rows:
        for task_token in row.task_tokens:
            coverage.setdefault(int(task_token[1:]), set()).update(row.acs)
    for entry in entries:
        for task in read_review_check_tasks(entry):
            coverage.setdefault(task, set()).add(entry.id)
    return coverage


def read_review_check_tasks(entry):
    """The task numbers the entry's review checks are tagged
    with."""
    review_texts = [proof.text for proof in entry.proofs if proof.review_check]
    return [int(tag[1:]) for text in review_texts for tag in REVIEW_CHECK_TAG.findall(text)]


def read_tag_lines(rows, entries):
    """{task number: heading line of the first criterion tree
    that tags it}."""
    tag_lines = {}
    for row in rows:
        for task_token in row.task_tokens:
            tag_lines.setdefault(int(task_token[1:]), row.line_number)
    for entry in entries:
        for task in read_review_check_tasks(entry):
            tag_lines.setdefault(task, entry.line)
    return tag_lines


def read_pr_field_lines(rows, *, field_line, token_pattern=None):
    coverage = {}
    label = None
    reading_links = False
    for number, text, heading in rows:
        if heading:
            label = heading
            coverage[label] = (number, set())
        if heading or text.startswith(("**", "</details>")):
            reading_links = False
        field = field_line.match(text)
        if label and field:
            tokens = set(token_pattern.findall(field.group(1))) if token_pattern else set()
            coverage[label] = (number, tokens)
            reading_links = not field.group(1).strip()
        elif reading_links:
            link = DESIGN_TESTS["PLAN_SECTION"]["linked_bullet"](text)
            if link:
                coverage[label][1].add(link[1])
    return coverage


def test_target(criterion):
    prefix, number = criterion.split("-")
    return f"#user-tests-{number}" if prefix == "UTAC" else f"#tests-{number}"


def linked_test_tags(targets, *, tasks, task_coverage):
    tags = set()
    valid = set()
    for task in tasks:
        criteria = {test_target(ac) for ac in task_coverage.get(task, set())}
        task_link = f"#task-{task}"
        valid.add(task_link)
        valid.update(criteria)
        if task in task_coverage and (task_link in targets or criteria <= targets):
            tags.add(f"T{task}")
    return tags, targets - valid


def find_split_mismatches(pr, *, source, fields):
    if not source or not source.tasks or pr.label not in source.deps.split(","):
        return [f"{pr.label} must be a dependency of its originating feature {pr.split_from}"]
    problems = []
    for name, by_label in fields.items():
        line, links = by_label[pr.label]
        expected = by_label[source.label][1]
        if not links or links != expected or not all(link.startswith("#") for link in links):
            problems.append(f"line {line}: {pr.label} **{name}** must match links in {source.label}")
    return problems


def find_pr_list_mismatches(plan, *, task_coverage, tag_lines):
    """Every PR whose `**Covers**:` or `**Tests**:` list differs
    from what its listed tasks' tests cover or carry, every task
    tag no PR's `**Tests**:` line lists, and the count of PRs
    checked. A `Single PR.` plan holds no list and checks
    none."""
    try:
        breakdown = pr_criteria.PR_BREAKDOWN["read_pr_breakdown"](plan)
    except pr_criteria.PR_BREAKDOWN["PlanSectionError"] as error:
        exit_with_usage_error(f"cannot read the PR Breakdown of {plan}: {error.message}")
    if breakdown.is_trivial or not breakdown.entries:
        return [], 0

    utf8_rows = [
        (number, text.encode("latin-1").decode("utf-8"), heading)
        for number, text, heading in breakdown.labeled_rows
    ]
    covers_by_label = read_pr_field_lines(
        utf8_rows, field_line=PR_COVERS_LINE, token_pattern=criterion_grammar.CRITERION_ID
    )
    tests_by_label = read_pr_field_lines(utf8_rows, field_line=PR_TESTS_LINE, token_pattern=TASK_TAG)
    fields = {
        "Acceptance criteria": covers_by_label,
        "Tests": tests_by_label,
        "Proofs": read_pr_field_lines(utf8_rows, field_line=PR_PROOFS_LINE),
    }
    by_label = {entry.label: entry for entry in breakdown.entries}
    mismatches = []
    listed_tags = set()
    for pr in breakdown.entries:
        if pr.split_from:
            mismatches += find_split_mismatches(pr, source=by_label.get(pr.split_from), fields=fields)
            continue
        tasks = [int(number) for number in pr_criteria.TASK_NUMBER.findall(pr.tasks)]
        mismatches += find_covers_mismatches(pr.label, tasks, covers_by_label[pr.label], task_coverage)
        line, tags = tests_by_label[pr.label]
        if any(tag.startswith("#") for tag in tags):
            tags, invalid = linked_test_tags(tags, tasks=tasks, task_coverage=task_coverage)
            for target in sorted(invalid):
                mismatches.append(f"line {line}: {pr.label} **Tests** has unrelated link {target}")
        listed_tags.update(tags)
        mismatches += find_tests_mismatches(pr.label, tasks, (line, tags), task_coverage)

    for task in sorted(task_coverage):
        if f"T{task}" not in listed_tags:
            mismatches.append(
                f"line {tag_lines[task]}: T{task} is on a criterion tree that no PR **Tests** line lists"
            )
    return mismatches, len(breakdown.entries)


def find_covers_mismatches(label, tasks, coverage, task_coverage):
    expected = set().union(*(task_coverage.get(task, set()) for task in tasks))
    line, listed = coverage
    linked = any(target.startswith("#") for target in listed)
    if linked:
        for target in sorted(listed):
            if not criterion_grammar.CRITERION_ID.fullmatch(target[1:].upper()):
                return [f"line {line}: {label} **Acceptance criteria** has invalid link {target}"]
        listed = {target[1:].upper() for target in listed}
    extra = pr_criteria.sorted_criteria(listed - expected)
    missing = pr_criteria.sorted_criteria(expected - listed)
    parts = []
    if extra:
        parts.append(f"lists {', '.join(extra)} that its tasks' tests do not cover")
    if missing:
        parts.append(f"omits {', '.join(missing)} that they cover")
    field = "Acceptance criteria" if linked else "Covers"
    return [f"line {line}: {label} **{field}** {'; '.join(parts)}"] if parts else []


def find_tests_mismatches(label, tasks, tests, task_coverage):
    """The mismatch of one PR's `**Tests**:` line, if any: it
    must equal the tags of its listed tasks that have tests."""
    expected = {f"T{task}" for task in tasks if task in task_coverage}
    line, listed = tests
    extra = sorted(listed - expected, key=lambda tag: int(tag[1:]))
    missing = sorted(expected - listed, key=lambda tag: int(tag[1:]))
    parts = []
    if extra:
        parts.append(f"lists {', '.join(extra)} that its tasks' tests do not carry")
    if missing:
        parts.append(f"omits {', '.join(missing)} that they carry")
    return [f"line {line}: {label} **Tests** {'; '.join(parts)}"] if parts else []


def read_task_heading_lines(lines):
    """{task number: (heading line, is a `[Gate]` task)} for
    each `### <n>.` entry under `## Task Breakdown`."""
    headings = {}
    in_breakdown = False
    for number, text in plan_criteria.read_unfenced_lines(lines):
        if plan_criteria.SECTION_END.match(text):
            in_breakdown = bool(plan_criteria.BREAKDOWN_HEADING.match(text))
            continue
        entry = plan_criteria.TASK_ENTRY.match(text)
        if in_breakdown and entry:
            headings[int(entry.group(1))] = (number, bool(GATE_TASK_TAG.match(text)))
    return headings


def find_unproven_declarations(lines, *, declared, task_coverage):
    """Every criterion a task's criteria field lists that none
    of its test leaves or review checks cover. A `[Gate]` task
    runs proofs rather than owning criteria, so it is skipped.
    A plan whose criterion trees carry no task tag at all has
    no task side to compare, and passes."""
    if not task_coverage:
        return []
    mismatches = []
    for task, (line, is_gate) in read_task_heading_lines(lines).items():
        if is_gate:
            continue
        unproven = declared.get(task, set()) - task_coverage.get(task, set())
        for criterion in pr_criteria.sorted_criteria(unproven):
            mismatches.append(f"line {line}: T{task} declares {criterion} that none of its tests cover")
    return mismatches


def main():
    if len(sys.argv) != 2:
        print(
            f"usage: {Path(sys.argv[0]).name} <plan-path>",
            file=sys.stderr,
        )
        sys.exit(2)

    plan = Path(sys.argv[1])
    if not plan.is_file():
        exit_with_usage_error(f"plan file not found: {plan}")

    text = plan.read_text(encoding="utf-8")
    lines = text.split("\n")

    open_line = plan_criteria.parse_fences.find_unclosed_fence(lines)
    if open_line is not None:
        exit_with_usage_error(
            f"unclosed code fence opened at line {open_line} in {plan}"
        )

    if not any(CRITERIA_HEADING.match(line) for line in lines):
        exit_with_usage_error(f"no '## {CRITERIA_SECTION}' section in {plan}")
    if not criterion_grammar.read_entries(text, CRITERIA_SECTION):
        exit_with_usage_error(
            f"no criterion entry in the '{CRITERIA_SECTION}' section of {plan}"
        )
    if not any(TASKS_HEADING.match(line) for line in lines):
        exit_with_usage_error(f"no '## Task Breakdown' section in {plan}")

    rows = read_annotation_rows(plan)
    headings, declared = plan_criteria.read_task_details(lines)
    mismatches, checked = find_citation_mismatches(rows, headings, declared)
    entries = criterion_grammar.read_entries(text, CRITERIA_SECTION)
    task_coverage = read_task_coverage(rows, entries)
    mismatches += find_unproven_declarations(lines, declared=declared, task_coverage=task_coverage)
    pr_mismatches, pr_checked = find_pr_list_mismatches(
        plan,
        task_coverage=task_coverage,
        tag_lines=read_tag_lines(rows, entries),
    )
    mismatches += pr_mismatches

    if mismatches:
        for mismatch in mismatches:
            print(mismatch, file=sys.stderr)
        sys.exit(1)

    print(
        f"OK: {len(rows)} test leaves, {checked} task-criterion citations "
        f"checked; every cited criterion is declared by its task. "
        f"{pr_checked} PR coverage lists checked, each equal to the "
        f"criteria its tasks' tests cover."
    )


if __name__ == "__main__":
    main()

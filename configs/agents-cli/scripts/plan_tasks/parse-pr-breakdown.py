#!/usr/bin/env -S PYTHONCOERCECLOCALE=0 python3
import re
import runpy
import sys
from dataclasses import dataclass
from pathlib import Path


PLAN_SECTION = runpy.run_path(str(Path(__file__).resolve().parent / "plan-section.py"))
PlanSectionError = PLAN_SECTION["PlanSectionError"]
TOGGLE_FENCE = PLAN_SECTION["FENCES"]["toggle_fence"]
FENCE_CLOSER_WHITESPACE = PLAN_SECTION["FENCE_CLOSER_WHITESPACE"]

USAGE = "usage: parse-pr-breakdown.py <plan-file>"
PR_BREAKDOWN_HEADING = r"^PR Breakdown[[:space:]]*$"
NO_ENTRIES_ERROR = "error: PR Breakdown section found but no PR-N entries could be parsed from it"
SINGLE_PR = "Single PR."

# The C locale's [[:space:]], without the newline a line never
# holds.
BLANK_CHARACTERS = " \t\v\f\r"
PR_LABEL = re.compile(r"PR-[0-9]+")
PR_HEADING = re.compile(r"###[ \t\v\f\r].*PR-[0-9]+")
ENTRY_HEADING = re.compile(r"###[ \t]")
BOLD_PR_SPAN = re.compile(r"\*\*[^*]*PR-[0-9]+[^*]*\*\*")
BRANCH_CLAUSE = re.compile(r"\*?\*?Branch\*?\*?:[ \t]*`([^`]*)`")
SHORTCUT_LINK = re.compile(r"\[Task (\d+)\]")


@dataclass(frozen=True)
class PrEntry:
    label: str
    tasks: str
    deps: str
    branch: str
    gates: str = ""
    split_from: str = ""


@dataclass(frozen=True)
class PrBreakdown:
    significant_lines: list
    entries: list
    labeled_rows: list

    @property
    def is_trivial(self):
        """True for an absent or empty section, or one reading
        only 'Single PR.'."""
        return self.significant_lines in ([], [SINGLE_PR])


def main(args):
    if args in (["-h"], ["--help"]):
        print_help()
        return 0
    if len(args) != 1:
        print(USAGE, file=sys.stderr)
        return 2

    try:
        entries = read_pr_entries(args[0])
    except PlanSectionError as error:
        if error.message:
            PLAN_SECTION["write_error"](error.message)
        return error.status

    rows = [f"{e.label}\t{read_task_list(e.tasks)}\t{e.deps}\t{e.branch}\n" for e in entries]
    sys.stdout.buffer.write("".join(rows).encode("latin-1"))
    return 0


def read_task_list(tasks):
    """Return the Tasks clause as written, with one exception.

    When it lists `[Task <n>]` shortcut links, join the task
    numbers with ", ".
    """
    links = SHORTCUT_LINK.findall(tasks)
    return ", ".join(links) if links else tasks


def read_pr_entries(plan_file):
    """Return the PR entries, or raise PlanSectionError: status
    1 for a trivial section, 2 for an unreadable plan or a
    section with no PR-N entry."""
    try:
        breakdown = read_pr_breakdown(plan_file)
    except PlanSectionError as error:
        raise PlanSectionError(2, error.message) from None
    if breakdown.is_trivial:
        raise PlanSectionError(1, None)
    if not breakdown.entries:
        raise PlanSectionError(2, NO_ENTRIES_ERROR)
    return breakdown.entries


def read_entries_by_label(plan_file, *, pr_label):
    """Return every entry keyed by its label, the first entry
    winning a repeated label, or raise PlanSectionError: status
    1 when no entry carries pr_label, 2 for a plan the parser
    cannot read."""
    try:
        entries = read_pr_entries(plan_file)
    except PlanSectionError as error:
        if error.status == 1:
            raise PlanSectionError(
                1,
                "error: PR-N label not found in the plan's PR Breakdown"
                f" (section absent or Single PR.): {pr_label}",
            ) from None
        raise PlanSectionError(2, error.message) from None

    entries_by_label = {}
    for entry in entries:
        entries_by_label.setdefault(entry.label, entry)
    if pr_label not in entries_by_label:
        raise PlanSectionError(1, f"error: PR-N label not found in the plan's PR Breakdown: {pr_label}")
    return entries_by_label


def read_pr_breakdown(plan_file):
    section = PLAN_SECTION["read_plan_section_with_start"](
        plan_file, marker="##", pattern=PR_BREAKDOWN_HEADING
    )
    if section is None:
        return PrBreakdown(significant_lines=[], entries=[], labeled_rows=[])
    first_line, body = section
    lines = [record.decode("latin-1") for record in body]
    significant_lines = [line for line in lines if line.strip(BLANK_CHARACTERS)]
    labeled_rows = label_rows(lines, first_line=first_line)
    return PrBreakdown(significant_lines, parse_entries(labeled_rows), labeled_rows)


def parse_pr_rows(lines):
    return parse_entries(label_rows(lines, first_line=1))


def label_rows(lines, *, first_line):
    rows = unfenced_rows(enumerate(lines, first_line))
    label_of = pr_entry_label_reader(line for _, line in rows)
    return [(number, line, label_of(line)) for number, line in rows]


def parse_entries(labeled_rows):
    entries = []
    for _, line, label in labeled_rows:
        if label:
            entries.append((label, []))
        if entries:
            entries[-1][1].append(line)
    return [parse_entry(body, label=label) for label, body in entries]


def parse_entry(body, *, label):
    fields = PLAN_SECTION["linked_entry_fields"](body)
    if "Dependencies" not in fields and "Deliverable" not in fields:
        draft = EntryDraft(label)
        for line in body:
            draft.read_fields(line)
        return draft.to_entry()

    tasks, _ = PLAN_SECTION["linked_ids"](fields.get("Tasks"))
    gates, deps = PLAN_SECTION["linked_ids"](fields.get("Dependencies"), allow_pr=True)
    branch = BRANCH_CLAUSE.search("Branch: " + " ".join(fields.get("Branch", [])))
    split = PLAN_SECTION["SPLIT_TITLE"].fullmatch(body[0].removeprefix(f"### {label}. "))
    return PrEntry(
        label=label,
        tasks=", ".join(tasks),
        deps=",".join(deps),
        branch=branch[1] if branch else "",
        gates=",".join(gates),
        split_from=split[1] if split and not tasks else "",
    )


def pr_entry_label_reader(lines):
    return heading_label if any(PR_HEADING.match(line) for line in lines) else bold_span_label


def unfenced_rows(rows):
    """Drop fence lines and everything between them, so a sample
    entry never opens a phantom entry or leaks its fields into
    a real one."""
    kept = []
    in_fence, fence_char, fence_length = False, "", 0
    for number, line in rows:
        was_in_fence = in_fence
        in_fence, fence_char, fence_length = TOGGLE_FENCE(
            line, in_fence, fence_char, fence_length, closing_whitespace=FENCE_CLOSER_WHITESPACE
        )
        if not (was_in_fence or in_fence):
            kept.append((number, line))
    return kept


def heading_label(line):
    if not ENTRY_HEADING.match(line):
        return ""
    label = PR_LABEL.search(line)
    return label.group() if label else ""


def bold_span_label(line):
    span = BOLD_PR_SPAN.search(line)
    label = PR_LABEL.search(span.group()) if span else None
    return label.group() if label else ""


class EntryDraft:
    """One entry's fields as its lines are read.

    The first occurrence of each field wins. Past the fields, an
    entry runs into free prose that may name a task or a PR
    without redefining either.
    """

    def __init__(self, label):
        self.label = label
        self.tasks = ""
        self.deps = None
        self.branch = ""

    def read_fields(self, line):
        if not self.tasks:
            self.tasks = field_value(line, name="Tasks")
        if self.deps is None:
            clause = field_value(line, name="Depends on")
            if clause:
                self.deps = ",".join(PR_LABEL.findall(clause))
        if not self.branch:
            branch = BRANCH_CLAUSE.search(line)
            self.branch = branch.group(1) if branch else ""

    def to_entry(self):
        return PrEntry(label=self.label, tasks=self.tasks, deps=self.deps or "", branch=self.branch)


def field_value(line, *, name):
    """A named field, bold or not, up to the next period or the
    end of the line.

    The heading grammar ends a field at the line break, and the
    older one-line grammar separates its fields with periods.
    """
    field = re.search(r"\*?\*?" + re.escape(name) + r"\*?\*?:[^.]*", line)
    if not field:
        return ""
    return field.group().split(":", 1)[1].strip(" \t")


def print_help():
    print("""parse-pr-breakdown.py - list the entries of a plan's PR Breakdown

Usage:
  read-plan-tasks.py pr-breakdown <plan-file>
  parse-pr-breakdown.py <plan-file>

Reads the "## PR Breakdown" section. Entries are "### PR-N" headings,
or, in plans written before that grammar, list lines with a bold PR-N
label. Fenced sample markup is ignored. Linked Tasks bullets and
[Task <n>] shortcuts print as task numbers. Dependencies lists
only PR labels in the TSV. Gate tasks remain in the task graph.

stdin: unused
stdout: one line per entry, as <label> TAB <tasks> TAB <deps> TAB <branch>
exit: 0 entries printed, 1 section absent or reading "Single PR.",
  2 usage error, unreadable plan, unclosed code fence, or a section
  with content but no PR-N entry""")


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

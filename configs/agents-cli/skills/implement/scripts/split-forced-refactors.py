#!/usr/bin/env python3
# split-forced-refactors.py - Split forced refactors off a PR
# branch into <branch>a, its behavior into <branch>b; local git
# only, never pushes, and never moves the PR branch itself.
#
# Splitting a <stem>b part again continues the letters:
# <stem>c holds its refactors, <stem>d its behavior.
#
# Usage:
#   split-forced-refactors.py --repo <path> --base <ref>
#     --feature-branch <name>
#     [--plan <file> --feature-pr <PR-N>] [--finding-out <file>]
#
# stdin: unused.
#
# stdout: one JSON object: outcome (moved, kept or conflict),
#   files, lines, commits, refactor_branch, behavior_branch,
#   needs_push, pr_entry (label or null); a conflict adds
#   conflict_operation and finding (path or null)
#
# exit: 0 on moved, kept or conflict, 2 on bad usage or plan

import argparse
import json
import os
import re
import runpy
import string
import subprocess
import sys
from pathlib import Path
from typing import NamedTuple, NoReturn

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "scripts"))

from quality_metrics.atomic_write import write_text_atomically

PLAN_SECTION = runpy.run_path(str(Path(__file__).resolve().parents[3] / "scripts" / "plan_tasks" / "plan-section.py"))

FORCED_REFACTOR_GATE = "metrics"
MAX_FILES = 2
MAX_CHANGED_LINES = 64
SPLIT_LETTERS = string.ascii_lowercase
LOCAL_BRANCH_REF_PREFIX = "refs/heads/"
PLAN_TEMP_PREFIX = ".split-forced-refactors-"
FINDING_TEMP_PREFIX = ".split-forced-refactors-finding-"
PR_BREAKDOWN_HEADING_RE = re.compile(r"^## PR Breakdown[ \t]*$", re.M)
SECTION_HEADING_RE = re.compile(r"^## ", re.M)
PR_ENTRY_HEADING_RE = re.compile(r"^### PR-(\d+)\.", re.M)

# A PR entry ends at the next heading or the --- divider.
PR_ENTRY_END_RE = re.compile(r"^(#{2,3} |---)", re.M)
DEPENDS_LINE_RE = re.compile(r"^\*\*Depends on\*\*:[ \t]*(.*)$", re.M)
BRANCH_LINE_RE = re.compile(r"^\*\*Branch\*\*:[ \t]*(?:\n\s*(?=`))?(.*)$", re.M)
PR_LABEL_RE = re.compile(r"PR-\d+")
REFACTOR_PR_ENTRY_TEMPLATE = """\
### {label}. Forced refactors split out of {feature_pr}

**Tasks**: none

**Depends on**: {dependencies}

**Gates**: none

**Branch**: `{refactor_branch}`

**Issue**:

Forced refactors moved off {feature_pr} so they land first."""
CONFLICT_FINDING_TEMPLATE = """\
### 1. 🟡 [Recommended][metrics] Forced refactors stay in the feature PR: {operation} conflict

**🟡 [Recommended]**

`{feature_branch}` has {count} `Gate: metrics` refactor commit(s), {files} files and {lines} lines, over the {max_files}-file or {max_changed_lines}-line limit, but moving them hit a {operation} conflict, so they stay in this PR.

```
{commit_list}
```

**Suggestion**

Resolve the {operation} conflict by hand and move the commits to their own PR.

**Trade-off of not doing it**

The PR keeps {lines} lines of forced refactor beside the feature, which is harder to review.
"""


class SplitBranches(NamedTuple):
    refactor: str
    behavior: str


def run_git(repo, *args):
    result = subprocess.run(
        ["git", *args], cwd=repo, check=True, capture_output=True, text=True
    )
    return result.stdout.strip()


def parse_arguments(argv):
    parser = argparse.ArgumentParser(
        description="Move Gate: metrics refactor commits into their own branch."
    )
    parser.add_argument("--repo", required=True)
    parser.add_argument("--base", required=True)
    parser.add_argument("--feature-branch", required=True)
    parser.add_argument("--plan", type=Path)
    parser.add_argument("--feature-pr")
    parser.add_argument("--finding-out", type=Path)
    arguments = parser.parse_args(argv)
    if (arguments.plan is None) != (arguments.feature_pr is None):
        parser.error("--plan and --feature-pr go together")
    return arguments


def fail_on_bad_plan(message) -> NoReturn:
    print(f"error: {message}", file=sys.stderr)
    raise SystemExit(2)


def get_pr_breakdown_span(plan_text):
    heading = PR_BREAKDOWN_HEADING_RE.search(plan_text)
    if heading is None:
        fail_on_bad_plan("the plan has no PR Breakdown section")
    next_section = SECTION_HEADING_RE.search(plan_text, heading.end())
    end = next_section.start() if next_section else len(plan_text)
    return heading.end(), end


def get_pr_entry_span(plan_text, label):
    heading = re.search(rf"^### {re.escape(label)}\.", plan_text, re.M)
    if heading is None:
        fail_on_bad_plan(f"the plan has no {label} entry")
    entry_end = PR_ENTRY_END_RE.search(plan_text, heading.end())
    return heading.start(), entry_end.start() if entry_end else len(plan_text)


def add_dependency_to_feature_pr(plan_text, feature_pr, label):
    feature_start, feature_end = get_pr_entry_span(plan_text, feature_pr)
    depends = DEPENDS_LINE_RE.search(plan_text, feature_start, feature_end)
    if depends is None:
        fail_on_bad_plan(f"{feature_pr} has no Depends on field")
    dependencies = PR_LABEL_RE.findall(depends.group(1))
    depends_line = "**Depends on**: " + ", ".join([*dependencies, label])
    updated_text = (
        plan_text[: depends.start()] + depends_line + plan_text[depends.end():]
    )
    return updated_text, dependencies


def get_plan_with_feature_pr_branch(plan_text, feature_pr, behavior_branch):
    feature_start, feature_end = get_pr_entry_span(plan_text, feature_pr)
    branch = BRANCH_LINE_RE.search(plan_text, feature_start, feature_end)
    if branch is None:
        fail_on_bad_plan(f"{feature_pr} has no Branch field")
    branch_line = f"**Branch**: `{behavior_branch}`"
    return plan_text[: branch.start()] + branch_line + plan_text[branch.end():]


def split_linked_pr(plan_text, feature_pr, label, refactor_branch):
    start, end = get_pr_entry_span(plan_text, feature_pr)
    feature = plan_text[start:end]
    fields = PLAN_SECTION["linked_entry_fields"](feature.splitlines())
    try:
        PLAN_SECTION["linked_ids"](fields["Dependencies"], allow_pr=True)
    except PLAN_SECTION["PlanSectionError"] as error:
        fail_on_bad_plan(error.message)
    title = f"Forced refactors split out of {feature_pr}"
    link = f"- [{label}. {title}](#{label.lower()})"
    dependencies = "\n".join(fields["Dependencies"])
    updated = link if dependencies == "- none" else f"{dependencies}\n{link}"
    original = f"**Dependencies**:\n\n{dependencies}"
    if original not in feature:
        fail_on_bad_plan(f"{feature_pr} needs a Dependencies bullet list")
    feature = feature.replace(original, f"**Dependencies**:\n\n{updated}", 1)
    verification = []
    for name in ("Acceptance criteria", "Tests", "Proofs"):
        bullets = fields.get(name)
        if not bullets or not all(PLAN_SECTION["linked_bullet"](line) for line in bullets):
            fail_on_bad_plan(f"{feature_pr} needs linked {name} bullets")
        verification.append(f"**{name}**:\n\n" + "\n".join(bullets))
    entry = "\n\n".join([
        f'<a id="{label.lower()}"></a>\n\n### {label}. {title}',
        f"<details>\n<summary>{title}</summary>",
        f"**Deliverable**:\n\nIsolate the refactors from {feature_pr} and preserve existing behavior.",
        "**Tasks**:\n\n- none",
        original,
        *verification,
        f"**Launch strategy**:\n\nMerge before {feature_pr} after the behavior checks pass.",
        f"**Rollback**:\n\nRevert dependent changes before reverting {label}.",
        f"**Branch**: `{refactor_branch}`",
        "**Issue**:",
        "</details>",
    ])
    return plan_text[:start] + feature + plan_text[end:], entry


def get_plan_with_refactor_entry(plan_text, feature_pr, split_branches):
    start, end = get_pr_breakdown_span(plan_text)
    if re.search(r"^Milestone: ", plan_text[:start], re.M):
        fail_on_bad_plan("allocate a unique PR number in the milestone index before splitting manually")
    numbers = PR_ENTRY_HEADING_RE.findall(plan_text, start, end)
    if not numbers:
        fail_on_bad_plan("the PR Breakdown has no PR entry")
    label = f"PR-{max(map(int, numbers)) + 1}"
    last_label = f"PR-{numbers[-1]}"
    first, after = get_pr_entry_span(plan_text, feature_pr)
    if "**Dependencies**:" in plan_text[first:after]:
        plan_text, new_entry = split_linked_pr(plan_text, feature_pr, label, split_branches.refactor)
    else:
        plan_text, dependencies = add_dependency_to_feature_pr(plan_text, feature_pr, label)
        new_entry = REFACTOR_PR_ENTRY_TEMPLATE.format(
            label=label,
            feature_pr=feature_pr,
            dependencies=", ".join(dependencies) or "none",
            refactor_branch=split_branches.refactor,
        )
    plan_text = get_plan_with_feature_pr_branch(
        plan_text, feature_pr, split_branches.behavior
    )
    _, last_end = get_pr_entry_span(plan_text, last_label)
    head = plan_text[:last_end].rstrip("\n")
    tail = plan_text[last_end:]
    separator = "\n" + tail if tail else ""
    return f"{head}\n\n{new_entry}\n{separator}", label


def get_local_branch_refs(repo):
    result = subprocess.run(
        ["git", "for-each-ref", "--format=%(refname)", LOCAL_BRANCH_REF_PREFIX],
        cwd=repo, check=True, capture_output=True,
    )
    return set(os.fsdecode(result.stdout).split("\n"))


def get_split_stem_and_letter(local_branch_refs, branch):
    stem, letter = branch[:-1], branch[-1:]
    first_split_ref = f"{LOCAL_BRANCH_REF_PREFIX}{stem}a"
    if letter in SPLIT_LETTERS[1:] and first_split_ref in local_branch_refs:
        return stem, letter
    return branch, ""


def get_split_branches(repo, feature_branch):
    """Return the next two free split parts for the feature
    branch, or None once a split already ran from it.

    A split already ran when a part lettered after the feature
    branch's own letter exists, as <stem>a does for <stem>.
    """
    local_branch_refs = get_local_branch_refs(repo)
    stem, own_letter = get_split_stem_and_letter(local_branch_refs, feature_branch)
    taken_letters = [
        letter for letter in SPLIT_LETTERS
        if f"{LOCAL_BRANCH_REF_PREFIX}{stem}{letter}" in local_branch_refs
    ]
    if any(letter > own_letter for letter in taken_letters):
        return None
    next_index = (
        SPLIT_LETTERS.index(taken_letters[-1]) + 1 if taken_letters else 0
    )
    if next_index + 1 >= len(SPLIT_LETTERS):
        print(f"error: {stem} has no split letters left after z", file=sys.stderr)
        raise SystemExit(2)
    return SplitBranches(
        refactor=f"{stem}{SPLIT_LETTERS[next_index]}",
        behavior=f"{stem}{SPLIT_LETTERS[next_index + 1]}",
    )


def list_forced_refactor_commits(repo, base, feature_branch):
    shas = run_git(
        repo, "rev-list", "--reverse", "--no-merges", f"{base}..{feature_branch}"
    ).splitlines()
    return [sha for sha in shas if is_forced_refactor(repo, sha)]


def is_forced_refactor(repo, sha):
    gate = run_git(
        repo, "log", "-1", "--format=%(trailers:key=Gate,valueonly)", sha
    )
    return gate.strip() == FORCED_REFACTOR_GATE


def sum_changed_files_and_lines(repo, shas):
    paths = set()
    lines = 0
    for sha in shas:
        numstat = run_git(repo, "show", "--numstat", "--format=", sha)
        for row in numstat.splitlines():
            added, deleted, path = row.split("\t", 2)
            paths.add(path)
            lines += count_text_lines(added) + count_text_lines(deleted)
    return len(paths), lines


def count_text_lines(numstat_cell):
    # git prints "-" for a binary file: no countable lines
    return 0 if numstat_cell == "-" else int(numstat_cell)


def git_succeeds(repo, *args):
    result = subprocess.run(
        ["git", *args], cwd=repo, capture_output=True, text=True
    )
    return result.returncode == 0


def move_onto_split_branches(
    *, repo, base, shas, split_branches, feature_branch
):
    """Return None once moved, else the operation that
    conflicted.

    A conflict is aborted and the repo goes back to the branch
    and commit it started on, with neither split branch left
    behind. A detached start goes back to its commit.
    """
    original_ref = run_git(repo, "rev-parse", "--abbrev-ref", "HEAD")
    if original_ref == "HEAD":
        original_ref = run_git(repo, "rev-parse", "HEAD")
    run_git(repo, "branch", split_branches.behavior, feature_branch)
    run_git(repo, "checkout", "-b", split_branches.refactor, base)
    conflicting_operation = None
    if not git_succeeds(repo, "cherry-pick", *shas):
        conflicting_operation = "cherry-pick"
    elif not git_succeeds(
        repo, "rebase", split_branches.refactor, split_branches.behavior
    ):
        conflicting_operation = "rebase"
    if conflicting_operation is not None:
        run_git(repo, conflicting_operation, "--abort")
        run_git(repo, "checkout", original_ref)
        run_git(repo, "branch", "-D", *split_branches)
    return conflicting_operation


def get_kept_report(shas, files, lines):
    return {
        "outcome": "kept",
        "files": files,
        "lines": lines,
        "commits": shas,
        "refactor_branch": None,
        "behavior_branch": None,
        "needs_push": [],
        "pr_entry": None,
    }


def get_moved_report_fields(split_branches):
    return {
        "outcome": "moved",
        "refactor_branch": split_branches.refactor,
        "behavior_branch": split_branches.behavior,
        "needs_push": [
            {"branch": branch, "force_with_lease": False}
            for branch in split_branches
        ],
    }


def read_plan_with_refactor_entry(arguments, split_branches):
    if arguments.plan is None:
        return None
    return get_plan_with_refactor_entry(
        arguments.plan.read_text(),
        arguments.feature_pr,
        split_branches,
    )


def get_conflict_finding(arguments, operation, report):
    return CONFLICT_FINDING_TEMPLATE.format(
        operation=operation,
        feature_branch=arguments.feature_branch,
        count=len(report["commits"]),
        files=report["files"],
        lines=report["lines"],
        max_files=MAX_FILES,
        max_changed_lines=MAX_CHANGED_LINES,
        commit_list="\n".join(report["commits"]),
    )


def get_conflict_report_fields(arguments, operation, report):
    finding_path = arguments.finding_out
    if finding_path is not None:
        finding = get_conflict_finding(arguments, operation, report)
        write_text_atomically(finding_path, finding, FINDING_TEMP_PREFIX)
    return {
        "outcome": "conflict",
        "conflict_operation": operation,
        "finding": None if finding_path is None else str(finding_path),
    }


def move_forced_refactors(arguments, report, split_branches):
    # Read the plan before any git move, so a bad
    # plan leaves the repo untouched.
    plan_update = read_plan_with_refactor_entry(arguments, split_branches)
    conflicting_operation = move_onto_split_branches(
        repo=arguments.repo,
        base=arguments.base,
        shas=report["commits"],
        split_branches=split_branches,
        feature_branch=arguments.feature_branch,
    )
    if conflicting_operation is not None:
        return get_conflict_report_fields(
            arguments, conflicting_operation, report
        )
    fields = get_moved_report_fields(split_branches)
    if plan_update is not None:
        plan_text, label = plan_update
        write_text_atomically(arguments.plan, plan_text, PLAN_TEMP_PREFIX)
        fields["pr_entry"] = label
    return fields


def main(argv):
    arguments = parse_arguments(argv)
    split_branches = get_split_branches(
        arguments.repo, arguments.feature_branch
    )
    shas = [] if split_branches is None else list_forced_refactor_commits(
        arguments.repo, arguments.base, arguments.feature_branch
    )
    files, lines = sum_changed_files_and_lines(arguments.repo, shas)
    report = get_kept_report(shas, files, lines)
    if files > MAX_FILES or lines > MAX_CHANGED_LINES:
        report.update(move_forced_refactors(arguments, report, split_branches))
    print(json.dumps(report))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

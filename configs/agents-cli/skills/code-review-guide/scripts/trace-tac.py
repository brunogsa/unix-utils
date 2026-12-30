#!/usr/bin/env python3
import json
import os
import re
import runpy
import sys
from pathlib import Path
from typing import TypedDict

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "scripts"))
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "scripts/plan_tasks"))
from plan_criteria import read_task_details
from pr_criteria import (
    CRITERION_HEADINGS_HELP,
    CheckFailure,
    read_criterion_titles,
    read_stack,
    read_text,
    sorted_criteria,
)

# Loaded by path because the hyphenated name blocks an import.
DESIGN_TESTS = runpy.run_path(str(Path(__file__).resolve().parents[3] / "scripts/plan_tasks/extract-design-tests.py"))

USAGE = "usage: trace-tac.py [<spec>] <plan> [--repo DIR] [--tac <criterion id>]"
OPTIONS = ("--repo", "--tac")

TEST_FILE = re.compile(r"\.(?:test|spec)\.[^.]+$|^test_.*\.py$|_test\.(?:py|go)$|\.bats$")
SKIPPED_DIRS = {".git", ".worktrees", "node_modules", "__pycache__", ".venv", "venv", "dist", "build", "coverage"}
TEST_TITLES = (
    re.compile(r"""\b(?:it|test|describe|context)(?:\.\w+)?(?:\(.*?\))?\(\s*(["'`])(?P<name>.*?)\1"""),
    re.compile(r"^\s*(?:async\s+)?def\s+(?P<name>test\w*)"),
    re.compile(r"^\s*class\s+(?P<name>Test\w*)"),
    re.compile(r'@test\s+"(?P<name>.*?)"'),
    re.compile(r"^func\s+(?P<name>Test\w+)"),
)
NON_WORD = re.compile(r"[^a-z0-9]+")


class UsageError(Exception):
    pass


class TestTitle(TypedDict):
    file: str
    line: int
    name: str


def print_help():
    print(f"""trace-tac.py - trace each Testable Acceptance Criterion to its PR, tasks and tests

{CRITERION_HEADINGS_HELP}

The `**Testable Acceptance criteria**` field under `## Task Breakdown`
links criteria to tasks. The `## PR Breakdown` section links tasks to PRs.
For legacy criterion headings, the error includes the rename command.

A test proves a criterion when a test file under --repo holds a test or
describe title that cites the criterion id (`UTAC-3`, `utac_3`), quotes
its title, or equals a title under Automated tests for that criterion in the plan.

Usage:
  trace-tac.py [<spec>] <plan> [--repo DIR] [--tac <criterion id>]

--repo DIR            the checkout to search for tests (default: the current dir)
--tac <criterion id>  trace only that criterion, e.g. UTAC-3

stdout: a JSON list, uncovered criteria first, then user criteria before
        delivery criteria, each by number:
        [{{"ac": "UTAC-1", "title": "...", "pr": "PR-1", "tasks": [1],
          "tests": [{{"file": "...", "line": 2, "name": "..."}}],
          "status": "covered"}}]
stderr: the error, or the usage text on a usage error
exit: 0 every traced criterion has a test; 1 one has none, or a missing
      spec, plan or criterion; 2 usage error""")


def main(args):
    if args in (["-h"], ["--help"]):
        print_help()
        return 0
    try:
        spec, plan, options = parse_args(args)
    except UsageError:
        print(USAGE, file=sys.stderr)
        return 2

    try:
        rows = trace_criteria(spec, plan, repo=Path(options.get("--repo", ".")), only=options.get("--tac"))
    except CheckFailure as failure:
        print(f"error: {failure}", file=sys.stderr)
        return 1
    print(json.dumps(rows, ensure_ascii=False, indent=2))
    return 1 if any(row["status"] == "uncovered" for row in rows) else 0


def parse_args(args):
    positional, options = [], {}
    remaining = list(args)
    while remaining:
        arg = remaining.pop(0)
        if arg in OPTIONS and remaining:
            options[arg] = remaining.pop(0)
        elif arg.startswith("-"):
            raise UsageError(arg)
        else:
            positional.append(arg)
    if len(positional) not in (1, 2):
        raise UsageError(positional)
    *spec, plan = positional
    return (spec[0] if spec else None), plan, options


def trace_criteria(spec, plan, *, repo, only):
    titles = read_criterion_titles(plan, spec)
    if only and only not in titles:
        raise CheckFailure(f"{only} is not defined in {spec or plan}")
    planned = read_planned_titles_by_criterion(plan)
    _, declared = read_task_details(read_text(plan).splitlines())
    owners = {criterion: pr.label for pr in reversed(read_stack(plan)) for criterion in pr.criteria}
    repo_tests = read_repo_test_titles(repo)

    rows = []
    for criterion in sorted_criteria([only] if only else titles):
        tasks = sorted(task for task, criteria in declared.items() if criterion in criteria)
        tests = [
            test for test in repo_tests
            if proves(test["name"], criterion=criterion, title=titles[criterion], planned=planned.get(criterion, set()))
        ]
        rows.append({
            "ac": criterion,
            "title": titles[criterion],
            "pr": owners.get(criterion),
            "tasks": tasks,
            "tests": tests,
            "status": "covered" if tests else "uncovered",
        })
    return sorted(rows, key=lambda row: row["status"] == "covered")


def read_planned_titles_by_criterion(plan):
    try:
        rows = DESIGN_TESTS["read_design_rows"](str(plan))
    except DESIGN_TESTS["PlanSectionError"] as error:
        raise CheckFailure(f"cannot read the Automated tests trees of {plan}: {error.message}") from None
    planned = {}
    for row in rows:
        for criterion in row.acs:
            planned.setdefault(criterion, set()).add(normalize(row.title))
    return planned


def read_repo_test_titles(repo) -> list[TestTitle]:
    from checkout.checkout_sources import is_checkout_path

    tests = []
    for directory, subdirectories, files in os.walk(repo):
        subdirectories[:] = sorted(name for name in subdirectories if name not in SKIPPED_DIRS)
        for name in sorted(files):
            path = Path(directory) / name
            if TEST_FILE.search(name) and is_checkout_path(repo=repo, source=path):
                tests += read_file_tests(path, repo=repo)
    return tests


def read_file_tests(path, *, repo) -> list[TestTitle]:
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeDecodeError):
        return []
    relative = path.relative_to(repo).as_posix()
    tests = []
    for number, text in enumerate(lines, start=1):
        title = next(filter(None, (pattern.search(text) for pattern in TEST_TITLES)), None)
        if title:
            tests.append(TestTitle(file=relative, line=number, name=title.group("name")))
    return tests


def proves(name, *, criterion, title, planned):
    prefix, number = criterion.split("-")
    cites_id = re.search(rf"(?<![a-z0-9]){prefix}[-_ ]?{number}(?![0-9])", name, re.IGNORECASE)
    normalized = normalize(name)
    return bool(cites_id) or normalize(title) in normalized or normalized in planned


def normalize(text):
    return NON_WORD.sub(" ", text.lower()).strip()


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

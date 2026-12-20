#!/usr/bin/env python3
# get-unplanned-tests.py - list tests a branch adds that no plan
#   title names.
#
# Usage:
#   get-unplanned-tests.py <plan-path> --base <ref>
#     [--reviewed <revision> [--diff <prepared-patch>]]
#
# stdin: none; run inside the repository under test.
# stdout: JSON array, one {path, line, title, gate} object per
#   unplanned test; [] when none.
# exit: 0 success, 2 bad ref, unreadable plan or no plan titles
import argparse
import json
import re
import subprocess
import sys
from pathlib import Path
from typing import NoReturn

HARNESS_SCRIPTS = Path(__file__).resolve().parent

PLAN_READER = HARNESS_SCRIPTS / "read-plan-tasks.py"

GATE_UNKNOWN = "gate unknown"

PYTHON_TEST = re.compile(
    r"^\s*(?:async\s+)?def\s+(?P<title>test_\w*)\s*\("
)

GO_TEST = re.compile(r"^func\s+(?P<title>Test\w*)\s*\(")

# The lookbehind rejects a member call like `/^a/.test("abc")`.
JS_TEST = re.compile(
    r"(?<![.\w$])(?:it|test)(?:\.(?:only|skip))?(?:\.each\(.*\))?"
    r"""\s*\(\s*(?P<quote>["'`])(?P<title>.*?)(?P=quote)"""
)

# A file declares tests only in its own language's form, so
# another language's form inside a string is not a test.
JS_EXTENSIONS = (".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs")

DECLARATION_PATTERN_BY_EXTENSION = {
    ".py": PYTHON_TEST,
    ".go": GO_TEST,
    **{extension: JS_TEST for extension in JS_EXTENSIONS},
}

HUNK_HEADER = re.compile(r"^@@ -\S+ \+(\d+)(?:,\d+)? @@")

CAMEL_BOUNDARY = re.compile(r"(?<=[a-z0-9])(?=[A-Z])")


def fail(message) -> NoReturn:
    print(f"get-unplanned-tests.py: {message}", file=sys.stderr)
    sys.exit(2)


def run_git(*args):
    completed = subprocess.run(
        ["git", "-c", "core.quotepath=off", *args],
        capture_output=True,
        encoding="utf-8",
        errors="replace",
    )
    if completed.returncode != 0:
        fail(f"`git {' '.join(args)}` failed: {completed.stderr.strip()}")
    return completed.stdout


def normalize_title(title):
    """Reduce a title to lowercase words so a Python name, a Go
    name and a JS sentence naming the same behavior compare
    equal."""
    if title.startswith("test_"):
        title = title[len("test_"):]
    elif re.match(r"Test[A-Z0-9]", title):
        title = CAMEL_BOUNDARY.sub(" ", title[len("Test"):])
    without_apostrophes = re.sub(r"['’]", "", title.lower())
    return " ".join(re.sub(r"[\W_]+", " ", without_apostrophes).split())


def read_planned_titles(plan_path):
    completed = subprocess.run(
        [str(PLAN_READER), "design-tests", plan_path],
        capture_output=True,
        text=True,
    )
    if completed.returncode != 0:
        fail(
            f"no planned titles read from {plan_path} "
            f"(extract-design-tests exit {completed.returncode}): "
            f"{completed.stderr.strip()}"
        )
    bare_titles = (
        line.split("\t", 1)[0] for line in completed.stdout.splitlines()
    )
    return {normalize_title(title) for title in bare_titles}


def declared_title(path, source_line):
    """Return the test title a source line of this file
    declares, else None."""
    pattern = DECLARATION_PATTERN_BY_EXTENSION.get(Path(path).suffix)
    if pattern is None:
        return None
    match = pattern.search(source_line)
    return match.group("title") if match else None


def file_diff_sections(diff):
    lines = []
    for diff_line in diff.splitlines():
        if diff_line.startswith("diff --git "):
            yield lines
            lines = []
        else:
            lines.append(diff_line)
    yield lines


def changed_diff_lines(lines):
    path = None
    new_line = None
    for diff_line in lines:
        prefix = diff_line[:1]
        if new_line is None and diff_line.startswith("+++ "):
            # git appends a TAB after a path that holds a space.
            path = (
                None
                if diff_line == "+++ /dev/null"
                else diff_line[len("+++ b/"):].removesuffix("\t")
            )
        elif hunk := HUNK_HEADER.match(diff_line):
            new_line = int(hunk.group(1))
        elif path is None or new_line is None:
            continue
        elif prefix == "+":
            yield path, new_line, diff_line
            new_line += 1
        elif prefix == "-":
            yield path, new_line, diff_line
        elif prefix == " ":
            new_line += 1


def list_added_tests(diff):
    """Skip declarations that the patch also removed in the same
    file."""
    added = []
    removed = set()
    for section in file_diff_sections(diff):
        for path, new_line, diff_line in changed_diff_lines(section):
            title = declared_title(path, diff_line[1:])
            if title is None:
                continue
            if diff_line.startswith("-"):
                removed.add((path, title))
            else:
                added.append((path, new_line, title))
    return [
        (added_path, line, title)
        for added_path, line, title in added
        if (added_path, title) not in removed
    ]


def read_gate(path, title, base, reviewed):
    """Return the Gate trailer of the first branch commit that
    introduced this title in this file, or GATE_UNKNOWN when
    that commit carries none. A later edit of the line never
    counts."""
    introducing_commits = run_git(
        "log",
        "--reverse",
        "--format=%H",
        f"-S{title}",
        f"{base}..{reviewed}",
        "--",
        path,
    ).split()
    if not introducing_commits:
        return GATE_UNKNOWN
    trailer = run_git(
        "log",
        "-1",
        "--format=%(trailers:key=Gate,valueonly,unfold)",
        introducing_commits[0],
    ).strip()
    return trailer or GATE_UNKNOWN


def main():
    parser = argparse.ArgumentParser(
        description="List tests the branch adds that match no planned "
        "title in the plan's criterion Automated tests trees."
    )
    parser.add_argument("plan", help="path to the plan markdown file")
    parser.add_argument(
        "--base", required=True, help="ref the branch diverged from"
    )
    parser.add_argument("--reviewed", help="reviewed revision (default: HEAD)")
    parser.add_argument(
        "--diff", type=Path, help="prepared patch for --base through --reviewed"
    )
    args = parser.parse_args()
    if args.diff is not None and args.reviewed is None:
        parser.error("--diff requires --reviewed")

    planned_titles = read_planned_titles(args.plan)
    reviewed = args.reviewed or "HEAD"
    if args.diff is None:
        diff = run_git(
            "diff", "--no-color", "--no-ext-diff", "--no-textconv", "-M",
            "--src-prefix=a/", "--dst-prefix=b/", "-U0", f"{args.base}...{reviewed}",
        )
    else:
        try:
            diff = args.diff.read_text(encoding="utf-8", errors="replace")
        except OSError as error:
            fail(f"cannot read prepared diff: {error}")
    unplanned = [
        {
            "path": path,
            "line": line,
            "title": title,
            "gate": read_gate(path, title, args.base, reviewed),
        }
        for path, line, title in list_added_tests(diff)
        if normalize_title(title) not in planned_titles
    ]
    print(json.dumps(unplanned, indent=2))


if __name__ == "__main__":
    main()

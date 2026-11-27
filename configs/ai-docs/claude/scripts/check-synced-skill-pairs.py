#!/usr/bin/env python3
# check-synced-skill-pairs.py - fail when same-name synced
#   skills differ in content
#
# Usage:
#   check-synced-skill-pairs.py [--root DIR]...
#
# stdin: none
# stdout: each synced skill name once, sorted, only on exit 0
# stderr: one line per differing pair or nameless skill
# exit: 0 when every same-name pair is identical, 1 otherwise

import argparse
import sys
from pathlib import Path

SKILL_FILE = "SKILL.md"
DEFAULT_ROOT = Path(__file__).resolve().parent.parent / "skills" / "synced"


def parse_args(argv):
    parser = argparse.ArgumentParser(
        description="Exit non-zero when same-name synced skills"
        " differ in content."
    )
    parser.add_argument(
        "--root",
        action="append",
        type=Path,
        help="directory holding synced skill buckets (default:"
        " skills/synced beside this script)",
    )
    return parser.parse_args(argv)


def read_frontmatter_name(text):
    lines = text.splitlines()
    if not lines or lines[0] != "---":
        return None
    for line in lines[1:]:
        if line == "---":
            return None
        key, _, value = line.partition(":")
        if key == "name" and value.strip():
            return value.strip().strip("\"'")
    return None


def group_paths_by_name(roots):
    paths_by_name = {}
    for root in roots:
        for path in sorted(root.rglob(SKILL_FILE)):
            name = read_frontmatter_name(path.read_text())
            paths_by_name.setdefault(name, []).append(path)
    return paths_by_name


def find_problems(paths_by_name):
    problems = []
    for name, paths in paths_by_name.items():
        if name is None:
            problems.extend(f"{path}: no frontmatter name" for path in paths)
            continue
        contents = {path: path.read_text() for path in paths}
        if len(set(contents.values())) > 1:
            files = ", ".join(str(path) for path in paths)
            problems.append(f"skill '{name}' differs across: {files}")
    return problems


def main(argv):
    args = parse_args(argv)
    roots = args.root or [DEFAULT_ROOT]
    missing_roots = [root for root in roots if not root.is_dir()]
    for root in missing_roots:
        print(f"{root}: synced skill root does not exist", file=sys.stderr)
    if missing_roots:
        return 1
    paths_by_name = group_paths_by_name(roots)
    problems = find_problems(paths_by_name)
    for problem in problems:
        print(problem, file=sys.stderr)
    if problems:
        return 1
    for name in sorted(paths_by_name):
        print(name)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

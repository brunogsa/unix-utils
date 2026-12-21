#!/usr/bin/env python3
import os
import re
import sys
from importlib import import_module
from pathlib import Path
from urllib.parse import unquote

HARNESS = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(HARNESS / "scripts"))
sys.path.insert(0, str(HARNESS / "tools" / "doc-format"))
drop_ignored = import_module("git_ignored").drop_ignored
scan_fence_events = import_module("parse-fences").scan_fence_events
refs = import_module("check-refs")
layout = import_module("check-hard-wrap")

SKILL = "SKILL.md"
EXCLUDED = {".git", ".pytest_cache", "__pycache__", "node_modules", ".venv"}
LICENSES = {"license", "license.txt", "license.md"}
MAIN_GUARD = re.compile(rb"""if\s+__name__\s*==\s*['"]__main__['"]""")
LINK = re.compile(r"(?<!\\)\[[^\]\n]*\]\(([^)\n]+)\)")


def print_help():
    print("""check-resource-links.py - Find resources unreachable from SKILL.md.

Usage:
  check-resource-links.py <skills-root> [skill-name ...]

Follows relative Markdown links and images within each selected skill.
Prints broken file links, unreachable paths and a summary for each skill.
Use check-refs.py to validate anchors and links across skills.
exit: 0 all reachable, 1 findings, 2 invalid input or read error""")


def select_skills(root, names):
    if not root.is_dir():
        raise ValueError(f"not a skills directory: {root}")
    candidates = [entry for entry in root.iterdir() if entry.name not in EXCLUDED | {"synced"} and entry.is_dir()]
    available = {path.name: path.resolve() for path in drop_ignored(candidates)}
    unknown = set(names) - available.keys()
    if unknown:
        raise ValueError("unknown skill: " + ", ".join(sorted(unknown)))
    if not available:
        raise ValueError(f"no skills in {root}")
    return [(name, available[name]) for name in sorted(set(names) or available)]


def raise_error(error):
    raise error


def resource_paths(skill):
    for base, directories, files in os.walk(skill, onerror=raise_error):
        directories[:] = [name for name in directories if name not in EXCLUDED]
        for name in files:
            if name.lower() in LICENSES or name.endswith((".pyc", ".pyo")):
                continue
            yield Path(base) / name


def inventories(skills):
    owners = {path: name for name, skill in skills for path in resource_paths(skill)}
    files = {name: set() for name, _ in skills}
    for path in drop_ignored(owners):
        files[owners[path]].add(path)
    return files


def can_group(path, skill):
    parts = path.relative_to(skill).parts
    if parts[0] == "usage-history" or parts[:2] == ("scripts", "tests"):
        return True
    if parts[0] != "scripts" or path.suffix != ".py" or path.is_symlink():
        return False
    source = path.read_bytes()
    return not source.startswith(b"#!") and not MAIN_GUARD.search(source)


def prose_lines(lines):
    events, _ = scan_fence_events(lines, indent=True)
    previous = ""
    column = 0
    in_code = False
    for line, event in zip(lines, events):
        if event.in_fence or event.event:
            previous = ""
            in_code = False
            continue
        indent = layout.indent_columns(line)
        in_code = layout.inside_indented_code(line, previous, indent, column + layout.INDENTED_CODE_INDENT, in_code)
        previous = line
        if not in_code:
            column = layout.update_list_column(line, indent, column)
            yield line


def markdown_targets(document):
    lines = refs.read_lines(document)
    if lines and lines[0].strip() == "---":
        for index, line in enumerate(lines[1:], 1):
            if line.rstrip() in {"---", "..."}:
                lines = lines[index + 1:]
                break
    prose = "\n".join(prose_lines(lines))
    for line in re.sub(r"<!--.*?(?:-->|\Z)", "", prose, flags=re.S).splitlines():
        for target in LINK.findall(refs.get_line_without_code_spans(line)):
            destination = target[1:].partition(">")[0] if target.startswith("<") else target.split(" ", 1)[0]
            path = re.split(r"[?#]", destination)[0]
            if path and not path.startswith(("/", "~")) and not re.search(r"[:{}]", path):
                yield unquote(path)


def audit(skill, files):
    pending = [skill / SKILL]
    visited = set()
    groups = set()
    dangling = {file for file in files if file.is_symlink() and not file.exists()}
    broken = {f"symlink {path.relative_to(skill)}" for path in dangling}
    while pending:
        document = pending.pop()
        if document in visited:
            continue
        visited.add(document)
        if document.is_symlink() or document.suffix.lower() not in refs.MARKDOWN_SUFFIXES:
            continue
        for path in markdown_targets(document):
            target = Path(os.path.abspath(document.parent / path))
            if not target.is_relative_to(skill):
                continue
            if not target.exists() or (path.endswith("/") and not target.is_dir()):
                broken.add(f"{document.relative_to(skill)} -> {path}")
            elif target in files:
                pending.append(target)
            elif target != skill and target.is_dir():
                groups.add(target)
    missing = {
        path for path in files - visited
        if not (groups.intersection(path.parents) and can_group(path, skill))
    }
    return missing | dangling, broken


def report(name, skill, files):
    if skill / SKILL not in files:
        print(f"{name}: missing {SKILL}")
        return 1
    missing, broken = audit(skill, files)
    for link in sorted(broken):
        print(f"{name}: broken {link}")
    for path in sorted(missing):
        print(f"{name}: unreachable {path.relative_to(skill)}")
    print(f"{name}: {len(files) - len(missing)}/{len(files)} files reachable")
    return len(missing) + len(broken)


def main(args):
    if args in (["--help"], ["-h"]):
        print_help()
        return 0
    if not args:
        print("ERROR: expected a skills root. See --help.", file=sys.stderr)
        return 2
    try:
        skills = select_skills(Path(args[0]).resolve(), args[1:])
        files = inventories(skills)
        skills = [(name, skill) for name, skill in skills if files[name]]
        if not skills:
            raise ValueError("no skill resources found")
        return int(sum(report(name, skill, files[name]) for name, skill in skills) > 0)
    except (OSError, ValueError, RuntimeError) as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

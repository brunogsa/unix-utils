#!/usr/bin/env python3
import os
import re
import sys
from importlib import import_module
from pathlib import Path
from urllib.parse import unquote, urlsplit

from markdown_it import MarkdownIt

HARNESS = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(HARNESS / "scripts"))
drop_ignored = import_module("git_ignored").drop_ignored
refs = import_module("check-refs")
manifest = import_module("gen-shard-manifest")

SKILL = "SKILL.md"
EXCLUDED = {".git", ".pytest_cache", "__pycache__", "node_modules", ".venv"}
LICENSES = {"license", "license.txt", "license.md"}
MAIN_GUARD = re.compile(rb"""if\s+__name__\s*==\s*['"]__main__['"]""")
MARKDOWN = MarkdownIt("commonmark").enable("table")
CONTRACT_SCRIPTS = {"scripts/plan_tasks/criterion_grammar.py"}
WORKFLOW_CALL = re.compile(
    r"(?i)(?:\b(?:load|use|follow|run|invoke|dispatch|call|spawn|ask|see|from|via)\s+"
    r"(?:the )?(?:skill |agent )?[`*]*|(?<![\w/])[$/])([\w-]+)\b"
)
WORKFLOW_OWNER = re.compile(
    r"(?i)\b([\w-]+)[`*]*\s+(?:owns|writes|reads|checks|runs|validates|handles|provides)\b"
)
LOCAL_PATH = re.compile(r"(?<![\w-])(?:(?:skills|internal-skills|agents|scripts)/[\w./-]+|AGENTS\.md\b)")


def print_help():
    print("""check-resource-links.py - Find resources unreachable from SKILL.md.

Usage:
  check-resource-links.py <skills-root> [skill-name ...]

Follows relative Markdown links and images within each selected skill.
Prints broken file links, unreachable paths and a summary for each skill.
Checks sibling formats/ for broken links and dependencies on workflows.
Use check-refs.py to validate anchors and links across skills.
exit: 0 all reachable, 1 findings, 2 invalid input or read error""")


def has_manifest_files(skills):
    files = [path for skill in skills for path in manifest.list_tree_files(str(skill))]
    return any(not manifest.is_data_file(path) for path in drop_ignored(files))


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
    selected = set(names) or available.keys()
    omitted = [available[name] for name in available.keys() - selected]
    is_full_audit = not has_manifest_files(omitted)
    return [(name, available[name]) for name in sorted(selected)], is_full_audit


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


def markdown_body(document):
    lines = refs.read_lines(document)
    if lines and lines[0].strip() == "---":
        for index, line in enumerate(lines[1:], 1):
            if line.rstrip() in {"---", "..."}:
                lines = lines[index + 1:]
                break
    return "\n".join(lines)


def markdown_destinations(document):
    for block in MARKDOWN.parse(markdown_body(document)):
        for token in block.children or []:
            if token.type == "link_open":
                destination = token.attrs["href"]
            elif token.type == "image":
                destination = token.attrs["src"]
            else:
                continue
            assert isinstance(destination, str)
            yield destination


def markdown_targets(document):
    for destination in markdown_destinations(document):
        encoded_path = re.split(r"[?#]", destination)[0]
        path = unquote(encoded_path)
        is_relative_path = (
            path and not path.startswith(("/", "~"))
            and ":" not in encoded_path and not re.search(r"[{}]", path)
        )
        if is_relative_path:
            yield path


def format_link_issue(document, destination, root):
    link = urlsplit(destination)
    if link.scheme in {"https", "http", "mailto"}:
        return None
    path = unquote(link.path)
    target = (document.parent / path).resolve() if path else document
    allowed = target.is_relative_to(root / "formats") or any(
        target == root / script for script in CONTRACT_SCRIPTS
    )
    if link.scheme or link.netloc or not allowed:
        return "forbidden dependency"
    if not target.is_file():
        return "broken link"
    if link.fragment and not refs.has_heading_anchor(target_path=target, anchor=unquote(link.fragment)):
        return "broken link"
    return None


def workflow_mentions(document, names):
    for number, line in refs.get_unfenced_lines(refs.read_lines(document)):
        prose = re.sub(r"https?://\S+|\]\([^)]+\)", "", line)
        for path in LOCAL_PATH.findall(prose):
            if path.rstrip(".") not in CONTRACT_SCRIPTS:
                yield number, path
        for name in WORKFLOW_CALL.findall(prose) + WORKFLOW_OWNER.findall(prose):
            if name in names:
                yield number, name


def format_findings(skills_root):
    root = skills_root.parent
    formats = root / "formats"
    if not formats.is_dir():
        return
    names = {file.parent.name for file in skills_root.glob("*/SKILL.md")}
    names.update(file.parent.name for file in (root / "internal-skills").glob("*/SKILL.md"))
    names.update(file.stem for file in (root / "agents").glob("*.md"))
    for document in sorted(drop_ignored(resource_paths(formats))):
        source = document.relative_to(root)
        if document.is_symlink():
            yield f"{source}: forbidden symlink"
            continue
        if document.suffix.lower() not in refs.MARKDOWN_SUFFIXES:
            continue
        for destination in markdown_destinations(document):
            issue = format_link_issue(document, destination, root)
            if issue:
                yield f"{source}: {issue} -> {destination}"
        for number, name in workflow_mentions(document, names):
            yield f"{source}:{number}: forbidden dependency -> {name}"


def is_workflow_document(document, skill):
    parts = document.relative_to(skill).with_suffix("").parts
    return not any(re.match(r"^(?:flowchart|diagrams?|examples?)(?:-|$)", part) for part in parts)


def local_targets(document, skill, calls, *, is_workflow):
    if document.is_symlink() or document.suffix.lower() not in refs.MARKDOWN_SUFFIXES:
        return
    for path in markdown_targets(document):
        target = Path(os.path.abspath(document.parent / path))
        if is_workflow and target.parent in calls and target.name == SKILL:
            calls[skill].add(target.parent)
        if target.is_relative_to(skill):
            yield path, target


def unreachable_files(skill, unvisited, groups):
    return {
        path for path in unvisited
        if not (groups.intersection(path.parents) and can_group(path, skill))
    }


def is_broken_target(path, target):
    if path.endswith("/"):
        return not target.is_dir()
    return not target.exists()


def audit(skill, files, calls):
    pending = [(skill / SKILL, True)]
    routes = set()
    groups = set()
    dangling = {file for file in files if file.is_symlink() and not file.exists()}
    broken = {f"symlink {path.relative_to(skill)}" for path in dangling}
    while pending:
        document, via_workflow = pending.pop()
        is_workflow = via_workflow and is_workflow_document(document, skill)
        route = (document, is_workflow)
        if route in routes:
            continue
        routes.add(route)
        for path, target in local_targets(document, skill, calls, is_workflow=is_workflow):
            if is_broken_target(path, target):
                broken.add(f"{document.relative_to(skill)} -> {path}")
            elif target in files:
                pending.append((target, is_workflow))
            elif target != skill and target.is_dir():
                groups.add(target)
    visited = {document for document, _ in routes}
    missing = unreachable_files(skill, files - visited, groups)
    return missing | dangling, broken


def report(name, skill, files, calls):
    if skill / SKILL not in files:
        print(f"{name}: missing {SKILL}")
        return 1
    missing, broken = audit(skill, files, calls)
    for link in sorted(broken):
        print(f"{name}: broken {link}")
    for path in sorted(missing):
        print(f"{name}: unreachable {path.relative_to(skill)}")
    print(f"{name}: {len(files) - len(missing)}/{len(files)} files reachable")
    return len(missing) + len(broken)


def orphaned_packages(calls, internal):
    pending = [skill for skill in calls if skill.parent != internal]
    reached = set()
    while pending:
        skill = pending.pop()
        if skill not in reached:
            reached.add(skill)
            pending.extend(calls[skill])
    return calls.keys() - reached


def audit_packages(root, names):
    skills, is_full_audit = select_skills(root, names)
    internal = root.parent / "internal-skills"
    packages = sorted(path for path in internal.glob("*") if path.is_dir())
    skills.extend((f"internal-skills/{path.name}", path) for path in packages)
    files = inventories(skills)
    selected = [(name, skill) for name, skill in skills if files[name]]
    if not selected:
        raise ValueError("no skill resources found")
    calls = {skill: set() for _, skill in selected}
    findings = sum(report(name, skill, files[name], calls) for name, skill in selected)
    if is_full_audit:
        for package in sorted(orphaned_packages(calls, internal)):
            print(f"{package.relative_to(root.parent)}/{SKILL}: unreachable from public skills")
            findings += 1
    return findings


def main(args):
    if args in (["--help"], ["-h"]):
        print_help()
        return 0
    if not args:
        print("ERROR: expected a skills root. See --help.", file=sys.stderr)
        return 2
    try:
        root = Path(args[0]).resolve()
        findings = audit_packages(root, args[1:])
        for issue in sorted(set(format_findings(root))):
            print(issue)
            findings += 1
        return int(findings > 0)
    except (OSError, ValueError, RuntimeError) as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

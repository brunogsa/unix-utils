#!/usr/bin/env python3
"""Report direct dependencies on another user-maintained skill's
implementation."""

import argparse
import ast
import os
from pathlib import Path
import posixpath
import re


SOURCE_EXTENSIONS = {
    ".md", ".sh", ".bash", ".zsh", ".py", ".js", ".ts", ".mjs", ".cjs",
    ".json", ".jsonc", ".yaml", ".yml", ".toml", ".ini", ".cfg", ".txt",
    ".html", ".css",
}
GENERATED_DIRS = {"node_modules", "__pycache__", ".git", ".venv", ".pytest_cache"}
PATH_TEXT = re.compile(r"""(?:[\w.$~{}%+@#:-]+/)+[\w.$~{}%+@#/:-]*""")
WEB_URL = re.compile(r"""https?://[^\s<>()"`]+""")
PRIVATE_DIR = r"(?:references|scripts|assets|agents|templates)"
FIXTURE_PATH = re.compile(
    r"""\b(?:fake_repo|relocated_repo|tmp_path)\s*[,/]\s*"""
    r"""(?:'[\w./-]+'|"[\w./-]+")(?:\s*/\s*(?:'[\w./-]+'|"[\w./-]+"))*""")


def is_source_file(path):
    if path.suffix.lower() in SOURCE_EXTENSIONS:
        return True
    if path.suffix or not os.access(path, os.X_OK):
        return False
    with path.open("rb") as stream:
        return stream.read(2) == b"#!"


def source_files(directory):
    for base, folders, names in os.walk(directory):
        folders[:] = sorted(name for name in folders if name not in GENERATED_DIRS)
        for name in sorted(names):
            path = Path(base) / name
            if is_source_file(path):
                yield path


def path_owner(path, names):
    parts = posixpath.normpath(path).rstrip(".").split("/")
    for index, name in enumerate(parts[:-1]):
        if name in names:
            target = "/".join(parts[index + 1:])
            explicit = index > 0 and parts[index - 1] in {"skills", "internal-skills", ".."}
            known_surface = re.match(rf"^(?:SKILL\.md|{PRIVATE_DIR})(?:$|[/#])", target)
            if (explicit or known_surface) and target != "SKILL.md":
                return name
    return None


class PublicBoundary:
    def __init__(self, names: set[str]):
        self.names = names
        choices = "|".join(re.escape(name) for name in sorted(names, key=len, reverse=True))
        provider = rf"(?<![\w-])(?P<skill>{choices})(?![\w-])"
        self.step = re.compile(
            provider + r"(?:/SKILL\.md\))?[`'\] )]*(?:and |then |, )*"
            r"(?:run|read|execute|perform|follow|use) (?:its )?(?:step|section)\s+[\d§]",
            re.I)
        self.owned_step = re.compile(provider + r"[`’']*s\s+(?:step\s+|section\s+|§)\d", re.I)
        self.piece = re.compile(
            provider + rf"(?:['’]s|\s+skill['’]s)\s+[`\x22']?{PRIVATE_DIR}/", re.I)
        self.joined = re.compile(
            rf"""['"]{provider}['"]\s*(?:/|,)\s*['"]{PRIVATE_DIR}(?:/|['"])""")
        self.module = re.compile(
            rf"(?:from|import)\s+(?:skills\.)?{provider}\.{PRIVATE_DIR}\b")

    def dependencies(self, line, owner):
        text = WEB_URL.sub("", line)
        targets = set()
        rules = []
        if "/" in text:
            targets.update(path_owner(match.group(), self.names)
                           for match in PATH_TEXT.finditer(text))
            rules.append(self.piece)
        if re.search(r"[\d§]", text):
            rules.extend((self.step, self.owned_step))
        if "'" in text or '"' in text:
            rules.append(self.joined)
        if "." in text:
            rules.append(self.module)
        for rule in rules:
            targets.update(match["skill"] for match in rule.finditer(text))
        return sorted(target for target in targets if target and target != owner)


def path_filters(source, text):
    """Recognize constants used solely to compare names, never
    to open a path."""
    if source.suffix != ".py":
        return set()
    nodes = list(ast.walk(ast.parse(text, filename=str(source))))
    comparisons = {node.left for node in nodes if isinstance(node, ast.Compare)
                   and len(node.ops) == 1 and isinstance(node.ops[0], (ast.In, ast.NotIn))}
    loads = {}
    for node in nodes:
        if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load):
            loads.setdefault(node.id, set()).add(node)
    return {node.lineno for node in nodes if isinstance(node, ast.Assign)
            and isinstance(node.value, ast.Constant) and isinstance(node.value.value, str)
            and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name)
            and loads.get(node.targets[0].id) and loads[node.targets[0].id] <= comparisons}


def evidence_kind(relative, line, historical):
    if relative.suffix == ".md" and "tests" in relative.parts[:-1]:
        return "test input"
    if historical and re.fullmatch(r"\s*- `[^\s`]+`\s*", line):
        return "captured path"
    if relative.suffix == ".md" and re.match(r"\| `[^|`]+` \| (?:convert|stays-sh) \|", line):
        return "conversion inventory row"
    if relative.suffix == ".json" and relative.parts[1:2] == ("run-values",):
        return "captured review run"
    if relative.parts[1:2] == ("usage-history",) and relative.suffix in {".json", ".html"}:
        return "usage report data"
    return None


def classify_source_lines(relative, lines, filters):
    historical = False
    for number, line in enumerate(lines, 1):
        if not line.startswith("  "):
            historical = "at capture time" in line.lower()
        kind = ("path filter" if number in filters
                else evidence_kind(relative, line, historical))
        yield number, line, kind


def classify_dependencies(relative, line, kind, boundary):
    owner = relative.parts[0]
    targets = boundary.dependencies(line, owner)
    actual_line = FIXTURE_PATH.sub("", line) if "tests" in relative.parts else line
    actual = targets if actual_line == line else boundary.dependencies(actual_line, owner)
    for target in targets:
        yield target, kind if target in actual else "temporary test input"


def inspect_source(source, directory, boundary, show_data):
    relative = source.relative_to(directory)
    text = source.read_text()
    lines = text.splitlines()
    filters = path_filters(source, text)
    for number, line, kind in classify_source_lines(relative, lines, filters):
        if kind and not show_data:
            continue
        for target, classification in classify_dependencies(relative, line, kind, boundary):
            if classification and not show_data:
                continue
            label = classification or "private dependency"
            yield classification, f"{relative}:{number}: {label}: {target}"


def inspect_skill(skill, directory, boundary, show_data):
    for source in source_files(skill):
        yield from inspect_source(source, directory, boundary, show_data)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("skills", type=Path)
    parser.add_argument("--show-data", action="store_true", help="also list historical and fixture references")
    args = parser.parse_args()
    directory = args.skills.resolve()
    skills = sorted(path.parent for path in directory.glob("*/SKILL.md"))
    if not skills:
        parser.error(f"no skill entry points in {directory}")
    internal = directory.parent / "internal-skills"
    helpers = sorted(path.parent for path in internal.glob("*/SKILL.md"))
    public_names = {skill.name for skill in skills}
    helper_names = {helper.name for helper in helpers}
    duplicates = public_names & helper_names
    if duplicates:
        parser.error("public and internal skills must have unique names: " + ", ".join(sorted(duplicates)))
    skills.extend(helpers)
    boundary = PublicBoundary(public_names | helper_names)
    count = 0
    for skill in skills:
        for kind, issue in inspect_skill(skill, skill.parent, boundary, args.show_data):
            print(issue)
            if not kind:
                count += 1
    print(f"{count} private dependencies across {len(skills)} skills")
    return int(count != 0)


if __name__ == "__main__":
    raise SystemExit(main())

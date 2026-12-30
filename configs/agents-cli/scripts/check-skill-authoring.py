#!/usr/bin/env python3
import argparse
import re
import sys
from pathlib import Path

import yaml
from markdown_it import MarkdownIt

import skill_caps


MARKER = re.compile(r"^\s*(?:>\s*)*(?:(?:[-*+]|\d+\.)\s+)?\[(Instruction|Why|Example)\]")
MARKDOWN = MarkdownIt("commonmark")


TEXT_FIELDS = {"name", "description", "compatibility"}
FLAGS = {"user-invocable", "disable-model-invocation"}
BUDGETS = {"instructions-budget", "words-budget"}


def header(body):
    lines = body.splitlines()
    if not lines or lines[0] != "---" or "---" not in lines[1:]:
        raise ValueError("expected YAML frontmatter between --- lines")
    source = "\n".join(lines[1:lines.index("---", 1)])
    root = yaml.compose(source, Loader=yaml.SafeLoader)
    if not isinstance(root, yaml.MappingNode):
        raise ValueError("frontmatter must be a mapping")
    fields = {}
    for key, value in root.value:
        if not isinstance(key, yaml.ScalarNode) or key.start_mark.column or key.style:
            raise ValueError("expected a plain field name at the left margin")
        if not lines[key.start_mark.line + 1].startswith(key.value + ":"):
            raise ValueError(f"write {key.value}: with no space before the colon")
        if key.value in fields:
            raise ValueError(f"duplicate field {key.value}")
        if not isinstance(value, yaml.ScalarNode):
            raise ValueError(f"{key.value} must be a scalar")
        raw = source[value.start_mark.index:value.end_mark.index]
        if value.start_mark.line < key.start_mark.line or raw.startswith(("!", "&")):
            raise ValueError(f"{key.value} cannot use YAML tags, anchors or aliases")
        if key.value not in TEXT_FIELDS and value.start_mark.line != key.start_mark.line:
            raise ValueError(f"{key.value} needs a value on the same line")
        fields[key.value] = value
    return fields


def text_errors(key, node, name):
    value = node.value
    if node.tag != "tag:yaml.org,2002:str" or not value.strip():
        yield f"{key} must be nonempty text"
    elif key == "name" and (value != name or len(value) > 64
                            or not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", value)):
        yield "name must match the lowercase directory slug and fit 64 characters"
    elif key == "description" and len(value) > 250:
        yield "description exceeds 250 characters"


def inventory_errors(fields, name):
    for key in ("name", "description"):
        if key not in fields:
            yield f"missing {key}"
    for key, node in fields.items():
        if key in TEXT_FIELDS:
            yield from text_errors(key, node, name)
        elif key in FLAGS:
            if node.style or node.value not in {"true", "false"}:
                yield f"{key} must be true or false"


def budget_errors(key, node, *, name):
    value = node.value
    if node.style or not re.fullmatch("[1-9][0-9]*", value):
        yield f"{key} must be a positive integer"
    elif key == "words-budget":
        ceiling = skill_caps.words_budget_ceiling(name)
        if len(value) > len(str(ceiling)) or int(value) > ceiling:
            yield f"words-budget exceeds {ceiling}"


def field_errors(fields, name):
    yield from inventory_errors(fields, name)
    if name.endswith("-standards") and "instructions-budget" not in fields:
        yield "missing instructions-budget"
    for key, node in fields.items():
        if key in BUDGETS:
            yield from budget_errors(key, node, name=name)
        elif key not in TEXT_FIELDS | FLAGS and key not in skill_caps.KEY_FORMAT:
            yield f"unknown field {key}"


def frontmatter_errors(path, body):
    try:
        fields = header(body)
    except (ValueError, yaml.YAMLError) as error:
        yield f"{path}: {error}"
        return
    for error in field_errors(fields, path.parent.name):
        yield f"{path}: {error}"
    yield from skill_caps.read_caps(path)["errors"]


def prose_lines(body):
    excluded = set()
    for token in MARKDOWN.parse(body):
        if token.type in {"fence", "code_block"}:
            if token.map is None:
                raise TypeError(f"Markdown {token.type} token has no source line map")
            excluded.update(range(*token.map))
    for index, line in enumerate(body.splitlines()):
        if index not in excluded and line.strip():
            yield index + 1, line


def pair_errors(body, standards):
    instructions = 0
    pending = None
    for number, line in prose_lines(body):
        match = MARKER.match(line)
        if pending and not line.startswith(("  - [Why] ", "  - [Example] ")):
            yield f"{pending}: missing [Why] after [Instruction]"
            pending = None
        if not match:
            continue
        kind = match[1]
        if not standards:
            yield f"{number}: [{kind}] belongs only in *-standards/SKILL.md"
        elif kind == "Instruction":
            instructions += 1
            if not line.startswith("- [Instruction] ") or not line.removeprefix("- [Instruction] ").strip():
                yield f"{number}: expected a top-level instruction with text"
            pending = number
        elif kind == "Why":
            if not pending or not line.startswith("  - [Why] ") or not line.removeprefix("  - [Why] ").strip():
                yield f"{number}: expected a nested reason for the preceding instruction"
            pending = None
    if pending:
        yield f"{pending}: missing [Why]"
    if standards and not instructions:
        yield "expected at least one instruction and reason pair"


def has_instruction_budget(body):
    if not body.startswith("---\n"):
        return False
    metadata = body.split("\n---", 1)[0]
    return re.search(r"""^\s*['"]?instructions-budget['"]?\s*:""", metadata, re.MULTILINE)


def check_skill(directory):
    entry = directory / "SKILL.md"
    standards = directory.name.endswith("-standards")
    if not entry.is_file():
        yield f"{entry}: missing skill entry point"
        return
    for path in sorted(directory.rglob("*.md")):
        if any(part.startswith(".") or part in {"node_modules", "__pycache__"}
               for part in path.relative_to(directory).parts):
            continue
        body = path.read_text(encoding="utf-8")
        if path == entry:
            yield from frontmatter_errors(path, body)
        if not (standards and path == entry) and has_instruction_budget(body):
            yield f"{path}: instructions-budget belongs only in *-standards/SKILL.md"
        for issue in pair_errors(body, standards and path == entry):
            yield f"{path}:{issue}"


def show_help():
    print("""Usage: check-skill-authoring.py [skills-directory]
Check personal skill documents for invalid frontmatter and rule pairs.
The default is the repository skills directory. Synced skills are excluded.
Exit 0 for success, 1 for violations and 2 for invalid arguments.""")


def main():
    if sys.argv[1:] in (["--help"], ["-h"]):
        show_help()
        return 0
    parser = argparse.ArgumentParser()
    parser.add_argument("skills", nargs="?", type=Path,
                        default=Path(__file__).resolve().parents[1] / "skills")
    root = parser.parse_args().skills
    if not root.is_dir():
        parser.error(f"missing skills directory: {root}")
    folders = sorted(p for p in root.iterdir() if p.is_dir()
                     and not p.name.startswith(".") and p.name != "synced")
    if not folders:
        parser.error("no personal skills found")
    errors = [error for folder in folders for error in check_skill(folder)]
    for error in errors:
        print(error, file=sys.stderr)
    print(f"Checked {len(folders)} skills, {len(errors)} errors")
    return int(bool(errors))


if __name__ == "__main__":
    sys.exit(main())

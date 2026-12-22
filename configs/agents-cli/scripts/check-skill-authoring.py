#!/usr/bin/env python3
import argparse
import re
import sys
from pathlib import Path

from markdown_it import MarkdownIt


MARKER = re.compile(r"^\s*(?:>\s*)*(?:(?:[-*+]|\d+\.)\s+)?\[(Instruction|Why|Example)\]")
MARKDOWN = MarkdownIt("commonmark")


def prose_lines(body):
    excluded = set()
    for token in MARKDOWN.parse(body):
        if token.type in {"fence", "code_block"}:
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
        if not (standards and path == entry) and has_instruction_budget(body):
            yield f"{path}: instructions-budget belongs only in *-standards/SKILL.md"
        for issue in pair_errors(body, standards and path == entry):
            yield f"{path}:{issue}"


def show_help():
    print("""Usage: check-skill-authoring.py [skills-directory]
Check personal skill documents for misplaced or incomplete rule pairs.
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

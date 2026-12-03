#!/usr/bin/env python3

import argparse
import io
import json
import re
import runpy
import sys
from dataclasses import dataclass
from itertools import groupby
from pathlib import Path


ONE_LINE_LIMIT = 128
INDENT = "  "
OPEN_CONTAINERS = {"[", "{"}
CLOSE_CONTAINERS = {"]", "}"}
JSON_TOKEN = re.compile(r'"(?:[^"\\]|\\.)*"|[{}\[\],:]|[^"{}\[\],: \t\r\n]+')
JSON_WHITESPACE = " \t\r\n"
LINE_DELIMITED = {"jsonl", "ndjson"}
JSON_FENCES = {"json", *LINE_DELIMITED}
LIST_MARKER = re.compile(r" *(?:[-+*]|\d{1,9}[.)]) {1,4}(?! )")
TOOL_DIR = Path(__file__).resolve().parent
TOGGLE_FENCE = runpy.run_path(str(TOOL_DIR.parents[1] / "scripts/parse-fences.py"))["toggle_fence"]


def reject_non_json_constant(token):
    raise ValueError(f"{token} is not a JSON value")


def json_tokens(source):
    json.loads(
        source, parse_int=str, parse_float=str, parse_constant=reject_non_json_constant,
    )
    return JSON_TOKEN.findall(source)


def pretty_json(tokens):
    pieces = []
    depth = 0
    previous = None
    for token in tokens:
        if token in CLOSE_CONTAINERS:
            depth -= 1
            if previous not in OPEN_CONTAINERS:
                pieces.extend(("\n", INDENT * depth))
        elif previous in OPEN_CONTAINERS or previous == ",":
            pieces.extend(("\n", INDENT * depth))

        pieces.append(token)
        if token in OPEN_CONTAINERS:
            depth += 1
        elif token == ":":
            pieces.append(" ")
        previous = token
    return "".join(pieces)


def format_value(source):
    tokens = json_tokens(source)
    compact = "".join(tokens)
    if len(compact) > ONE_LINE_LIMIT:
        return pretty_json(tokens)
    trimmed = source.strip(JSON_WHITESPACE)
    if "\n" not in trimmed and "\r" not in trimmed and len(trimmed) <= ONE_LINE_LIMIT:
        return trimmed
    return compact


def line_delimited_records(source):
    if not source:
        return []
    return source.removesuffix("\n").split("\n")


@dataclass
class MarkdownFence:
    start: int
    column: int
    list_column: int
    marker: str
    width: int
    language: str

    def closes(self, line):
        stripped = line.lstrip(" ")
        indent = len(line) - len(stripped)
        if not self.list_column <= indent <= self.list_column + 3:
            return False
        is_open, _, _ = TOGGLE_FENCE(stripped, True, self.marker, self.width)
        return not is_open

    @property
    def delimiter(self):
        return self.marker * self.width


def find_opener(line, index, list_columns):
    stripped = line.lstrip(" ")
    indent = len(line) - len(stripped)
    if not stripped.strip():
        return None
    while indent < list_columns[-1]:
        list_columns.pop()
    if indent > list_columns[-1] + 3:
        return None

    list_marker = LIST_MARKER.match(line)
    if list_marker:
        indent = list_marker.end()
        list_columns.append(indent)

    opening = line[indent:]
    is_open, marker, width = TOGGLE_FENCE(opening, False, "", 0)
    if not is_open:
        return None
    info = opening[width:].strip()
    if marker == "`" and marker in info:
        return None
    return MarkdownFence(index, indent, list_columns[-1], marker, width, info.lower())


def markdown_fences(lines):
    opened = None
    list_columns = [0]
    in_comment = False
    for index, line in enumerate(lines):
        if opened is not None:
            if opened.closes(line):
                yield opened, index
                opened = None
            continue
        if in_comment or line.lstrip(" ").startswith("<!--"):
            in_comment = "-->" not in line
            continue
        opened = find_opener(line, index, list_columns)

    if opened is not None:
        yield opened, None


def fenced_records(language, source):
    if language == "json":
        return [(language, format_value(source))]

    records = [format_value(line) for line in line_delimited_records(source)]
    blocks = []
    for multiline, values in groupby(records, key=lambda value: "\n" in value):
        if multiline:
            blocks.extend(("json", value) for value in values)
        else:
            blocks.append((language, "\n".join(values)))
    return blocks or [(language, "")]


def newline_for(line):
    for newline in ("\r\n", "\n", "\r"):
        if line.endswith(newline):
            return newline
    return "\n"


def render_fence_block(block, opener, closer, indent, newline):
    content = "".join(indent + line + newline for line in block.split("\n")) if block else ""
    return opener + content + closer


def format_fence(lines, fence, last):
    original_open = lines[fence.start]
    original_close = lines[last]
    newline = newline_for(original_open)
    indent = " " * fence.column
    source = "".join(lines[fence.start + 1:last])
    blocks = fenced_records(fence.language, source)
    rendered_blocks = []
    for index, (language, block) in enumerate(blocks):
        opening_prefix = indent if index else original_open[:fence.column]
        opener = opening_prefix + fence.delimiter + language + newline
        if index == 0 and language == fence.language:
            opener = original_open
        closer = original_close if index == len(blocks) - 1 else indent + fence.delimiter + newline
        rendered_blocks.append(render_fence_block(block, opener, closer, indent, newline))
    return newline.join(rendered_blocks)


def markdown_lines(source):
    return list(io.StringIO(source, newline=""))


def format_markdown(source, *, changed_lines=None, deleted_gaps=()):
    lines = markdown_lines(source)
    output = []
    cursor = 0
    for fence, end in markdown_fences(lines):
        if fence.language not in JSON_FENCES:
            continue
        last_selected_line = len(lines) if end is None else end + 1
        fence_lines = range(fence.start + 1, last_selected_line + 1)
        deletion_limit = len(lines) + 1 if end is None else end + 1
        contains_deletion = any(fence.start + 1 <= gap < deletion_limit for gap in deleted_gaps)
        if changed_lines is not None and changed_lines.isdisjoint(fence_lines) and not contains_deletion:
            continue
        try:
            if end is None:
                raise ValueError("unclosed JSON fence")
            formatted = format_fence(lines, fence, end)
        except ValueError as error:
            raise ValueError(f"line {fence.start + 1}: {error}") from error
        output.extend(lines[cursor:fence.start])
        output.append(formatted)
        cursor = end + 1
    output.extend(lines[cursor:])
    return "".join(output)


def read_utf8(path):
    return path.read_bytes().decode("utf-8")


def format_file(path, original):
    source = read_utf8(path)
    extension = path.suffix.lower().removeprefix(".")
    if extension == "md":
        changed_lines = None
        deleted_gaps = ()
        if original is not None:
            change_detector = runpy.run_path(str(TOOL_DIR / "review-markdown.py"))
            changed_lines, deleted_gaps = change_detector["changed_line_numbers"](
                markdown_lines(read_utf8(original)), markdown_lines(source),
            )
        return source, format_markdown(source, changed_lines=changed_lines, deleted_gaps=deleted_gaps)
    if extension == "json":
        return source, format_value(source).replace("\n", newline_for(source)) + newline_for(source)
    if extension in LINE_DELIMITED:
        records = ["".join(json_tokens(record)) for record in line_delimited_records(source)]
        newline = newline_for(source)
        return source, (newline.join(records) + newline) if records else ""
    raise ValueError("expected a .md, .json, .jsonl or .ndjson file")


def main():
    parser = argparse.ArgumentParser(description="Format an authored JSON example to stdout.")
    parser.add_argument("--check", action="store_true", help="report formatting changes without printing the file")
    parser.add_argument("--against", type=Path, help="with --check, inspect Markdown fences changed since this file")
    parser.add_argument("path", type=Path)
    args = parser.parse_args()
    if args.against and (not args.check or args.path.suffix.lower() != ".md"):
        parser.error("--against requires --check and a .md input")

    try:
        source, formatted = format_file(args.path, args.against)
    except (OSError, ValueError, RecursionError) as error:
        print(f"{args.path}: {error}", file=sys.stderr)
        return 2
    if args.check:
        if formatted != source:
            print(f"{args.path}: JSON formatting differs")
            return 1
        return 0

    sys.stdout.buffer.write(formatted.encode("utf-8"))
    return 0


if __name__ == "__main__":
    sys.exit(main())

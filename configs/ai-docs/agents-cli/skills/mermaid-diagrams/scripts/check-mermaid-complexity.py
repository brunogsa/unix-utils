#!/usr/bin/env python3

import html
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

from mermaid_blocks import mermaid_blocks


PARSER = Path(__file__).resolve().with_name("read-mermaid-structure.cjs")
FLOWCHART_DECLARATIONS = {"flowchart", "graph", "flowchart-elk", "flowchart-v2"}
FRONTMATTER = re.compile(
    r"\A(?P<indent>[ \t]*)---[ \t]*\r?\n.*?^(?P=indent)---[ \t]*\r?\n",
    re.MULTILINE | re.DOTALL,
)
DIRECTIVE = re.compile(r"%%\{.*?\}%%", re.DOTALL)
C4_MARKER = "%% complexity: c4"
NODE_CAPS = {"flowchart": 16, "C4 flowchart": 32, "sequence": 4}
EDGE_CAP = 32
NODE_WORD_CAP = 16
EDGE_WORD_CAP = 32
NOTE_WORD_CAP = 64


def print_help():
    print("""Usage: check-mermaid-complexity.py FILE [FILE ...]
       check-mermaid --changed-blocks-json
       check-mermaid --extract FILE...
       check-mermaid --extract-before-edit FILE...

Read Mermaid fences from Markdown or standalone .mmd diagrams.
The hook mode reads an array of {path, line, source} objects from stdin.
Print each diagram's counts to stdout and violations or errors to stderr.

Exit 0 when supported diagrams pass, 1 for violations, and 2 if a check fails to run.""")


def diagram_kind(source):
    header = FRONTMATTER.sub("", source.lstrip("\ufeff"), count=1)
    header = DIRECTIVE.sub("", header)
    previous_line = ""
    for line in header.splitlines():
        text = line.strip()
        if text and not text.startswith("%%"):
            kind = re.split(r"[\s;]", text, maxsplit=1)[0]
            if kind in FLOWCHART_DECLARATIONS:
                return "C4 flowchart" if previous_line == C4_MARKER else "flowchart"
            return "sequence" if kind == "sequenceDiagram" else kind
        previous_line = text
    raise ValueError("empty Mermaid diagram")


def read_blocks(arguments, *, allow_unclosed=False):
    if arguments == ["--changed-blocks-json"]:
        blocks = json.load(sys.stdin)
        if not isinstance(blocks, list):
            raise ValueError("expected a JSON array of Mermaid blocks")
        return blocks

    if not arguments or any(argument.startswith("-") for argument in arguments):
        raise ValueError("expected Markdown or .mmd paths (see --help)")
    blocks = []
    for argument in arguments:
        path = Path(argument)
        if path.suffix.lower() not in {".md", ".mmd"}:
            raise ValueError(f"{path}: expected a .md or .mmd file")
        blocks.extend(mermaid_blocks(path.read_text(encoding="utf-8"), path, allow_unclosed=allow_unclosed))
    return blocks


def parse_diagrams(diagrams):
    mmdc = shutil.which("mmdc")
    node = shutil.which("node")
    if not mmdc or not node:
        raise ValueError("checking Mermaid complexity requires node and mmdc on PATH")

    result = subprocess.run(
        [node, str(PARSER), mmdc],
        input=json.dumps(diagrams),
        text=True,
        capture_output=True,
        timeout=35,
        check=False,
    )
    if result.returncode != 0:
        details = result.stderr.strip() or f"exited {result.returncode}"
        raise ValueError(f"cannot start the Mermaid parser: {details}")
    return json.loads(result.stdout)


def visible_label(text):
    with_breaks = re.sub(r"</?(?:br|div|p|li)\b[^>]*>", " ", text, flags=re.IGNORECASE)
    without_tags = re.sub(r"</?[a-zA-Z][^>]*>", "", with_breaks)
    decoded = re.sub(r"#(\w+);", r"&\1;", without_tags)
    return " ".join(html.unescape(decoded).split())


def label_words(labels, kind, cap, violations):
    total = 0
    for name, text in labels:
        label = visible_label(text)
        count = len(label.split())
        total += count
        if count > cap:
            violations.append(
                f'{kind} "{name}": {count} words exceeds {cap}. Shorten "{label}" '
                "or move details into nearby prose."
            )
    return total


def report_diagram(location, kind, diagram):
    if "error" in diagram:
        print(f"{location}: cannot parse Mermaid: {diagram['error']}", file=sys.stderr)
        return 2

    nodes = diagram["nodes"]
    edges = diagram["edges"]
    notes = diagram["notes"]
    violations = []
    for count, noun, cap in [(len(nodes), "nodes", NODE_CAPS[kind]), (len(edges), "edges", EDGE_CAP)]:
        if count > cap:
            violations.append(f"{count} {noun} exceeds {cap}. Split the diagram by phase.")

    words = label_words(nodes, "node label", NODE_WORD_CAP, violations)
    words += label_words(edges, "edge label", EDGE_WORD_CAP, violations)
    words += label_words(notes, "note", NOTE_WORD_CAP, violations)
    edge_noun = "edge" if len(edges) == 1 else "edges"
    node_noun = "node" if len(nodes) == 1 else "nodes"
    summary = f"{len(nodes)} {node_noun}, {len(edges)} {edge_noun}"
    if kind == "sequence":
        note_noun = "note" if len(notes) == 1 else "notes"
        summary += f", {len(notes)} {note_noun}"
    print(f"{location}: {kind}: {summary}, {words} words")
    for violation in violations:
        print(f"{location}: {violation}", file=sys.stderr)
    return int(bool(violations))


def check_blocks(blocks):
    diagrams = []
    status = 0
    for block in blocks:
        location = f"{block['path']}:{block['line']}"
        try:
            kind = diagram_kind(block["source"])
        except ValueError as error:
            print(f"{location}: {error}", file=sys.stderr)
            status = 2
            continue
        if kind in NODE_CAPS:
            diagrams.append({"location": location, "kind": kind, "source": block["source"]})
        else:
            print(f"{location}: complexity unchecked for {kind}")

    if diagrams:
        for block, diagram in zip(diagrams, parse_diagrams(diagrams), strict=True):
            verdict = report_diagram(block["location"], block["kind"], diagram)
            status = max(status, verdict)
    return status


def main(arguments):
    if arguments == ["--help"]:
        print_help()
        return 0
    try:
        if arguments[:1] in (["--extract"], ["--extract-before-edit"]):
            print(json.dumps(read_blocks(arguments[1:], allow_unclosed=arguments[0] == "--extract-before-edit")))
            return 0
        return check_blocks(read_blocks(arguments))
    except (ValueError, OSError, KeyError, TypeError, subprocess.TimeoutExpired) as error:
        print(f"check-mermaid-complexity: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

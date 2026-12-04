#!/usr/bin/env -S PYTHONCOERCECLOCALE=0 python3
import os
import re
import runpy
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

AGENTS_CLI = Path(__file__).resolve().parents[3]
FENCES = runpy.run_path(str(AGENTS_CLI / "scripts" / "parse-fences.py"))

USAGE = "usage: check-mermaid-renders.py <doc-path>"
MERMAID_INFO = "mermaid"

# The C locale's [[:space:]], without the newline a line never
# holds.
BLANK_CHARACTERS = " \t\v\f\r"
STACK_NOISE = re.compile(r"[ \t\v\f\r]*at |Parser\.parseError")


class MermaidBlock:
    def __init__(self, *, index, fence_line):
        self.index = index
        self.fence_line = fence_line
        self.lines = []


def main(args):
    if args in (["-h"], ["--help"]):
        print_help()
        return 0
    if len(args) != 1:
        print(USAGE, file=sys.stderr)
        return 2

    doc = args[0]
    if not os.path.isfile(doc):
        print(f"error: file not found: {doc}", file=sys.stderr)
        return 2
    mmdc = shutil.which("mmdc")
    if mmdc is None:
        print(
            "error: mmdc not found on PATH; install it by running install.sh"
            " (it installs @mermaid-js/mermaid-cli).",
            file=sys.stderr,
        )
        return 2

    lines = read_lines(doc)
    blocks, opener_line = find_mermaid_blocks(lines)
    if opener_line is not None:
        print(f"error: unclosed code fence opened at line {opener_line} in {doc}", file=sys.stderr)
        return 2

    doc_name = os.path.basename(doc)
    if not blocks:
        print(f"OK: no mermaid diagrams to check in {doc_name}.")
        return 0
    with tempfile.TemporaryDirectory() as work_dir:
        failed = sum(not renders(block, mmdc=mmdc, work_dir=Path(work_dir), doc=doc) for block in blocks)
    if failed:
        write_stderr_lines(
            [
                f"{failed} of {len(blocks)} mermaid diagrams in {doc_name} failed to render.",
                f"Dispatch the mermaid-fixer agent on {doc} to repair them.",
            ]
        )
        return 1
    print(f"OK: all {len(blocks)} mermaid diagrams render in {doc_name}.")
    return 0


def read_lines(doc):
    with open(doc, "rb") as document:
        text = document.read().decode("latin-1")
    lines = text.split("\n")
    if text.endswith("\n"):
        lines.pop()
    return lines


def find_mermaid_blocks(lines):
    """Return (each mermaid block in document order, the line of
    a fence left open or None). A fence indented under a list
    item still counts."""
    events, opener_line = FENCES["scan_fence_events"](lines, indent=True)
    blocks, current = [], None
    for number, (line, event) in enumerate(zip(lines, events), start=1):
        if event.event == "open":
            info = event.tail.replace(" ", "").replace("\t", "")
            current = MermaidBlock(index=len(blocks) + 1, fence_line=number) if info == MERMAID_INFO else None
            if current is not None:
                blocks.append(current)
        elif event.event == "close":
            current = None
        elif current is not None:
            current.lines.append(line)
    return blocks, opener_line


def renders(block, *, mmdc, work_dir, doc):
    source = work_dir / f"block-{block.index}.mmd"
    source.write_bytes("".join(line + "\n" for line in block.lines).encode("latin-1"))
    result = subprocess.run(
        [mmdc, "-i", str(source), "-o", str(work_dir / f"block-{block.index}.svg")],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
        check=False,
    )
    if result.returncode == 0:
        return True
    diagnostics = [
        f"  {line}"
        for line in result.stderr.decode("latin-1").splitlines()
        if not STACK_NOISE.match(line) and line.strip(BLANK_CHARACTERS)
    ]
    write_stderr_lines(
        [f"FAIL: the mermaid diagram opened at {doc}:{block.fence_line} does not render:", *diagnostics]
    )
    return False


def write_stderr_lines(lines):
    sys.stderr.buffer.write("".join(line + "\n" for line in lines).encode("latin-1"))


def print_help():
    print("""Usage: check-mermaid-renders.py <doc-path>

Renders every mermaid code block of a doc through mmdc, including a
block indented under a list item, and reports each one that fails with
mmdc's error minus its stack trace.

stdin: unused
stdout: an OK line naming how many diagrams render
stderr: each failing diagram's fence line and mmdc error, then a count
exit: 0 when every diagram renders or the doc has none, 1 when one
      fails to render, 2 for bad usage, a missing file, mmdc missing
      from PATH or an unclosed code fence""")


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

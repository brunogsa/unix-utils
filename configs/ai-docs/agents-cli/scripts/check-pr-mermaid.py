#!/usr/bin/env python3
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

USAGE_EXIT = 1
RENDER_FAILED_EXIT = 3
MMDC_MISSING_EXIT = 4

# A node whose label starts with %% is a comment mermaid
# misread as a node.
PHANTOM_NODE_LABEL = re.compile(rb'nodeLabel"[^>\n]*>(<p>)?%%')

# Stack frames name mmdc's internals, never the diagram.
STACK_FRAME = re.compile(rb"^\s+at ")


def print_help(stream=sys.stdout):
    print("""check-pr-mermaid.py - Render every ```mermaid block in a
Markdown file with mmdc, and fail when any block does not
render.

GitHub shows a parse error in place of a diagram it cannot
render, and no other create-pr gate renders mermaid - so a
broken diagram ships unless this gate runs.

Usage:
  check-pr-mermaid.py <file>

  <file>  Markdown file to check, e.g.
          pr_<slug>_pr<N>.ideal.md or .final.md.

Output: one verdict line on stdout. On a render failure,
mmdc's error (stack frames stripped) goes to stderr: its
"Parse error on line N" excerpt quotes the broken line, which
tells the caller which diagram broke and why.

A file with no mermaid block passes: mmdc itself exits 0
on it.

Exit codes:
  0  every mermaid block renders (or there is none).
  1  bad usage / file missing or unreadable (stderr).

  3  a mermaid block failed to render (mmdc error on stderr),
     or rendered a phantom node labelled "%%". A bare "%%"
     line or arrows inside a "%%" comment draw a stray box
     that mmdc does not reject.

  4  mmdc is not on PATH - install it; never skip this gate.

Examples:
  check-pr-mermaid.py pr_<slug>_pr<N>.ideal.md
  check-pr-mermaid.py pr_<slug>_pr<N>.final.md

On exit 3, dispatch the mermaid-fixer agent with <file>, then
re-run this check until it exits 0.""", file=stream)


def main(args):
    first = args[0] if args else ""
    if first in ("-h", "--help"):
        print_help()
        return 0
    if not first:
        print("error: missing <file> argument", file=sys.stderr)
        print_help(sys.stderr)
        return USAGE_EXIT
    if not (os.path.isfile(first) and os.access(first, os.R_OK)):
        print(f"error: file not found or unreadable: {first}", file=sys.stderr)
        return USAGE_EXIT

    # Checked before the file's content, so a body with no
    # diagram still fails on a machine that could not check one.
    if shutil.which("mmdc") is None:
        print(
            "error: mmdc not found on PATH - install it with: npm install -g @mermaid-js/mermaid-cli",
            file=sys.stderr,
        )
        return MMDC_MISSING_EXIT
    with tempfile.TemporaryDirectory() as out_dir:
        return check_rendering(first, Path(out_dir))


def check_rendering(markdown_file, out_dir):
    log = out_dir / "mmdc.log"
    if not render_with_mmdc(markdown_file, out_dir, log):
        print(f"FAIL: a mermaid block in {markdown_file} does not render - mmdc said:", file=sys.stderr)
        sys.stderr.flush()
        sys.stderr.buffer.write(get_render_errors(log.read_bytes()))
        return RENDER_FAILED_EXIT
    phantom_svg = find_first_phantom_svg(out_dir)
    if phantom_svg is not None:
        print(
            f"FAIL: a mermaid block in {markdown_file} renders a phantom node labelled %% (in {phantom_svg}) "
            "- a bare %% comment line, or arrow tokens inside a %% comment.",
            file=sys.stderr,
        )
        return RENDER_FAILED_EXIT
    print(f"OK: every mermaid block in {markdown_file} renders.")
    return 0


def render_with_mmdc(markdown_file, out_dir, log):
    """True when mmdc exits 0; its stdout and stderr land in
    log."""
    with log.open("wb") as log_stream:
        try:
            completed = subprocess.run(
                ["mmdc", "-i", markdown_file, "-o", str(out_dir / "rendered.md")],
                stdout=log_stream,
                stderr=subprocess.STDOUT,
                check=False,
            )
        except OSError as error:
            log_stream.write(f"mmdc: {error.strerror}\n".encode())
            return False
    return completed.returncode == 0


def find_first_phantom_svg(out_dir):
    """The name of the first rendered-<n>.svg holding a phantom
    %% node, or None. mmdc writes one such file per block."""
    for svg in sorted(out_dir.glob("rendered-*.svg")):
        lines = svg.read_bytes().split(b"\n")
        if any(PHANTOM_NODE_LABEL.search(line) for line in lines):
            return svg.name
    return None


def get_render_errors(log_bytes):
    """The log without stack frames, or the whole log should a
    future mmdc format leave nothing after the filter."""
    kept_lines = [line for line in log_bytes.split(b"\n") if not STACK_FRAME.match(line)]
    errors = b"\n".join(kept_lines).rstrip(b"\n")
    return errors + b"\n" if errors else log_bytes


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

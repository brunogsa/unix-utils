#!/usr/bin/env python3
import os
import runpy
import sys
from pathlib import Path
from typing import BinaryIO, TextIO


SHARED_SCRIPTS_DIR = Path(__file__).resolve().parents[3] / "scripts"
public_lines = runpy.run_path(str(SHARED_SCRIPTS_DIR / "extract-public-document.py"))["public_lines"]
OPEN_FENCE = b"```mermaid"
CLOSE_FENCE = b"```"
COUNT_EXAMPLE = "LC_ALL=C grep -c '^[[:blank:]]*```mermaid[[:blank:]]*$' <file>"


def print_usage(stream: TextIO) -> None:
    print(rf"""extract-mermaid-blocks - Print every public ```mermaid
fenced block from Markdown files.

Before parsing fences, extract-public-document.py cuts off each
document at the first reserved interview heading, even inside a
code fence. See its --help for the reserved lines.

Emits each block with its fences intact, in file order, blocks
separated by a blank line, so the output pastes straight into
a PR description's Architecture section.

Built so diagrams reach the PR by copy, never by an AI
re-drawing them from the source file - a re-drawn diagram
silently diverges from the one the spec/plan was reviewed
against.

Sibling of extract-md-sections.py, which cherry-picks "## "
sections instead; together they cover both halves of a
spec/plan (headings and diagrams).

Usage:
  extract-mermaid-blocks.py <file> [<file> ...]

  <file>  Markdown file to read. Several files are read in
          argument order.

Output: the fenced blocks on stdout (redirect/pipe as needed).

Exit codes:
  0  at least one block was found
  1  bad usage / missing or unreadable file (message on stderr)
  2  no block found in any file (empty stdout; hint on stderr)

An unterminated block (opening fence with no closing fence) is
printed up to EOF and warned about on stderr, since dropping
it silently would lose a diagram the author did write.

Examples:
  extract-mermaid-blocks.py spec_sge.md plan_sge.md \
    > diagrams.md
  extract-mermaid-blocks.py plan_sge.md | wc -l

Count matching opening-fence lines:  {COUNT_EXAMPLE}
""", end="", file=stream)


def main(filenames: list[str]) -> int:
    if filenames and filenames[0] in ("-h", "--help"):
        print_usage(sys.stdout)
        return 0
    if not filenames:
        print("error: missing <file> argument", file=sys.stderr)
        print_usage(sys.stderr)
        return 1

    for filename in filenames:
        if not os.path.isfile(filename):
            sys.stderr.buffer.write(b"error: file not found: " + os.fsencode(filename) + b"\n")
            return 1

    return print_blocks(filenames)


def print_blocks(filenames: list[str]) -> int:
    extracted = []
    has_unterminated_block = False
    for filename in filenames:
        try:
            with open(filename, "rb") as source:
                blocks, is_unterminated = read_blocks(source)
        except ValueError as error:
            print(error, file=sys.stderr)
            return 1
        except OSError:
            sys.stderr.buffer.write(b"error: cannot read file: " + os.fsencode(filename) + b"\n")
            return 1
        if blocks:
            extracted.append(blocks)
        has_unterminated_block = has_unterminated_block or is_unterminated

    if not extracted:
        paths = b" ".join(map(os.fsencode, filenames))
        sys.stderr.buffer.write(b"warning: no ```mermaid block found in: " + paths + b"\n")
        print(f"hint: count matching opening-fence lines with  {COUNT_EXAMPLE}", file=sys.stderr)
        return 2
    if has_unterminated_block:
        print("warning: unterminated ```mermaid block, printed up to EOF", file=sys.stderr)

    sys.stdout.buffer.write(b"\n".join(extracted).rstrip(b"\n") + b"\n")
    return 0


def read_blocks(source: BinaryIO) -> tuple[bytearray, bool]:
    blocks = bytearray()
    is_inside_block = False
    for line in public_lines(source):
        record = line.removesuffix(b"\n")
        fence = record.strip(b" \t")
        if not is_inside_block:
            if fence != OPEN_FENCE:
                continue
            if blocks:
                blocks.extend(b"\n")
            is_inside_block = True
        blocks.extend(record + b"\n")
        if fence == CLOSE_FENCE:
            is_inside_block = False
    return blocks, is_inside_block


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

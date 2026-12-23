#!/usr/bin/env python3
import os
import runpy
import sys
from pathlib import Path


SHARED_SCRIPTS_DIR = Path(__file__).resolve().parents[3] / "scripts"
FENCES = runpy.run_path(str(SHARED_SCRIPTS_DIR / "parse-fences.py"))
public_lines = runpy.run_path(str(SHARED_SCRIPTS_DIR / "extract-public-document.py"))["public_lines"]
HEADING_PREFIX = "## "
HORIZONTAL_WHITESPACE = " \t"


def main(args):
    file_arg = args[0] if args else ""
    if file_arg in ("-h", "--help"):
        print_usage()
        return 0
    if not file_arg:
        print("error: missing <file> argument", file=sys.stderr)
        print_usage(sys.stderr)
        return 1

    try:
        lines = read_records(file_arg)
    except ValueError as error:
        write_diagnostic(str(error))
        return 1
    except (FileNotFoundError, IsADirectoryError, NotADirectoryError):
        write_diagnostic(f"error: file not found: {file_arg}")
        return 1
    except OSError as error:
        write_diagnostic(f"error: cannot read {file_arg}: {error.strerror}")
        return 1

    opener = FENCES["find_unclosed_fence"](
        lines, closing_whitespace=HORIZONTAL_WHITESPACE
    )
    if opener is not None:
        write_diagnostic(
            f"error: unclosed code fence opened at line {opener} in {file_arg}"
        )
        return 1

    titles = args[1:]
    if not titles:
        print("error: name at least one section title to extract", file=sys.stderr)
        print_usage(sys.stderr)
        return 1

    return write_sections(file_arg, lines, titles)


def write_sections(file_arg, lines, titles):
    wanted_headings = requested_headings(titles, set(lines))
    kept_lines = select_sections(lines, wanted_headings)
    if not kept_lines:
        write_diagnostic(f"warning: no requested section matched in {file_arg}")
        hint_path = f"./{file_arg}" if file_arg.startswith("-") else file_arg
        write_diagnostic(f"hint: list sections with  grep -n '^## ' \"{hint_path}\"")
        return 2

    output = "\n".join(kept_lines).rstrip("\n") + "\n"
    sys.stdout.buffer.write(output.encode("utf-8", errors="surrogateescape"))
    return 0


def read_records(path):
    if not os.path.isfile(path):
        raise FileNotFoundError(path)

    # Split on LF to preserve carriage returns in the output.
    with open(path, "rb") as document:
        return [
            line.removesuffix(b"\n").decode("utf-8", errors="surrogateescape")
            for line in public_lines(document)
        ]


def requested_headings(titles, document_lines):
    wanted_headings = set()
    for title in titles:
        heading = HEADING_PREFIX + os.fsencode(title).decode("utf-8", errors="surrogateescape")
        patterns = heading.split("\n")
        if document_lines.isdisjoint(patterns):
            write_diagnostic(f"warning: section not found: '{HEADING_PREFIX}{title}'")
        wanted_headings.update(patterns)
    return wanted_headings


def select_sections(lines, wanted_headings):
    kept_lines = []
    is_kept = False
    is_in_fence, fence_char, fence_len = False, "", 0
    for line in lines:
        is_in_fence, fence_char, fence_len = FENCES["toggle_fence"](
            line,
            is_in_fence,
            fence_char,
            fence_len,
            closing_whitespace=HORIZONTAL_WHITESPACE,
        )
        if not is_in_fence:
            if line.startswith(HEADING_PREFIX):
                is_kept = line in wanted_headings
            elif line.rstrip(HORIZONTAL_WHITESPACE) == "# Appendix":
                is_kept = False
        if is_kept:
            kept_lines.append(line)
    return kept_lines


def write_diagnostic(message):
    sys.stderr.buffer.write(os.fsencode(message + "\n"))


def print_usage(stream=sys.stdout):
    print(r"""extract-md-sections - Print selected level-2 (##) sections
from a Markdown file.

Pulls each named "## <section>" heading plus its body -
everything up to the next "## " heading or EOF - and prints
the kept sections in file order.

Built for embedding chosen slices of spec_<slug>.md /
plan_<slug>.md into a PR description without hand-copying,
since the whole file usually blows GitHub's 65536-char body
cap (see the sibling check-pr-body-size.py).

Content before the first kept heading (title, preamble) is
dropped, as are any "## " sections you don't name.

Nested "### " sub-headings ride along inside their parent
section untouched.

A kept section also stops at a literal "# Appendix" H1 line,
so a doc split into a human body plus an AI-only appendix
never bleeds the boundary line (or the appendix content past
it) into a body section's output.

A generic "^# " line, such as a "# comment" inside a ``` or
~~~ fenced code block, is never treated as this boundary -
only the exact "# Appendix" text is.

Before parsing sections or fences, extract-public-document.py
cuts off the document at the first reserved interview heading,
even inside a code fence. See its --help for the reserved lines.

Other "## " lines inside a ``` or ~~~ fenced code block are
sample content. A fence closes only on a line of the same
marker, at least as long as the opener, with no info string.

Usage:
  extract-md-sections.py <file> "<section title>" \
    ["<section title>" ...]

  <file>          Markdown file to read.
  <section title> Exact heading text WITHOUT the leading
                  "## ". Whole-line, case-sensitive match.

Output: kept sections on stdout (redirect/pipe as needed).

Exit codes:
  0  at least one section matched
  1  bad usage / file not found / a ``` or ~~~
     fence left open at EOF (message on stderr)

  2  no requested section matched (empty stdout; hint on
     stderr)

A requested title that isn't found prints a non-fatal
warning on stderr, so typos surface without aborting the
run.

Examples:
  extract-md-sections.py spec_sge.md "Background / Context" \
    "Testable Acceptance Criteria" > slice.md

  extract-md-sections.py plan_sge.md "AS-IS" \
    "Technical Decisions"

List the file's sections first:  grep -n '^## ' <file>""", file=stream)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

#!/usr/bin/env python3

import argparse
import re
import sys
from pathlib import Path


SHA = r"[0-9a-f]{40}"
MARKER = re.compile(rf"<!-- quality-gate-reviewed-commit: ({SHA}) -->")
LEGACY_STAMP = re.compile(rf"Reviewed commit: ({SHA})")
LEGACY_HEADING = "## Unreviewed commits"
FENCE = re.compile(r"^\s*(\x60{3,}|~{3,})")


def lines_outside_fences(lines):
    fence = ""
    for index, line in enumerate(lines):
        opening = FENCE.match(line)
        if opening:
            delimiter = opening.group(1)
            if not fence:
                fence = delimiter
            elif delimiter.startswith(fence) and not line[opening.end() :].strip():
                fence = ""
            continue
        if not fence:
            yield index, line


def review_metadata(lines):
    hidden = []
    legacy = []
    legacy_start = None
    for index, line in lines_outside_fences(lines):
        if line.startswith(("# ", "## ")) and legacy_start is not None:
            legacy.append((legacy_start, index))
            legacy_start = None
        if line == LEGACY_HEADING:
            legacy_start = index
        match = MARKER.fullmatch(line)
        if match:
            hidden.append((index, match.group(1)))
    if legacy_start is not None:
        legacy.append((legacy_start, len(lines)))
    return hidden, legacy


def find_commit(lines, hidden, legacy):
    if len(hidden) > 1:
        raise ValueError("more than one completed review marker")
    if hidden:
        return hidden[0][1]
    for start, end in legacy:
        first_line = next((line for line in lines[start + 1 : end] if line.strip()), "")
        match = LEGACY_STAMP.fullmatch(first_line)
        if match:
            return match.group(1)
    return None


def render_body(lines, hidden, legacy, commit):
    removed = {index for index, _ in hidden}
    for start, end in legacy:
        for index in range(start, end):
            line = lines[index]
            if line.startswith(("<!--", "<p><a ")):
                break
            removed.add(index)
    body = "\n".join(line for index, line in enumerate(lines) if index not in removed)
    if commit:
        return f"{body.rstrip()}\n\n<!-- quality-gate-reviewed-commit: {commit} -->\n"
    return f"{body.rstrip()}\n"


def main():
    parser = argparse.ArgumentParser(description="Read or migrate a PR completion stamp.")
    parser.add_argument("mode", choices=("read", "render"))
    parser.add_argument("body", type=Path)
    parser.add_argument("--reviewed")
    args = parser.parse_args()
    if args.reviewed and (args.mode != "render" or not re.fullmatch(SHA, args.reviewed)):
        parser.error("--reviewed requires render and a full lowercase SHA")
    try:
        lines = args.body.read_text(encoding="utf-8").splitlines()
        hidden, legacy = review_metadata(lines)
        commit = find_commit(lines, hidden, legacy)
    except (OSError, UnicodeError, ValueError) as error:
        print(error, file=sys.stderr)
        return 2
    if args.mode == "render":
        print(render_body(lines, hidden, legacy, args.reviewed or commit), end="")
    elif commit:
        print(commit)
    else:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())

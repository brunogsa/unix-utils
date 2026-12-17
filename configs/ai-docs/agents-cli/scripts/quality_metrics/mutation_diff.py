import re
from itertools import groupby

HUNK_HEADER = re.compile(r"@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@(?: .*)?")


def changed_variant(diff, path, first_line, ranges):
    if not diff:
        return None
    lines = diff.removesuffix("\n").split("\n")
    if lines[:2] != [f"--- {path}", f"+++ {path}"]:
        raise ValueError(f"diff headers do not match {path}")
    location = None
    found_hunk = False
    for header, body in _hunks(lines[2:]):
        found_hunk = True
        for old_lines, replacement in _removed_blocks(header, body, first_line):
            line = _first_overlap(old_lines, ranges)
            if line is not None and location is None:
                location = (line, replacement)
    if not found_hunk:
        raise ValueError("diff has no hunks")
    return location


def _first_overlap(old_lines, ranges):
    return min(
        (max(start, old_lines.start) for start, end in ranges if start < old_lines.stop and old_lines.start <= end),
        default=None,
    )


def _hunks(lines):
    header, body = None, []
    for line in lines:
        if line.startswith("@@"):
            if header is not None:
                yield header, body
            header, body = line, []
        elif header is None or not line.startswith((" ", "-", "+")):
            raise ValueError("unexpected diff line")
        else:
            body.append(line)
    if header is not None:
        yield header, body


def _removed_blocks(header, body, first_line):
    match = HUNK_HEADER.fullmatch(header)
    if match is None:
        raise ValueError("invalid diff hunk header")
    old_start, old_count, new_start, new_count = (int(part or 1) for part in match.groups())
    if (old_count and not old_start) or (new_count and not new_start):
        raise ValueError("invalid diff hunk start")
    old_line = first_line + old_start - 1
    old_end, new_lines = old_line + old_count, 0
    for context, lines in groupby(body, key=lambda line: line.startswith(" ")):
        block = list(lines)
        if context:
            old_line += len(block)
            new_lines += len(block)
            continue
        removed = sum(line.startswith("-") for line in block)
        if not removed:
            raise ValueError("insertion has no removed source line")
        additions = [line[1:] for line in block if line.startswith("+")]
        yield range(old_line, old_line + removed), "\n".join(additions).strip()
        old_line += removed
        new_lines += len(additions)
    if old_line != old_end or new_lines != new_count:
        raise ValueError("diff hunk length does not match its header")

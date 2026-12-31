#!/usr/bin/env python3
import os
import re
import shutil
import sys
import tempfile


ENTRY_HEADER = re.compile(r"^### \d+\. (?:\[[^\]]*\])+ (.+)$")
ENTRY_START = re.compile(r"^### \d+\. \[")
SOURCE_LABEL = "**Source notes**:"
FENCE_OPEN = "```text"
FENCE_CLOSE = "```"


def print_help():
    usage = """capture-backlog-notes.py - Move note paragraphs into backlog tasks without losing a byte

Usage:
  capture-backlog-notes.py absorb NOTES BACKLOG --lines A[-B] --task TITLE [--task TITLE ...]
  capture-backlog-notes.py check BACKUP BACKLOG NOTES
  capture-backlog-notes.py note INBOX < IDEA

absorb: copies NOTES lines A to B into the source block of each named task,
  re-reads BACKLOG to confirm the copies, then deletes the lines from NOTES
  and prints the moved text after the "Moved" line. Lines A to B must form
  one whole blank-line-separated paragraph. Each TITLE must match exactly
  one entry header after its category marks. A paragraph already in a
  target block is not copied again, so duplicate notes merge into one copy.
  Exit 0 on success, 1 when it refuses; a refusal changes neither file.

check: lists every BACKUP paragraph found neither in NOTES nor in a
  source block of BACKLOG, then prints a progress bar line counting the
  backup paragraphs absorbed into source blocks and those left in NOTES.
  Exit 0 when none is missing, 1 when some are, 2 on bad input.

note: appends the idea read from stdin to the end of INBOX as one or more
  paragraphs, separated from earlier text by one blank line, and prints it.
  Leading and trailing blank lines are dropped. INBOX must already exist.
  Refuses an empty idea or one holding a code fence or entry header line,
  which absorb could never move. Exit 0 on success, 1 when it refuses;
  a refusal leaves INBOX unchanged.

Any other command exits 2.

A source block is the ```text fence after a task's "**Source notes**:" line."""
    print(usage)


def split_lines(text):
    pieces = text.split("\n")
    lines = [piece + "\n" for piece in pieces[:-1]]
    return lines + [pieces[-1]] if pieces[-1] else lines


def read_lines(path):
    with open(path, encoding="utf-8", newline="") as handle:
        return split_lines(handle.read())


def write_atomically(path, lines):
    directory = os.path.dirname(os.path.abspath(path))
    descriptor, temporary = tempfile.mkstemp(dir=directory, prefix=".capture-")
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8", newline="") as handle:
            handle.writelines(lines)
        shutil.copymode(path, temporary)
        os.replace(temporary, path)
    except BaseException:
        os.unlink(temporary)
        raise


def is_blank(line):
    return not line.strip()


def bare(line):
    return line.rstrip("\r\n")


def paragraphs(lines):
    start = None
    for index, line in enumerate(lines + ["\n"]):
        if not is_blank(line) and start is None:
            start = index
        elif is_blank(line) and start is not None:
            yield start + 1, index, tuple(bare(item) for item in lines[start:index])
            start = None


def entries(lines):
    starts = [(index, match.group(1)) for index, line in enumerate(lines)
              if (match := ENTRY_HEADER.match(bare(line)))]
    bounds = [index for index, _ in starts[1:]] + [len(lines)]
    return [(title, start, end) for (start, title), end in zip(starts, bounds)]


def source_block(lines, start, end):
    label = next((index for index in range(start, end) if bare(lines[index]) == SOURCE_LABEL), None)
    if label is None:
        return None
    opening = next((index for index in range(label + 1, end) if not is_blank(lines[index])), None)
    if opening is None or bare(lines[opening]) != FENCE_OPEN:
        return None
    closing = next((index for index in range(opening + 1, end) if bare(lines[index]) == FENCE_CLOSE), None)
    return None if closing is None else (opening, closing)


def block_paragraphs(lines):
    found = set()
    for _, start, end in entries(lines):
        block = source_block(lines, start, end)
        if block:
            found.update(texts for _, _, texts in paragraphs(lines[block[0] + 1:block[1]]))
    return found


def parse_range(text, count):
    match = re.fullmatch(r"(\d+)(?:-(\d+))?", text or "")
    if not match:
        raise ValueError(f"--lines expects A or A-B, got {text!r}")
    first, last = int(match.group(1)), int(match.group(2) or match.group(1))
    if not 1 <= first <= last <= count:
        raise ValueError(f"lines {first}-{last} fall outside the notes file's {count} lines")
    return first, last


def whole_paragraph(notes, first, last):
    for start, end, _ in paragraphs(notes):
        if (start, end) == (first, last):
            chunk = notes[first - 1:last]
            if any(line.lstrip().startswith(FENCE_CLOSE) or ENTRY_START.match(line) for line in chunk):
                raise ValueError("the paragraph holds a code fence or entry header line; leave it in the notes")
            return [line if line.endswith("\n") else line + "\n" for line in chunk]
    raise ValueError(f"lines {first}-{last} are not one whole paragraph")


def target_blocks(backlog, titles):
    if not titles:
        raise ValueError("name at least one --task")
    blocks = []
    for title in titles:
        matches = [(start, end) for name, start, end in entries(backlog) if name == title]
        if len(matches) != 1:
            raise ValueError(f"{len(matches)} entries are titled {title!r}; expected exactly one")
        block = source_block(backlog, *matches[0])
        if block is None:
            raise ValueError(f"task {title!r} has no '{SOURCE_LABEL}' line followed by a {FENCE_OPEN} fence")
        blocks.append(block)
    return blocks


def insert_copies(backlog, blocks, chunk):
    texts = tuple(bare(line) for line in chunk)
    updated = list(backlog)
    for opening, closing in sorted(blocks, reverse=True):
        existing = {found for _, _, found in paragraphs(backlog[opening + 1:closing])}
        if texts in existing:
            continue
        separator = ["\n"] if closing > opening + 1 else []
        updated[closing:closing] = separator + chunk
    return updated


def confirm_copies(path, titles, chunk):
    backlog = read_lines(path)
    texts = tuple(bare(line) for line in chunk)
    for title, (opening, closing) in zip(titles, target_blocks(backlog, titles)):
        if texts not in {found for _, _, found in paragraphs(backlog[opening + 1:closing])}:
            raise RuntimeError(f"re-read of the backlog misses the copy in {title!r}; notes left unchanged")


def remaining_notes(notes, first, last):
    start, end = first - 1, last
    if end < len(notes) and is_blank(notes[end]):
        end += 1
    elif start > 0 and is_blank(notes[start - 1]):
        start -= 1
    kept = notes[:start] + notes[end:]
    return kept if any(not is_blank(line) for line in kept) else []


def parse_absorb(args):
    if len(args) < 2:
        raise ValueError("absorb needs NOTES and BACKLOG. See --help.")
    notes_path, backlog_path, rest = args[0], args[1], args[2:]
    lines, titles = None, []
    while rest:
        if len(rest) < 2 or rest[0] not in ("--lines", "--task"):
            raise ValueError(f"unexpected argument {rest[0]!r}. See --help.")
        if rest[0] == "--lines":
            lines = rest[1]
        else:
            titles.append(rest[1])
        rest = rest[2:]
    return notes_path, backlog_path, lines, list(dict.fromkeys(titles))


def absorb(args):
    notes_path, backlog_path, line_range, titles = parse_absorb(args)
    notes = read_lines(notes_path)
    backlog = read_lines(backlog_path)
    first, last = parse_range(line_range, len(notes))
    chunk = whole_paragraph(notes, first, last)
    blocks = target_blocks(backlog, titles)
    write_atomically(backlog_path, insert_copies(backlog, blocks, chunk))
    try:
        confirm_copies(backlog_path, titles, chunk)
        write_atomically(notes_path, remaining_notes(notes, first, last))
    except BaseException:
        write_atomically(backlog_path, backlog)
        raise
    print(f"Moved notes lines {first}-{last} into: {'; '.join(titles)}")
    sys.stdout.write("".join(chunk))
    return 0


def check(args):
    if len(args) != 3:
        print("check needs BACKUP, BACKLOG and NOTES. See --help.", file=sys.stderr)
        return 2
    try:
        backup, backlog, notes = (read_lines(path) for path in args)
    except (OSError, UnicodeDecodeError) as error:
        print(error, file=sys.stderr)
        return 2
    pending = {texts for _, _, texts in paragraphs(notes)}
    absorbed = block_paragraphs(backlog)
    originals = list(paragraphs(backup))
    missing = [(start, end, texts) for start, end, texts in originals if texts not in absorbed | pending]
    for start, end, texts in missing:
        print(f"Missing backup lines {start}-{end}:")
        print("\n".join(texts))
        print()
    print(f"{len(missing)} of {len(originals)} backup paragraphs missing")
    left = sum(texts in pending for _, _, texts in originals)
    done = sum(texts in absorbed and texts not in pending for _, _, texts in originals)
    print(f"Progress: {progress_bar(done, len(originals))} {done} of {len(originals)} "
          f"backup paragraphs absorbed, {left} left in notes")
    return 1 if missing else 0


def progress_bar(done, total, width=20):
    filled = width * done // total if total else 0
    return "[" + "#" * filled + "-" * (width - filled) + "]"


def note(args):
    if len(args) != 1:
        raise ValueError("note needs INBOX and the idea on stdin. See --help.")
    inbox = args[0]
    if not os.path.isfile(inbox):
        raise ValueError(f"inbox {inbox!r} does not exist")
    idea = split_lines(sys.stdin.read())
    while idea and is_blank(idea[0]):
        idea.pop(0)
    while idea and is_blank(idea[-1]):
        idea.pop()
    if not idea:
        raise ValueError("the idea is empty")
    if any(line.lstrip().startswith(FENCE_CLOSE) or ENTRY_START.match(line) for line in idea):
        raise ValueError("the idea holds a code fence or entry header line, which absorb cannot move")
    kept = read_lines(inbox)
    while kept and is_blank(kept[-1]):
        kept.pop()
    if kept:
        kept[-1] = kept[-1] if kept[-1].endswith("\n") else kept[-1] + "\n"
        kept.append("\n")
    idea = [line if line.endswith("\n") else line + "\n" for line in idea]
    write_atomically(inbox, kept + idea)
    print(f"Noted {len(idea)} lines in {inbox}:")
    sys.stdout.write("".join(idea))
    return 0


def main(args):
    if args[:1] in (["--help"], ["-h"]):
        print_help()
        return 0
    if args[:1] == ["check"]:
        return check(args[1:])
    commands = {"absorb": absorb, "note": note}
    if args[:1] == [] or args[0] not in commands:
        print("Expected absorb, check or note. See --help.", file=sys.stderr)
        return 2
    try:
        return commands[args[0]](args[1:])
    except (OSError, UnicodeDecodeError, ValueError, RuntimeError) as error:
        print(f"Refused: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

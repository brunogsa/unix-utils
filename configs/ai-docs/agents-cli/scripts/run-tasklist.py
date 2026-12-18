#!/usr/bin/env python3
# run-tasklist.py - read and change a Codex session tasklist.md
# so every entry keeps the canonical shape the HUD parser reads.
#
# Usage:
#   run-tasklist.py [--file PATH] add --category C \
#       [--priority P] --title T [--blocked-by 1,2] \
#       [--completion TEXT]

#   run-tasklist.py [--file PATH] start|done|cancel|drop ID
#   run-tasklist.py [--file PATH] block ID --by 3,4
#   run-tasklist.py [--file PATH] edit ID --title T

#   run-tasklist.py [--file PATH] list [--open]
#   run-tasklist.py [--file PATH] validate
#   run-tasklist.py [--file PATH] path

# stdout: after a change, the open tasks; validate prints each
# problem exit: 0 ok, 1 validate found problems, 2 usage error,
# unknown id,
#   or no tasklist could be resolved
import argparse
import fcntl
import os
import sys
import tempfile
from pathlib import Path

from codex_scratchpad import durable_tasklist_path, make_private_dirs, read_legacy_tasklist, scratchpad_path
from codex_tasklist import (
    NewTask,
    TasklistError,
    add_task,
    drop_task,
    edit_title,
    format_progress_checkpoint,
    set_blocked_by,
    set_status,
    task_blocks,
    task_rows,
    tasklist_segments,
    validate,
    with_tasklist_progress,
)

THREAD_ID_ENV = "CODEX_THREAD_ID"
PRIORITIES = ("Important", "Recommended", "Nit")
STATUS_BY_COMMAND = {"start": "in_progress", "done": "completed", "cancel": "canceled"}


def parse_args(argv):
    parser = argparse.ArgumentParser(description="Read and change a Codex session tasklist.md.")
    parser.add_argument("--file", type=Path, help="tasklist to use instead of the CODEX_THREAD_ID session's")
    commands = parser.add_subparsers(dest="command", required=True)

    add = commands.add_parser("add", help="append a pending task with the next unused id")
    add.add_argument("--category", required=True, help="one word, e.g. Task, Harness, Scout")
    add.add_argument("--priority", choices=PRIORITIES)
    add.add_argument("--title", required=True)
    add.add_argument("--blocked-by", default="", help="comma-separated prerequisite ids")
    add.add_argument("--completion", help="the condition that makes the task done")

    for command, status in STATUS_BY_COMMAND.items():
        commands.add_parser(command, help=f"set the task's status to {status}").add_argument("id")
    commands.add_parser("drop", help="delete the task and remove it from every Blocked by").add_argument("id")

    block = commands.add_parser("block", help="add prerequisites to a task")
    block.add_argument("id")
    block.add_argument("--by", required=True, help="comma-separated prerequisite ids")

    edit = commands.add_parser("edit", help="replace a task's title")
    edit.add_argument("id")
    edit.add_argument("--title", required=True)

    progress = commands.add_parser("progress", help="record verified work, remaining work, and the next action")
    progress.add_argument("--done", required=True)
    progress.add_argument("--remaining", required=True)
    progress.add_argument("--next", required=True, dest="next_action")

    listing = commands.add_parser("list", help="print every task in creation order")
    listing.add_argument("--open", action="store_true", help="leave out completed and canceled tasks")
    commands.add_parser("validate", help="print every entry the HUD parser would misread")
    commands.add_parser("path", help="print the tasklist path")
    return parser.parse_args(argv)


def tasklist_path(file):
    if file is not None:
        return file
    thread_id = os.environ.get(THREAD_ID_ENV)
    path = durable_tasklist_path(thread_id)
    if path is None:
        raise TasklistError(f"set {THREAD_ID_ENV} to a Codex session id or pass --file")
    if not os.path.lexists(path):
        migrate_legacy_tasklist(path, scratchpad=scratchpad_path(thread_id))
    return path


def migrate_legacy_tasklist(path, *, scratchpad):
    markdown = read_legacy_tasklist(scratchpad)
    if markdown is None:
        return
    make_private_dirs(path.parent)
    with open(f"{path}.lock", "a", encoding="utf-8") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if not os.path.lexists(path):
            write_atomically(path, contents=markdown)


def id_list(text):
    return [reference.strip() for reference in text.split(",") if reference.strip()]


def changed_markdown(args, markdown):
    if args.command == "add":
        new_task = NewTask(
            category=args.category,
            priority=args.priority,
            title=args.title,
            blocked_by=id_list(args.blocked_by),
            completion=args.completion,
        )
        updated, new_id = add_task(markdown, new_task)
        return updated, f"added #{new_id}"
    if args.command in STATUS_BY_COMMAND:
        return set_status(markdown, args.id, STATUS_BY_COMMAND[args.command]), None
    if args.command == "drop":
        return drop_task(markdown, args.id), None
    if args.command == "block":
        blocks = {block.task_id: block for block in task_blocks(tasklist_segments(markdown))}
        current = blocks[args.id].prerequisite_ids if args.id in blocks else ()
        return set_blocked_by(markdown, args.id, [*current, *id_list(args.by)]), None
    return edit_title(markdown, args.id, args.title), None


def updated_tasklist(args, markdown):
    if args.command == "progress":
        checkpoint = format_progress_checkpoint(done=args.done, remaining=args.remaining, next_action=args.next_action)
        return with_tasklist_progress(markdown, checkpoint=checkpoint), None
    updated, headline = changed_markdown(args, markdown)
    return with_tasklist_progress(updated), headline


def write_atomically(path, *, contents):
    temporary = tempfile.NamedTemporaryFile("wb", dir=path.parent, delete=False)
    try:
        with temporary:
            temporary.write(contents)
            temporary.flush()
            os.fsync(temporary.fileno())
        os.replace(temporary.name, path)
    finally:
        Path(temporary.name).unlink(missing_ok=True)


def apply_change(args, path):
    if args.command == "add":
        if args.file is None:
            make_private_dirs(path.parent)
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
    elif not path.is_file():
        raise TasklistError(f"no tasklist at {path}")
    with open(f"{path}.lock", "a", encoding="utf-8") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        markdown = path.read_text(encoding="utf-8") if path.is_file() else ""
        updated, headline = updated_tasklist(args, markdown)
        write_atomically(path, contents=updated.encode("utf-8"))
    return updated, headline


def read_markdown(path):
    return path.read_text(encoding="utf-8") if path.is_file() else ""


def run(args):
    path = tasklist_path(args.file)
    if args.command == "path":
        print(path)
        return 0
    if args.command == "validate":
        problems = validate(read_markdown(path))
        for problem in problems:
            print(problem)
        return 1 if problems else 0
    if args.command == "list":
        rows = task_rows(read_markdown(path), open_only=args.open)
        print("\n".join(rows) if rows else "no tasks")
        return 0
    updated, headline = apply_change(args, path)
    if headline:
        print(headline)
    rows = task_rows(updated, open_only=True)
    print("\n".join(rows) if rows else "no open tasks")
    return 0


def main(argv=None):
    args = parse_args(sys.argv[1:] if argv is None else argv)
    try:
        return run(args)
    except (TasklistError, OSError) as error:
        print(f"run-tasklist: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())

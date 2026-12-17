#!/usr/bin/env python3
# export-open-scouts.py - export a session's open [Scout] tasks
#   as markdown, so /scout-review can judge them
#   without TaskList tools.
#
# Usage:
#   export-open-scouts.py <session_id> <out_path>
#   export-open-scouts.py --tasks-root <dir> <session_id> \
#     <out_path>
#
# Claude reads <tasks-root>/<session_id>/*.json (default
# ~/.claude/tasks).
#
# --vendor codex reads
# <tasks-root>/<session_id>/scratchpad/tasklist.md
#   (default /tmp/agent-cli/codex). Export pending Scout
#   entries.
#
# An in_progress scout is left out: a subagent or lateral
#   session may be fixing it, and exporting it would apply the
#   same fix twice.
#
# stdin: none.
#
# stdout: the number of tasks exported. <out_path> gets one
#   "## #<id> <subject>" section per task, in numeric id order,
#   with the task's description below. An empty list prints 0
#   without writing a file.
#
# exit: 0 success, 1 unreadable or malformed input or failed
# output,
#   2 bad arguments, 3 missing tasklist with explicit --vendor
import argparse
import json
import re
import sys
from pathlib import Path

from codex_scratchpad import CODEX_SCRATCH_ROOT, scratchpad_path
from codex_tasklist import task_entries, task_id

SCRIPT_NAME = "export-open-scouts.py"

DEFAULT_TASKS_ROOT = Path.home() / ".claude/tasks"

OPEN_STATUS = "pending"
SCOUT_MARK = "[Scout]"

# The TaskList subject carries a " <n>. [#<id>]" prefix ahead of
# its category tag; the section heading already shows the id.
SUBJECT_ID_PREFIX = re.compile(r"^\s*\d+\.\s*(?:\[#\d+\]\s*)?")


class MalformedTaskError(Exception):
    pass


def read_text(task_path):
    try:
        return task_path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as error:
        raise MalformedTaskError(f"cannot read {task_path}: {error}") from error


def read_task(task_path):
    try:
        task = json.loads(read_text(task_path))
    except json.JSONDecodeError as error:
        raise MalformedTaskError(f"cannot read {task_path}: {error}") from error
    is_well_formed = (
        isinstance(task, dict)
        and isinstance(task.get("subject"), str)
        and isinstance(task.get("status"), str)
        and (task.get("description") is None or isinstance(task["description"], str))
        and str(task.get("id", "")).isdigit()
    )
    if not is_well_formed:
        raise MalformedTaskError(
            f"{task_path} must hold an object with a numeric id, "
            "a string subject, a string status and an optional string description"
        )
    return task


def is_open_scout(task):
    return task["status"] == OPEN_STATUS and scout_subject(task).startswith(SCOUT_MARK)


def scout_subject(task):
    return SUBJECT_ID_PREFIX.sub("", task["subject"]).strip()


def read_markdown_tasks(tasklist):
    markdown = read_text(tasklist)
    entries = [entry for _, entry in task_entries(markdown)]
    ids = [task_id(entry) for entry in entries]
    if len(ids) != len(set(ids)):
        raise MalformedTaskError(f"{tasklist} contains duplicate task IDs")

    for index, entry in enumerate(entries):
        next_start = entries[index + 1].start() if index + 1 < len(entries) else len(markdown)
        status = entry["status"]
        yield {
            "id": task_id(entry),
            "subject": entry["heading"],
            "status": OPEN_STATUS if status is None else status.strip().casefold(),
            "description": markdown[entry.end():next_start],
        }


def get_scout_section(task):
    description = (task.get("description") or "").strip()
    return f"## #{task['id']} {scout_subject(task)}\n\n{description}\n"


def write_scouts(out_path, open_scouts):
    if not open_scouts:
        return
    sections = [get_scout_section(task) for task in open_scouts]
    try:
        out_path.write_text("\n".join(sections), encoding="utf-8")
    except OSError as error:
        print(f"{SCRIPT_NAME}: cannot write {out_path}: {error}", file=sys.stderr)
        sys.exit(1)


def main():
    parser = argparse.ArgumentParser(
        description="Export a session's open [Scout] tasks as markdown "
        "and print how many were exported."
    )
    parser.add_argument(
        "--vendor",
        choices=("claude", "codex"),
        help="the running CLI (default: claude for legacy calls)",
    )
    parser.add_argument(
        "--tasks-root",
        type=Path,
        help="directory holding the vendor's session directories",
    )
    parser.add_argument("session_id", help="the session whose tasks to read")
    parser.add_argument("out_path", type=Path, help="markdown file to write")
    arguments = parser.parse_args()
    if arguments.vendor == "codex":
        scratchpad = scratchpad_path(
            arguments.session_id, arguments.tasks_root or CODEX_SCRATCH_ROOT
        )
        if scratchpad is None:
            parser.error("expected a Codex session ID")
        source = scratchpad / "tasklist.md"
        source_exists = source.is_file()
        tasks = read_markdown_tasks(source)
    else:
        if (
            Path(arguments.session_id).name != arguments.session_id
            or arguments.session_id in {".", ".."}
        ):
            parser.error("expected a Claude session ID")
        source = (arguments.tasks_root or DEFAULT_TASKS_ROOT) / arguments.session_id
        source_exists = source.is_dir()
        tasks = (read_task(task_path) for task_path in source.glob("*.json"))
    if not source_exists and arguments.vendor:
        print(f"{SCRIPT_NAME}: no tasklist at {source}", file=sys.stderr)
        sys.exit(3)
    try:
        open_scouts = sorted(
            (task for task in tasks if is_open_scout(task)),
            key=lambda task: int(task["id"]),
        )
    except MalformedTaskError as error:
        print(f"{SCRIPT_NAME}: {error}", file=sys.stderr)
        sys.exit(1)
    write_scouts(arguments.out_path, open_scouts)
    print(len(open_scouts))


if __name__ == "__main__":
    main()

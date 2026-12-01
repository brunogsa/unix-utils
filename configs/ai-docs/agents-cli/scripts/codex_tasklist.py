import re
import subprocess
from graphlib import CycleError, TopologicalSorter
from math import inf
from pathlib import Path

TASKLIST_ENTRY = re.compile(
    r"^### (?:[✓◼🔒] )?"
    r"(?P<heading>(?P<number>[0-9]+)\. \[(?:#(?P<task_id>[0-9]+)(?=\]))?[^\r\n]+)"
    r"(?:\r?\n(?:[ \t]*\r?\n)*\*\*Status\*\*:[ \t]*(?P<status>[^\r\n]*))?"
    r"(?:\r?\n(?:[ \t]*\r?\n)*\*\*Blocked by\*\*:[ \t]*(?P<blocked_by>[^\r\n]*))?",
    re.MULTILINE,
)
STATUS_PRIORITY = {"in_progress": 0, "in progress": 0, "pending": 1, "todo": 1, "completed": 2, "done": 2}
IN_PROGRESS_MARK = "◼"
COMPLETED_MARK = "✔"
BLOCKED_MARK = "🔒"
TASK_MARKS = (IN_PROGRESS_MARK, "◻", COMPLETED_MARK)
HEADING_WIDTH = 80
MAX_OPEN_TASK_IDS = 4
PANE_TASKLIST_OPTION = "@codex_tasklist"
PANE_OWNER_OPTION = "@codex_tasklist_owner"
PANE_LOOKUP_TIMEOUT = 0.05


def ordered_tasks(entries):
    tasks = [(priority, entry) for priority, entry in entries if priority is not None]
    completed_ids = completed_task_ids(tasks)
    prerequisites_by_id = {
        task_id(entry): unmet_prerequisites(entry, completed_ids)
        for priority, entry in tasks
        if priority != 2
    }
    layers = execution_layers(prerequisites_by_id)
    return sorted(
        tasks,
        key=lambda task: (task[0] == 2, layers.get(task_id(task[1]), inf), task[0]),
    )


def execution_layers(prerequisites_by_id):
    sorter = TopologicalSorter(prerequisites_by_id)
    try:
        sorter.prepare()
    except CycleError:
        # Independent tasks can still run.
        pass

    layers = {}
    for depth, ready_ids in enumerate(iter(sorter.get_ready, ())):
        available_ids = [task_id for task_id in ready_ids if task_id in prerequisites_by_id]
        layers.update(dict.fromkeys(available_ids, depth))
        sorter.done(*available_ids)
    return layers


def task_entries(markdown):
    entries = []
    for entry in TASKLIST_ENTRY.finditer(markdown):
        raw_status = entry["status"]
        status = raw_status.strip().casefold() if raw_status is not None else "pending"
        entries.append((STATUS_PRIORITY.get(status), entry))
    return entries


def first_task_line(markdown):
    tasks = ordered_tasks(task_entries(markdown))
    return markdown.count("\n", 0, tasks[0][1].start()) + 1 if tasks else None


def task_id(entry):
    return entry["task_id"] or entry["number"]


def completed_task_ids(tasks):
    return {task_id(entry) for priority, entry in tasks if priority == 2}


def unmet_prerequisites(entry, completed_ids):
    blocked_by = entry["blocked_by"]
    if not blocked_by:
        return set()
    prerequisite_ids = {reference.strip().removeprefix("#") for reference in blocked_by.split(",")}
    return prerequisite_ids - completed_ids


def task_heading_mark(priority, entry, completed_ids):
    if priority != 2 and unmet_prerequisites(entry, completed_ids):
        return BLOCKED_MARK
    return TASK_MARKS[priority]


def upcoming_task_id(*, priority, entry, completed_ids):
    mark = task_heading_mark(priority, entry, completed_ids)
    if mark == BLOCKED_MARK:
        return f"{mark}{task_id(entry)}"
    if mark == IN_PROGRESS_MARK:
        return f"{mark} {task_id(entry)}"
    return task_id(entry)


def tasklist_preview_rows(markdown):
    entries = task_entries(markdown)
    if not entries:
        return []
    tasks = ordered_tasks(entries)
    task_count = len(entries)
    done_count = sum(priority == 2 for priority, _ in tasks)
    open_count = len(tasks) - done_count
    other_count = task_count - len(tasks)
    counts = f"{open_count} open, {done_count} done"
    if other_count:
        counts += f", {other_count} other"
    noun = "task" if task_count == 1 else "tasks"
    summary = f"{task_count} {noun} ({counts})"
    if not tasks:
        return [summary]
    completed_ids = completed_task_ids(tasks)
    if open_count:
        shown_tasks = tasks[:min(open_count, MAX_OPEN_TASK_IDS)]
        open_ids = [
            upcoming_task_id(priority=priority, entry=entry, completed_ids=completed_ids)
            for priority, entry in shown_tasks
        ]
        summary += " · " + ", ".join(open_ids)
    if open_count > MAX_OPEN_TASK_IDS:
        summary += " …"
    priority, entry = tasks[0]
    mark = task_heading_mark(priority, entry, completed_ids)
    return [summary, format_task_heading(heading=entry["heading"], mark=mark)]


def format_task_heading(*, heading, mark):
    title = "".join(char for char in heading.rstrip() if char.isprintable())
    title_width = HEADING_WIDTH - (3 if mark == BLOCKED_MARK else 2)
    if len(title) > title_width:
        title = title[:title_width - 1] + "…"
    if mark == COMPLETED_MARK:
        title = "".join(f"{char}\u0336" for char in title)
    return f"{mark} {title}"


def pane_command_output(command):
    try:
        completed = subprocess.run(
            command, timeout=PANE_LOOKUP_TIMEOUT, text=True, capture_output=True, check=True
        )
    except (OSError, subprocess.SubprocessError):
        return None
    return completed.stdout.strip()


def is_codex_pane_process(pid, tty):
    return tty.startswith("/dev/") and codex_process_tty(pid) == tty


def codex_process_tty(pid):
    if not pid.isascii() or not pid.isdecimal():
        return ""
    result = pane_command_output(["ps", "-o", "tty=", "-o", "comm=", "-p", pid])
    if result is None:
        return None
    process_tty, _, command = result.partition(" ")
    if not process_tty or process_tty.startswith("?") or Path(command.strip()).name != "codex":
        return ""
    return f"/dev/{process_tty.removeprefix('/dev/')}"

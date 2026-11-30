import re
import subprocess
from pathlib import Path

TASKLIST_ENTRY = re.compile(
    r"^### (?:[✓◼🔒] )?"
    r"(?P<heading>(?P<number>[0-9]+)\. \[(?:#(?P<task_id>[0-9]+)(?=\]))?[^\r\n]+)"
    r"(?:\r?\n(?:[ \t]*\r?\n)*\*\*Status\*\*:[ \t]*(?P<status>[^\r\n]*))?"
    r"(?:\r?\n(?:[ \t]*\r?\n)*\*\*Blocked by\*\*:[ \t]*(?P<blocked_by>[^\r\n]*))?",
    re.MULTILINE,
)
STATUS_PRIORITY = {"in_progress": 0, "pending": 1, "todo": 1, "completed": 2, "done": 2}
COMPLETED_MARK = "✔"
BLOCKED_MARK = "🔒"
TASK_MARKS = ("◼", "◻", COMPLETED_MARK)
HEADING_WIDTH = 80
MAX_OPEN_TASK_IDS = 4
PANE_TASKLIST_OPTION = "@codex_tasklist"
PANE_OWNER_OPTION = "@codex_tasklist_owner"
PANE_LOOKUP_TIMEOUT = 0.05


def ordered_tasks(markdown):
    tasks = []
    for entry in TASKLIST_ENTRY.finditer(markdown):
        raw_status = entry["status"]
        status = raw_status.strip().casefold() if raw_status is not None else "pending"
        priority = STATUS_PRIORITY.get(status)
        if priority is not None:
            tasks.append((priority, entry))
    return sorted(tasks, key=lambda task: task[0])


def first_task_line(markdown):
    tasks = ordered_tasks(markdown)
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


def task_heading_mark(priority, entry, tasks):
    if priority != 2 and unmet_prerequisites(entry, completed_task_ids(tasks)):
        return BLOCKED_MARK
    return TASK_MARKS[priority]


def tasklist_preview_rows(markdown):
    tasks = ordered_tasks(markdown)
    if not tasks:
        return []
    task_count = len(tasks)
    done_count = sum(priority == 2 for priority, _ in tasks)
    open_count = task_count - done_count
    noun = "task" if task_count == 1 else "tasks"
    summary = f"{task_count} {noun} ({open_count} open, {done_count} done)"
    if open_count:
        shown_tasks = tasks[:min(open_count, MAX_OPEN_TASK_IDS)]
        open_ids = [task_id(entry) for _, entry in shown_tasks]
        summary += " · " + ", ".join(open_ids)
    if open_count > MAX_OPEN_TASK_IDS:
        summary += " …"
    priority, entry = tasks[0]
    mark = task_heading_mark(priority, entry, tasks)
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

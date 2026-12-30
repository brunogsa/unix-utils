import re
import subprocess
from collections import Counter
from dataclasses import dataclass, replace
from graphlib import CycleError, TopologicalSorter
from itertools import pairwise
from math import inf
from pathlib import Path

COMPLETED_MARK = "✓"
IN_PROGRESS_MARK = "◼"
BLOCKED_MARK = "🔒"
HEADING_MARKS = (COMPLETED_MARK, IN_PROGRESS_MARK, BLOCKED_MARK)

# The HUD draws heavier glyphs than the file headings so a
# one-row preview reads at a glance.
HUD_COMPLETED_MARK = "✔"
HUD_PENDING_MARK = "◻"

IN_PROGRESS_PRIORITY, PENDING_PRIORITY, DONE_PRIORITY = range(3)
HEADING_MARK_BY_PRIORITY = {
    IN_PROGRESS_PRIORITY: IN_PROGRESS_MARK,
    PENDING_PRIORITY: "",
    DONE_PRIORITY: COMPLETED_MARK,
}
HUD_MARK_BY_PRIORITY = {
    IN_PROGRESS_PRIORITY: IN_PROGRESS_MARK,
    PENDING_PRIORITY: HUD_PENDING_MARK,
    DONE_PRIORITY: HUD_COMPLETED_MARK,
}
STATUSES = ("pending", "in_progress", "completed", "canceled")
STATUS_PRIORITY = {
    "in_progress": IN_PROGRESS_PRIORITY,
    "in progress": IN_PROGRESS_PRIORITY,
    "pending": PENDING_PRIORITY,
    "todo": PENDING_PRIORITY,
    "completed": DONE_PRIORITY,
    "done": DONE_PRIORITY,
    "canceled": DONE_PRIORITY,
}

ENTRY_FIELDS = (
    r"(?:\r?\n(?:[ \t]*\r?\n)*\*\*Status\*\*:[ \t]*(?P<status>[^\r\n]*))?"
    r"(?:\r?\n(?:[ \t]*\r?\n)*\*\*Blocked by\*\*:[ \t]*(?P<blocked_by>[^\r\n]*))?"
)
TASKLIST_ENTRY = re.compile(
    rf"^### (?:[{''.join(HEADING_MARKS)}] )?"
    r"(?P<heading>(?P<number>[0-9]+)\. \[(?:#(?P<task_id>[0-9]+)(?=\]))?[^\r\n]+)"
    + ENTRY_FIELDS,
    re.MULTILINE,
)

# Any numbered heading whatever its mark, so validate can name
# what the strict entry pattern skips.
NUMBERED_HEADING = re.compile(
    r"^### (?:(?P<mark>\S+) )?(?P<number>[0-9]+)\. (?P<rest>[^\r\n]*)" + ENTRY_FIELDS,
    re.MULTILINE,
)
HEADING_ID = re.compile(r"\[#(?P<task_id>[0-9]+)\]")
HEADING_LABELS = re.compile(r"(?P<labels>[0-9]+\. (?:\[[^\]\r\n]*\])+) ?(?P<title>[^\r\n]*)")
SECTION_START = re.compile(r"^### ", re.MULTILINE)
MISPLACED_STATUS = re.compile(r"^\*\*Status\*\*:", re.MULTILINE)
MISPLACED_BLOCKED_BY = re.compile(r"^\*\*Blocked by\*\*:", re.MULTILINE)

# Dropping the highest task must not free its id, so the file
# records the highest id it ever held.
LAST_ID_COMMENT = re.compile(r"^<!-- tasklist last-id: (?P<task_id>[0-9]+) -->\n*", re.MULTILINE)
PROGRESS_START = "<!-- tasklist progress -->\n"
PROGRESS_END = "\n<!-- /tasklist progress -->"
PROGRESS_BLOCK = re.compile(
    re.escape(PROGRESS_START)
    + r"(?P<summary>## Progress\n\n\*\*Tasks\*\* [^\n]+"
    + r"(?P<checkpoint>\n\n\*\*Verified\*\* [^\n]+\n\n\*\*Remaining\*\* [^\n]+\n\n\*\*Next\*\* [^\n]+)?)"
    + re.escape(PROGRESS_END) + r"(?=\n|$)\n{0,2}"
)
LABEL_WORD = re.compile(r"[A-Za-z][A-Za-z-]*")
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
        if priority != DONE_PRIORITY
    }
    layers = execution_layers(prerequisites_by_id)
    return sorted(
        tasks,
        key=lambda task: (task[0] == DONE_PRIORITY, layers.get(task_id(task[1]), inf), task[0]),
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
    return [(status_priority(entry["status"]), entry) for entry in TASKLIST_ENTRY.finditer(markdown)]


def status_priority(raw_status):
    status = raw_status.strip().casefold() if raw_status is not None else "pending"
    return STATUS_PRIORITY.get(status)


def first_task_line(markdown):
    tasks = ordered_tasks(task_entries(markdown))
    return line_number(markdown, tasks[0][1].start()) if tasks else None


def line_number(markdown, position):
    return markdown.count("\n", 0, position) + 1


def task_id(entry):
    return entry["task_id"] or entry["number"]


def completed_task_ids(tasks):
    return {task_id(entry) for priority, entry in tasks if priority == DONE_PRIORITY}


def prerequisite_ids(blocked_by):
    references = (reference.strip().removeprefix("#") for reference in (blocked_by or "").split(","))
    return tuple(reference for reference in references if reference)


def unmet_prerequisites(entry, completed_ids):
    return set(prerequisite_ids(entry["blocked_by"])) - completed_ids


def task_heading_mark(priority, entry, completed_ids):
    if priority != DONE_PRIORITY and unmet_prerequisites(entry, completed_ids):
        return BLOCKED_MARK
    return HUD_MARK_BY_PRIORITY[priority]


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
    done_count = sum(priority == DONE_PRIORITY for priority, _ in tasks)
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
    if mark == HUD_COMPLETED_MARK:
        title = "".join(f"{char}\u0336" for char in title)
    return f"{mark} {title}"


class TasklistError(ValueError):
    pass


@dataclass(frozen=True)
class TaskBlock:
    task_id: str
    mark: str
    heading: str
    status: str | None
    prerequisite_ids: tuple[str, ...]
    tail: str


def tasklist_segments(markdown):
    section_starts = [section.start() for section in SECTION_START.finditer(markdown)]
    bounds = sorted({0, *section_starts, len(markdown)})
    segments = []
    for start, end in pairwise(bounds):
        chunk = markdown[start:end]
        entry = TASKLIST_ENTRY.match(chunk)
        segments.append(task_block(chunk, entry) if entry else chunk)
    return segments


def task_block(chunk, entry):
    status = entry["status"]
    return TaskBlock(
        task_id=task_id(entry),
        mark=chunk[len("### "):entry.start("heading")].strip(),
        heading=entry["heading"],
        status=status.strip() if status is not None else None,
        prerequisite_ids=prerequisite_ids(entry["blocked_by"]),
        tail=chunk[entry.end():],
    )


def render_entry(block):
    mark = f"{block.mark} " if block.mark else ""
    entry = f"### {mark}{block.heading}"
    if block.status is not None:
        entry += f"\n\n**Status**: {block.status}"
    if block.prerequisite_ids:
        entry += "\n\n**Blocked by**: " + ", ".join(f"#{prerequisite}" for prerequisite in block.prerequisite_ids)
    return entry + block.tail


def render_segments(segments):
    return "".join(render_entry(segment) if isinstance(segment, TaskBlock) else segment for segment in segments)


def task_blocks(segments):
    return [segment for segment in segments if isinstance(segment, TaskBlock)]


def synced_segments(segments):
    done_ids = {block.task_id for block in task_blocks(segments) if status_priority(block.status) == DONE_PRIORITY}
    return [
        replace(segment, mark=synced_heading_mark(segment, done_ids)) if isinstance(segment, TaskBlock) else segment
        for segment in segments
    ]


def synced_heading_mark(block, done_ids):
    priority = status_priority(block.status)
    if priority is None:
        return block.mark
    if priority != DONE_PRIORITY and set(block.prerequisite_ids) - done_ids:
        return BLOCKED_MARK
    return HEADING_MARK_BY_PRIORITY[priority]


def sync_marks(markdown):
    return render_segments(synced_segments(tasklist_segments(markdown)))


def highest_id(markdown):
    heading_ids = set()
    for heading in NUMBERED_HEADING.finditer(markdown):
        heading_ids.add(int(heading["number"]))
        explicit_id = HEADING_ID.match(heading["rest"])
        if explicit_id:
            heading_ids.add(int(explicit_id["task_id"]))
    recorded = LAST_ID_COMMENT.search(markdown)
    if recorded:
        heading_ids.add(int(recorded["task_id"]))
    return max(heading_ids, default=0)


def next_id(markdown):
    return str(highest_id(markdown) + 1)


def with_last_id(markdown, last_id):
    recorded = LAST_ID_COMMENT.search(markdown)
    comment = f"<!-- tasklist last-id: {last_id} -->\n\n"
    if recorded:
        return markdown[:recorded.start()] + comment + markdown[recorded.end():]
    return comment + markdown


def progress_position(markdown):
    first_section = SECTION_START.search(markdown)
    preamble_end = first_section.start() if first_section else len(markdown)
    last_id = LAST_ID_COMMENT.search(markdown, 0, preamble_end)
    return last_id.end() if last_id else 0


def progress_checkpoint(markdown):
    progress = PROGRESS_BLOCK.match(markdown, progress_position(markdown))
    return progress["summary"] if progress and progress["checkpoint"] else ""


def task_count_summary(markdown):
    preferred_labels = {
        DONE_PRIORITY: "completed",
        IN_PROGRESS_PRIORITY: "in progress",
        PENDING_PRIORITY: "pending",
        None: "unknown",
    }
    statuses = (
        "canceled" if (entry["status"] or "").strip().casefold() == "canceled" else preferred_labels[priority]
        for priority, entry in task_entries(markdown)
    )
    counts = Counter(statuses)
    labels = ["completed", "in progress", "pending", "canceled"]
    if counts["unknown"]:
        labels.append("unknown")
    return " · ".join(f"{counts[label]} {label}" for label in labels)


def with_tasklist_progress(markdown, *, checkpoint=None):
    start = progress_position(markdown)
    previous = PROGRESS_BLOCK.match(markdown, start)
    if checkpoint is None and previous:
        checkpoint = previous["checkpoint"]
    end = previous.end() if previous else start
    summary = f"## Progress\n\n**Tasks** {task_count_summary(markdown)}"
    progress = f"{PROGRESS_START}{summary}{checkpoint or ''}{PROGRESS_END}\n\n"
    return markdown[:start] + progress + markdown[end:]


def format_progress_checkpoint(*, done, remaining, next_action):
    verified = checked_line(done, "done")
    left = checked_line(remaining, "remaining")
    following = checked_line(next_action, "next")
    return f"\n\n**Verified** {verified}\n\n**Remaining** {left}\n\n**Next** {following}"


def block_index(segments, task_id):
    for index, segment in enumerate(segments):
        if isinstance(segment, TaskBlock) and segment.task_id == task_id:
            return index
    raise TasklistError(f"no task #{task_id} in the tasklist")


def checked_line(text, field):
    if "\n" in text or "\r" in text:
        raise TasklistError(f"{field} must fit on one line")
    if not text.strip():
        raise TasklistError(f"{field} must not be empty")
    return text.strip()


def checked_label(text, field):
    if not LABEL_WORD.fullmatch(text):
        raise TasklistError(f"{field} must be one word of letters, got {text!r}")
    return text


def checked_prerequisites(segments, task_id, prerequisites):
    known_ids = {block.task_id for block in task_blocks(segments)}
    checked_ids = set()
    for reference in prerequisites:
        prerequisite = reference.strip().removeprefix("#")
        if prerequisite == task_id:
            raise TasklistError(f"task #{task_id} cannot be blocked by itself")
        if prerequisite not in known_ids:
            raise TasklistError(f"no task #{prerequisite} in the tasklist")
        checked_ids.add(prerequisite)
    return tuple(sorted(checked_ids, key=int))


@dataclass(frozen=True)
class NewTask:
    category: str
    title: str
    priority: str | None = None
    blocked_by: tuple[str, ...] | list[str] = ()
    completion: str | None = None


def add_task(markdown, task):
    labels = f"[{checked_label(task.category, 'category')}]"
    if task.priority is not None:
        labels += f"[{checked_label(task.priority, 'priority')}]"
    title = checked_line(task.title, "title")
    completion = task.completion
    tail = f"\n\nCompletion: {checked_line(completion, 'completion')}\n" if completion is not None else "\n"
    new_id = next_id(markdown)
    segments = tasklist_segments(markdown)
    block = TaskBlock(
        task_id=new_id,
        mark="",
        heading=f"{new_id}. [#{new_id}]{labels} {title}",
        status="pending",
        prerequisite_ids=checked_prerequisites(segments, new_id, task.blocked_by),
        tail=tail,
    )
    existing = render_segments(segments).rstrip("\n")
    updated = (f"{existing}\n\n" if existing else "") + render_entry(block)
    return sync_marks(with_last_id(updated, new_id)), new_id


def changed_task(markdown, task_id, change):
    segments = tasklist_segments(markdown)
    index = block_index(segments, task_id)
    segments[index] = change(segments, segments[index])
    return render_segments(synced_segments(segments))


def set_status(markdown, task_id, status):
    if status not in STATUSES:
        raise TasklistError(f"status must be one of {', '.join(STATUSES)}, got {status!r}")
    return changed_task(markdown, task_id, lambda _, block: replace(block, status=status))


def set_blocked_by(markdown, task_id, prerequisites):
    return changed_task(
        markdown,
        task_id,
        lambda segments, block: replace(
            block, prerequisite_ids=checked_prerequisites(segments, task_id, prerequisites)
        ),
    )


def edit_title(markdown, task_id, title):
    title = checked_line(title, "title")

    def retitled(_, block):
        labels = HEADING_LABELS.match(block.heading)
        if labels is None:
            raise TasklistError(f"task #{task_id} heading has no closed [label] to keep: {block.heading}")
        return replace(block, heading=f"{labels['labels']} {title}")

    return changed_task(markdown, task_id, retitled)


def task_row_text(heading):
    labels = HEADING_LABELS.match(heading)
    if labels is None:
        return heading.split(". ", 1)[1]
    labels_after_id = labels["labels"].split("]", 1)[1]
    return f"{labels_after_id} {labels['title']}"


def task_pr(block):
    title = HEADING_LABELS.match(block.heading)
    prefix = re.match(r"PR-\d+\b", title["title"]) if title else None
    return prefix.group() if prefix else None


def recovery_tasks(blocks, *, done_ids):
    active = [block for block in blocks if status_priority(block.status) == IN_PROGRESS_PRIORITY]
    selected = {block.task_id for block in active}
    for block in active:
        selected.update(block.prerequisite_ids)
    active_prs = {task_pr(block) for block in active}
    next_tasks = {}
    for block in blocks:
        if status_priority(block.status) != PENDING_PRIORITY or not done_ids.issuperset(block.prerequisite_ids):
            continue
        pr = task_pr(block)
        if not active:
            selected.add(block.task_id)
            break
        if pr is None or pr in active_prs:
            next_tasks.setdefault(pr, block.task_id)
    selected.update(next_tasks.values())
    return [block for block in blocks if block.task_id in selected]


def task_rows(markdown, *, open_only, recovery=False):
    blocks = task_blocks(tasklist_segments(markdown))
    done_ids = {block.task_id for block in blocks if status_priority(block.status) == DONE_PRIORITY}
    if recovery:
        blocks = recovery_tasks(blocks, done_ids=done_ids)
    rows = []
    for block in blocks:
        is_done = block.task_id in done_ids
        if open_only and is_done:
            continue
        row = f"#{block.task_id} [{block.status or 'pending'}] {task_row_text(block.heading)}"
        unmet_ids = [prerequisite for prerequisite in block.prerequisite_ids if prerequisite not in done_ids]
        if unmet_ids and not is_done:
            row += " 🔒 blocked by " + ", ".join(f"#{prerequisite}" for prerequisite in unmet_ids)
        rows.append(row)
    return rows


def drop_task(markdown, task_id):
    segments = tasklist_segments(markdown)
    del segments[block_index(segments, task_id)]
    remaining = [
        replace(segment, prerequisite_ids=tuple(i for i in segment.prerequisite_ids if i != task_id))
        if isinstance(segment, TaskBlock) else segment
        for segment in segments
    ]
    updated = render_segments(synced_segments(remaining)).rstrip("\n") + "\n"
    return with_last_id(updated, highest_id(markdown))


def validate(markdown):
    headings = list(NUMBERED_HEADING.finditer(markdown))
    if not headings:
        return ["no `###` task headings found"]
    section_starts = [section.start() for section in SECTION_START.finditer(markdown)] + [len(markdown)]
    seen_ids = set()
    problems = []
    for heading in headings:
        section_end = next(start for start in section_starts if start > heading.start())
        problems += heading_problems(markdown, heading, seen_ids)
        problems += placement_problems(markdown, heading.end(), section_end)
    return [f"line {line}: {message}" for line, message in sorted(problems, key=lambda problem: problem[0])]


def heading_problems(markdown, heading, seen_ids):
    line = line_number(markdown, heading.start())
    problems = []
    mark = heading["mark"]
    if mark is not None and mark not in HEADING_MARKS:
        problems.append((line, f"unknown heading mark '{mark}' (expected {', '.join(HEADING_MARKS)} or none)"))
    explicit_id = HEADING_ID.match(heading["rest"])
    if explicit_id is None:
        problems.append((line, f"heading has no [#id]: {heading['number']}. {heading['rest'].strip()}"))
    heading_id = explicit_id["task_id"] if explicit_id else heading["number"]
    if heading_id in seen_ids:
        problems.append((line, f"duplicate id #{heading_id}"))
    seen_ids.add(heading_id)
    status = heading["status"]
    if status is not None and status.strip().casefold() not in STATUSES:
        expected = f"{', '.join(STATUSES[:-1])} or {STATUSES[-1]}"
        problems.append(
            (line_number(markdown, heading.start("status")), f"unknown status '{status.strip()}' (expected {expected})")
        )
    return problems


def placement_problems(markdown, start, end):
    misplaced_fields = (
        (MISPLACED_STATUS, "**Status** is not directly below its heading"),
        (MISPLACED_BLOCKED_BY, "**Blocked by** is not directly below its heading or **Status** line"),
    )
    return [
        (line_number(markdown, field.start()), message)
        for pattern, message in misplaced_fields
        for field in pattern.finditer(markdown, start, end)
    ]


def pane_command_output(command):
    try:
        completed = subprocess.run(
            command, timeout=PANE_LOOKUP_TIMEOUT, text=True, capture_output=True, check=True
        )
    except (OSError, subprocess.SubprocessError):
        return None
    return completed.stdout.strip()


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

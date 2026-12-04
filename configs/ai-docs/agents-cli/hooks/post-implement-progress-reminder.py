#!/usr/bin/env python3
import glob
import json
import sys
from pathlib import Path
from typing import NamedTuple

from lib.hook_vendor_adapter import get_field_text, json_object_or_none

STATE_FILE_DIR = "/tmp"
MID_FLIGHT_PHASES = ("tasks", "gates", "tails")
PRESENTED_PHASE = "presented"
DONE_STATUS = "done"
UNREADABLE = object()

PR_STEP = " → open the draft PR via the pr-creator agent (create only; the pushes above already ran)"

TASK_LOOP_DIRECTIVE = """A /implement batch for '{slug}' has {unit} still in phase '{phase}', with {unfinished_count} task(s) not yet done: {unfinished_ids}. The batch isn't done yet, and this compaction may have dropped that from working memory.

Keep working the task loop (see the implement skill and implement-loop-state.py) instead of winding the batch down: ask implement-loop-state.py for the unit's next verdict and dispatch from there. Do NOT start the batch-end procedure - it falls due only when that verdict moves this unit to phase 'gates', which cannot happen while a task is still unfinished.
{remaining}
"""

BATCH_END_DIRECTIVE = """A /implement batch for '{slug}' has {unit} mid-flight (state phase: '{phase}'). This compaction may have dropped the §8 batch-end steps from working memory - do NOT let the batch end at the last task's commit.

Resume the §8 batch-end procedure (implement skill §8, detail in references/batch-end-review.md - re-read it, do not work from this summary). Remaining steps, in order:
§8.1 push with 'git push -u origin refs/heads/<branch>:refs/heads/<branch>', using the literal checked-out branch (ALWAYS, no toggle) → record it as the Branch: clause on the plan's PR line → §8.2 quality-gate tail, always --report-only (only when quality_gate.wanted) → §8.3 repo-green gate: full suite + full lint, fix-loop until green (only when repo_green_gate.wanted) → §8.4 Finalize: re-push when §8.2/§8.3 landed commits → write the delivery report{pr_step} → print the batch-end package, closing with the review notification (review starts at {base_sha}).
{remaining}

Verify the batch-end [Reminder] tasks are still in your TaskList; if this compaction dropped them, re-seed exactly the ones §2.2 seeds for this run's toggles - a step the interview turned off gets no entry at all. The run is done only when phase reaches 'presented'; a 'halted' unit is waiting on the human and won't resume on its own.
"""


class UnfinishedTasks(NamedTuple):
    ids: str
    total: str


def read_state(path):
    try:
        text = Path(path).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return UNREADABLE
    if not text.strip():
        return None
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        return UNREADABLE


def get_phase(state):
    return get_field_text(state.get("phase")) if isinstance(state, dict) else ""


def get_task_id_text(task):
    task_id = task.get("id") if task else None
    if isinstance(task_id, (dict, list)):
        raise TypeError("a task id must be a scalar to be listed")
    if task_id is None:
        return ""
    return task_id if isinstance(task_id, str) else json.dumps(task_id)


def get_task_items(state):
    tasks = state.get("tasks")
    if isinstance(tasks, dict):
        return list(tasks.values())
    return tasks if isinstance(tasks, list) else []


def get_unfinished_tasks(state):
    items = get_task_items(state)
    if any(item is not None and not isinstance(item, dict) for item in items):
        return UnfinishedTasks(ids="", total="")
    unfinished = [item for item in items if (item or {}).get("status") != DONE_STATUS]
    total = str(len(unfinished))
    try:
        return UnfinishedTasks(ids=", ".join(get_task_id_text(item) for item in unfinished), total=total)
    except TypeError:
        return UnfinishedTasks(ids="", total=total)


def is_pr_wanted(state):
    pr = state.get("pr")
    return isinstance(pr, dict) and get_field_text(pr.get("wanted")) == "true"


def build_directive(state, phase, pending_after):
    slug = state.get("slug")
    pr_label = get_field_text(state.get("pr_label"))
    unfinished = get_unfinished_tasks(state)
    fields = {
        "slug": "unknown" if slug is None or slug is False else get_field_text(slug),
        "unit": f"PR '{pr_label}'" if pr_label else "the plain run",
        "phase": phase,
        "remaining": f"{pending_after} more unit(s) remain after this one." if pending_after else "",
    }
    if unfinished.ids:
        template = TASK_LOOP_DIRECTIVE
        fields.update(unfinished_ids=unfinished.ids, unfinished_count=unfinished.total)
    else:
        template = BATCH_END_DIRECTIVE
        base_sha = get_field_text(state.get("batch_base_sha"))
        fields.update(pr_step=PR_STEP if is_pr_wanted(state) else "", base_sha=base_sha or "<BATCH_BASE_SHA>")
    return template.format(**fields).strip(" \t\n")


def get_session_states(session_id):
    pattern = f"{STATE_FILE_DIR}/implement_{glob.escape(session_id)}*.json"
    states = [read_state(path) for path in sorted(glob.glob(pattern))]
    return [state for state in states if state is not UNREADABLE]


def build_reminder(states):
    phases = [get_phase(state) for state in states]
    chosen = next((index for index, phase in enumerate(phases) if phase in MID_FLIGHT_PHASES), None)
    if chosen is None:
        return None
    others = phases[:chosen] + phases[chosen + 1:]
    pending_after = sum(1 for phase in others if phase != PRESENTED_PHASE)
    return build_directive(states[chosen], phases[chosen], pending_after)


def main(stdin=sys.stdin.buffer):
    payload = json_object_or_none(stdin.read().decode("utf-8", "replace")) or {}
    session_id = get_field_text(payload.get("session_id"))
    if not session_id or get_field_text(payload.get("agent_id")):
        return 0
    directive = build_reminder(get_session_states(session_id))
    if directive is None:
        return 0
    output = {"hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": directive}}
    print(json.dumps(output, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())

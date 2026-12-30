#!/usr/bin/env python3
import glob
import json
import sys
from pathlib import Path
from typing import NamedTuple

from lib.hook_vendor_adapter import get_field_text, read_payload_or_empty

STATE_FILE_DIR = "/tmp"
MID_FLIGHT_PHASES = ("tasks", "gates", "tails")
PRESENTED_PHASE = "presented"
DONE_STATUS = "done"
UNREADABLE = object()

PR_STEP = (
    " → run reconcile-publication.py on the absolute state path with action inspect in JSON on stdin"
    " before any dispatch, including resume after a normal Stop. Check legacy runs against batch-end-pr.md."
    " Reconcile pending work from frozen files and adopt verified results. Hold on uncertainty."
    " For fresh work ask the pr-creator agent for a draft only."
    " The coordinator records intent before writing and verifies the result. Recheck authorization before each write."
)

TASK_LOOP_DIRECTIVE = """A /implement batch for '{slug}' has {unit} still in phase '{phase}', with {unfinished_count} task(s) not yet done: {unfinished_ids}. The batch isn't done yet, and this compaction may have dropped that from working memory.

Keep working the task loop (see the implement skill and implement-loop-state.py) instead of winding the batch down: ask implement-loop-state.py for the unit's next verdict and dispatch from there. Do NOT start the batch-end procedure - it falls due only when that verdict moves this unit to phase 'gates', which cannot happen while a task is still unfinished.
{remaining}
"""

BATCH_END_DIRECTIVE = """A /implement batch for '{slug}' has {unit} mid-flight (state phase: '{phase}'). This compaction may have dropped the §8 batch-end steps from working memory - do NOT let the batch end at the last task's commit.

Resume the §8 batch-end procedure. Reread §8 of implement/SKILL.md before continuing. Follow its link to references/batch-end-review.md for enabled gates. Remaining steps, in order:
Check saved results and skip completed steps. A phase alone cannot authorize replay.
§8.1 run get-push-route.py first. When it says by-hand on master or main, stay local. Only on the push route use 'git push -u origin refs/heads/<branch>:refs/heads/<branch>', using the literal checked-out branch → record it as the Branch: clause on the plan's PR line → §8.2 quality-gate tail, {fix_mode} (only when quality_gate.wanted) → §8.3 repo-green gate: full suite + full lint, fix-loop until green (only when repo_green_gate.wanted) → §8.4 Finalize: recheck the route before pushing when §8.2/§8.3 landed commits → write the delivery report{pr_step} → print the batch-end package, closing with the review notification (review starts at {base_sha}).
{remaining}

Verify the batch-end [Reminder] tasks are still in your TaskList; if this compaction dropped them, re-seed exactly the ones §2.2 seeds for this run's toggles - a step the interview turned off gets no entry at all. The run is done only when phase reaches 'presented'; a 'halted' unit is waiting on the human and won't resume on its own.
"""


UNREADABLE_TASKS_DIRECTIVE = """A /implement batch for '{slug}' has {unit} still in phase '{phase}', and its state file holds task item(s) this reminder cannot read: {unreadable_items}. An unreadable item may still be an unfinished task, so the batch isn't done yet.

Fix each unreadable task item in place in {state_path} before proceeding, then ask implement-loop-state.py for the unit's next verdict and dispatch from there. Do NOT start the batch-end procedure while any task item is unreadable.
{remaining}
"""

NOT_AN_OBJECT = "not an object"
ID_NOT_SCALAR = "its id is not a scalar"
NO_ID = "it has no id"
TASKS_NOT_A_COLLECTION = "not a list or object"


class SessionState(NamedTuple):
    path: str
    data: object


class TaskListReading(NamedTuple):
    unfinished_ids: list
    unreadable_items: list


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
    task_id = task["id"]
    return task_id if isinstance(task_id, str) else json.dumps(task_id)


def get_labeled_task_items(tasks):
    if isinstance(tasks, dict):
        return [(f"tasks[{json.dumps(key)}]", item) for key, item in tasks.items()]
    return [(f"tasks[{index}]", item) for index, item in enumerate(tasks)]


def get_unreadable_reason(item):
    if not isinstance(item, dict):
        return NOT_AN_OBJECT
    if item.get("status") == DONE_STATUS:
        return None
    task_id = item.get("id")
    if isinstance(task_id, (dict, list)):
        return ID_NOT_SCALAR
    if task_id is None or task_id == "":
        return NO_ID
    return None


def read_task_list(state):
    tasks = state.get("tasks")
    if tasks is None:
        return TaskListReading(unfinished_ids=[], unreadable_items=[])
    if not isinstance(tasks, (dict, list)):
        return TaskListReading(unfinished_ids=[], unreadable_items=[f"tasks ({TASKS_NOT_A_COLLECTION})"])
    labeled_items = get_labeled_task_items(tasks)
    labeled_reasons = [(label, get_unreadable_reason(item)) for label, item in labeled_items]
    unreadable_items = [f"{label} ({reason})" for label, reason in labeled_reasons if reason]
    if unreadable_items:
        return TaskListReading(unfinished_ids=[], unreadable_items=unreadable_items)
    unfinished_ids = [get_task_id_text(item) for _, item in labeled_items if item.get("status") != DONE_STATUS]
    return TaskListReading(unfinished_ids=unfinished_ids, unreadable_items=[])


def is_pr_wanted(state):
    pr = state.get("pr")
    return isinstance(pr, dict) and get_field_text(pr.get("wanted")) == "true"


def saved_fix_mode(state):
    gate = state.get("quality_gate")
    if isinstance(gate, dict) and gate.get("auto_fix") is True:
        return "with the saved fix permission"
    return "with --report-only"


def build_directive(session_state, phase, pending_after):
    state = session_state.data
    slug = state.get("slug")
    pr_label = get_field_text(state.get("pr_label"))
    task_list = read_task_list(state)
    fields = {
        "slug": "unknown" if slug is None or slug is False else get_field_text(slug),
        "unit": f"PR '{pr_label}'" if pr_label else "the plain run",
        "phase": phase,
        "remaining": f"{pending_after} more unit(s) remain after this one." if pending_after else "",
    }
    if task_list.unreadable_items:
        template = UNREADABLE_TASKS_DIRECTIVE
        fields.update(unreadable_items="; ".join(task_list.unreadable_items), state_path=session_state.path)
    elif task_list.unfinished_ids:
        template = TASK_LOOP_DIRECTIVE
        fields.update(unfinished_ids=", ".join(task_list.unfinished_ids), unfinished_count=len(task_list.unfinished_ids))
    else:
        template = BATCH_END_DIRECTIVE
        base_sha = get_field_text(state.get("batch_base_sha"))
        fields["fix_mode"] = saved_fix_mode(state)
        fields.update(pr_step=PR_STEP if is_pr_wanted(state) else "", base_sha=base_sha or "<BATCH_BASE_SHA>")
    return template.format(**fields).strip(" \t\n")


def get_session_states(session_id):
    pattern = f"{STATE_FILE_DIR}/implement_{glob.escape(session_id)}*.json"
    states = [SessionState(path=path, data=read_state(path)) for path in sorted(glob.glob(pattern))]
    return [state for state in states if state.data is not UNREADABLE]


def build_reminder(states):
    phases = [get_phase(state.data) for state in states]
    chosen = next((index for index, phase in enumerate(phases) if phase in MID_FLIGHT_PHASES), None)
    if chosen is None:
        return None
    others = phases[:chosen] + phases[chosen + 1:]
    pending_after = sum(1 for phase in others if phase != PRESENTED_PHASE)
    return build_directive(states[chosen], phases[chosen], pending_after)


def main(stdin=sys.stdin.buffer):
    payload = read_payload_or_empty(stdin)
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

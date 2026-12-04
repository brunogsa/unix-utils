import json
import sys

from lib.hook_vendor_adapter import get_field_text, json_object_or_none

WAKING_TASK_TYPES = ("subagent", "workflow")


def read_stop_payload(stdin):
    text = stdin.read().decode("utf-8", "replace")
    return json_object_or_none(text) or {}


def is_reentered_stop(payload):
    return get_field_text(payload.get("stop_hook_active")) == "true"


def are_all_tasks_objects(tasks):
    return all(task is None or isinstance(task, dict) for task in tasks)


def count_waking_background_tasks(payload):
    tasks = payload.get("background_tasks")
    if tasks is None or tasks is False:
        return 0
    if isinstance(tasks, dict):
        tasks = list(tasks.values())
    if not isinstance(tasks, list) or not are_all_tasks_objects(tasks):
        return 0
    return sum(1 for task in tasks if task and task.get("type") in WAKING_TASK_TYPES)


def print_block(reason):
    print(json.dumps({"decision": "block", "reason": reason}, indent=2, ensure_ascii=False))
    sys.stdout.flush()

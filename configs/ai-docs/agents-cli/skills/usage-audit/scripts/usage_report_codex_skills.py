import json
import re
from collections import defaultdict
from pathlib import Path

from usage_report_core import parse_ts


EXPLICIT_SKILL = re.compile(r"^<skill>\n<name>([^<>\n]+)</name>\n<path>[^<>\n]+/SKILL\.md</path>\n")


def explicit_skill_loads(payload):
    if payload.get("type") != "message" or payload.get("role") != "user":
        return
    metadata = payload.get("internal_chat_message_metadata_passthrough")
    if not isinstance(metadata, dict):
        return
    turn = metadata.get("turn_id")
    if not isinstance(turn, str) or not turn:
        return
    for kind, item in zip(metadata.get("content_item_kinds") or (), payload.get("content") or ()):
        if (kind == "skills.selected_skill_instructions" and isinstance(item, dict)
                and item.get("type") == "input_text"):
            text = item.get("text")
            match = EXPLICIT_SKILL.match(text) if isinstance(text, str) else None
            if match and text.rstrip().endswith("</skill>"):
                yield turn, match[1]


def read_skill_export(path):
    """Read the covered interval and exported skill events."""
    if path is None:
        return None
    manifest_path = Path(path)
    manifest = json.loads(manifest_path.read_text())
    start = parse_ts(manifest["from"])
    end = parse_ts(manifest["until"])
    if start is None or end is None or start >= end:
        raise ValueError("skill export requires a valid from/until interval")
    events = collections_by_thread(manifest_path, manifest["files"], start, end)
    return start, end, events


def collections_by_thread(manifest_path, files, start, end):
    by_thread = defaultdict(set)
    for name in files:
        export = json.loads((manifest_path.parent / name).read_text())
        for event in skill_events(export):
            thread, turn, name, invocation_type, epoch = event
            if start <= epoch < end:
                by_thread[thread].add((turn, name, invocation_type, epoch))
    return by_thread


def skill_events(export):
    for resource in export["resourceLogs"]:
        for scope in resource["scopeLogs"]:
            for log in scope["logRecords"]:
                attrs = {item["key"]: item["value"].get("stringValue")
                         for item in log.get("attributes", [])}
                event_name = (log.get("eventName") or attrs.get("event.name")
                              or log.get("body", {}).get("stringValue"))
                if event_name != "codex.skill_invocation":
                    continue
                yield (attrs["conversation.id"], attrs["turn.id"], attrs["skill.name"],
                       attrs["skill.invocation_type"], int(log["timeUnixNano"]) / 1e9)

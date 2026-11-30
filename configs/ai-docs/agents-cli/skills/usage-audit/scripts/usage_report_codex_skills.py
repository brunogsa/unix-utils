import json
from collections import defaultdict
from pathlib import Path

from usage_report_core import parse_ts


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

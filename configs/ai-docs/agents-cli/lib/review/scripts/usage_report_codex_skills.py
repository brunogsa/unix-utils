import json
import re
import shlex
from collections import defaultdict
from pathlib import Path

from usage_report_core import parse_ts


EXPLICIT_SKILL = re.compile(r"^<skill>\n<name>([^<>\n]+)</name>\n<path>[^<>\n]+/SKILL\.md</path>\n")
SHELL_COMMAND = re.compile(r'\btools\.exec_command\(\s*\{\s*cmd\s*:\s*("(?:[^"\\]|\\.)*")')
SKILL_PATH = re.compile(r"(?:.*/)?skills/(?:[^/]+/)*([a-zA-Z0-9_-]+)/SKILL\.md")
SKILL_HEADER = re.compile(r"^---\r?\nname:[ \t]*([a-zA-Z0-9_-]+)[ \t]*\r?$", re.MULTILINE)
JSON_DECODER = json.JSONDecoder()


def shell_commands(payload):
    script = payload.get("input")
    if (payload.get("type") == "custom_tool_call" and payload.get("name") == "exec"
            and isinstance(script, str) and "SKILL.md" in script):
        yield from embedded_shell_commands(script)
    if payload.get("type") == "function_call" and payload.get("name") == "exec_command":
        try:
            args = json.loads(payload.get("arguments") or "{}")
        except (ValueError, TypeError):
            return
        if isinstance(args, dict) and isinstance(args.get("cmd"), str):
            yield args["cmd"]


def embedded_shell_commands(script):
    for match in SHELL_COMMAND.finditer(script):
        try:
            yield json.loads(match[1])
        except ValueError:
            continue


def skill_read_targets(payload):
    names = set()
    for command in shell_commands(payload):
        for line in command.splitlines():
            if "SKILL.md" in line:
                names.update(skill_reads_in_shell_line(line))
    return names


def skill_reads_in_shell_line(line):
    try:
        lexer = shlex.shlex(line, posix=True, punctuation_chars=";&|")
        lexer.whitespace_split = True
        words = list(lexer)
    except ValueError:
        return
    start = 0
    for end, word in enumerate([*words, ";"]):
        if word.strip(";&|"):
            continue
        yield from skill_read_paths(words[start:end])
        start = end + 1


def skill_read_paths(words):
    if not words or words[0] not in {"cat", "head", "sed"}:
        return
    if words[0] == "sed" and "-n" not in words:
        return
    for word in words[1:]:
        match = SKILL_PATH.fullmatch(word)
        if match:
            yield match[1]


def skill_read_output(output):
    if isinstance(output, str):
        yield from skills_in_output_text(output)
        return
    if isinstance(output, list):
        children = output
    elif isinstance(output, dict):
        if output.get("exit_code") not in (None, 0):
            return
        children = (output[key] for key in ("output", "text", "value") if key in output)
    else:
        return
    for item in children:
        yield from skill_read_output(item)


def skills_in_output_text(output):
    if re.search(r"Process exited with code [1-9]", output):
        return
    yield from SKILL_HEADER.findall(output)
    for line in output.splitlines():
        if not line.startswith(("{", "[")):
            continue
        try:
            nested, _ = JSON_DECODER.raw_decode(line)
        except ValueError:
            continue
        yield from skill_read_output(nested)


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
        if kind != "skills.selected_skill_instructions":
            continue
        name = skill_name_from_instruction(item)
        if name is not None:
            yield turn, name


def skill_name_from_instruction(item):
    if not isinstance(item, dict) or item.get("type") != "input_text":
        return None
    text = item.get("text")
    if not isinstance(text, str) or not text.rstrip().endswith("</skill>"):
        return None
    match = EXPLICIT_SKILL.match(text)
    return match[1] if match else None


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
            yield from skill_events_in_scope(scope["logRecords"])


def skill_events_in_scope(logs):
    for log in logs:
        attrs = {item["key"]: item["value"].get("stringValue") for item in log.get("attributes", [])}
        event_name = (log.get("eventName") or attrs.get("event.name")
                      or log.get("body", {}).get("stringValue"))
        if event_name != "codex.skill_invocation":
            continue
        yield (attrs["conversation.id"], attrs["turn.id"], attrs["skill.name"],
               attrs["skill.invocation_type"], int(log["timeUnixNano"]) / 1e9)

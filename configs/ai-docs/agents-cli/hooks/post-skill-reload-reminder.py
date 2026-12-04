#!/usr/bin/env python3
import json
import re
import sys
from pathlib import Path

from lib.hook_vendor_adapter import get_field_text, json_object_or_none

SKILL_TOOL_MARKER = b'"name":"Skill"'
SKILL_NAME = re.compile(rb'"skill":"([^"\n]+)"')

DIRECTIVE = """This compaction may have dropped skills you loaded earlier out of working memory. Skills loaded this session (from the transcript): {skills}.

BEFORE continuing the task, RELOAD -- as your FIRST action -- any of these that still govern what you are doing. Procedural/orchestrator skills (especially 'brainstorm-why' and 'implement') carry multi-step state that compaction drops, so re-establish those first, then re-ground from any /tmp scratchpad and your TaskList.

'*-standards' skills can stay lazy -- reload each when its trigger next fires. Reload only what is still necessary; you decide which."""


def get_loaded_skills(transcript):
    try:
        lines = transcript.read_bytes().split(b"\n")
    except OSError:
        return []
    skill_call_lines = [line for line in lines if SKILL_TOOL_MARKER in line]
    names = {name for line in skill_call_lines for name in SKILL_NAME.findall(line)}
    return [name.decode("utf-8", "replace") for name in sorted(names)]


def main(stdin=sys.stdin.buffer):
    payload = json_object_or_none(stdin.read().decode("utf-8", "replace")) or {}
    if get_field_text(payload.get("agent_id")):
        return 0
    transcript_path = get_field_text(payload.get("transcript_path"))
    if not transcript_path or not Path(transcript_path).is_file():
        return 0
    skills = get_loaded_skills(Path(transcript_path))
    if not skills:
        return 0
    directive = DIRECTIVE.format(skills=", ".join(skills))
    output = {"hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": directive}}
    print(json.dumps(output, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())

"""Tell which tool called a guard hook and answer in its format.

A guard reads its stdin once through read_hook_call, then
answers through the returned call; a guard whose answer text
differs per tool reads call.vendor or vendor_of().
"""

import json
import re
import sys
from dataclasses import dataclass
from typing import NoReturn

# Codex response shape, from its PreToolUse hook schemas:
# https://raw.githubusercontent.com/openai/codex/main/codex-rs/hooks/schema/generated/pre-tool-use.command.output.schema.json
# https://raw.githubusercontent.com/openai/codex/main/codex-rs/hooks/schema/generated/pre-tool-use.command.input.schema.json
#
# The input schema carries turn_id and Claude Code's payload has
# none, which tells the two tools apart.
#
# Claude Code decision shape:
# https://code.claude.com/docs/en/hooks

VENDOR_CLAUDE = "claude"
VENDOR_CODEX = "codex"

# What a deny message tells each tool's commit to end with;
# the check that accepts it lives in
# check-commit-subject-length.py.
ATTRIBUTION_TRAILER_HINTS = {
    VENDOR_CLAUDE: "Co-Authored-By: Claude ...",
    VENDOR_CODEX: "Co-Authored-By: <model name> <noreply@openai.com>",
}

DECISION_DENY = "deny"
DECISION_ASK = "ask"

# Exit 2 with the reason on stderr blocks on both tools, and any
# other non-zero exit lets the call run.
#
# Codex hooks guide:
# https://learn.chatgpt.com/docs/hooks
#
# Claude Code hooks reference, section Exit code 2:
# https://code.claude.com/docs/en/hooks
BLOCKING_EXIT_CODE = 2


@dataclass(frozen=True)
class HookCall:
    vendor: str
    payload: dict

    def answer(self, decision, reason):
        """Build the PreToolUse response for this tool.

        Codex cannot ask from a hook and would run the tool, so
        an ask there becomes a deny whose reason names what the
        user must approve.
        """
        if decision == DECISION_ASK and self.vendor == VENDOR_CODEX:
            decision = DECISION_DENY
            reason = (
                "Needs the user's approval, which a Codex hook "
                f"cannot ask for. Ask the user to approve: {reason}"
            )
        return {
            "hookSpecificOutput": {
                "hookEventName": "PreToolUse",
                "permissionDecision": decision,
                "permissionDecisionReason": reason,
            }
        }

    def edit_calls(self):
        """List this call's (tool_name, tool_input) pairs.

        The pairs use Claude Code's Write and Edit shapes. A
        Codex apply_patch becomes the pairs parse_apply_patch
        lists, one or two per touched path; any other call is
        its own single pair.
        """
        tool_name = self.payload.get("tool_name")
        tool_input = self.payload.get("tool_input")
        if not isinstance(tool_input, dict):
            return []
        patch = tool_input.get("command")
        if tool_name == APPLY_PATCH_TOOL and isinstance(patch, str):
            return parse_apply_patch(patch)
        return [(tool_name, tool_input)]


# apply_patch text, per the Codex hooks guide (the patch sits in
# tool_input.command): https://learn.chatgpt.com/docs/hooks
APPLY_PATCH_TOOL = "apply_patch"
ADD_FILE_PREFIX = "*** Add File: "
UPDATE_FILE_PREFIX = "*** Update File: "
MOVE_TO_PREFIX = "*** Move to: "
DELETE_FILE_PREFIX = "*** Delete File: "
MARKER_PREFIX = "*** "
END_OF_FILE_MARKER = "*** End of File"
PATCH_BOUNDARY_MARKERS = ("*** Begin Patch", "*** End Patch")


class UnknownPatchMarker(ValueError):
    """A patch line starts with "*** " but is no known marker.

    Codex may still apply what that line introduces, so a
    guard that cannot read it must deny the patch.
    """


def parse_apply_patch(patch):
    """Turn apply_patch text into Write and Edit calls.

    Every touched path yields a call:
    - an added file, a Write
    - an updated file, an Edit
    - a moved file, an Edit for its source, one for its target
    - a deleted file, an Edit with empty text

    Raises UnknownPatchMarker on a marker line it does not know.
    """
    sections = []
    section = None
    for raw_line in patch.splitlines():
        header = _marker_candidate(raw_line, section)
        if header.startswith(ADD_FILE_PREFIX):
            section = _new_section("Write", header[len(ADD_FILE_PREFIX):])
            sections.append(section)
        elif header.startswith(UPDATE_FILE_PREFIX):
            section = _new_section("Edit", header[len(UPDATE_FILE_PREFIX):], is_update=True)
            sections.append(section)
        elif header.startswith(DELETE_FILE_PREFIX):
            section = _new_section("Edit", header[len(DELETE_FILE_PREFIX):])
            sections.append(section)
        elif header.startswith(MOVE_TO_PREFIX):
            if section is not None:
                section["paths"].append(header[len(MOVE_TO_PREFIX):])
        elif header in PATCH_BOUNDARY_MARKERS:
            section = None
        elif header == END_OF_FILE_MARKER:
            pass
        elif header.startswith(MARKER_PREFIX):
            raise UnknownPatchMarker(f"unknown apply_patch marker: {header!r}")
        elif section is not None:
            _add_hunk_line(section, raw_line)
    return [_as_claude_call(section, path) for section in sections for path in section["paths"]]


def _marker_candidate(raw_line, section):
    """The text of a line to compare against the markers.

    Codex trims only the line end inside an update hunk, so an
    indented "*** ..." there is a context line, not a marker.
    """
    is_in_update_hunk = section is not None and section["is_update"]
    return raw_line.rstrip() if is_in_update_hunk else raw_line.strip()


def _new_section(kind, path, is_update=False):
    return {"kind": kind, "paths": [path], "old": [], "new": [], "is_update": is_update}


def _add_hunk_line(section, line):
    if line.startswith("+"):
        section["new"].append(line[1:])
    elif line.startswith("-"):
        section["old"].append(line[1:])
    elif line.startswith(" "):
        section["old"].append(line[1:])
        section["new"].append(line[1:])


def _as_claude_call(section, path):
    if section["kind"] == "Write":
        return ("Write", {"file_path": path, "content": "\n".join(section["new"])})
    return (
        "Edit",
        {
            "file_path": path,
            "old_string": "\n".join(section["old"]),
            "new_string": "\n".join(section["new"]),
        },
    )


# A Codex rollout records each shell or patch call as a
# custom_tool_call named exec, whose input is JavaScript the
# model wrote, so only one exact call shape may count.
#
# Any other script, such as text("<stamp>") or a
# Promise.allSettled of two calls, is no tool call here.
EXEC_TOOL = "exec"
JSON_STRING = r'("(?:[^"\\\n]|\\.)*")'
CODEX_SHELL_CALL = re.compile(
    r"text\(await tools\.exec_command\(\{cmd:" + JSON_STRING + r"(?:,\s*yield_time_ms:\d+)?\}\)\);?\s*"
)
CODEX_PATCH_CALL = re.compile(r"text\(await tools\.apply_patch\(" + JSON_STRING + r"\)\);?\s*")


def codex_records_as_claude(records):
    """Turn Codex rollout records into Claude Code transcript
    records, so one transcript reader serves both tools.

    Each record keeps its timestamp, and only exact exec shell
    and patch calls, with their outputs, carry content.
    """
    return [_codex_record_as_claude(record) for record in records if isinstance(record, dict)]


def _codex_record_as_claude(record):
    item = record.get("payload")
    stamped = {"timestamp": record.get("timestamp")}
    is_exec_item = isinstance(item, dict) and record.get("type") == "response_item"
    if not is_exec_item:
        return stamped
    if item.get("type") == "custom_tool_call" and item.get("name") == EXEC_TOOL:
        blocks = _codex_exec_blocks(item.get("call_id"), item.get("input"))
        return {**stamped, "type": "assistant", "message": {"content": blocks}}
    if item.get("type") == "custom_tool_call_output":
        result = {"type": "tool_result", "tool_use_id": item.get("call_id"), "content": _codex_exec_output(item)}
        return {**stamped, "type": "user", "message": {"content": [result]}}
    return stamped


def _codex_exec_blocks(call_id, script):
    if not isinstance(script, str):
        return []
    shell_call = CODEX_SHELL_CALL.fullmatch(script)
    patch_call = CODEX_PATCH_CALL.fullmatch(script)
    try:
        if shell_call:
            command = json.loads(shell_call.group(1))
            return [{"type": "tool_use", "id": call_id, "name": "Bash", "input": {"command": command}}]
        if patch_call:
            calls = parse_apply_patch(json.loads(patch_call.group(1)))
            return [{"type": "tool_use", "id": call_id, "name": name, "input": args} for name, args in calls]
    except (json.JSONDecodeError, UnknownPatchMarker):
        return []
    return []


def _codex_exec_output(item):
    """The shell's printed text, from the exec JSON chunk that
    follows the "Script completed" preamble."""
    texts = [part.get("text") for part in item.get("output") or [] if isinstance(part, dict)]
    chunks = [_json_object_or_none(text) for text in texts if isinstance(text, str)]
    outputs = [chunk.get("output") for chunk in chunks if chunk is not None]
    printed = [output for output in outputs if isinstance(output, str)]
    return printed[-1] if printed else ""


def _json_object_or_none(text):
    try:
        value = json.loads(text)
    except json.JSONDecodeError:
        return None
    return value if isinstance(value, dict) else None


def read_hook_call(stdin):
    """Parse stdin once; block unless it is a JSON object."""
    raw = stdin.read()
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError:
        payload = None
    if not isinstance(payload, dict):
        _block_loudly(raw)
    return hook_call_of(payload)


def hook_call_of(payload):
    """Wrap an already-parsed hook payload object."""
    return HookCall(vendor=vendor_of(payload), payload=payload)


def vendor_of(payload):
    """Name the tool that sent an already-parsed payload."""
    return VENDOR_CODEX if "turn_id" in payload else VENDOR_CLAUDE


def _block_loudly(raw) -> NoReturn:
    print(
        f"hook stdin is not a JSON object, call blocked: {raw[:200]!r}",
        file=sys.stderr,
    )
    sys.exit(BLOCKING_EXIT_CODE)

#!/usr/bin/env python3
"""check-review-round-cap - PreToolUse gate capping spec-reviewer
and plan-reviewer rounds per document between user messages."""

import importlib.util
import json
import re
import sys
from collections import Counter
from pathlib import Path

HOOKS_DIR = Path(__file__).resolve().parent
VENDOR_ADAPTER_PATH = HOOKS_DIR / "lib" / "hook_vendor_adapter.py"
CLAUDE_AGENT_TOOL = "Agent"
ROUND_CAP = 2
REVIEWED_DOCUMENT_PATTERNS = {
    "spec-reviewer": re.compile(r"(?<![\w.-])spec_[\w.-]+\.md"),
    "plan-reviewer": re.compile(r"(?<![\w.-])plan_[\w.-]+\.md"),
}
HUMAN_ORIGIN_KIND = "human"


def load_vendor_adapter():
    spec = importlib.util.spec_from_file_location("hook_vendor_adapter", VENDOR_ADAPTER_PATH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def reviewed_document(tool_input):
    """Return the (reviewer, document file name) a capped review
    dispatch covers, or None when the cap does not apply."""
    if not isinstance(tool_input, dict):
        return None
    reviewer = tool_input.get("subagent_type")
    pattern = REVIEWED_DOCUMENT_PATTERNS.get(reviewer)
    prompt = tool_input.get("prompt")
    if pattern is None or not isinstance(prompt, str):
        return None
    match = pattern.search(prompt)
    return (reviewer, match.group(0)) if match else None


def is_genuine_user_message(record):
    """True for a message the user typed or queued; tool results,
    task notifications, skill loads and compaction summaries are
    user records the user never wrote."""
    if record.get("isMeta") or record.get("isCompactSummary") or record.get("isSidechain"):
        return False
    origin = record.get("origin")
    return isinstance(origin, dict) and origin.get("kind") == HUMAN_ORIGIN_KIND


def capped_reviews_dispatched(record):
    """List the (reviewer, document) pairs an assistant record's
    Agent calls dispatched for review."""
    message = record.get("message")
    content = message.get("content") if isinstance(message, dict) else None
    if not isinstance(content, list):
        return []
    agent_inputs = [
        block.get("input")
        for block in content
        if isinstance(block, dict) and block.get("type") == "tool_use" and block.get("name") == CLAUDE_AGENT_TOOL
    ]
    reviews = [reviewed_document(tool_input) for tool_input in agent_inputs]
    return [review for review in reviews if review is not None]


def transcript_records(transcript_path):
    with open(transcript_path, encoding="utf-8") as transcript:
        for line in transcript:
            try:
                record = json.loads(line)
            except json.JSONDecodeError:
                continue  # a partially written last line
            if isinstance(record, dict):
                yield record


def count_rounds_since_user_message(transcript_path):
    rounds = Counter()
    for record in transcript_records(transcript_path):
        if record.get("type") == "user" and is_genuine_user_message(record):
            rounds.clear()
        elif record.get("type") == "assistant" and not record.get("isSidechain"):
            rounds.update(capped_reviews_dispatched(record))
    return rounds


def round_cap_reason(reviewer, document, rounds):
    return (
        f"{reviewer} already reviewed {document} {rounds} times since the user's last message, "
        f"which reaches the round cap of {ROUND_CAP}. Do not start another round: report the open "
        "findings to the user and let them decide whether another review round is worth it. "
        "Rule: dispatch-and-verify-agents skill, section Review loops."
    )


def find_round_cap_denial(payload):
    review = reviewed_document(payload.get("tool_input"))
    transcript_path = payload.get("transcript_path")
    if review is None or not isinstance(transcript_path, str):
        return None
    rounds = count_rounds_since_user_message(transcript_path)[review]
    if rounds < ROUND_CAP:
        return None
    return round_cap_reason(*review, rounds)


def main():
    try:
        payload = json.load(sys.stdin)
        # Codex spawn_agent calls pass through: codex_records_as_claude in
        # lib/hook_vendor_adapter.py maps no spawn_agent call or user turn
        # from a rollout, so there are no rounds to count.
        if not isinstance(payload, dict) or payload.get("tool_name") != CLAUDE_AGENT_TOOL:
            return
        adapter = load_vendor_adapter()
        call = adapter.hook_call_of(payload)
        reason = find_round_cap_denial(payload)
    except Exception:
        return  # fail open: a cap that cannot read its inputs must not block dispatch
    if reason:
        print(json.dumps(call.answer(adapter.DECISION_DENY, reason)))


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
import hashlib
import json
from collections.abc import Iterator
from pathlib import Path
import re
import sys

from lib.hook_vendor_adapter import DECISION_DENY, hook_call_of, read_payload_or_empty

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
from review.decisions import round_limit, saved_decision
from review.history import parse_json, validate_record

CLAUDE_AGENT_TOOL = "Agent"
CONTEXT_PREFIX = "Review context:"
REVIEWED_DOCUMENT_PATTERNS = {
    "spec-reviewer": re.compile(r"(?<![\w.-])spec_[\w.-]+\.md"),
    "plan-reviewer": re.compile(r"(?<![\w.-])plan_[\w.-]+\.md"),
}
DOCUMENT_END = re.compile(r"""[`'")\]}>]|[.,;:!?]?(?:\s|$)""")


def review_context(prompt: str) -> tuple[dict, str]:
    lines = prompt.splitlines()
    indices = [index for index, line in enumerate(lines) if line.strip().startswith(CONTEXT_PREFIX)]
    if len(indices) != 1:
        raise ValueError("Supply one Review context line for the requested document.")
    context = parse_json(lines.pop(indices[0]).strip().removeprefix(CONTEXT_PREFIX))
    if type(context.get("round")) is not int:
        raise ValueError("Supply the reserved round number.")
    return context, "\n".join(lines)


def context_strings(value: object) -> Iterator[str]:
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for key, item in value.items():
            yield key
            yield from context_strings(item)
    elif isinstance(value, list):
        for item in value:
            yield from context_strings(item)


def evidence_path(context, field):
    value = context.get(field)
    if not isinstance(value, str) or not Path(value).is_absolute():
        raise ValueError(f"Supply an absolute path for {field}.")
    path = Path(value)
    if not path.is_file():
        raise ValueError(f"Missing file for {field}.")
    return path


def matches_assigned_path(match, assigned_path):
    prompt = match.string
    start = match.end() - len(assigned_path)
    if start < 0 or prompt[start:match.end()] != assigned_path:
        return False
    has_boundary = start == 0 or prompt[start - 1].isspace() or prompt[start - 1] in "`'\"([{<:="
    return has_boundary and DOCUMENT_END.match(prompt, match.end()) is not None


def matches_target(prompt, pattern, document):
    if "\x00" in prompt or not pattern.fullmatch(document.name):
        return False
    assigned_path = str(document)
    return all(matches_assigned_path(match, assigned_path) for match in pattern.finditer(prompt))


def document_history(context, document):
    expected = evidence_path(context, "expected_assignment").read_text(encoding="utf-8")
    record = evidence_path(context, "record").read_text(encoding="utf-8")
    revision = hashlib.sha256(document.read_bytes()).hexdigest()
    return validate_record(parse_json(record), expected_assignment=parse_json(expected), actual_revision=revision)


def round_denial(*, history, reviewer, requested_round):
    denial = "Dispatch only an outstanding reviewer in the authorized pending round."
    decision = saved_decision(history)
    if decision.round != requested_round or not history.rounds:
        return denial
    current = history.rounds[-1]
    _, reviewers = current.outstanding_results(history.assignment)
    if reviewer not in reviewers:
        return denial
    if decision.result == "pending":
        return None
    limit = round_limit(history)
    is_over_limit = decision.result == "blocked" and decision.round > limit
    if current.verdict == "pending" and is_over_limit:
        document = Path(history.assignment.scope).name
        return (
            f"{reviewer} cannot review {document} because round {decision.round} exceeds the limit of {limit}. "
            "Report unresolved findings and preserve pending work for handoff."
        )
    return denial


def dispatch_denial(reviewer, prompt, pattern):
    try:
        context, instructions = review_context(prompt)
        document = evidence_path(context, "document")
        targets = (instructions, *context_strings(context))
        if not all(matches_target(text, pattern, document) for text in targets):
            return "Specify one review target that matches the assigned document."
        history = document_history(context, document)
    except (OSError, ValueError, RecursionError):
        return "Supply a valid Review context with the current document, review record and expected assignment."
    if history.assignment.scope != str(document) or history.assignment.review_id != context.get("review_id"):
        return "Use the document and review ID from the original assignment."
    return round_denial(history=history, reviewer=reviewer, requested_round=context["round"])


def main():
    payload = read_payload_or_empty(sys.stdin.buffer)
    if payload.get("tool_name") != CLAUDE_AGENT_TOOL:
        return
    tool_input = payload.get("tool_input")
    if not isinstance(tool_input, dict):
        return
    reviewer = tool_input.get("subagent_type")
    if not isinstance(reviewer, str):
        return
    pattern = REVIEWED_DOCUMENT_PATTERNS.get(reviewer)
    prompt = tool_input.get("prompt")
    if pattern is None or not isinstance(prompt, str):
        return
    if CONTEXT_PREFIX not in prompt and not pattern.search(prompt):
        return
    reason = dispatch_denial(reviewer, prompt, pattern)
    if reason:
        print(json.dumps(hook_call_of(payload).answer(DECISION_DENY, reason)))


if __name__ == "__main__":
    main()

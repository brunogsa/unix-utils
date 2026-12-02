"""Mode tags of code-writing runs, read from the flags a
transcript shows."""

import importlib
import re
from collections import namedtuple

usage_report_core = importlib.import_module("usage_report_core")

AUTO_SOLVE = "auto-solve"
ATTENDED = "attended"

FLAG_PATTERN = re.compile(r"(?<![\w-])--[a-z][\w-]*")

# A run that carries the retired flag after the address-skills
# phase stops with this notice before it applies anything.
RETIRED_FLAG_NOTICE = "is retired; use --auto"

# The flags that make a developer's run of each skill
# auto-solve. A skill outside this table carries no mode.
AUTO_SOLVE_FLAGS = {
    "address-pr-comments": {"--auto", "--auto-solve"},
    "address-ai-comments": {"--auto"},
    "address-verdicts": {"--auto"},
}

# A skill another skill calls runs with no developer, so the
# retired --no-ask of a backfilled run also means auto-solve.
CALLED_AUTO_SOLVE_FLAGS = {
    **AUTO_SOLVE_FLAGS,
    "address-verdicts": {"--auto", "--no-ask"},
}

# Skills that are review-skill runs only when typed on their
# own; quality-gate calls test-sdd as one of its legs.
STANDALONE_REVIEW_SKILLS = ("test-sdd", "sdd-test-review", "compare-plan-and-tests")

Invocation = namedtuple("Invocation", "flags is_called")


def flags_in(text):
    return set(FLAG_PATTERN.findall(text))


def typed_flags(record, skill):
    """The flags of the message the developer typed to invoke
    skill, or None when the record is no such message."""
    content = (record.get("message") or {}).get("content")
    if record.get("type") != "user":
        return None
    if not usage_report_core.is_human_message(record, content):
        return None
    for text in usage_report_core.iter_text_payloads(content):
        if f"/{skill}" in text:
            return flags_in(text.split(f"/{skill}", 1)[1])
    return None


def called_flags(record, skill):
    """The flags of the Skill tool call that invokes skill
    from another skill, or None when the record has none."""
    content = (record.get("message") or {}).get("content")
    if record.get("type") != "assistant":
        return None
    for block in content if isinstance(content, list) else []:
        if not isinstance(block, dict):
            continue
        tool_input = block.get("input") or {}
        if (block.get("type") == "tool_use"
                and block.get("name") == "Skill"
                and tool_input.get("skill") == skill):
            return flags_in(tool_input.get("args") or "")
    return None


def invocation_of(path, skill):
    """The first invocation of skill, or None when the
    transcript never invokes it."""
    for record in usage_report_core.iter_records(path):
        flags = typed_flags(record, skill)
        if flags is not None:
            return Invocation(flags, False)
        flags = called_flags(record, skill)
        if flags is not None:
            return Invocation(flags, True)
    return None


def is_within(record, span):
    """Whether the record falls inside span, a (start, end)
    pair of epoch seconds. With no span every record does."""
    if span is None:
        return True
    epoch = usage_report_core.parse_ts(record.get("timestamp"))
    return epoch is not None and span[0] <= epoch <= span[1]


def was_stopped_by_retired_flag(path, span=None):
    """True when an assistant turn inside span reports the
    retired flag."""
    return any(
        RETIRED_FLAG_NOTICE in text
        for record in usage_report_core.iter_records(path)
        if record.get("type") == "assistant"
        and is_within(record, span)
        for text in usage_report_core.iter_text_payloads(
            (record.get("message") or {}).get("content")))


def standalone_review_skills(path):
    """The skills of STANDALONE_REVIEW_SKILLS the developer
    ran by typing them. A leg another skill calls through the
    Skill tool stays part of that skill's run."""
    return [
        skill for skill in STANDALONE_REVIEW_SKILLS
        if (invocation := invocation_of(path, skill))
        and not invocation.is_called]


def mode_of(path, skill, span=None):
    """auto-solve or attended for a run of skill, or None
    when the skill has no mode or the transcript never runs
    it. span is the run's (start, end) in epoch seconds, so a
    retired-flag notice another run printed is not read as
    this run's."""
    invocation = invocation_of(path, skill)
    if invocation is None:
        return None
    table = (CALLED_AUTO_SOLVE_FLAGS if invocation.is_called
             else AUTO_SOLVE_FLAGS)
    if skill not in table:
        return None
    is_auto = bool(invocation.flags & table[skill])
    if is_auto and not was_stopped_by_retired_flag(path, span):
        return AUTO_SOLVE
    return ATTENDED

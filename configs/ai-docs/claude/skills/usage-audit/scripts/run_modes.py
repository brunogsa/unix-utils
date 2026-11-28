"""Mode tags of code-writing runs, read from the flags a
transcript shows."""

import importlib
import re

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
}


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


def invocation_flags(path, skill):
    """The flags of the first invocation of skill, or None
    when the transcript never invokes it."""
    for record in usage_report_core.iter_records(path):
        flags = typed_flags(record, skill)
        if flags is not None:
            return flags
    return None


def was_stopped_by_retired_flag(path):
    """True when an assistant turn reports the retired flag."""
    return any(
        RETIRED_FLAG_NOTICE in text
        for record in usage_report_core.iter_records(path)
        if record.get("type") == "assistant"
        for text in usage_report_core.iter_text_payloads(
            (record.get("message") or {}).get("content")))


def mode_of(path, skill):
    """auto-solve or attended for a run of skill, or None
    when the skill has no mode or the transcript never runs
    it."""
    flags = invocation_flags(path, skill)
    if flags is None or skill not in AUTO_SOLVE_FLAGS:
        return None
    is_auto = bool(flags & AUTO_SOLVE_FLAGS[skill])
    if is_auto and not was_stopped_by_retired_flag(path):
        return AUTO_SOLVE
    return ATTENDED

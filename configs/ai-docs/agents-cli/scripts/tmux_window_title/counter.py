"""The trailing "[main+subagent]" compaction counter of a window
name, read and written as plain strings."""

import re

COUNTER_PATTERN = re.compile(r"\[([0-9]+(?:\+[0-9]+)?)\]\Z")
ROOT_SEPARATOR = "/"


def counter_body(name):
    """The text inside a trailing "[N]" or "[N+M]", or "" when
    the name carries no counter."""
    match = COUNTER_PATTERN.search(name)
    return match.group(1) if match else ""


def without_counter(name):
    return COUNTER_PATTERN.sub("", name, count=1)


def main_count(body):
    """The main-compaction half; "0" for an absent counter."""
    return body.partition("+")[0] if body else "0"


def subagent_count(body):
    """The subagent-compaction half; "0" when it is absent."""
    _main, separator, subagent = body.partition("+")
    return subagent if separator else "0"


def has_no_main_compaction(body):
    """Whether the main half is zero or absent, compared as text
    so a 30-digit count injected by hand still reads
    correctly."""
    return set(main_count(body)) == {"0"}


def joined_counter(main, subagent):
    """The counter body; a zero subagent half renders as
    nothing, so "[3]" never reads "[3+0]"."""
    return f"{main}+{subagent}" if subagent > 0 else str(main)


def compact_focus_base(name):
    """The label after the last root separator, counter
    removed."""
    return without_counter(name).rpartition(ROOT_SEPARATOR)[2]

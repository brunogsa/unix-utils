#!/usr/bin/env python3
"""check-agent-contract.py - validate agent files\
 against the agent-authoring contract

For every *.md file in <agents-directory>\
 (hidden and non-.md files skipped):

- frontmatter: name: matches the filename,\
 description: is non-empty and
    within MAX_DESC_CHARS, model: and effort: are both present.

    A shadow file is exempt from the model:, effort:\
 and description-budget
    checks; DESC_BUDGET_EXEMPT names the other exemptions.

- frontmatter: when allowedSubagents: is present,\
 its list is non-empty, and
    it is not declared alongside a disallowedTools: list\
 containing Agent
    (that combination can never fire).

- body (fenced code blocks stripped first):\
 either exactly one non-empty
    "## Shadows" heading (a shadow file),\
 or all six canonical headings.

    The six: Objective, Inputs, Sources and tools, Procedure,\
 Boundaries,
    Report format. Each must be h2 (`## `),\
 with non-empty content, in that
    exact order, none duplicated.

Usage:
  check-agent-contract.py <agents-directory>

Exit codes:
  exit: 0 - every *.md file in the directory passes.
  exit: 1 - at least one file fails (reasons printed to stdout).
  exit: 2 - usage error, missing directory,\
 or unreadable agent file.

Examples:
  check-agent-contract.py configs/agents-cli/agents
  check-agent-contract.py /tmp/fixture-agents
"""

import re
import sys
from dataclasses import dataclass, field
from io import TextIOWrapper
from pathlib import Path
from typing import cast

# Nothing truncates an agent description, so every char is both
# always-on context in every session and live routing input.
MAX_DESC_CHARS = 250

# Names exempt from MAX_DESC_CHARS.
# Each needs a reason the budget's own rationale never covered -
# a longer description alone is never one.
#
#   markdown-standards-fixer - carries an ask-the-user-first
#     guard the caller must read BEFORE dispatching. It cannot
#     move to ## Boundaries, which loads only after that
#     decision is made.
#
#   comment-format-fixer - same ask-the-user-first guard, same
#     reason: the file may not be the caller's to hold to
#     these standards, and that must be read before dispatch,
#     not after.
DESC_BUDGET_EXEMPT = frozenset({"markdown-standards-fixer", "comment-format-fixer"})

SHADOWS_HEADING = "## Shadows"
CANONICAL_HEADINGS = (
    "## Objective",
    "## Inputs",
    "## Sources and tools",
    "## Procedure",
    "## Boundaries",
    "## Report format",
)
AGENT_ALONGSIDE_DISALLOWED = (
    "frontmatter allowedSubagents: is declared alongside a disallowedTools: list containing Agent"
    " -- the carve-out can never fire because the guard denies every Agent dispatch"
    " before allowedSubagents is ever consulted"
)

FENCE_LINE = re.compile(r"^[ \t]*(```|~~~)")
FRONTMATTER_DELIMITER = re.compile(r"^---[ \t]*$")
FRONTMATTER_KEY = re.compile(r"^(name|description|model|effort|disallowedTools|allowedSubagents):[ \t]*")
QUOTES_AND_BLANKS = re.compile(r'^[ \t"]+|[ \t"]+\Z')


@dataclass
class AgentFile:
    values: dict = field(default_factory=dict)
    first_description: str | None = None
    body: list = field(default_factory=list)


@dataclass
class Heading:
    name: str
    position: int


def get_lines(text):
    lines = text.split("\n")
    return lines[:-1] if lines[-1] == "" else lines


def record_frontmatter_line(agent, line):
    match = FRONTMATTER_KEY.match(line)
    if not match:
        return
    key = match.group(1)
    value = QUOTES_AND_BLANKS.sub("", line[match.end():])
    agent.values[key] = value
    if key == "description" and agent.first_description is None:
        agent.first_description = value


def parse_agent(text):
    agent = AgentFile()
    lines = get_lines(text)
    is_in_frontmatter = bool(lines) and FRONTMATTER_DELIMITER.match(lines[0]) is not None
    is_in_fence = False
    for line in lines[1:] if is_in_frontmatter else lines:
        if is_in_frontmatter and FRONTMATTER_DELIMITER.match(line):
            is_in_frontmatter = False
        elif is_in_frontmatter:
            record_frontmatter_line(agent, line)
        elif FENCE_LINE.match(line):
            is_in_fence = not is_in_fence
        elif not is_in_fence:
            agent.body.append(line)
    return agent


def get_description_chars(agent):
    """Match the Bash checker by counting each byte except
    UTF-8 continuation bytes.
    """
    if agent.first_description is None:
        return -1
    encoded = agent.first_description.encode("utf-8", "surrogateescape")
    return sum(1 for byte in encoded if not 0x80 <= byte <= 0xBF)


def get_list_items(value):
    return [item.strip(" \t") for item in value.split(",")]


def get_allowed_subagents_reasons(agent):
    if "allowedSubagents" not in agent.values:
        return []
    reasons = []
    if not any(get_list_items(agent.values["allowedSubagents"])):
        reasons.append("frontmatter allowedSubagents: is present but has an empty list")
    if "Agent" in get_list_items(agent.values.get("disallowedTools", "")):
        reasons.append(AGENT_ALONGSIDE_DISALLOWED)
    return reasons


def get_frontmatter_reasons(agent, base):
    name = agent.values.get("name", "")
    reasons = []
    if name != base:
        reasons.append(f'frontmatter name ("{name}") does not match filename ("{base}")')
    if not agent.values.get("description"):
        reasons.append("frontmatter description is missing or empty")
    return reasons + get_allowed_subagents_reasons(agent)


def get_headings(body):
    known = {SHADOWS_HEADING, *CANONICAL_HEADINGS}
    stripped = [line.rstrip(" \t") for line in body]
    return [Heading(line, index) for index, line in enumerate(stripped) if line in known]


def has_content(body, start, end):
    return any(line.strip(" \t") for line in body[start + 1:end])


def get_section_end(headings, index, body):
    return headings[index + 1].position if index + 1 < len(headings) else len(body)


def get_shadow_reasons(body, headings):
    shadow_indexes = [index for index, heading in enumerate(headings) if heading.name == SHADOWS_HEADING]
    if len(shadow_indexes) > 1:
        return ["multiple ## Shadows headings found"]
    index = shadow_indexes[0]
    if has_content(body, headings[index].position, get_section_end(headings, index, body)):
        return []
    return ["## Shadows heading has no content"]


def get_heading_count_reasons(sequence):
    names = [heading.name for heading in sequence]
    reasons = []
    for canonical in CANONICAL_HEADINGS:
        count = names.count(canonical)
        if count == 0:
            reasons.append(f"missing required heading: {canonical}")
        elif count > 1:
            reasons.append(f"duplicate heading: {canonical}")
    return reasons or ["required headings are present but out of canonical order"]


def get_canonical_heading_reasons(body, headings):
    sequence = [heading for heading in headings if heading.name != SHADOWS_HEADING]
    if tuple(heading.name for heading in sequence) != CANONICAL_HEADINGS:
        return get_heading_count_reasons(sequence)
    return [
        f'heading "{heading.name}" has no content beneath it'
        for index, heading in enumerate(sequence)
        if not has_content(body, heading.position, get_section_end(sequence, index, body))
    ]


def get_non_shadow_reasons(agent, base, headings):
    reasons = []
    if "model" not in agent.values:
        reasons.append("frontmatter model: key is missing")

    # Paired with model: on purpose.
    # check-subagent-dispatch-policy.py gates model only, so an
    # undeclared effort silently inherits the tier of whatever
    # session dispatched the agent.
    if "effort" not in agent.values:
        reasons.append("frontmatter effort: key is missing")

    # A shadow file skips this: its description must mirror the
    # built-in it shadows.
    description_chars = get_description_chars(agent)
    if base not in DESC_BUDGET_EXEMPT and description_chars > MAX_DESC_CHARS:
        reasons.append(f"frontmatter description is {description_chars} chars, over the {MAX_DESC_CHARS}-char budget")
    return reasons + get_canonical_heading_reasons(agent.body, headings)


def get_agent_reasons(text, base):
    agent = parse_agent(text)
    headings = get_headings(agent.body)
    is_shadow = any(heading.name == SHADOWS_HEADING for heading in headings)
    body_reasons = get_shadow_reasons(agent.body, headings) if is_shadow else get_non_shadow_reasons(agent, base, headings)
    return get_frontmatter_reasons(agent, base) + body_reasons


def get_agent_paths(directory):
    candidates = sorted(directory.iterdir(), key=lambda path: path.name)
    entries = [path for path in candidates if path.suffix == ".md" and not path.name.startswith(".") and path.is_file()]
    originals = {path.resolve() for path in entries if not path.is_symlink()}
    return [path for path in entries if not path.is_symlink() or path.resolve() not in originals]


def report_directory(directory):
    has_failure = False
    for path in get_agent_paths(directory):
        text = path.read_bytes().decode("utf-8", "surrogateescape")
        reasons = get_agent_reasons(text, path.name[: -len(".md")])
        if reasons:
            has_failure = True
            print(f"== {path.name}")
            print("".join(f"  - {reason}\n" for reason in reasons), end="")
    return 1 if has_failure else 0


def main(args):
    if args == ["--help"]:
        print(__doc__, end="")
        return 0
    if len(args) != 1:
        print("usage: check-agent-contract.py <agents-directory>", file=sys.stderr)
        return 2
    directory = Path(args[0])
    if not directory.is_dir():
        print(f"error: directory not found: {args[0]}", file=sys.stderr)
        return 2
    try:
        return report_directory(directory)
    except OSError as error:
        print(f"error: cannot read agent file: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    cast(TextIOWrapper, sys.stdout).reconfigure(errors="surrogateescape")
    sys.exit(main(sys.argv[1:]))

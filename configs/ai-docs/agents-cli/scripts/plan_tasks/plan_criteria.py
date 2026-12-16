"""plan_criteria.py - read a plan's Task Details acceptance
criteria and a spec's criterion headings.

Usage:
  import sys
  sys.path.insert(0, "<agents-cli>/scripts/plan_tasks")
  import plan_criteria

stdin: none
stdout: none
exit: not a command; imported by check-ac-task-consistency.py,
  check-tac-verification.py and pr_criteria.py
"""

import importlib.util
import re
from pathlib import Path

import criterion_grammar

SCRIPTS_DIR = Path(__file__).resolve().parents[1]

SECTION_HEADING = re.compile(r"^## ")
DETAILS_HEADING = re.compile(r"^## Task Details[ \t]*$")
SUMMARY_TASK = re.compile(r"<summary>Task (\d+)")
AC_FIELD = re.compile(r"\*\*Testable Acceptance criteria\*\*")
AC_TOKEN = criterion_grammar.CRITERION_ID
SPEC_CRITERION = re.compile(r"^### (UTAC-\d+):")

# The criteria field ends at the entry's next field marker or
# its closing tag, never at a blank line: doc-standards'
# bullet-gap rule puts a blank line after every long criteria
# bullet.
FIELD_MARKER = re.compile(r"^\*\*[^*]+\*\*:")
DETAILS_CLOSE = re.compile(r"</details>")

# A criteria bullet declares only the IDs that open it, as one
# ID or a comma list (`- UTAC-4, DTAC-7: ...`).
#
# An ID later in the bullet text ("the premise of UTAC-37") is a
# passing mention. Counting it would let a Test Design row cite
# a criterion the task never declares.
_ID = r"(?:UTAC|DTAC)-\d+"
AC_DECLARATION = re.compile(rf"^\s*[-*]\s+({_ID}(?:\s*,\s*{_ID})*)")

# The fence rule is shared repo-wide, so a heading or
# `<summary>Task N` line quoted as sample markup inside a fence
# is never mistaken for the real thing.
#
# Loaded by path because the hyphenated name blocks an import.
_PARSE_FENCES = SCRIPTS_DIR / "parse-fences.py"
_spec = importlib.util.spec_from_file_location("parse_fences", _PARSE_FENCES)
if _spec is None or _spec.loader is None:
    raise ImportError(f"cannot load {_PARSE_FENCES}: no import spec")
parse_fences = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(parse_fences)
toggle_fence = parse_fences.toggle_fence


def read_unfenced_lines(lines):
    """(line number, text) pairs of every line outside a
    fence."""
    in_fence, fence_char, fence_len = False, "", 0
    unfenced = []
    for number, text in enumerate(lines, start=1):
        was_fenced = in_fence
        in_fence, fence_char, fence_len = toggle_fence(text, in_fence, fence_char, fence_len)
        if not (was_fenced or in_fence):
            unfenced.append((number, text))
    return unfenced


def read_details_section(lines):
    """Yield every unfenced line under `## Task Details`, up to
    the next `## ` heading."""
    in_details = False
    in_fence = False
    fence_char = ""
    fence_len = 0

    for text in lines:
        in_fence, fence_char, fence_len = toggle_fence(
            text, in_fence, fence_char, fence_len
        )
        if not in_fence and SECTION_HEADING.match(text):
            if in_details:
                return
            in_details = bool(DETAILS_HEADING.match(text))
            continue
        if in_details and not in_fence:
            yield text


def read_task_details(lines):
    """Map each `<summary>Task <n>` entry under `## Task
    Details` to the AC tokens its
    `**Testable Acceptance criteria**` field lists.

    Returns the set of task numbers with a Task Details entry,
    and the subset of those mapped to their declared ACs. An
    entry missing from the second dict has no criteria field at
    all, which is a different defect from a field that names no
    AC token.

    The field's tokens sit on the bullet lines below the field
    marker, not on the marker's own line, so this reads every
    line up to the entry's next `**<Name>**:` field marker,
    its `</details>` or next `<summary>` line, or the next `## `
    heading as part of the field - blank lines included - and
    counts only the IDs that open a bullet (see AC_DECLARATION).
    A `<summary>Task N` line shown as sample markup inside a
    fenced block is skipped entirely, the same way a fenced
    real entry never registers as a phantom Task Details
    entry."""
    entries = set()
    declared = {}
    current = None
    in_ac_field = False

    for text in read_details_section(lines):
        summary = SUMMARY_TASK.search(text)
        if summary:
            current = int(summary.group(1))
            entries.add(current)
            in_ac_field = False
            continue

        if current is None:
            continue

        if AC_FIELD.search(text):
            declared.setdefault(current, set())
            in_ac_field = True
            continue

        if not in_ac_field:
            continue

        if FIELD_MARKER.match(text) or DETAILS_CLOSE.search(text):
            in_ac_field = False
            continue

        opening = AC_DECLARATION.match(text)
        if opening:
            declared[current] |= set(AC_TOKEN.findall(opening.group(1)))

    return entries, declared

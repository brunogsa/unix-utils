"""plan_criteria.py - read the acceptance criteria each task of a
plan's Task Breakdown declares, and a spec's criterion headings.

Usage:
  import sys
  sys.path.insert(0, "<agents-cli>/scripts/plan_tasks")
  import plan_criteria

stdin: none
stdout: none
exit: not a command; imported by check-ac-task-consistency.py,
  pr_criteria.py and trace-tac.py
"""

import importlib.util
import re
from pathlib import Path

import criterion_grammar

SCRIPTS_DIR = Path(__file__).resolve().parents[1]

BREAKDOWN_HEADING = re.compile(r"^## Task Breakdown[ \t]*$")
SECTION_END = re.compile(r"^#{1,2} ")
TASK_ENTRY = re.compile(r"^### (\d+)\.")
AC_FIELD = re.compile(r"\*\*Testable Acceptance criteria\*\*")
AC_TOKEN = criterion_grammar.CRITERION_ID
SPEC_CRITERION = re.compile(r"^### (UTAC-\d+):")

# The criteria field ends at the entry's next field marker or
# its next heading, never at a blank line: doc-standards'
# bullet-gap rule puts a blank line after every long criteria
# bullet.
FIELD_MARKER = re.compile(r"^\*\*[^*]+\*\*:")
ENTRY_END = re.compile(r"^(?:#{1,6} |---[ \t]*$)")

# A criteria bullet declares only the ids between "Covers" and
# the word "through" (`- Covers UTAC-4, DTAC-7 and UTAC-9 through
# the 3 tests tagged T2.`), or to the end of the line when it
# has no "through".
AC_DECLARATION = re.compile(r"^\s*[-*]\s+Covers\s+(?P<ids>.*?)(?:\s+through\b.*)?$")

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


def read_breakdown_section(lines):
    """Yield every unfenced line under `## Task Breakdown`, up to
    the next `# ` or `## ` heading."""
    in_breakdown = False
    for _, text in read_unfenced_lines(lines):
        if SECTION_END.match(text):
            if in_breakdown:
                return
            in_breakdown = bool(BREAKDOWN_HEADING.match(text))
            continue
        if in_breakdown:
            yield text


def read_task_details(lines):
    """Map each `### <n>.` entry under `## Task Breakdown` to the
    criterion ids its `**Testable Acceptance criteria**` field
    declares.

    Returns the set of task numbers with a Task Breakdown entry,
    and the subset of those mapped to their declared criteria. An
    entry missing from the second dict has no criteria field at
    all, which is a different defect from a field that names no
    criterion id.

    The field's ids sit on the bullet lines below the field
    marker, so this reads every line up to the entry's next
    `**<Name>**:` marker, heading or `---` divider - blank lines
    included - and counts only the ids a `Covers` bullet names
    before its "through". A heading inside a fenced block is
    skipped."""
    entries = set()
    declared = {}
    current = None
    in_ac_field = False

    for text in read_breakdown_section(lines):
        entry = TASK_ENTRY.match(text)
        if entry:
            current = int(entry.group(1))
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

        if FIELD_MARKER.match(text) or ENTRY_END.match(text):
            in_ac_field = False
            continue

        covers = AC_DECLARATION.match(text)
        if covers:
            declared[current] |= set(AC_TOKEN.findall(covers.group("ids")))

    return entries, declared

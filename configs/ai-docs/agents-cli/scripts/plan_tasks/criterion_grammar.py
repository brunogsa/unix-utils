"""criterion_grammar.py - read spec and plan criterion entries.

One entry starts with a `### UTAC-<n>:` (user) or
`### DTAC-<n>:` (delivery) heading followed by:
  - a collapsed Given/When/Then scenario with bullets like
    `- **Given** ...`
  - an `**Automated tests**` tree: a test file per top-level
    bullet and each test title a sub-bullet ending in a task
    tag like `// T4`
  - a `**Proofs**` tree: one top-level bullet per leaf, naming
    "(step N of 7)", an optional `after deploy` marker right
    after it, then a colon and the why. A leaf starting with
    "Review check" holds named questions and an `**Answer**`
    slot as sub-bullets.

A legacy acceptance-criterion heading has kind "legacy"
instead of "user". Code fences are skipped.

Usage:
  import sys
  sys.path.insert(0, "<agents-cli>/scripts/plan_tasks")
  import criterion_grammar

stdin: none
stdout: none
exit: not a command; imported by the spec and plan checkers
"""

import re
from dataclasses import dataclass, field
from pathlib import Path

LEGACY_PREFIX_SPLIT_FOR_ID_SWEEP = "A" + "C"
RENAME_SCRIPT = Path(__file__).resolve().parents[1] / "rename-criterion-ids.py"

UTAC_ID = re.compile(r"\bUTAC-(\d+)\b")
DTAC_ID = re.compile(r"\bDTAC-(\d+)\b")
CRITERION_ID = re.compile(r"\b(?:UTAC|DTAC)-\d+\b")
LEGACY_ID = re.compile(rf"\b{LEGACY_PREFIX_SPLIT_FOR_ID_SWEEP}-(\d+)\b")

CRITERION_HEADING = re.compile(
    rf"^### (?P<id>(?P<prefix>UTAC|DTAC|{LEGACY_PREFIX_SPLIT_FOR_ID_SWEEP})-(?P<number>\d+)):[ \t]*(?P<title>.*?)[ \t]*$"
)
KIND_BY_PREFIX = {"UTAC": "user", "DTAC": "delivery", LEGACY_PREFIX_SPLIT_FOR_ID_SWEEP: "legacy"}

ENTRY_PARTS = ("title", "scenario", "automated_tests", "proofs")

SECTION_HEADING = re.compile(r"^## (?P<name>.*?)[ \t]*$")
ANY_HEADING = re.compile(r"^#{1,6} ")
FENCE = re.compile(r"^[ \t]*(```|~~~)")
TESTS_MARKER = "<summary>Automated tests</summary>"
PROOFS_MARKER = "<summary>Proofs</summary>"
SECTION_MODES = {
    "<summary>Scenario in Gherkin</summary>": "scenario",
    "<summary>Scenario</summary>": "scenario",
    TESTS_MARKER: "tests",
    "**Automated tests**": "tests",
    PROOFS_MARKER: "proofs",
    "**Proofs**": "proofs",
}
SCENARIO_LINE = re.compile(r"^- \*\*(?P<word>Given|When|Then|And)\*\*[ \t]*(?P<text>.*?)[ \t]*$")
TEST_FILE_LEAF = re.compile(r"^- `(?P<file>[^`]+)`[ \t]*$")
TEST_TITLE_LEAF = re.compile(
    r'^[ \t]+- `it(?:\.each\(.*?\))?\("(?P<title>.*)"\);?(?:[ \t]*// (?P<tag>T\d+))?`[ \t]*$'
)
TOP_BULLET = re.compile(r"^- (?P<text>.*?)[ \t]*$")
SUB_BULLET = re.compile(r"^[ \t]+- (?P<text>.*?)[ \t]*$")
PROOF_STEP = re.compile(r"\(step (?P<step>\d+) of 7\)")
AFTER_DEPLOY_MARKER = re.compile(r"^[ \t,]*after[ -]deploy\b", re.IGNORECASE)
ANSWER_SLOT = "**Answer**"
REVIEW_CHECK_PREFIX = "Review check"


@dataclass
class Scenario:
    given: list = field(default_factory=list)
    when: list = field(default_factory=list)
    then: list = field(default_factory=list)


@dataclass
class PlannedTest:
    file: str
    title: str
    task_tag: object


@dataclass
class ProofLeaf:
    text: str
    step: object
    why: str
    after_deploy: bool
    review_check: bool
    questions: list = field(default_factory=list)
    answer_slot: object = None


@dataclass
class Entry:
    kind: str
    id: str
    number: int
    title: str
    line: int
    scenario: Scenario = field(default_factory=Scenario)
    tests: list = field(default_factory=list)
    proofs: list = field(default_factory=list)


def read_entries(text, section=None):
    """Return every criterion entry in document order.

    With `section`, only the `## <section>` section is read.
    """
    entries = []
    reader = None
    for line_number, line in _unfenced_lines(text, section):
        heading = CRITERION_HEADING.match(line)
        if heading:
            reader = _EntryReader(heading, line_number)
            entries.append(reader.entry)
        elif ANY_HEADING.match(line):
            reader = None
        elif reader:
            reader.read_line(line)
    return entries


def legacy_failure(path, line_number, what):
    """Name the rename command in the failure for `what`.

    The failure locates a legacy criterion "id" or "heading"
    at `path:line_number`.
    """
    return (
        f"{path}:{line_number}: legacy acceptance-criterion {what} - "
        f"rename it with: {RENAME_SCRIPT} --write {path}"
    )


def read_legacy_failures(path, text):
    """Report each legacy criterion heading in `text`."""
    return [
        legacy_failure(path, entry.line, "heading")
        for entry in read_entries(text)
        if entry.kind == "legacy"
    ]


def entry_shape(entry):
    """Name the parts the entry holds in ENTRY_PARTS order."""
    held = {
        "title": bool(entry.title),
        "scenario": bool(entry.scenario.given or entry.scenario.when or entry.scenario.then),
        "automated_tests": bool(entry.tests),
        "proofs": bool(entry.proofs),
    }
    return tuple(part for part in ENTRY_PARTS if held[part])


def _unfenced_lines(text, section):
    in_fence = False
    in_section = section is None
    for line_number, line in enumerate(text.split("\n"), start=1):
        if FENCE.match(line):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        section_heading = SECTION_HEADING.match(line)
        if section is not None and section_heading:
            in_section = section_heading.group("name") == section
        if in_section or section_heading:
            yield line_number, line


class _EntryReader:
    def __init__(self, heading, line_number):
        self.entry = Entry(
            kind=KIND_BY_PREFIX[heading.group("prefix")],
            id=heading.group("id"),
            number=int(heading.group("number")),
            title=heading.group("title"),
            line=line_number,
        )
        self.mode = "scenario"
        self.scenario_words = None
        self.test_file = None

    def read_line(self, line):
        stripped = line.strip()
        if stripped in SECTION_MODES:
            self.mode = SECTION_MODES[stripped]
        elif stripped == "</details>":
            self.mode = None
        elif self.mode == "scenario":
            self._read_scenario_line(line)
        elif self.mode == "tests":
            self._read_test_line(line)
        elif self.mode == "proofs":
            self._read_proof_line(line)

    def _read_scenario_line(self, line):
        match = SCENARIO_LINE.match(line)
        if not match:
            return
        word = match.group("word")
        if word != "And":
            self.scenario_words = getattr(self.entry.scenario, word.lower())
        if self.scenario_words is not None:
            self.scenario_words.append(match.group("text"))

    def _read_test_line(self, line):
        file_match = TEST_FILE_LEAF.match(line)
        if file_match:
            self.test_file = file_match.group("file")
            return
        title_match = TEST_TITLE_LEAF.match(line)
        if title_match and self.test_file:
            self.entry.tests.append(
                PlannedTest(self.test_file, title_match.group("title"), title_match.group("tag"))
            )

    def _read_proof_line(self, line):
        top = TOP_BULLET.match(line)
        if top:
            self.entry.proofs.append(_read_proof_leaf(top.group("text")))
            return
        sub = SUB_BULLET.match(line)
        if sub and self.entry.proofs:
            _add_review_line(self.entry.proofs[-1], sub.group("text"))


def _read_proof_leaf(text):
    step_match = PROOF_STEP.search(text)
    if step_match:
        step = int(step_match.group("step"))
        rest = text[step_match.end():]
    else:
        step = None
        rest = text.partition(":")[2]
    marker = AFTER_DEPLOY_MARKER.match(rest)
    if marker:
        rest = rest[marker.end():]
    return ProofLeaf(
        text=text,
        step=step,
        why=rest.lstrip(" \t:").strip(),
        after_deploy=bool(marker),
        review_check=text.startswith(REVIEW_CHECK_PREFIX),
    )


def _add_review_line(leaf, text):
    if text.startswith(ANSWER_SLOT):
        leaf.answer_slot = text
    else:
        leaf.questions.append(text)

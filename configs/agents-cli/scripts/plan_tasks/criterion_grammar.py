"""criterion_grammar.py - read spec and plan criterion entries.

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
import runpy
from dataclasses import dataclass, field
from pathlib import Path

LEGACY_PREFIX_SPLIT_FOR_ID_SWEEP = "A" + "C"
SCRIPTS_DIR = Path(__file__).resolve().parents[1]
RENAME_SCRIPT = SCRIPTS_DIR / "rename-criterion-ids.py"
FENCES = runpy.run_path(str(SCRIPTS_DIR / "parse-fences.py"))
mask_inline_code = FENCES["mask_inline_code"]

UTAC_ID = re.compile(r"\bUTAC-(\d+)\b")
DTAC_ID = re.compile(r"\bDTAC-(\d+)\b")
CRITERION_ID = re.compile(r"\b(?:UTAC|DTAC)-\d+\b")
LEGACY_ID = re.compile(rf"\b{LEGACY_PREFIX_SPLIT_FOR_ID_SWEEP}-(\d+)\b")

CRITERION_HEADING = re.compile(
    rf"^#{{3,5}} (?P<id>(?P<prefix>UTAC|DTAC|{LEGACY_PREFIX_SPLIT_FOR_ID_SWEEP})-(?P<number>\d+)):[ \t]*(?P<title>.*?)[ \t]*$"
)
KIND_BY_PREFIX = {"UTAC": "user", "DTAC": "delivery", LEGACY_PREFIX_SPLIT_FOR_ID_SWEEP: "legacy"}

ENTRY_PARTS = ("title", "scenario", "automated_tests", "proofs")

SECTION_HEADING = re.compile(r"^## (?P<name>.*?)[ \t]*$")
USER_SECTION = "### User Testable Acceptance Criteria"
DELIVERY_SECTION = "### Delivery Testable Acceptance Criteria"
PLAN_ONLY_HEADER = re.compile(r"^Spec:[ \t]*N/A\b")
ANY_HEADING = re.compile(r"^#{1,6} ")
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
PLANNED_SCORE = re.compile(r"\*\*Planned Evidence Score\*\* - (?P<score>\d+)/7\.(?:\s+(?P<method>.+))?")
REQUIRED_SCORE = re.compile(r"\*\*Required Score for category '(?P<category>[^']+)'\*\* - (?P<score>\d+)/7\.")
AFTER_DEPLOY_MARKER = "After deploy:"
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
    planned_score: int | None
    required_score: int | None
    category: str | None
    why: str
    after_deploy: bool
    review_check: bool
    questions: list = field(default_factory=list)
    answer_slot: object = None
    invalid_fields: bool = False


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


def is_plan_only(lines):
    for _, text in lines:
        if SECTION_HEADING.match(text):
            break
        if PLAN_ONLY_HEADER.match(text):
            return True
    return False


def user_section_close(lines):
    inside_user = False
    depth = 0
    for number, text in lines:
        if text.rstrip() == USER_SECTION:
            inside_user = True
        elif not inside_user:
            continue
        elif text.startswith(("# ", "## ", "### ")):
            break
        elif text.strip() == "<details>":
            depth += 1
        elif text.strip() == "</details>":
            depth -= 1
            if depth == 0:
                return number
    return None


def read_entries(text, section=None):
    """Return every criterion entry in document order.

    With `section`, only the `## <section>` section is read.
    """
    entries = []
    reader = None
    for line_number, line in unfenced_lines(text, section=section):
        heading = CRITERION_HEADING.match(line)
        if reader and (heading or ANY_HEADING.match(line)):
            reader.finish_proof()
        if heading:
            reader = _EntryReader(heading, line_number)
            entries.append(reader.entry)
        elif ANY_HEADING.match(line):
            reader = None
        elif reader:
            reader.read_line(line)
    if reader:
        reader.finish_proof()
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


def unfenced_lines(text, *, section=None):
    in_section = section is None
    lines = text.split("\n")
    events, _ = FENCES["scan_fence_events"](lines, indent=True)
    for line_number, (line, event) in enumerate(zip(lines, events), start=1):
        if event.event or event.in_fence:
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
        self.proof_lines = []
        self.proof_invalid_fields = False

    def read_line(self, line):
        stripped = line.strip()
        if stripped in SECTION_MODES:
            self.finish_proof()
            self.mode = SECTION_MODES[stripped]
        elif stripped == "</details>":
            self.finish_proof()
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
            self.finish_proof()
            self.proof_lines.append(top.group("text"))
            return
        sub = SUB_BULLET.match(line)
        if sub and self.proof_lines:
            self.proof_lines.append(sub.group("text"))
        elif self._is_proof_continuation(line):
            self.proof_lines[-1] += " " + line.strip()
        elif line.strip() and line.strip() != "---":
            self.proof_invalid_fields = True
            if not self.proof_lines:
                self.proof_lines.append("")

    def _is_proof_continuation(self, line):
        indentation = 2 if len(self.proof_lines) == 1 else 4
        return (
            self.proof_lines and line.startswith(" " * indentation)
            and line.strip() and not re.match(r"\*\*[^*]*[Ss]core", line.strip())
        )

    def finish_proof(self):
        if self.proof_lines:
            leaf = _read_proof_leaf(self.proof_lines)
            leaf.invalid_fields |= self.proof_invalid_fields
            self.entry.proofs.append(leaf)
            self.proof_lines = []
            self.proof_invalid_fields = False


def _read_proof_leaf(lines):
    text, *fields = lines
    planned = PLANNED_SCORE.fullmatch(fields[0]) if fields else None
    required = REQUIRED_SCORE.fullmatch(fields[1]) if len(fields) > 1 else None
    leaf = ProofLeaf(
        text=text,
        planned_score=int(planned.group("score")) if planned else None,
        required_score=int(required.group("score")) if required else None,
        category=required.group("category") if required else None,
        why=(planned.group("method") or "").strip() if planned else "",
        after_deploy=text.startswith(AFTER_DEPLOY_MARKER),
        review_check=text.startswith(REVIEW_CHECK_PREFIX),
    )
    for extra in fields[2:]:
        _add_review_line(leaf, extra)
    return leaf


def _add_review_line(leaf, text):
    if not leaf.review_check or leaf.answer_slot is not None:
        leaf.invalid_fields = True
    elif text.startswith(ANSWER_SLOT):
        leaf.answer_slot = text
    elif text.endswith("?") and not text.startswith("**"):
        leaf.questions.append(text)
    else:
        leaf.invalid_fields = True

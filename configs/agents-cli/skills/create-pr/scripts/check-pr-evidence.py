#!/usr/bin/env python3
import io
import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path


EVIDENCE_SECTION_CHECKER = Path(__file__).resolve().parents[3] / "scripts" / "check-proof-section.py"

RISK_LABELS = {
    "Low": ("Low", "Baixo"),
    "Medium": ("Medium", "Médio"),
    "High": ("High", "Alto"),
    "Unknown": ("Unknown", "Não avaliado"),
}
SHARED_SECTION_LINES = ("## Evidências", "### Nível de risco")
FINISHED_CONCLUSIONS = ("success", "failure")

ANCHOR = re.compile(r'<a id="scenario-([0-9]+)"></a>')
LINK = re.compile(r"#scenario-([0-9]+)")
DATE = re.compile(r"20[0-9][0-9]-[0-9][0-9]-[0-9][0-9]")
FENCE = re.compile(r"[ \t]*\x60\x60\x60")
IMAGE = re.compile(r"!\[[^\]]*\]\([^)]*\)")
BLANK = re.compile(r"[ \t]*")
DETAILS_LINE = re.compile(r"[ \t]*<details")
DETAILS_CLOSE_LINE = re.compile(r"[ \t]*</details>")
COLLAPSED_DETAILS_LINE = re.compile(r"[ \t]*<details>[ \t]*")
DETAILS_OPEN_TAG = re.compile(r"<details[ \t>]")
DETAILS_OPEN_ATTRIBUTE = re.compile(r"<details[ \t]+open")
RISK_SUMMARY = re.compile(r"<summary>Risk: .*</summary>")
SCENARIO_SUMMARY = re.compile(r"<summary>Scenario [0-9]+ - .*</summary>")
OUTPUT_SUMMARY = re.compile(r"<summary>.* output</summary>")
COMMIT_LINE = re.compile(r"Commit: \x60[0-9a-f]+\x60")
EXECUTION_SHA = re.compile(r"[0-9a-f]{40}")
LAST_FIELD = re.compile(r"[ \t]+[^ \t]+[ \t]*$")
FIELD_SEPARATOR = re.compile(r"[ \t]+")

COMMIT_SHA_START = len("Commit: \x60")
SHA_LENGTH = 40


USAGE = """check-pr-evidence - Check that every manual-evidence
scenario in a PR body pastes an artifact rather than a
claim about one, and that any option asked for finds its
structure in the Evidences section.

A narrated scenario ("ran four collection shapes against
the ERP and read back each response") asserts an outcome
no reviewer can check. A pasted request/response, log
tail or screenshot can be checked; this is that gate.

Why the base scenario check keys off the anchors, not the
section heading: this skill writes PR bodies in the team's
primary language, so `## Evidences` is often
`## Evidências`.

The option checks do read the Evidences section, matching
its heading by the `## Evid` prefix.

The `<a id="scenario-N"></a>` anchor is mandated verbatim
by references/pr-template.md, and is the same in every
language.

Usage:
  check-pr-evidence.py [options] <file>

  <file>  Markdown file to check, e.g.
          pr_<slug>_pr<N>.ideal.md.

Each option adds checks that exit 3 on a miss.

  --risk <Low|Medium|High|Unknown>
      A collapsed `<details>` whose summary reads
      `Risk: <tier>`, in the English or PT-BR label of
      the assessment. Use Unknown when the assessment fails.

      Its body gives a reason.

  --evidence-file <path>
      Every fenced block of that proof_<slug>.md is
      pasted verbatim inside a collapsed `<details>`
      under the Evidences heading.

  --flow-order <flow,flow,...>
      Highest-risk flow first. Scenario summaries read
      `Scenario N - <flow>: <check>`.

      Entries of one flow sit together, flows follow
      this order, and no check repeats.

      A text line, the automated-coverage line, comes
      before the first scenario.

  --ci-badges <path>
      One `<checker> <conclusion> <execution SHA>` line per CI badge.
      Legacy rows without a SHA match unstamped output only.

      A checker whose badge finished (`success` or
      `failure`) has no `<details>` under Evidences
      whose summary reads `<checker> output` at that SHA.

      Any other conclusion keeps the pasted output.

Checks, in order:
- A fenced non-mermaid block, or an image, per scenario.
- An anchor for every `#scenario-N` link in the file.
- A 20NN-NN-NN date per scenario - warn, never fail.

The date only warns because the rules require a timestamp
but leave its form free, so failing on it would flag a
real timestamp the regex happens not to match.

Output: a verdict line, then one line per scenario - on a
pass too, since a passing total says nothing about which
scenarios were checked.

Exit codes:

- 0, every scenario carries a dated artifact.
- 1, bad usage / file not found (message on stderr).

- 2, every artifact present, one or more dates missing.
- 3, a scenario has no artifact, a link dangles, or an
  option's structure check failed (BAD STRUCTURE).

Examples:
  check-pr-evidence.py pr_<slug>_pr<N>.ideal.md"""


class HelpRequested(Exception):
    pass


class UsageError(Exception):
    pass


@dataclass
class Options:
    risk: str = ""
    evidence_file: str = ""
    flow_order: str = ""
    ci_badges: str = ""
    file: str = ""


VALUE_OPTIONS = {
    "--risk": ("risk", "--risk needs a tier"),
    "--evidence-file": ("evidence_file", "--evidence-file needs a path"),
    "--flow-order": ("flow_order", "--flow-order needs a comma-separated flow list"),
    "--ci-badges": ("ci_badges", "--ci-badges needs a path"),
}


def parse_options(args):
    options = Options()
    index = 0
    while index < len(args):
        argument = args[index]
        if argument in ("-h", "--help"):
            raise HelpRequested
        if argument not in VALUE_OPTIONS:
            options.file = argument
            index += 1
            continue
        field, missing_value = VALUE_OPTIONS[argument]
        if index + 1 >= len(args):
            raise UsageError(missing_value)
        setattr(options, field, args[index + 1])
        index += 2
    return options


def validate(options):
    if options.evidence_file and not Path(options.evidence_file).is_file():
        raise UsageError(f"evidence file not found: {options.evidence_file}")
    if options.ci_badges and not Path(options.ci_badges).is_file():
        raise UsageError(f"CI badges file not found: {options.ci_badges}")
    if options.risk and options.risk not in RISK_LABELS:
        raise UsageError(f"--risk takes Low, Medium, High or Unknown, got: {options.risk}")
    if not options.file:
        raise UsageError("missing <file> argument")


def decode(data):
    return data.decode("utf-8", "surrogateescape")


def read_lines(path):
    lines = decode(Path(path).read_bytes()).split("\n")
    if lines[-1] == "":
        lines.pop()
    return lines


def is_blank(line):
    return BLANK.fullmatch(line) is not None


def feed_all(scan, lines):
    for line in lines:
        scan.feed(line)
    return scan


def text_between(line, prefix_pattern, suffix_pattern):
    """The text after the last match of prefix_pattern, cut at
    the first match of suffix_pattern after it."""
    after_prefix = re.sub(".*" + prefix_pattern, "", line, count=1)
    return re.sub(suffix_pattern + ".*", "", after_prefix, count=1)


def section_starts(line):
    """None on a line that opens no `## ` section, else whether
    that section is Evidences, matched by its `## Evid` prefix
    in any language."""
    if not line.startswith("## "):
        return None
    return line.startswith("## Evid")


@dataclass
class Scenario:
    has_artifact: bool = False
    is_dated: bool = False


class ScenarioScan:
    """One Scenario per `<a id="scenario-N"></a>` anchor, in the
    order the anchors first appear, plus every `#scenario-N`
    link in the file."""

    def __init__(self):
        self.scenarios = {}
        self.linked = set()
        self.open_block: Scenario | None = None
        self.in_fence = False

    def feed(self, line):
        self.linked.update(int(number) for number in LINK.findall(line))
        anchor = ANCHOR.search(line)
        if anchor:
            self.open_block = self.scenarios.setdefault(int(anchor.group(1)), Scenario())
            self.in_fence = False
        elif self.open_block is not None:
            self.feed_block_line(self.open_block, line)

    def feed_block_line(self, scenario, line):
        # A log tail's timestamp dates the block as well as a
        # prose one.
        if DATE.search(line):
            scenario.is_dated = True
        if FENCE.match(line):
            if not self.in_fence and "mermaid" not in line.lower():
                scenario.has_artifact = True
            self.in_fence = not self.in_fence
            return
        if self.in_fence:
            return
        if IMAGE.search(line):
            scenario.has_artifact = True
        if DETAILS_CLOSE_LINE.match(line):
            self.open_block = None

    def dangling_links(self):
        return sorted(self.linked - self.scenarios.keys())


class RiskSectionScan:
    def __init__(self, tier):
        self.tier = tier
        self.in_evidences = False
        self.lines_in_evidences = 0
        self.is_found = False
        self.is_first = False
        self.is_collapsed = False
        self.in_risk = False
        self.has_reason = False
        self.shown = ""
        self.previous = ""

    def feed(self, line):
        starts_evidences = section_starts(line)
        if starts_evidences is not None:
            self.in_evidences = starts_evidences
            self.lines_in_evidences = 0
        if RISK_SUMMARY.search(line):
            self.open_risk_block(line)
            return
        if self.in_risk:
            self.read_risk_line(line)
        if is_blank(line):
            return
        self.previous = line
        if self.in_evidences and starts_evidences is None:
            self.lines_in_evidences += 1

    def open_risk_block(self, line):
        self.is_found = True

        # Its <details> line is the only non-blank line before
        # the summary.
        self.is_first = self.in_evidences and self.lines_in_evidences <= 1
        self.shown = text_between(line, "<summary>Risk: ", "</summary>")
        self.is_collapsed = COLLAPSED_DETAILS_LINE.fullmatch(self.previous) is not None
        self.in_risk = True

    def read_risk_line(self, line):
        if DETAILS_CLOSE_LINE.match(line):
            self.in_risk = False
        elif not is_blank(line):
            self.has_reason = True

    def failures(self):
        if not self.is_found:
            return [f'NO RISK SECTION - no collapsed <details> with a "Risk: {self.tier}" summary']
        checks = (
            (self.is_first, "RISK SECTION NOT FIRST - the risk block must open ## Evidences"),
            (self.is_collapsed, "RISK SECTION EXPANDED - its <details> must start collapsed"),
            (
                self.shown in RISK_LABELS[self.tier],
                f'RISK TIER MISMATCH - the summary shows "{self.shown}", the stored tier is {self.tier}',
            ),
            (self.has_reason, "RISK SECTION WITHOUT A REASON - nothing between its summary and </details>"),
        )
        return [message for holds, message in checks if not holds]


def risk_failures(path, lines, tier):
    """A PT-BR body built from the shared evidence section is
    judged by that section's own checker; any other body by the
    collapsed Risk block."""
    if all(heading in lines for heading in SHARED_SECTION_LINES):
        result = subprocess.run(
            [sys.executable, str(EVIDENCE_SECTION_CHECKER), "--risk", tier, path],
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
        )
        return [decode(result.stdout).rstrip("\n")]
    return feed_all(RiskSectionScan(tier), lines).failures()


def fenced_runs(lines):
    """The content of every closed, non-mermaid fenced block. A
    blank line is dropped while the block is still empty, as the
    Bash checker did."""
    runs = []
    current = None
    is_diagram = False
    for line in lines:
        if FENCE.match(line):
            if current is None:
                current = ""
                is_diagram = "mermaid" in line.lower()
            elif is_diagram:
                current = None
            else:
                runs.append(current)
                current = None
        elif current is not None and not is_diagram:
            current = line if current == "" else f"{current}\n{line}"
    return runs


class CollapsedEvidenceScan:
    """Text counts as collapsed only inside a <details> that has
    no `open` and sits in no open one, under an Evidences
    heading."""

    def __init__(self):
        self.in_evidences = False
        self.depth = 0
        self.expanded_depth = 0
        self.collapsed = []

    def feed(self, line):
        starts_evidences = section_starts(line)
        if starts_evidences is not None:
            self.in_evidences = starts_evidences
        if not self.in_evidences:
            return
        opens = len(DETAILS_OPEN_TAG.findall(line))
        if opens:
            self.depth += opens
            if self.expanded_depth == 0 and DETAILS_OPEN_ATTRIBUTE.search(line):
                self.expanded_depth = self.depth
        elif self.depth > 0 and self.expanded_depth == 0:
            self.collapsed.append(f"{line}\n")
        closes = line.count("</details>")
        if closes:
            if 0 < self.expanded_depth and self.depth <= self.expanded_depth:
                self.expanded_depth = 0
            self.depth -= closes


def evidence_copy_failures(evidence_lines, body_lines):
    runs = fenced_runs(evidence_lines)
    if not runs:
        return ["EVIDENCE FILE HOLDS NO FENCED RUN - nothing to copy"]
    collapsed = "\n" + "".join(feed_all(CollapsedEvidenceScan(), body_lines).collapsed)
    return [
        f"EVIDENCE RUN {number} NOT PASTED VERBATIM - its output is not inside a collapsed <details> under Evidences"
        for number, run in enumerate(runs, 1)
        if f"\n{run}\n" not in collapsed
    ]


class FlowOrderScan:
    """Scenario summaries read `Scenario N - <flow>: <check>`.
    The coverage line is any text outside a <details> and before
    the first anchor."""

    def __init__(self, flow_order):
        self.rank = {flow: index for index, flow in enumerate(flow_order.split(","), 1)}
        self.in_evidences = False
        self.depth = 0
        self.has_coverage_line = False
        self.is_scenario_seen = False
        self.shown_checks = set()
        self.finished_flows = set()
        self.previous_flow = ""
        self.previous_rank = 0
        self.failures = []

    def feed(self, line):
        starts_evidences = section_starts(line)
        if starts_evidences is not None:
            self.in_evidences = starts_evidences
        if DETAILS_LINE.match(line):
            self.depth += 1
        elif DETAILS_CLOSE_LINE.match(line):
            self.depth -= 1
        elif ANCHOR.search(line):
            self.see_scenario()
        else:
            self.read_line(line)

    def see_scenario(self):
        if not self.has_coverage_line and not self.is_scenario_seen:
            self.failures.append(
                "SCENARIO BEFORE THE AUTOMATED-COVERAGE LINE - the counted-tests line must come first"
            )
        self.is_scenario_seen = True

    def read_line(self, line):
        if self.in_evidences and self.is_coverage_line(line):
            self.has_coverage_line = True
        if SCENARIO_SUMMARY.search(line):
            self.read_scenario_title(text_between(line, "<summary>Scenario [0-9]+ - ", "</summary>"))

    def is_coverage_line(self, line):
        if line == "### Testes automatizados" or "<summary>Testes automatizados</summary>" in line:
            return True
        is_text = not is_blank(line) and not line.startswith("#")
        return self.depth == 0 and is_text and not self.is_scenario_seen

    def read_scenario_title(self, title):
        flow, separator, check = title.partition(": ")
        if not separator:
            flow, check = "", title
        if check in self.shown_checks:
            self.failures.append(f'CHECK SHOWN TWICE - "{check}"')
        self.shown_checks.add(check)
        if flow not in self.rank:
            self.failures.append(f'FLOW NOT IN THE ORDER GIVEN - "{flow}"')
        elif flow != self.previous_flow:
            self.enter_flow(flow)

    def enter_flow(self, flow):
        if flow in self.finished_flows:
            self.failures.append(f'FLOW SCATTERED - "{flow}" entries are split by another flow')
        if self.previous_flow != "":
            self.finished_flows.add(self.previous_flow)
        if self.rank[flow] < self.previous_rank:
            self.failures.append(
                f'FLOW OUT OF ORDER - "{flow}" is riskier than "{self.previous_flow}" and must come first'
            )
        self.previous_flow = flow
        self.previous_rank = self.rank[flow]


def finished_badges(lines):
    """(checker, execution SHA) per badge that finished; a
    legacy row without a SHA keys on an empty SHA."""
    finished = set()
    for line in lines:
        fields = [field for field in FIELD_SEPARATOR.split(line) if field]
        if not fields:
            continue
        name = line
        badge_sha = ""
        if len(fields) >= 3 and EXECUTION_SHA.fullmatch(fields[-1]):
            badge_sha = fields.pop()
            name = LAST_FIELD.sub("", name, count=1)
        name = LAST_FIELD.sub("", name, count=1)
        if fields[-1] in FINISHED_CONCLUSIONS:
            finished.add((name, badge_sha))
    return finished


class PastedOutputScan:
    """Only a finished badge at the execution SHA replaces
    pasted output."""

    def __init__(self, finished):
        self.finished = finished
        self.in_fence = False
        self.in_evidences = False
        self.checker = ""
        self.execution_sha = ""
        self.failures = []

    def feed(self, line):
        if FENCE.match(line):
            self.in_fence = not self.in_fence
            return
        if self.in_fence:
            return
        starts_evidences = section_starts(line)
        if starts_evidences is not None:
            self.in_evidences = starts_evidences
        if self.in_evidences and OUTPUT_SUMMARY.search(line):
            self.checker = text_between(line, "<summary>", " output</summary>")
        elif self.checker:
            self.read_output_line(line)

    def read_output_line(self, line):
        if COMMIT_LINE.match(line):
            self.execution_sha = line[COMMIT_SHA_START:COMMIT_SHA_START + SHA_LENGTH]
        if not DETAILS_CLOSE_LINE.match(line):
            return
        if (self.checker, self.execution_sha) in self.finished:
            self.failures.append(
                f"PASTED OUTPUT KEPT AFTER CI BADGE - drop the {self.checker} output, the badge is its evidence"
            )
        self.checker = ""
        self.execution_sha = ""


def structure_failures(options, lines):
    """One text chunk per option check that found a broken
    rule."""
    chunks = []
    if options.risk:
        chunks += risk_failures(options.file, lines, options.risk)
    if options.evidence_file:
        chunks += evidence_copy_failures(read_lines(options.evidence_file), lines)
    if options.flow_order:
        chunks += feed_all(FlowOrderScan(options.flow_order), lines).failures
    if options.ci_badges:
        badges = finished_badges(read_lines(options.ci_badges))
        chunks += feed_all(PastedOutputScan(badges), lines).failures
    return [chunk for chunk in chunks if chunk]


def scenario_verdict(scenario):
    if not scenario.has_artifact:
        return "NO ARTIFACT - prose or a mermaid diagram only, nothing pasted"
    if not scenario.is_dated:
        return "no 20NN-NN-NN date in the block"
    return "artifact pasted, block dated"


def breakdown(scan):
    lines = [f"  scenario {number}  {scenario_verdict(scenario)}" for number, scenario in scan.scenarios.items()]
    lines += [
        f'  scenario {number}  DANGLING LINK - no <a id="scenario-{number}"></a> anchor'
        for number in scan.dangling_links()
    ]
    return lines


def verdict(scan, failures):
    """The verdict lines and exit code, worst finding first."""
    scenarios = scan.scenarios.values()
    count = len(scenarios)
    noun = "manual scenario" if count == 1 else "manual scenarios"
    missing_artifact = sum(not scenario.has_artifact for scenario in scenarios)
    missing_date = sum(not scenario.is_dated for scenario in scenarios)
    dangling_count = len(scan.dangling_links())
    if failures:
        failure_lines = [f"  {line}" for chunk in failures for line in chunk.split("\n")]
        return ["BAD STRUCTURE: the description breaks a rule the options asked for.", *failure_lines], 3
    if missing_artifact or dangling_count:
        header = f"MISSING EVIDENCE: {missing_artifact} of {count} {noun} with no pasted artifact, {dangling_count} dangling link(s)."
        return [header], 3
    if missing_date:
        return [f"UNDATED: every artifact pasted, {missing_date} with no date - {count} {noun} checked."], 2
    if count == 0:
        return ["OK: no manual scenarios - this body claims only automated coverage."], 0
    return [f"OK: a dated artifact pasted in every one - {count} {noun} checked."], 0


def check(options):
    lines = read_lines(options.file)
    scan = feed_all(ScenarioScan(), lines)
    header, code = verdict(scan, structure_failures(options, lines))
    is_bare_pass = code == 0 and not scan.scenarios
    print("\n".join(header if is_bare_pass else [*header, *breakdown(scan)]))
    return code


def main(args):
    for stream in (sys.stdout, sys.stderr):
        if isinstance(stream, io.TextIOWrapper):
            stream.reconfigure(encoding="utf-8", errors="surrogateescape")
    try:
        options = parse_options(args)
        validate(options)
    except HelpRequested:
        print(USAGE)
        return 0
    except UsageError as error:
        print(f"error: {error}", file=sys.stderr)
        print(USAGE, file=sys.stderr)
        return 1
    if not Path(options.file).is_file():
        print(f"error: file not found: {options.file}", file=sys.stderr)
        return 1
    try:
        return check(options)
    except OSError as error:
        print(f"error: cannot read {error.filename}: {error.strerror}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

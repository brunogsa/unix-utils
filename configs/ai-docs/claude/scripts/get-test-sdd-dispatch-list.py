#!/usr/bin/env python3
# get-test-sdd-dispatch-list.py - list test-sdd findings for
#   tdd-coder.
#
# Usage:
#   get-test-sdd-dispatch-list.py <verdict-path>
#     [--today YYYY-MM-DD]
#
# verdict-path: a verdict_test-sdd_*.md, or a merged
#   verdict_quality-gate_*.md (only [test-sdd] findings listed).
#
# stdin: none.
#
# stdout: heading line of each finding to dispatch, verbatim,
#   one per line in file order; SKIPPED, INVALID,
#   [Pre-Existing], [Harness] and [Intent] findings are left
#   out; empty when none qualify.
#
# stderr: one line per heading with no farol once its legacy
#   read has ended; that heading is not listed.
# exit: 0 success, 1 unreadable verdict file, 2 bad arguments
import argparse
import importlib.util
import re
import sys
from datetime import date
from pathlib import Path

UNPLANNED_TESTS_FINDING_TITLE = "Unplanned tests added by the branch"

TEST_SDD_TAG = "test-sdd"

# A heading with none of these tags reads as test-sdd, so a new
# lens goes here as well as in the merge-check regex of
# skills/quality-gate/SKILL.md, which must list these same 5
# tags.
LENS_TAGS = {"auto-review", "refactor", "metrics", "scout", TEST_SDD_TAG}

SEVERITY_TAGS = ("Important", "Recommended", "Nit")

# Verdicts written before the scale moved to Important /
# Recommended / Nit still sit untracked in users' CWDs, so the
# old tags still read. Remove this legacy read on 2026-12-31.
LEGACY_SEVERITY_TAGS = ("HIGH", "MEDIUM", "LOW")

# Headings without a farol before the severity tag are still
# read through this day, ISO-8601 2026-12-25, and reported as
# unparsed from the day after. Delete the legacy read once it
# passes.
LEGACY_HEADING_LAST_DAY = date(2026, 12, 25)

FAROLS = "🔴🟡🟢"

# Optional mark before the farol: [Done], or the selection
# mark [AI!], [AI!: <message>] or [AI! <message>]. Then the
# farol and a space; the `farol` group is empty in a legacy
# heading.
#
# Further bracket tags may follow the severity, as in a merged
# verdict: [Recommended][refactor][LINTER GAP].
FINDING_HEADING = re.compile(
    r"^### \d+\. (?:\[Done\]|\[AI!(?:[: ][^\]]*)?\])?"
    rf"(?:(?P<farol>[{FAROLS}]) )?"
    rf"\[(?:{'|'.join(SEVERITY_TAGS + LEGACY_SEVERITY_TAGS)})\]"
    r"(?P<tags>(?:\[[^\]]*\])*) (?P<title>.*?)\s*$"
)

BRACKET_TAG = re.compile(r"\[([^\]]*)\]")

# A [Pre-Existing], [Harness] or [Intent] finding from any leg
# never enters the dispatch list: the branch did not introduce
# it, or it is routed to the harness backlog or the author.
# Same set as get-fix-apply-list.py (which also skips [Done]).
EXCLUDED_TAGS = {"Pre-Existing", "Harness", "Intent"}

# Any finding heading, dispatchable or not: it ends the
# previous finding's body.
FINDING_START = re.compile(r"^### \d+\. ")

# A ruling /address-verdicts wrote into a finding body at
# column 0 - SKIPPED ( or INVALID ( - makes the finding final,
# so it is never dispatched again.
RULING_ANNOTATION = re.compile(r"^(?:SKIPPED|INVALID) \(")


def is_test_sdd_finding(heading):
    tags = set(BRACKET_TAG.findall(heading["tags"]))
    return TEST_SDD_TAG in tags or not tags & LENS_TAGS

PARSE_FENCES_PATH = Path(__file__).with_name("parse-fences.py")


def load_toggle_fence():
    spec = importlib.util.spec_from_file_location("parse_fences", PARSE_FENCES_PATH)
    if spec is None or spec.loader is None:
        raise ImportError(f"cannot load {PARSE_FENCES_PATH}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.toggle_fence


def read_verdict(path):
    try:
        return Path(path).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as error:
        print(
            f"get-test-sdd-dispatch-list.py: cannot read {path}: {error}",
            file=sys.stderr,
        )
        sys.exit(1)


def is_dispatchable_heading(heading):
    if heading["title"] == UNPLANNED_TESTS_FINDING_TITLE:
        return False
    if set(BRACKET_TAG.findall(heading["tags"])) & EXCLUDED_TAGS:
        return False
    return is_test_sdd_finding(heading)


def iter_lines_outside_fences(verdict_text):
    toggle_fence = load_toggle_fence()
    fence_state = (False, "", 0)
    for line in verdict_text.splitlines():
        previous_state = fence_state
        fence_state = toggle_fence(line, *fence_state)
        is_inside_fence = previous_state[0] or fence_state[0]
        if not is_inside_fence:
            yield line


def is_expired_legacy_heading(heading, today):
    return heading["farol"] is None and today > LEGACY_HEADING_LAST_DAY


def list_dispatchable_headings(verdict_text, today):
    """Return (dispatchable headings, unparsed headings).

    The second holds headings with no farol, past the
    legacy read.
    """
    findings = []
    unparsed_headings = []
    current_finding = None
    for line in iter_lines_outside_fences(verdict_text):
        if FINDING_START.match(line) or line.startswith("## "):
            current_finding = None
            heading = FINDING_HEADING.match(line)
            if heading is None:
                continue
            if is_expired_legacy_heading(heading, today):
                unparsed_headings.append(line)
            elif is_dispatchable_heading(heading):
                current_finding = {"heading": line, "is_ruled": False}
                findings.append(current_finding)
        elif current_finding and RULING_ANNOTATION.match(line):
            current_finding["is_ruled"] = True
    headings = [f["heading"] for f in findings if not f["is_ruled"]]
    return headings, unparsed_headings


def main():
    parser = argparse.ArgumentParser(
        description="Print the test-sdd finding headings that go to "
        "tdd-coder, leaving out the unplanned-tests finding."
    )
    parser.add_argument(
        "verdict",
        help="path to a verdict_test-sdd_*.md or a merged "
        "verdict_quality-gate_*.md",
    )
    parser.add_argument(
        "--today",
        type=date.fromisoformat,
        default=date.today(),
        help="the date that decides whether a heading with no farol "
        "is still read (default: the real date)",
    )
    arguments = parser.parse_args()
    headings, unparsed_headings = list_dispatchable_headings(
        read_verdict(arguments.verdict), arguments.today
    )
    for heading in headings:
        print(heading)
    for heading in unparsed_headings:
        print(
            "get-test-sdd-dispatch-list.py: unparsed heading, no farol "
            f"(read ended {LEGACY_HEADING_LAST_DAY.isoformat()}): {heading}",
            file=sys.stderr,
        )


if __name__ == "__main__":
    main()
